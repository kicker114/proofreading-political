#!/usr/bin/env python3
"""
verify_political.py — Phase 3: Web verification for political findings.

Two-phase design（借鉴 proofread-deep/scripts/verify_changes.py）:

Phase 1 --collect:
  扫描 results/*.json 中 needs_verification=true && category="political" 的 findings,
  按 verification_query 聚类，输出 _verification_plan.json

Phase 2 --apply:
  读取 verification agents 的输出結果，回写 findings

Usage:
    python3 verify_political.py <output_dir> --collect
    python3 verify_political.py <output_dir> --apply <verification_results.json>
    python3 verify_political.py <output_dir> --summary
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict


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
    """Normalize a query string for dedup comparison."""
    return re.sub(r'\s+', '', query.lower())[:60]


# ── Phase 1: Collect ─────────────────────────────────────────────────

def collect(output_dir: str):
    """Scan results/*.json for needs_verification items, cluster by topic."""
    results_dir = os.path.join(output_dir, 'results')
    if not os.path.exists(results_dir):
        print(f'No results directory: {results_dir}', file=sys.stderr)
        return 0

    items = []
    for fname in sorted(os.listdir(results_dir)):
        if not fname.endswith('.json'):
            continue
        if fname.startswith('_'):
            continue
        fpath = os.path.join(results_dir, fname)
        with open(fpath, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                continue

        issues = data.get('issues', []) if isinstance(data, dict) else data
        for i, issue in enumerate(issues):
            if (issue.get('needs_verification') and
                    issue.get('category') == 'political'):
                items.append({
                    'file': fname,
                    'index': i,
                    'query': issue.get('verification_query', ''),
                    'topic': _classify_query(issue.get('verification_query', '')),
                    'finding': issue,
                })

    if not items:
        print('No items needing verification found.', file=sys.stderr)
        return 0

    # Dedup by normalized query
    seen = set()
    unique = []
    for item in items:
        fp = _query_fingerprint(item['query'])
        if fp not in seen:
            seen.add(fp)
            unique.append(item)

    # Cluster by topic
    clusters = defaultdict(list)
    for item in unique:
        clusters[item['topic']].append(item)

    plan = {
        'total_items': len(items),
        'unique_queries': len(unique),
        'clusters': {
            topic: [
                {
                    'query': item['query'],
                    'file': item['file'],
                    'index': item['index'],
                    'finding_fingerprint': _query_fingerprint(item['query']),
                }
                for item in cluster_items
            ]
            for topic, cluster_items in clusters.items()
        }
    }

    plan_path = os.path.join(output_dir, '_verification_plan.json')
    with open(plan_path, 'w', encoding='utf-8') as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    print(f'Verification plan written: {plan_path}', file=sys.stderr)
    print(f'  Total items needing verify: {len(items)}', file=sys.stderr)
    print(f'  Unique queries: {len(unique)}', file=sys.stderr)
    print(f'  Clusters: {len(clusters)}', file=sys.stderr)
    for topic, items in sorted(clusters.items()):
        print(f'    {topic}: {len(items)} queries', file=sys.stderr)
    return len(clusters)


# ── Phase 2: Apply ────────────────────────────────────────────────────

def apply_results(output_dir: str, results_path: str):
    """Apply verification agent results back to findings."""
    results_dir = os.path.join(output_dir, 'results')

    # Load verification results
    with open(results_path, 'r', encoding='utf-8') as f:
        vdata = json.load(f)

    verifications = vdata.get('verifications', [])
    if not verifications:
        print('No verifications in results file.', file=sys.stderr)
        return

    stats = {'confirmed': 0, 'corrected': 0, 'refuted': 0, 'not_found': 0}

    for v in verifications:
        finding_file = v.get('file', '')
        finding_idx = v.get('index', -1)

        if not finding_file:
            continue

        fpath = os.path.join(results_dir, finding_file)
        if not os.path.exists(fpath):
            stats['not_found'] += 1
            continue

        with open(fpath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        issues = data.get('issues', []) if isinstance(data, dict) else data
        if finding_idx < 0 or finding_idx >= len(issues):
            stats['not_found'] += 1
            continue

        issue = issues[finding_idx]
        status = v.get('status', 'CONFIRMED')

        if status == 'CONFIRMED':
            issue['verification_status'] = 'confirmed'
            if v.get('evidence'):
                issue['reason'] = issue.get('reason', '') + f' | 核实: {v["evidence"]}'
            if v.get('source_url'):
                issue.setdefault('source_urls', []).append(v['source_url'])
            stats['confirmed'] += 1

        elif status == 'CORRECTED':
            issue['verification_status'] = 'corrected'
            if v.get('corrected_text'):
                issue['suggested'] = v['corrected_text']
            if v.get('evidence'):
                issue['reason'] = issue.get('reason', '') + f' | 更正: {v["evidence"]}'
            if v.get('source_url'):
                issue.setdefault('source_urls', []).append(v['source_url'])
            stats['corrected'] += 1

        elif status == 'REFUTED':
            issue['verification_status'] = 'refuted'
            # Downgrade to polish (no auto-correct)
            issue['fix_class'] = 'polish'
            if v.get('evidence'):
                issue['reason'] = issue.get('reason', '') + f' | 未确认: {v["evidence"]}'
            stats['refuted'] += 1

        # Clear verification flags
        issue['needs_verification'] = False
        issue.pop('verification_query', None)

        # Write back
        if isinstance(data, dict) and 'issues' in data:
            data['issues'] = issues
        with open(fpath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # Write verification summary
    summary = {
        'stats': stats,
        'timestamp': __import__('datetime').datetime.now().isoformat(),
    }
    summary_path = os.path.join(output_dir, 'results', '_verification_summary.json')
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(f'Verification applied. Stats: {stats}', file=sys.stderr)


# ── Phase 3: Summary ──────────────────────────────────────────────────

def summary(output_dir: str):
    """Show verification status summary."""
    plan_path = os.path.join(output_dir, '_verification_plan.json')
    summary_path = os.path.join(output_dir, 'results', '_verification_summary.json')

    if os.path.exists(plan_path):
        with open(plan_path, 'r', encoding='utf-8') as f:
            plan = json.load(f)
        print(f'Pending verification: {plan.get("unique_queries", 0)} queries in '
              f'{len(plan.get("clusters", {}))} clusters')
    else:
        print('No verification plan found.')

    if os.path.exists(summary_path):
        with open(summary_path, 'r', encoding='utf-8') as f:
            s = json.load(f)
        print(f'Completed verification: {s.get("stats", {})}')
    else:
        print('No completed verification summary found.')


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
    args = ap.parse_args()

    if args.collect:
        collect(args.output_dir)
    elif args.apply:
        apply_results(args.output_dir, args.apply)
    elif args.summary:
        summary(args.output_dir)
    else:
        ap.print_help()


if __name__ == '__main__':
    main()
