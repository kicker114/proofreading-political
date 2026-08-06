#!/usr/bin/env python3
"""
verify_political.py — Phase 3: Web verification for political findings.

Two-phase design（借鉴 proofread-deep/scripts/verify_changes.py）:

Phase 1 --collect:
  扫描 results/*.json 中 needs_verification=true 的 findings,
  按统一 query fingerprint 聚类，输出 _verification_plan.json

Phase 2 --apply:
  读取 verification agents 的输出结果，同一查询结果回写全部对应 findings。
  核验结果协议见 references/verification-prompt.md：每条必须带非空
  source_urls 且 fingerprint 逐字复制自 _verification_plan.json；无来源的
  结果会被 rejected_no_source 拒绝，不会回写任何 finding。

Usage:
    python3 verify_political.py <output_dir> --collect
    python3 verify_political.py <output_dir> --apply <verification_results.json>
    python3 verify_political.py <output_dir> --summary
    python3 verify_political.py <output_dir> --check [--strict]
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from review_state import (  # noqa: E402
    finding_query,
    has_authoritative_source,
    query_fingerprint,
    write_json_atomic,
)


# ── Clustering ───────────────────────────────────────────────────────

# Verification query topic clusters (keyword-based)
CLUSTER_TOPICS = {
    'territory_sovereignty': [
        '台湾', 'Taiwan', '一个中国', '领土', '主权',
        '西藏', 'Tibet', '新疆', 'Xinjiang', '钓鱼岛',
        '南海', '藏南', '香港', 'Hong Kong',
    ],
    'historical_event': [
        '历史', '事件', '革命', '战争', '运动', '近代',
        'Cultural Revolution', 'Great Leap', '建国', '解放',
    ],
    'leader_evaluation': [
        '毛泽东', '周恩来', '邓小平', '习近平', '领导人',
        'Mao', 'Xi Jinping', '蒋介石', '评价',
    ],
    'ideology_political': [
        '意识形态', '社会主义', '价值观', '民主', '自由',
        '极权', 'totalitarian', 'authoritarian', 'human rights',
    ],
    'economic_data': [
        'GDP', '增长', '财政', '经济', '数据', '统计',
        '通胀', 'CPI', '失业', '贸易',
    ],
    'foreign_policy': [
        '外交', '国际', '联合国', '制裁', '关系',
        '一带一路', '倡议', 'global',
    ],
}

_TOPIC_CACHE = {}


def _classify_query(query: str) -> str:
    """Classify a verification query into a topic cluster."""
    if query in _TOPIC_CACHE:
        return _TOPIC_CACHE[query]
    query_lower = query.lower()
    for topic, keywords in CLUSTER_TOPICS.items():
        for kw in keywords:
            if kw.lower() in query_lower:
                _TOPIC_CACHE[query] = topic
                return topic
    _TOPIC_CACHE[query] = 'general'
    return 'general'


def _query_fingerprint(query: str) -> str:
    """Shared online/verify query fingerprint."""
    return query_fingerprint(query)


def _result_files(output_dir):
    results_dir = os.path.join(output_dir, 'results')
    if not os.path.isdir(results_dir):
        return []
    return [
        os.path.join(results_dir, fname)
        for fname in sorted(os.listdir(results_dir))
        if fname.endswith('.json') and not fname.startswith('_')
    ]


def _load_result(path):
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    issues = data.get('issues', []) if isinstance(data, dict) else data
    return data, issues if isinstance(issues, list) else []


# ── Phase 1: Collect ─────────────────────────────────────────────────

def collect(output_dir: str):
    """Scan unresolved findings and retain all targets for each query."""
    files = _result_files(output_dir)
    if not files:
        print(f'No results directory: {os.path.join(output_dir, "results")}', file=sys.stderr)
        return 0

    groups = {}
    total = skipped_sourced = skipped_no_query = 0
    for fpath in files:
        try:
            _, issues = _load_result(fpath)
        except (OSError, json.JSONDecodeError):
            continue
        for i, issue in enumerate(issues):
            if not isinstance(issue, dict) or not issue.get('needs_verification'):
                continue
            total += 1
            if has_authoritative_source(issue):
                skipped_sourced += 1
                continue
            query = finding_query(issue)
            fp = _query_fingerprint(query)
            if not fp:
                skipped_no_query += 1
                continue
            group = groups.setdefault(fp, {
                'query': query,
                'fingerprint': fp,
                'topic': _classify_query(query),
                'targets': [],
            })
            group['targets'].append({'file': os.path.basename(fpath), 'index': i})

    if not groups:
        print('No unresolved items needing verification found.', file=sys.stderr)
        return 0

    clusters = defaultdict(list)
    for group in groups.values():
        clusters[group['topic']].append({
            'query': group['query'],
            'fingerprint': group['fingerprint'],
            'targets': group['targets'],
        })

    plan = {
        'schema': 'proofreading-political.verification-plan.v2',
        'total_candidates': total,
        'pending_targets': sum(len(group['targets']) for group in groups.values()),
        'unique_queries': len(groups),
        'skipped_authoritatively_sourced': skipped_sourced,
        'skipped_without_query': skipped_no_query,
        'clusters': dict(clusters),
    }

    plan_path = os.path.join(output_dir, '_verification_plan.json')
    write_json_atomic(plan_path, plan)
    print(f'Verification plan written: {plan_path}', file=sys.stderr)
    print(f'  Pending targets: {plan["pending_targets"]}', file=sys.stderr)
    print(f'  Unique queries: {len(groups)}', file=sys.stderr)
    print(f'  Already sourced: {skipped_sourced}', file=sys.stderr)
    for topic, items in sorted(clusters.items()):
        print(f'    {topic}: {len(items)} queries', file=sys.stderr)
    return len(clusters)


# ── Phase 2: Apply ────────────────────────────────────────────────────

def _verification_urls(v):
    source_urls = v.get('source_urls') or []
    values = source_urls if isinstance(source_urls, list) else [source_urls]
    values.append(v.get('source_url'))
    evidence = v.get('evidence')
    if isinstance(evidence, dict):
        values.append(evidence.get('url'))
    elif isinstance(evidence, list):
        for item in evidence:
            values.append(item.get('url') if isinstance(item, dict) else item)
    elif isinstance(evidence, str):
        values += re.findall(r'https?://\S+', evidence)
    urls = []
    for value in values:
        if isinstance(value, str):
            matches = re.findall(r'https?://\S+', value)
            for url in matches:
                if url not in urls:
                    urls.append(url)
    return urls


def _append_reason(issue, label, evidence):
    if not evidence:
        return
    text = (json.dumps(evidence, ensure_ascii=False, separators=(',', ':'))
            if isinstance(evidence, (dict, list)) else str(evidence))
    addition = f'{label}: {text}'
    reason = str(issue.get('reason') or '')
    if addition not in reason:
        issue['reason'] = f'{reason} | {addition}' if reason else addition


def _apply_verification(issue, v, urls):
    status = str(v.get('status', 'CONFIRMED')).upper()
    if status not in ('CONFIRMED', 'CORRECTED', 'REFUTED'):
        return 'not_found'
    if not urls:
        return 'rejected_no_source'

    if status == 'CONFIRMED':
        issue['verification_status'] = 'confirmed'
        _append_reason(issue, '核实', v.get('evidence'))
        stat = 'confirmed'
    elif status == 'CORRECTED':
        issue['verification_status'] = 'corrected'
        if v.get('corrected_text') is not None:
            issue['suggested'] = v['corrected_text']
        _append_reason(issue, '更正', v.get('evidence'))
        stat = 'corrected'
    else:
        issue['verification_status'] = 'refuted'
        issue['fix_class'] = 'polish'
        _append_reason(issue, '未确认', v.get('evidence'))
        stat = 'refuted'

    source_urls = issue.setdefault('source_urls', [])
    for url in urls:
        if url not in source_urls:
            source_urls.append(url)
    issue['needs_verification'] = False
    issue.pop('verification_query', None)
    return stat


def _verification_fingerprint(v, loaded):
    fp = (v.get('fingerprint') or v.get('finding_fingerprint') or
          v.get('query_fingerprint'))
    if fp:
        return str(fp)
    if v.get('query'):
        return _query_fingerprint(str(v['query']))

    # Backward compatibility: resolve legacy file/index, then fan out by query.
    finding_file = str(v.get('file') or '')
    try:
        finding_idx = int(v.get('index', -1))
    except (TypeError, ValueError):
        return ''
    if finding_file in loaded:
        issues = loaded[finding_file][1]
        if (0 <= finding_idx < len(issues) and
                isinstance(issues[finding_idx], dict)):
            return _query_fingerprint(finding_query(issues[finding_idx]))
    return ''


def apply_results(output_dir: str, results_path: str):
    """Apply one sourced verification to all findings with the same query."""
    results_dir = os.path.join(output_dir, 'results')
    with open(results_path, 'r', encoding='utf-8') as f:
        vdata = json.load(f)
    verifications = vdata.get('verifications', [])
    if not verifications:
        print('No verifications in results file.', file=sys.stderr)
        return {}

    loaded = {}
    for fpath in _result_files(output_dir):
        try:
            loaded[os.path.basename(fpath)] = _load_result(fpath)
        except (OSError, json.JSONDecodeError):
            continue

    targets = defaultdict(list)
    for fname, (_, issues) in loaded.items():
        for issue in issues:
            if (not isinstance(issue, dict) or
                    not issue.get('needs_verification') or
                    has_authoritative_source(issue)):
                continue
            fp = _query_fingerprint(finding_query(issue))
            if fp:
                targets[fp].append((fname, issue))

    stats = {
        'confirmed': 0, 'corrected': 0, 'refuted': 0,
        'not_found': 0, 'rejected_no_source': 0,
    }
    changed_files = set()
    applied = set()
    for v in verifications:
        if not isinstance(v, dict):
            continue
        fp = _verification_fingerprint(v, loaded)
        if not fp:
            stats['not_found'] += 1
            continue
        if fp in applied:
            continue
        applied.add(fp)
        matches = targets.get(fp, [])
        if not matches:
            stats['not_found'] += 1
            continue
        urls = _verification_urls(v)
        for fname, issue in matches:
            stat = _apply_verification(issue, v, urls)
            stats[stat] += 1
            if stat in ('confirmed', 'corrected', 'refuted'):
                changed_files.add(fname)

    for fname in changed_files:
        data, issues = loaded[fname]
        if isinstance(data, dict) and 'issues' in data:
            data['issues'] = issues
        else:
            data = issues
        write_json_atomic(os.path.join(results_dir, fname), data)

    summary_data = {'stats': stats, 'timestamp': datetime.now().isoformat()}
    write_json_atomic(os.path.join(results_dir, '_verification_summary.json'), summary_data)
    print(f'Verification applied. Stats: {stats}', file=sys.stderr)
    return stats


# ── Phase 3: Summary ──────────────────────────────────────────────────

def summary(output_dir: str):
    """Show verification status summary."""
    plan_path = os.path.join(output_dir, '_verification_plan.json')
    summary_path = os.path.join(output_dir, 'results', '_verification_summary.json')

    if os.path.exists(plan_path):
        with open(plan_path, 'r', encoding='utf-8') as f:
            plan = json.load(f)
        print(f'Pending verification: {plan.get("unique_queries", 0)} queries, '
              f'{plan.get("pending_targets", plan.get("total_items", 0))} targets')
    else:
        print('No verification plan found.')

    if os.path.exists(summary_path):
        with open(summary_path, 'r', encoding='utf-8') as f:
            s = json.load(f)
        print(f'Completed verification: {s.get("stats", {})}')
    else:
        print('No completed verification summary found.')


# ── Phase 3b: Coverage check ──────────────────────────────────────────

def check(output_dir: str, strict: bool = False) -> bool:
    """Read-only verification coverage report; --strict makes hard gaps fail.

    Returns True when no hard gap exists (caller maps to exit 0/1).

    Hard gap (only meaningful when items are still pending verification):
      - plan exists but results/_verification_summary.json is missing
        → --apply never ran or never succeeded;
      - the latest --apply rejected every result (rejected_no_source > 0 and
        confirmed+corrected+refuted == 0) → verification output violated
        references/verification-prompt.md (missing source_urls / fingerprint).
    """
    plan_path = os.path.join(output_dir, '_verification_plan.json')
    summary_path = os.path.join(output_dir, 'results', '_verification_summary.json')
    plan_exists = os.path.exists(plan_path)
    summary_exists = os.path.exists(summary_path)

    # Items still unresolved: needs_verification and not authoritatively sourced.
    remaining = 0
    for fpath in _result_files(output_dir):
        try:
            _, issues = _load_result(fpath)
        except (OSError, json.JSONDecodeError):
            continue
        for issue in issues:
            if (isinstance(issue, dict) and issue.get('needs_verification')
                    and not has_authoritative_source(issue)):
                remaining += 1

    plan_queries = plan_targets = 0
    if plan_exists:
        try:
            plan = load_json_or_default(plan_path)
            plan_queries = int(plan.get('unique_queries', 0) or 0)
            plan_targets = int(plan.get('pending_targets', 0) or 0)
        except (TypeError, ValueError, AttributeError):
            plan_queries = plan_targets = 0

    stats = {}
    if summary_exists:
        try:
            stats = load_json_or_default(summary_path).get('stats', {})
        except AttributeError:
            stats = {}
    applied = sum(int(stats.get(k, 0) or 0)
                  for k in ('confirmed', 'corrected', 'refuted'))
    rejected = int(stats.get('rejected_no_source', 0) or 0)

    print(f'验证计划: {"存在" if plan_exists else "无"}'
          f'（{plan_queries} 查询 / {plan_targets} 目标）' if plan_exists
          else '验证计划: 无（从未 --collect 或无待核项）')
    if summary_exists:
        print(f'最近一次回写: confirmed {stats.get("confirmed", 0)} / '
              f'corrected {stats.get("corrected", 0)} / '
              f'refuted {stats.get("refuted", 0)}'
              + (f' / 缺来源被拒 {rejected}' if rejected else ''))
    else:
        print('已回写: 无（results/_verification_summary.json 缺失）')
    print(f'剩余待核: {remaining}')

    gaps = []
    if remaining > 0 and not summary_exists:
        gaps.append(f'{remaining} 条待核但验证从未回写（--apply 未运行或失败）')
    elif remaining > 0 and applied == 0 and rejected > 0:
        gaps.append(f'验证结果全部被拒（{rejected} 条缺 source_urls）——'
                    '未遵循 references/verification-prompt.md，'
                    '见 "无来源不输出" 条款')
    for gap in gaps:
        print(f'  ⚠ {gap}')
    if gaps:
        print('  提示：先按 references/verification-prompt.md 派发核实 agent 并 --apply，'
              '确认回写后再进入报告与写回阶段。')
        if strict:
            print('  （--strict 命中缺口 → 返回非零）')
    return not gaps


def load_json_or_default(path):
    """Small local helper: read JSON or return {} (never raise here)."""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


# ── Main ─────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description='Political verification pass — Phase 3')
    ap.add_argument('output_dir', help='Output directory')
    ap.add_argument('--collect', action='store_true',
                    help='Phase 1: Collect needs_verification items and cluster')
    ap.add_argument('--apply', metavar='RESULTS_JSON',
                    help='Phase 2: Apply verification agent results')
    ap.add_argument('--summary', action='store_true',
                    help='Phase 3: Show verification status')
    ap.add_argument('--check', action='store_true',
                    help='Phase 3b: 只读报告验证覆盖状态（剩余待核/回写/缺口）')
    ap.add_argument('--strict', action='store_true',
                    help='配合 --check：存在硬缺口（未回写/全部被拒）时返回非零')
    args = ap.parse_args()

    if args.collect:
        collect(args.output_dir)
    elif args.apply:
        apply_results(args.output_dir, args.apply)
    elif args.summary:
        summary(args.output_dir)
    elif args.check:
        ok = check(args.output_dir, args.strict)
        # 默认只读报告（exit 0）；仅 --strict 把缺口升级为门禁（exit 1）
        sys.exit(1 if (args.strict and not ok) else 0)
    else:
        ap.print_help()


if __name__ == '__main__':
    main()
