#!/usr/bin/env python3
"""gate_online_findings.py — 联网通读审校发现的证据门禁。

读 results/political_online.json，对每条 must_fix 做两项检查：
  1. 证据：事实型（政策口径/讲话/引述/概念）须 source_urls 或 reason 含官方来源标记；
           自证型（逻辑连贯/术语一致/时效淡化）可凭 reason 中的书稿内部对照依据通过；
           均不满足 → 降级 verify（待核批注，防 V4-flash 联网幻觉直接自动改文）。
  2. 文本失配：current 是对应 P 段接受态（_document_text.txt）的逐字子串；
               不满足 → 降级 verify（防 P-number/文本失配导致错位）。

统计并原地回写 results/political_online.json（--no-gate 则只报告不改）。
审计报告写 _online_gate_report.json（output_dir 根，不放 results/，
避免被 apply_corrections_officecli.py 当 findings 读取）。

Usage:
    python3 gate_online_findings.py <output_dir> [--no-gate]
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime

# 官方来源标记（reason 中出现即可视为有联网出处）
EVIDENCE_MARKERS = ('http', '官网', '官方', '新华社', '人民日报', '国新办', '白皮书', '部委')

# 事实型：必须联网核实（无出处不得自动修订）
WEB_EVIDENCE_TYPES = {'policy_alignment', 'leader_speech', 'quote_accuracy', 'concept_error'}

# 自证型：证据来自书稿内部前后文（reason 写明对照依据即可，无需 URL）
SELF_EVIDENT_TYPES = {'logic_coherence', 'term_consistency', 'timeliness_expression'}

# 书稿内部对照依据标记（自证型 reason 中出现即视为有证据）
INTERNAL_EVIDENCE_MARKERS = (
    '上文', '下文', '前文', '后文', '前段', '后段', '前句', '后句', '上句', '下句',
    '本书', '前章', '后章', '本段', '本句', '同段', '重复', '冗余', '矛盾', '衔接',
    '逻辑', '统一', '一致', '全书', '出版', '时效', '锚点', '语境', '淡化',
    '当时', '以往', '同时', '对应',
)


def load_paragraphs(path):
    """Load [P{N}] tagged paragraphs → {pn: text}."""
    paras = {}
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            m = re.match(r'\[P(\d+)\]\s?(.*)', line.rstrip('\n'))
            if m:
                paras[int(m.group(1))] = m.group(2)
    return paras


def has_evidence(issue):
    """类型感知证据检查。

    事实型 → 必须 URL 或官方来源标记；
    自证型 → URL / 官方来源 / 书稿内部对照依据 任一即可。
    """
    urls = issue.get('source_urls') or []
    if urls:
        return True
    reason = str(issue.get('reason') or '')
    if any(mk in reason for mk in EVIDENCE_MARKERS):
        return True
    it = str(issue.get('issue_type') or '')
    if it in SELF_EVIDENT_TYPES:
        return any(mk in reason for mk in INTERNAL_EVIDENCE_MARKERS)
    return False


def parse_pn(issue):
    for m in re.finditer(r'P(\d+)', str(issue.get('location', ''))):
        return int(m.group(1))
    return None


def gate(output_dir, no_gate=False):
    path = os.path.join(output_dir, 'results', 'political_online.json')
    if not os.path.exists(path):
        print(f'No findings file: {path}（先跑 merge_results.py）', file=sys.stderr)
        return

    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    issues = data.get('issues', []) if isinstance(data, dict) else data

    doc_txt = os.path.join(output_dir, '_document_text.txt')
    paras = load_paragraphs(doc_txt) if os.path.exists(doc_txt) else {}

    total = downgraded = 0
    decisions = []
    for iss in issues:
        if iss.get('fix_class') != 'must_fix':
            continue
        total += 1
        reasons = []
        if not has_evidence(iss):
            reasons.append('无出处证据(source_urls/官方来源)')
        cur = str(iss.get('current') or '')
        pn = parse_pn(iss)
        if pn is None:
            reasons.append('location 缺 P 号')
        elif cur not in paras.get(pn, ''):
            reasons.append(f'current 非 P{pn} 接受态子串')
        if reasons:
            downgraded += 1
            decisions.append({
                'location': iss.get('location'),
                'issue_type': iss.get('issue_type', ''),
                'current': cur[:50],
                'suggested': str(iss.get('suggested') or '')[:50],
                'reasons': reasons,
            })
            if not no_gate:
                iss['fix_class'] = 'verify'
                iss['reason'] = f"{iss.get('reason', '')} | 证据门禁: {'; '.join(reasons)}"

    if not no_gate and downgraded:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    report = {
        'gate_applied': not no_gate,
        'total_must_fix': total,
        'kept': total - downgraded,
        'downgraded': downgraded,
        'decisions': decisions,
        'timestamp': datetime.now().isoformat(),
    }
    report_path = os.path.join(output_dir, '_online_gate_report.json')
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f'证据门禁: {total} must_fix → kept {total - downgraded} / downgraded {downgraded}')
    if no_gate:
        print('  （--no-gate：仅报告，未实际降级）')
    else:
        print(f'  已降级并回写: {path}')
    print(f'审计: {report_path}')
    for d in decisions:
        print(f'  ↓ {d["location"]}: {d["current"][:28]}… → {"; ".join(d["reasons"])}')


def main():
    ap = argparse.ArgumentParser(description='联网通读审校发现的证据门禁')
    ap.add_argument('output_dir', help='output_{docname} 目录')
    ap.add_argument('--no-gate', action='store_true',
                    help='仅报告不降级（dry-run 模式）')
    args = ap.parse_args()

    if not os.path.isdir(args.output_dir):
        print(f'ERROR: output_dir not found: {args.output_dir}', file=sys.stderr)
        sys.exit(1)

    gate(args.output_dir, args.no_gate)


if __name__ == '__main__':
    main()
