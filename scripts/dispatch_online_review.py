#!/usr/bin/env python3
"""dispatch_online_review.py — 联网通读审校 Pass 的 Agent 调度计划生成器。

读取 output 目录的 chunks/，生成 _online_review_plan.txt：
  1. 书稿画像 agent（1 个）：通读全文 → _online_book_profile.md
  2. 每 chunk 联网审校 agent（N 个）：读画像 + chunk → chunks/political_online_chunk{N}.json

主 Claude session 按计划派发 Agent（≤3 并发、即时补位），产出合并：
  merge_results.py  → results/political_online.json
  gate_online_findings.py → 证据门禁（无出处 must_fix 降级 verify）

模型绑定（~/.claude/settings.json 实配）：
  --model flash → model="haiku"  → DeepSeek V4 Flash（用户指定默认）
  --model pro   → model="opus"   → DeepSeek V4 Pro

Usage:
    python3 dispatch_online_review.py <output_dir> [--model flash|pro]
                                      [--skip N...] [--profile-only]
"""

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime

# settings.json 实配：haiku→deepseek-v4-flash，opus→deepseek-v4-pro
MODEL_PARAM = {
    'flash': 'model="haiku"',   # DeepSeek V4 Flash（用户指定）
    'pro': 'model="opus"',      # DeepSeek V4 Pro
}


def script_dir():
    return os.path.dirname(os.path.abspath(__file__))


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


def check_completed(output_dir, chunk_n):
    """Check if this chunk's online finding file already exists (to skip)."""
    p = os.path.join(output_dir, 'chunks', f'political_online_chunk{chunk_n}.json')
    if not os.path.exists(p):
        return False
    try:
        with open(p, encoding='utf-8') as f:
            data = json.load(f)
        items = data.get('issues', data if isinstance(data, list) else [])
        return bool(items)
    except Exception:
        return False


def parse_p_ranges(output_dir):
    """Parse chunks/_chunks.txt into {chunk_n: 'P{first}-P{last}'}."""
    ranges = {}
    idx = os.path.join(output_dir, 'chunks', '_chunks.txt')
    if not os.path.exists(idx):
        return ranges
    with open(idx, encoding='utf-8') as f:
        for line in f:
            m = re.match(r'chunk (\d+): P(\d+)-P(\d+)', line.strip())
            if m:
                ranges[int(m.group(1))] = f'P{m.group(2)}-P{m.group(3)}'
    return ranges


