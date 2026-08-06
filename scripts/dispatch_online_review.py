#!/usr/bin/env python3
"""dispatch_online_review.py — 联网通读审校 Pass 的 Agent 调度计划生成器。

读取 output 目录的 chunks/，生成 _online_review_plan.txt：
  1. 书稿画像 agent（1 个）：通读全文 → _online_book_profile.md
  2. 每 chunk 联网审校 agent（N 个）：读画像 + chunk → chunks/political_online_chunk{N}.json

主 Claude session 按计划派发 Agent（≤3 并发、即时补位），产出合并：
  merge_results.py  → results/political_online.json
  gate_online_findings.py → 证据门禁（无出处 must_fix 降级 verify）

Usage:
    python3 dispatch_online_review.py <output_dir> [--model flash|pro]
                                      [--skip N...] [--profile-only]
    python3 dispatch_online_review.py <output_dir> --list [--json]
    python3 dispatch_online_review.py <output_dir> --check-coverage [--require-phase2]
"""

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from review_state import (  # noqa: E402
    CHUNK_RESULT_SCHEMA,
    PROFILE_SCHEMA,
    chunk_result_is_complete,
    chunk_result_legacy_format,
    chunk_result_path,
    chunk_sha256,
    load_json,
    profile_cache_is_valid,
    source_sha256,
    write_json_atomic,
)

# settings.json 实配：haiku→deepseek-v4-flash，opus→deepseek-v4-pro
MODEL_PARAM = {
    'flash': 'model="haiku"',
    'pro': 'model="opus"',
}


def script_dir():
    return SCRIPT_DIR


def list_chunks(output_dir):
    chunks_dir = os.path.join(output_dir, 'chunks')
    if not os.path.isdir(chunks_dir):
        return []
    files = sorted(glob.glob(os.path.join(chunks_dir, '_chunk_*.txt')))
    chunks = []
    for f in files:
        m = re.search(r'_chunk_(\d+)\.txt$', f)
        if m:
            chunks.append(int(m.group(1)))
    return sorted(chunks)


def check_completed(output_dir, chunk_n, review_type='online', source_hash=None,
                    chunk_hash=None):
    """Only a schema- and hash-matched result is complete; issues may be empty."""
    try:
        source_hash = source_hash or source_sha256(output_dir)
        chunk_hash = chunk_hash or chunk_sha256(output_dir, chunk_n)
    except OSError:
        return False
    return chunk_result_is_complete(
        chunk_result_path(output_dir, review_type, chunk_n),
        review_type=review_type,
        chunk=chunk_n,
        source_hash=source_hash,
        chunk_hash=chunk_hash,
    )


