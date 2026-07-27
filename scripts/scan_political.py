#!/usr/bin/env python3
"""
scan_political.py — Phase 1: Deterministic political keyword scanner.

Rule→Token→Diagnostic pattern (借鉴 ai-proofread-develop/src/structure_checker/).

Reads:
  - <output_dir>/_document_text.txt     (extract_text.py 输出的 [P{N}] 文本)
  - references/keyword-master-list.md    (关键词库)
  - references/terminology-mapping.md    (术语合规映射表)

Writes:
  - _political_hits.json                (原始命中清单，供 Phase 2 聚类)
  - results/political_scan.json          (标准 issues[] 格式，供 merge_results / 报告)
  - _political_digest.txt               (扫描摘要)

Usage:
    python3 scan_political.py <output_dir> [--keywords <keyword_md>] [--terms <terminology_md>]
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import List, Optional

# ── Data Models (Rule→Token→Diagnostic) ──────────────────────────────

@dataclass
class KeywordRule:
    """A single keyword matching rule."""
    id: str                    # unique rule id
    keyword: str               # the keyword text
    risk_level: str            # critical | high | monitor | info
    category: str              # territory | organization | ideology | leader | event | ...
    match_mode: str            # exact | word_boundary
    notes: str                 # human notes
    regex: re.Pattern = field(repr=False)  # compiled regex

@dataclass
class TerminologyRule:
    """A forbidden → approved term replacement rule."""
    id: str
    forbidden: str             # the banned term
    approved: str              # the approved replacement
    severity: str              # critical | high | info
    category: str
    notes: str

@dataclass
class Hit:
    """A keyword match at a specific paragraph."""
    rule_id: str
    keyword: str
    risk_level: str
    category: str
    pn: int                    # paragraph number
    matched_text: str          # the actual matched string
    start: int                 # char position in paragraph
    end: int                   # end position
    context_window: List[int] = field(default_factory=list)  # nearby P numbers

@dataclass
class Finding:
    """An issue finding (for standard issues[] output)."""
    category: str
    fix_class: str
    severity: str
    issue_type: str
    location: str
    current: str
    suggested: str
    reason: str
    keyword: str = ""
    rule_id: str = ""
    pns: List[int] = field(default_factory=list)


# ── Paragraph Loading ────────────────────────────────────────────────

def load_paragraphs(path: str) -> List[tuple]:
    """Load [P{N}] tagged paragraphs. Returns list of (pn, text)."""
    paras = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            m = re.match(r'\[P(\d+)\]\s?(.*)', line.rstrip('\n'))
            if m:
                paras.append((int(m.group(1)), m.group(2)))
    return paras


# ── Keyword / Terminology Loading ────────────────────────────────────

def _parse_md_table(lines: List[str]) -> List[List[str]]:
    """Parse a markdown table from raw lines. Returns list of row cell lists."""
    rows = []
    header_found = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('<!--'):
            continue
        if stripped.startswith('|') and stripped.endswith('|'):
            cells = [c.strip() for c in stripped.strip('|').split('|')]
            # skip separator line (---|---|---)
            if re.match(r'^[-: ]+$', cells[0]) and len(cells) >= 2:
                header_found = True
                continue
            if header_found:
                rows.append(cells)
    return rows


def load_keywords(md_path: str) -> List[KeywordRule]:
    """Parse keyword-master-list.md. Returns list of KeywordRule."""
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Split by ## sections
    sections = re.split(r'\n## ', content)
    rules = []

    for section in sections:
        lines = section.split('\n')
        # First line is section title
        section_title = lines[0].strip().lstrip('#').strip()
        table_lines = [l for l in lines if l.strip().startswith('|')]

        # Each section may have multiple tables; process all
        if not table_lines:
            continue

        rows = _parse_md_table(table_lines)

        for cells in rows:
            if len(cells) < 4:
                continue
            keyword = cells[0].strip()
            risk_level = cells[1].strip().lower()
            category = cells[2].strip().lower()
            match_mode = cells[3].strip().lower() if len(cells) > 3 else 'exact'
            notes = cells[4].strip() if len(cells) > 4 else ''

            if not keyword or keyword.startswith('<!--'):
                continue

            # Build regex based on match_mode
            if match_mode == 'word_boundary':
                if re.match(r'^[a-zA-Z]', keyword):
                    # English: \b word boundary
                    pattern = r'\b' + re.escape(keyword) + r'\b'
                else:
                    # Chinese: look around for boundary
                    pattern = r'(?<![^\s，。、；：""''（）])' + re.escape(keyword) + r'(?![^\s，。、；：""''（）])'
            else:
                pattern = re.escape(keyword)

            try:
                compiled = re.compile(pattern, re.IGNORECASE if keyword.isascii() else 0)
            except re.error as e:
                print(f"  [WARN] Regex failed for keyword '{keyword}': {e}", file=sys.stderr)
                continue

            rule_id = f"kw_{category}_{risk_level}_{len(rules):03d}"

            rules.append(KeywordRule(
                id=rule_id,
                keyword=keyword,
                risk_level=risk_level,
                category=category,
                match_mode=match_mode,
                notes=notes,
                regex=compiled,
            ))

    return rules


def load_terminology(md_path: str) -> List[TerminologyRule]:
    """Parse terminology-mapping.md. Returns list of TerminologyRule."""
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    sections = re.split(r'\n## ', content)
    rules = []

    for section in sections:
        lines = section.split('\n')
        section_title = lines[0].strip().lstrip('#').strip()
        table_lines = [l for l in lines if l.strip().startswith('|')]
        if not table_lines:
            continue

        rows = _parse_md_table(table_lines)

        for cells in rows:
            if len(cells) < 4:
                continue
            forbidden = cells[0].strip()
            approved = cells[1].strip()
            severity = cells[2].strip().lower() if len(cells) > 2 else 'high'
            category = cells[3].strip().lower() if len(cells) > 3 else 'territory'
            notes = cells[4].strip() if len(cells) > 4 else ''

            if not forbidden or forbidden.startswith('<!--'):
                continue

            rule_id = f"term_{category}_{len(rules):03d}"

            rules.append(TerminologyRule(
                id=rule_id,
                forbidden=forbidden,
                approved=approved,
                severity=severity,
                category=category,
                notes=notes,
            ))

    return rules


# ── The Scanner ──────────────────────────────────────────────────────

class PoliticalScanner:
    """Deterministic keyword scanner. Follows Rule→Token→Diagnostic pattern."""

    def __init__(self, paras: List[tuple],
                 keywords: List[KeywordRule],
                 terminology: List[TerminologyRule]):
        self.paras = paras
        self.keywords = keywords
        self.terminology = terminology
        self.hits: List[Hit] = []
        self.findings: List[Finding] = []
        self.stats = {
            'total_paragraphs': len(paras),
            'total_keywords': len(keywords),
            'total_terminology_rules': len(terminology),
            'total_hits': 0,
            'hits_by_risk': {},
            'hits_by_category': {},
        }

    def scan_keywords(self):
        """Apply all keyword rules across all paragraphs. Produces hits."""
        for pn, text in self.paras:
            if not text.strip():
                continue
            for rule in self.keywords:
                for m in rule.regex.finditer(text):
                    hit = Hit(
                        rule_id=rule.id,
                        keyword=rule.keyword,
                        risk_level=rule.risk_level,
                        category=rule.category,
                        pn=pn,
                        matched_text=m.group(0),
                        start=m.start(),
                        end=m.end(),
                    )
                    self.hits.append(hit)

        # Compute stats
        self.stats['total_hits'] = len(self.hits)
        risk_counts = {}
        cat_counts = {}
        for h in self.hits:
            risk_counts[h.risk_level] = risk_counts.get(h.risk_level, 0) + 1
            cat_counts[h.category] = cat_counts.get(h.category, 0) + 1
        self.stats['hits_by_risk'] = risk_counts
        self.stats['hits_by_category'] = cat_counts

    def scan_terminology(self):
        """Apply terminology compliance rules. Produces findings (must_fix)."""
        for pn, text in self.paras:
            if not text.strip():
                continue
            for rule in self.terminology:
                if rule.forbidden in text:
                    idx = text.find(rule.forbidden)
                    # Build suggested replacement
                    suggested = text[:idx] + rule.approved + text[idx + len(rule.forbidden):]
                    # Only use first 80 chars of context for current
                    start_ctx = max(0, idx - 20)
                    end_ctx = min(len(text), idx + len(rule.forbidden) + 20)
                    current_ctx = text[start_ctx:end_ctx]

                    finding = Finding(
                        category='political',
                        fix_class='must_fix',
                        severity='critical' if rule.severity == 'critical' else 'major',
                        issue_type='terminology_compliance',
                        location=f'P{pn}',
                        current=current_ctx,
                        suggested=suggested,
                        reason=f'术语合规："{rule.forbidden}" 应改为 "{rule.approved}"',
                        keyword=rule.forbidden,
                        rule_id=rule.id,
                        pns=[pn],
                    )
                    self.findings.append(finding)

    def trim_overlaps(self):
        """Resolve overlapping hits (multiple keywords match same position).

        Priority: critical > high > monitor > info.
        Within same risk: keep first match (longest? no, earliest).
        """
        if not self.hits:
            return

        # Group hits by paragraph number
        by_pn = {}
        for h in self.hits:
            by_pn.setdefault(h.pn, []).append(h)

        trimmed = []
        risk_order = {'critical': 0, 'high': 1, 'monitor': 2, 'info': 3, 'trigger_only': 4}

        for pn, hits in by_pn.items():
            # Sort by start position, then by risk (higher=better)
            hits.sort(key=lambda h: (h.start, risk_order.get(h.risk_level, 99)))
            kept = [hits[0]]
            for h in hits[1:]:
                last = kept[-1]
                if h.start >= last.end:
                    # Non-overlapping
                    kept.append(h)
                else:
                    # Overlapping: compare risk levels
                    last_risk = risk_order.get(last.risk_level, 99)
                    curr_risk = risk_order.get(h.risk_level, 99)
                    if curr_risk < last_risk:
                        # New hit has higher priority -> replace
                        kept[-1] = h
                    # else: keep the existing one
            trimmed.extend(kept)

        self.hits = trimmed
        self.stats['total_hits_after_trim'] = len(trimmed)
        self.stats['hits_trimmed'] = self.stats['total_hits'] - len(trimmed)

    def generate_findings(self):
        """Generate standard issues[] findings from critical/high hits."""
        hit_groups = {}
        for h in self.hits:
            if h.risk_level in ('trigger_only', 'info'):
                continue
            key = (h.category, h.keyword)
            if key not in hit_groups:
                hit_groups[key] = {'keyword': h.keyword, 'category': h.category,
                                    'risk': h.risk_level, 'pns': [], 'count': 0}
            hit_groups[key]['pns'].append(h.pn)
            hit_groups[key]['count'] += 1

        for key, g in hit_groups.items():
            # Get the first paragraph's text for context
            context_text = ''
            context_pn = g['pns'][0]
            for pn, text in self.paras:
                if pn == context_pn:
                    context_text = text[:120]
                    break

            severity_map = {'critical': 'critical', 'high': 'major', 'monitor': 'minor'}
            fix_class_map = {'critical': 'verify', 'high': 'verify', 'monitor': 'polish'}

            # Build location string
            pns_sorted = sorted(set(g['pns']))
            if len(pns_sorted) <= 5:
                loc = ','.join(f'P{p}' for p in pns_sorted)
            else:
                loc = f"P{pns_sorted[0]}~P{pns_sorted[-1]} ({len(pns_sorted)}处)"

            finding = Finding(
                category='political',
                fix_class=fix_class_map.get(g['risk'], 'verify'),
                severity=severity_map.get(g['risk'], 'minor'),
                issue_type=f"keyword_{g['category']}",
                location=loc,
                current=context_text,
                suggested='',
                reason=f'关键词"{g["keyword"]}"出现{g["count"]}次，需上下文评估',
                keyword=g['keyword'],
                rule_id=f"hit_{g['category']}_{g['keyword']}",
                pns=pns_sorted,
            )
            self.findings.append(finding)

    def run(self):
        """Run all scanning phases."""
        self.scan_keywords()
        self.trim_overlaps()
        self.scan_terminology()
        self.generate_findings()
        return self

    def to_hits_dict(self) -> dict:
        """Serialize hits to JSON-compatible dict."""
        risk_counts = {}
        cat_counts = {}
        for h in self.hits:
            risk_counts[h.risk_level] = risk_counts.get(h.risk_level, 0) + 1
            cat_counts[h.category] = cat_counts.get(h.category, 0) + 1

        return {
            'scan_info': {
                'total_paragraphs': len(self.paras),
                'total_hits': len(self.hits),
                'total_findings': len(self.findings),
                'hits_by_risk': risk_counts,
                'hits_by_category': cat_counts,
            },
            'hits': [
                {
                    'rule_id': h.rule_id,
                    'keyword': h.keyword,
                    'risk_level': h.risk_level,
                    'category': h.category,
                    'pn': h.pn,
                    'matched_text': h.matched_text,
                    'start': h.start,
                    'end': h.end,
                }
                for h in self.hits
            ],
        }

    def to_issues_dict(self) -> dict:
        """Serialize findings to standard issues[] format."""
        issues = []
        for f in self.findings:
            issue = {
                'category': f.category,
                'fix_class': f.fix_class,
                'severity': f.severity,
                'issue_type': f.issue_type,
                'location': f.location,
                'current': f.current,
                'suggested': f.suggested,
                'reason': f.reason,
                'keyword': f.keyword,
                'rule_id': f.rule_id,
            }
            if f.pns:
                issue['paragraphs'] = f.pns[:10]  # limit to first 10
            issues.append(issue)

        return {'issues': issues}

    def digest(self) -> str:
        """Short human-readable summary."""
        import datetime
        lines = [
            f"# 政治敏感度扫描摘要 (scan_political.py)",
            f"扫描时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}",
            f"",
            f"总段落数: {len(self.paras)}",
            f"关键词规则: {len(self.keywords)} | 术语规则: {len(self.terminology)}",
            f"命中总计: {self.stats.get('total_hits', 0)}",
            f"  命中后去重: {self.stats.get('total_hits_after_trim', 'N/A')}",
        ]
        risk_counts = self.stats.get('hits_by_risk', {})
        for level in ['critical', 'high', 'monitor', 'info', 'trigger_only']:
            if level in risk_counts:
                lines.append(f"    {level}: {risk_counts[level]}")
        lines.append(f"")
        lines.append(f"术语合规发现: {sum(1 for f in self.findings if f.issue_type == 'terminology_compliance')}")
        lines.append(f"待评估关键词发现: {sum(1 for f in self.findings if f.issue_type.startswith('keyword_'))}")
        lines.append(f"")
        lines.append(f"按类别分布:")
        for cat, cnt in sorted(self.stats.get('hits_by_category', {}).items()):
            lines.append(f"  {cat}: {cnt}")

        return '\n'.join(lines)


# ── Main ─────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description='Political keyword scan — Phase 1')
    ap.add_argument('output_dir', help='Output directory (contains _document_text.txt)')
    ap.add_argument('--keywords', default=None,
                    help='Path to keyword-master-list.md (auto-detect if not set)')
    ap.add_argument('--terms', default=None,
                    help='Path to terminology-mapping.md (auto-detect if not set)')
    args = ap.parse_args()

    # Detect paths
    src_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(src_dir)  # scripts/../ = project root

    ref_dir = os.path.join(project_root, 'references')
    kw_path = args.keywords or os.path.join(ref_dir, 'keyword-master-list.md')
    tm_path = args.terms or os.path.join(ref_dir, 'terminology-mapping.md')

    # Read document text
    doc_txt = os.path.join(args.output_dir, '_document_text.txt')
    if not os.path.exists(doc_txt):
        print(f'ERROR: not found: {doc_txt} (run extract_text.py first)', file=sys.stderr)
        sys.exit(1)

    paras = load_paragraphs(doc_txt)
    print(f'Loaded {len(paras)} paragraphs from {doc_txt}', file=sys.stderr)

    # Load rules
    keywords = load_keywords(kw_path)
    print(f'Loaded {len(keywords)} keyword rules from {kw_path}', file=sys.stderr)

    terminology = load_terminology(tm_path)
    print(f'Loaded {len(terminology)} terminology rules from {tm_path}', file=sys.stderr)

    # Scan
    scanner = PoliticalScanner(paras, keywords, terminology)
    scanner.run()

    # Ensure results directory
    results_dir = os.path.join(args.output_dir, 'results')
    os.makedirs(results_dir, exist_ok=True)

    # Write hits (raw, for Phase 2 clustering)
    hits_path = os.path.join(args.output_dir, '_political_hits.json')
    with open(hits_path, 'w', encoding='utf-8') as f:
        json.dump(scanner.to_hits_dict(), f, ensure_ascii=False, indent=2)
    print(f'Written: {hits_path}', file=sys.stderr)

    # Write findings (standard issues[] format)
    issues_path = os.path.join(results_dir, 'political_scan.json')
    with open(issues_path, 'w', encoding='utf-8') as f:
        json.dump(scanner.to_issues_dict(), f, ensure_ascii=False, indent=2)
    print(f'Written: {issues_path}', file=sys.stderr)

    # Write digest
    digest_path = os.path.join(args.output_dir, '_political_digest.txt')
    digest = scanner.digest()
    with open(digest_path, 'w', encoding='utf-8') as f:
        f.write(digest + '\n')
    print(f'Written: {digest_path}', file=sys.stderr)

    print(f'\n{digest}')


if __name__ == '__main__':
    main()