def build_plan(output_dir, model='flash', skip=set(), profile_only=False):
    chunks = list_chunks(output_dir)
    if not chunks:
        print(f'ERROR: no chunks found in {output_dir}/chunks/', file=sys.stderr)
        return None

    root = os.path.abspath(output_dir)
    prompt_path = os.path.join(script_dir(), '..', 'references', 'online-review-prompt.md')
    model_param = MODEL_PARAM.get(model, MODEL_PARAM['flash'])
    ranges = parse_p_ranges(output_dir)

    lines = [
        f'# 联网通读审校 Pass 调度计划',
        f'# Output: {root}',
        f'# Model: {model} → {model_param}',
        f'# Chunks: {len(chunks)}',
        f'# Generated: {datetime.now().isoformat(timespec="minutes")}',
        '',
        '## 执行顺序',
        '1. 先派发 **Agent 0 书稿画像**（run_in_background 但先等它完成）。',
        '2. 再逐批派发各 chunk 联网审校 agent（≤3 并发、即时补位）。',
        '3. 全部完成后：merge_results.py → gate_online_findings.py。',
        '',
    ]

    # 1. Book profile agent
    lines += [
        '### Agent 0 — 书稿画像（前置，须先完成）',
        '```',
        'Agent(',
        '  prompt=f"""',
        '  你是政策书稿审校的「书稿画像」分析 agent。',
        f'  Read: {prompt_path}',
        '',
        '  通读全文并输出书稿画像：',
        f'  Read: {root}/_document_text.txt',
        '',
        f'  输出: {root}/_online_book_profile.md',
        '  内容（紧凑要点式，≤40 行）：',
        '    - 书稿类型 / 主题',
        '    - 写作时间框架与出版时间线索（是否历史文章合集？各篇写作年代？）',
        '    - 是否大量使用「当下/目前/当前/近年」等时间点表述（哪些章节最密集）',
        '    - 关键时间锚点（书稿提到的具体年份/政策/事件）',
        '    - 全书核心术语/称呼要点：同一概念的不同表述（供 chunk agent 做术语一致性对照）',
        '    - 领导人称呼与职务线索：书中领导人出现时点与职务（供职务时效核查）',
        '    - 引用的重要文件/报告清单：文件名 + 书中引述位置（供原文引述核查）',
        '    - 时效性判断注意事项（哪些内容最可能已过时或与现状冲突）',
        '  只输出要点，不要摘录全文。',
        f'  """, {model_param}, run_in_background=True)',
        '```',
        '',
    ]

    if profile_only:
        lines += ['# --profile-only：仅书稿画像，不生成 chunk agent。', '']
        return '\n'.join(lines)

    # 2. Per-chunk agents
    total = 0
    already = 0
    for n in chunks:
        if n in skip:
            continue
        if check_completed(root, n):
            already += 1
            continue
        total += 1
        pr = ranges.get(n, '')
        title = pr if pr else f'chunk {n}'
        lines += [
            f'### Chunk {n} — 联网通读审校（{title}）',
            '```',
            'Agent(',
            '  prompt=f"""',
            '  你是政策书稿联网审校专家，专攻七维审校：时效纠偏/政策口径/领导人讲话·职务/概念常识/逻辑连贯/术语一致/重要文件引述。',
            '  逻辑连贯性、术语一致性、重要文件引述核查是本次**重点核查项**。',
            f'  Read: {prompt_path}',
            '',
            '  书稿画像（判断时效性语境 + 全书术语/职务/引文要点的依据）:',
            f'  Read: {root}/_online_book_profile.md',
            '',
            '  本 chunk:',
            f'  Read: {root}/chunks/_chunk_{n}.txt',
            '',
            f'  输出: {root}/chunks/political_online_chunk{n}.json',
            '  格式: {"issues": [...]}，纯 JSON 无代码块',
            '',
            '  逐段审校本 chunk，按联网通读审校协议七维框架找问题；',
            '  每条候选用 web_search / web_fetch 联网核实官方来源后再定稿；',
            '  未查到出处不得标 must_fix（标 verify 并附 verification_query）；',
            '  逻辑连贯/术语一致/时效淡化等自证型问题，reason 写明书稿内部对照依据。',
            f'  """, {model_param}, run_in_background=True)',
            '```',
            '',
        ]

    plan = '\n'.join(lines)
    plan_path = os.path.join(root, '_online_review_plan.txt')
    with open(plan_path, 'w', encoding='utf-8') as f:
        f.write(plan)

    print(f'调度计划已生成: {plan_path}')
    print(f'  Chunks: {len(chunks)} | 待执行 agent: {total} | 已完成/跳过: {already}')
    print(f'  模型: {model} → {model_param}')
    print('使用方法：Read _online_review_plan.txt，先派发 Agent 0，完成后逐批派发 chunk agents（≤3 并发）。')
    return None


def main():
    ap = argparse.ArgumentParser(description='联网通读审校 Pass 调度计划生成器')
    ap.add_argument('output_dir', help='output_{docname} 目录（含 chunks/）')
    ap.add_argument('--model', default='flash', choices=['flash', 'pro'],
                    help='模型档：flash=deepseek-v4-flash（默认），pro=deepseek-v4-pro')
    ap.add_argument('--skip', nargs='*', type=int, default=[], help='跳过的 chunk 编号')
    ap.add_argument('--profile-only', action='store_true', help='仅生成书稿画像 agent')
    args = ap.parse_args()

    if not os.path.isdir(args.output_dir):
        print(f'ERROR: output_dir not found: {args.output_dir}', file=sys.stderr)
        sys.exit(1)

    build_plan(args.output_dir, args.model, set(args.skip), args.profile_only)


if __name__ == '__main__':
    main()