def parse_chunk_ranges(output_dir):
    """Parse chunks/_chunks.txt into {chunk_n: (first_p, last_p)}."""
    ranges = {}
    idx = os.path.join(output_dir, 'chunks', '_chunks.txt')
    if not os.path.exists(idx):
        return ranges
    with open(idx, encoding='utf-8') as f:
        for line in f:
            m = re.match(r'chunk (\d+): P(\d+)-P(\d+)', line.strip())
            if m:
                ranges[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
    return ranges


def parse_p_ranges(output_dir):
    """Parse chunks/_chunks.txt into {chunk_n: 'P{first}-P{last}'}"""
    return {
        n: f'P{bounds[0]}-P{bounds[1]}'
        for n, bounds in parse_chunk_ranges(output_dir).items()
    }


def _profile_legacy(output_dir, source_hash):
    """True when a profile exists but cannot be trusted for the current source.

    A profile written before the meta/source-hash binding (no .meta.json, or a
    meta that does not match the current source) is unusable as a cache hit.
    Distinguishing this from "no profile at all" tells the operator the file
    will be overwritten rather than created from scratch.
    """
    profile_path = os.path.join(output_dir, '_online_book_profile.md')
    if not os.path.exists(profile_path):
        return False
    return not profile_cache_is_valid(output_dir, source_hash)


def political_hit_chunks(output_dir):
    """Map every non-trivial deterministic hit to one containing chunk."""
    data = load_json(os.path.join(output_dir, '_political_hits.json'), {})
    hits = data.get('hits', []) if isinstance(data, dict) else []
    ranges = parse_chunk_ranges(output_dir)
    selected = set()
    for hit in hits:
        if not isinstance(hit, dict) or hit.get('risk_level') in ('info', 'trigger_only'):
            continue
        try:
            pn = int(hit['pn'])
        except (KeyError, TypeError, ValueError):
            continue
        for n, (first, last) in sorted(ranges.items()):
            if first <= pn <= last:
                selected.add(n)
                break
    return sorted(selected)


def build_status(output_dir, skip=None):
    """Return resume state and persist it for workflow invocation."""
    skip = set(skip or ())
    root = os.path.abspath(output_dir)
    chunks = list_chunks(root)
    if not chunks:
        raise ValueError(f'no chunks found in {root}/chunks/')
    doc_txt = os.path.join(root, '_document_text.txt')
    if not os.path.exists(doc_txt):
        raise ValueError(f'source text not found: {doc_txt}')

    source_hash = source_sha256(root)
    chunk_hashes = {n: chunk_sha256(root, n) for n in chunks}

    def split(review_type, candidates):
        completed, pending, legacy = [], [], []
        for n in candidates:
            if check_completed(root, n, review_type, source_hash, chunk_hashes[n]):
                completed.append(n)
            elif n not in skip:
                if chunk_result_legacy_format(
                        chunk_result_path(root, review_type, n)):
                    legacy.append(n)
                pending.append(n)
        return completed, pending, legacy

    p2_candidates = political_hit_chunks(root)
    completed_online, pending_online, legacy_online = split('online', chunks)
    completed_p2, pending_p2, legacy_p2 = split('phase2', p2_candidates)
    status = {
        'schema': 'proofreading-political.dispatch.v1',
        'output_dir': root,
        'source_sha256': source_hash,
        'profile_cached': profile_cache_is_valid(root, source_hash),
        'profile_legacy': _profile_legacy(root, source_hash),
        'chunks': chunks,
        'chunk_sha256': {str(n): value for n, value in chunk_hashes.items()},
        'online': {
            'pending': pending_online,
            'completed': completed_online,
            'legacy': legacy_online,
        },
        'phase2': {
            'candidates': p2_candidates,
            'pending': pending_p2,
            'completed': completed_p2,
            'legacy': legacy_p2,
        },
        'skipped': sorted(set(skip).intersection(chunks)),
    }
    write_json_atomic(os.path.join(root, '_online_review_state.json'), status)
    return status


def result_contract(review_type, n, source_hash, chunk_hash):
    return json.dumps({
        'schema': CHUNK_RESULT_SCHEMA,
        'review_type': review_type,
        'chunk': n,
        'source_sha256': source_hash,
        'chunk_sha256': chunk_hash,
        'issues': [],
    }, ensure_ascii=False, separators=(',', ':'))


def build_plan(output_dir, model='flash', skip=None, profile_only=False):
    try:
        status = build_status(output_dir, skip)
    except ValueError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return None

    root = status['output_dir']
    chunks = status['chunks']
    source_hash = status['source_sha256']
    prompt_path = os.path.join(script_dir(), '..', 'references', 'online-review-prompt.md')
    model_param = MODEL_PARAM.get(model, MODEL_PARAM['flash'])
    ranges = parse_p_ranges(output_dir)

    lines = [
        f'# 联网通读审校 Pass 调度计划',
        f'# Output: {root}',
        f'# Source SHA-256: {source_hash}',
        f'# Model: {model} → {model_param}',
        f'# Chunks: {len(chunks)}',
        f'# Generated: {datetime.now().isoformat(timespec="minutes")}',
        '',
        '## 执行顺序',
        '1. 画像缓存未命中时先派发 Agent 0。',
        '2. 再逐批派发待执行 chunk agent（≤3 并发、即时补位）。',
        '3. 全部完成后：merge_results.py → gate_online_findings.py。',
        '',
    ]

    if status['profile_cached']:
        lines += ['### Agent 0 — 书稿画像（源哈希匹配，复用缓存）', '']
    else:
        profile_meta = json.dumps({
            'schema': PROFILE_SCHEMA,
            'source_sha256': source_hash,
        }, ensure_ascii=False, separators=(',', ':'))
        lines += [
            '### Agent 0 — 书稿画像（前置，须先完成）',
            '```',
            'Agent(',
            '  prompt=f"""',
            '  你是政策书稿审校的「书稿画像」分析 agent。',
            f'  Read: {prompt_path}',
            f'  Read: {root}/_document_text.txt',
            f'  输出画像: {root}/_online_book_profile.md（紧凑要点式，≤40 行）',
            f'  输出元数据: {root}/_online_book_profile.meta.json',
            f'  元数据必须精确为: {profile_meta}',
            '  覆盖书稿类型、时间框架、关键时间锚点、术语、领导人职务、重要文件引述及时效风险。',
            f'  """, {model_param}, run_in_background=True)',
            '```',
            '',
        ]

    if profile_only:
        lines += ['# --profile-only：仅书稿画像，不生成 chunk agent。', '']
    else:
        for n in status['online']['pending']:
            title = ranges.get(n, f'chunk {n}')
            contract = result_contract('online', n, source_hash,
                                       status['chunk_sha256'][str(n)])
            lines += [
                f'### Chunk {n} — 联网通读审校（{title}）',
                '```',
                'Agent(',
                '  prompt=f"""',
                '  你是政策书稿联网审校专家，执行七维审校：时效纠偏/政策口径/领导人讲话·职务/概念常识/逻辑连贯/术语一致/重要文件引述。',
                f'  Read: {prompt_path}',
                f'  Read: {root}/_online_book_profile.md',
                f'  Read: {root}/chunks/_chunk_{n}.txt',
                f'  输出: {root}/chunks/political_online_chunk{n}.json',
                f'  顶层 JSON 必须为: {contract}',
                '  将 findings 写入 issues；零发现也保留 issues: [] 及全部哈希字段。',
                '  逐段按七维框架核查；外部事实须联网核实权威来源。',
                '  未查到出处不得标 must_fix（标 verify 并附 verification_query）。',
                '  自证型问题须在 reason 写明书稿内部对照依据。',
                f'  """, {model_param}, run_in_background=True)',
                '```',
                '',
            ]

    plan = '\n'.join(lines)
    plan_path = os.path.join(root, '_online_review_plan.txt')
    with open(plan_path, 'w', encoding='utf-8') as f:
        f.write(plan)

    print(f'调度计划已生成: {plan_path}')
    print(f'  Chunks: {len(chunks)} | 待执行 agent: {len(status["online"]["pending"])} '
          f'| 已完成: {len(status["online"]["completed"])}')
    print(f'  画像缓存: {"命中" if status["profile_cached"] else "未命中"}')
    if status.get('profile_legacy'):
        print('  画像为旧格式（无哈希绑定）→ 将重建')
    for name in ('online', 'phase2'):
        legacy = status[name].get('legacy', [])
        if legacy:
            print(f'  {name} 含 {len(legacy)} 个旧格式结果（视同重跑）: '
                  f'{" ".join(map(str, legacy))}')
    print(f'  模型: {model} → {model_param}')
    return plan


def print_status(status, as_json=False):
    if as_json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return
    print(f'source_sha256: {status["source_sha256"]}')
    print(f'profile: {"cached" if status["profile_cached"] else "pending"}')
    if status.get('profile_legacy'):
        print('  ⚠ 画像存在但无哈希绑定（缺 .meta.json 或源已变更）→ 将重建')
    for name in ('online', 'phase2'):
        print(f'{name} pending: {" ".join(map(str, status[name]["pending"])) or "none"}')
        print(f'{name} completed: {" ".join(map(str, status[name]["completed"])) or "none"}')
        legacy = status[name].get('legacy', [])
        if legacy:
            print(f'{name} legacy(旧格式无哈希绑定，视同重跑): '
                  f'{" ".join(map(str, legacy))}')
    legacy_all = status['online'].get('legacy', []) + status['phase2'].get('legacy', [])
    if legacy_all:
        print('')
        print('⚠ 检测到旧格式结果（裸 {"issues": [...]}，无 schema/source_sha256/chunk_sha256）。')
        print('  这些结果无法证明对应当前源文本，已视同待重跑；')
        print('  若确认源文本未变且内容可用，请手动补全 envelope 字段或重跑对应 chunk。')


def check_coverage(output_dir, require_phase2=False):
    """Hard coverage gate before merge/report/write-back.

    Every chunk must have a hash-bound online result; legacy (pre-envelope)
    results do not count and are reported. Phase 2 coverage over the political
    hit chunks is reported, and only required when --require-phase2 is set.

    Returns True when no hard gap exists.
    """
    try:
        status = build_status(output_dir)
    except ValueError as e:
        print(f'ERROR: {e}', file=sys.stderr)
        return False

    chunks = status['chunks']
    online = status['online']
    p2 = status['phase2']
    online_missing = [n for n in chunks if n not in online['completed']]
    p2_missing = [n for n in p2['candidates'] if n not in p2['completed']]

    print(f'覆盖检查: {status["output_dir"]}')
    print(f'  online: {len(online["completed"])}/{len(chunks)} 完成'
          f'（旧格式 {len(online["legacy"])}）')
    if online['legacy']:
        print(f'    ⚠ 旧格式（无哈希绑定，视同缺失）: '
              f'{" ".join(map(str, online["legacy"]))}')
    print(f'  phase2: {len(p2["completed"])}/{len(p2["candidates"])} 完成'
          f'（candidates {len(p2["candidates"])}，旧格式 {len(p2["legacy"])}）')

    gaps = []
    if online_missing:
        gaps.append(f'online 未全覆盖：缺失 {len(online_missing)} 个 chunk 结果'
                    f'（含旧格式 {len(online["legacy"])} 个）→ '
                    f'{" ".join(map(str, online_missing))}')
    if require_phase2 and p2_missing:
        gaps.append(f'phase2 未全覆盖（--require-phase2）：缺失 {len(p2_missing)} 个 → '
                    f'{" ".join(map(str, p2_missing))}')

    if gaps:
        print('')
        for gap in gaps:
            print(f'  ✗ {gap}')
        print('  请先补跑缺失 chunk（workflow 或 dispatch 计划），再 merge/报告/写回。')
        return False
    print('  无硬缺口 → 可进入 merge / 报告 / 写回。')
    return True


def main():
    ap = argparse.ArgumentParser(description='联网通读审校 Pass 调度计划生成器')
    ap.add_argument('output_dir', help='output_{docname} 目录（含 chunks/）')
    ap.add_argument('--model', default='flash', choices=['flash', 'pro'],
                    help='模型档：flash=deepseek-v4-flash（默认），pro=deepseek-v4-pro')
    ap.add_argument('--skip', nargs='*', type=int, default=[], help='跳过的 chunk 编号')
    ap.add_argument('--profile-only', action='store_true', help='仅生成书稿画像 agent')
    ap.add_argument('--list', action='store_true', help='列出哈希校验后的待执行/已完成 chunk')
    ap.add_argument('--json', action='store_true', help='配合 --list 输出 JSON')
    ap.add_argument('--check-coverage', action='store_true',
                    help='merge 前硬性覆盖检查：每 chunk 须有哈希绑定结果，'
                         '旧格式视同缺失；有缺口返回非零')
    ap.add_argument('--require-phase2', action='store_true',
                    help='配合 --check-coverage：把 Phase 2 覆盖也列为硬性要求')
    args = ap.parse_args()

    if not os.path.isdir(args.output_dir):
        print(f'ERROR: output_dir not found: {args.output_dir}', file=sys.stderr)
        sys.exit(1)
    if args.json and not args.list:
        ap.error('--json requires --list')

    if args.list:
        try:
            print_status(build_status(args.output_dir, set(args.skip)), args.json)
        except ValueError as e:
            print(f'ERROR: {e}', file=sys.stderr)
            sys.exit(1)
        return

    if args.check_coverage:
        ok = check_coverage(args.output_dir, args.require_phase2)
        sys.exit(0 if ok else 1)

    if build_plan(args.output_dir, args.model, set(args.skip), args.profile_only) is None:
        sys.exit(1)


if __name__ == '__main__':
    main()
