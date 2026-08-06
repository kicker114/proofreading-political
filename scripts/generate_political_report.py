#!/usr/bin/env python3
"""
generate_political_report.py — Phase 4: Specialized political sensitivity HTML report.

Reads:
  - <output_dir>/_political_hits.json       (raw hit inventory)
  - <output_dir>/results/*.json             (full findings after evaluation + verification)
  - <output_dir>/_document_text.txt         (original text for context)

Outputs:
  - <output_dir>/political_sensitivity_report.html

Design 借鉴 ai-proofread-develop/src/structure_checker/report.py:
  - Side panel (tree/index) + main (annotated text) layout
  - Anchor-based navigation with smooth scroll
  - Risk matrix, dimension scores, source URL lists
"""

import argparse
import html
import json
import os
import re
import sys
from collections import defaultdict


# ── Scoring Utilities ─────────────────────────────────────────────────

def severity_score(severity: str) -> int:
    return {'critical': 3, 'high': 2, 'major': 2, 'minor': 1, 'info': 0}.get(severity, 0)


# ── Load Data ─────────────────────────────────────────────────────────

def load_json(path: str) -> dict:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_text(path: str) -> str:
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def collect_findings(results_dir: str):
    """Collect all issues from results/*.json files.

    含联网通读审校 Pass 的四类中文 category（写回批注标题用中文更可读）。
    """
    findings = []
    if not os.path.exists(results_dir):
        return findings

    # 联网通读审校 Pass 的七类 category（online-review-prompt.md）
    online_categories = ('时效性纠偏', '政策口径对齐', '领导人讲话核实', '概念常识纠错',
                         '逻辑连贯性', '术语一致性', '重要文件引述')

    for fname in sorted(os.listdir(results_dir)):
        if not fname.endswith('.json'):
            continue
        if fname.startswith('_'):
            continue
        fpath = os.path.join(results_dir, fname)
        try:
            data = load_json(fpath)
        except (json.JSONDecodeError, IOError):
            continue

        issues = data.get('issues', []) if isinstance(data, dict) else []
        for issue in issues:
            cat = issue.get('category', '')
            if cat == 'political' or cat.startswith('political') or cat in online_categories:
                issue['_source_file'] = fname
                findings.append(issue)

    return findings


# ── HTML Generation ───────────────────────────────────────────────────

def esc(s: str) -> str:
    return html.escape(s or '', quote=False)


def generate_report(output_dir: str):
    """Generate the specialized HTML report."""
    # Load data
    hits_path = os.path.join(output_dir, '_political_hits.json')
    results_dir = os.path.join(output_dir, 'results')
    doc_text_path = os.path.join(output_dir, '_document_text.txt')

    hits_data = load_json(hits_path) if os.path.exists(hits_path) else {}
    findings = collect_findings(results_dir)
    doc_text = load_text(doc_text_path) if os.path.exists(doc_text_path) else ''

    # Compute stats
    scan_info = hits_data.get('scan_info', {})
    total_hits = scan_info.get('total_hits', 0)
    hits_by_risk = scan_info.get('hits_by_risk', {})
    hits_by_cat = scan_info.get('hits_by_category', {})

    severity_counts = {'critical': 0, 'major': 0, 'minor': 0}
    for f in findings:
        sev = f.get('severity', 'minor')
        if sev in severity_counts:
            severity_counts[sev] += 1

    verified_count = sum(1 for f in findings if (
        f.get('verification_status') in ('confirmed', 'corrected')
        or bool(f.get('source_urls'))   # 联网通读审校 findings 用 source_urls 而非 verification_status
    ))
    refuted_count = sum(1 for f in findings if f.get('verification_status') == 'refuted')
    pending_count = sum(1 for f in findings if f.get('needs_verification'))

    # Group findings by dimension
    findings_by_dimension = defaultdict(list)
    for f in findings:
        dim = f.get('dimension', f.get('issue_type', 'unknown'))
        findings_by_dimension[dim].append(f)

    # Separate high-risk for detailed display
    high_risk = [f for f in findings if severity_score(f.get('severity', '')) >= 2]
    medium_risk = [f for f in findings if severity_score(f.get('severity', '')) == 1]
    low_risk = [f for f in findings if severity_score(f.get('severity', '')) == 0]

    terminology_findings = [f for f in findings if f.get('issue_type') == 'terminology_compliance']
    non_term_findings = [f for f in findings if f.get('issue_type') != 'terminology_compliance']

    # Determine dimension distribution from findings
    dim_counts = defaultdict(int)
    for f in findings:
        dim = f.get('dimension', '')
        if not dim:
            # infer from issue_type
            it = f.get('issue_type', '')
            # 联网通读审校七维先判（更具体；'leader_speech' 须在 'leader' 前）
            if 'timeliness' in it:
                dim = 'timeliness'
            elif 'policy' in it:
                dim = 'policy_alignment'
            elif 'leader_speech' in it:
                dim = 'leader_speech'
            elif 'concept' in it:
                dim = 'concept_error'
            elif 'logic' in it:
                dim = 'logic_coherence'
            elif 'term' in it:
                dim = 'term_consistency'
            elif 'quote' in it:
                dim = 'quote_accuracy'
            elif 'territory' in it or 'territory' in f.get('keyword', ''):
                dim = 'sensitive_topic'
            elif 'leader' in it:
                dim = 'historical_figure'
            elif 'event' in it or 'historical' in it:
                dim = 'historical_event'
            elif 'ideology' in it:
                dim = 'ideology'
            elif 'data' in it:
                dim = 'data_reliability'
            else:
                dim = 'other'
        dim_counts[dim] += 1

    # Build dimension scores
    dim_labels = {
        'historical_event': '历史事件描述',
        'historical_figure': '历史人物评价',
        'sensitive_topic': '敏感议题处理',
        'ideology': '意识形态一致性',
        'data_reliability': '引用数据可靠性',
        'timeliness': '时效性纠偏',
        'policy_alignment': '政策口径对齐',
        'leader_speech': '领导人讲话核实',
        'concept_error': '概念常识纠错',
        'logic_coherence': '逻辑连贯性',
        'term_consistency': '术语一致性',
        'quote_accuracy': '重要文件引述核查',
        'other': '其他',
    }

    # ── Begin HTML ──
    title = "政治敏感度审查报告"
    html_parts = [f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Noto Sans SC', 'Microsoft Yahei', sans-serif;
          line-height: 1.6; color: #222; background: #f5f6fa; }}
  .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}

  /* Header */
  .report-header {{ background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
                    color: #fff; padding: 32px; border-radius: 12px; margin-bottom: 24px; }}
  .report-header h1 {{ font-size: 24px; margin-bottom: 8px; }}
  .report-header .subtitle {{ color: #8899aa; font-size: 14px; }}

  /* Stats cards */
  .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
                 gap: 12px; margin-bottom: 24px; }}
  .stat-card {{ background: #fff; border-radius: 8px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  .stat-card .value {{ font-size: 32px; font-weight: 700; line-height: 1.2; }}
  .stat-card .label {{ font-size: 13px; color: #666; margin-top: 4px; }}
  .stat-card.critical .value {{ color: #e74c3c; }}
  .stat-card.high .value {{ color: #e67e22; }}
  .stat-card.medium .value {{ color: #f39c12; }}
  .stat-card.info .value {{ color: #3498db; }}

  /* Verification coverage banner */
  .banner {{ padding: 12px 16px; border-radius: 8px; margin-bottom: 16px; font-size: 14px; line-height: 1.5; }}
  .banner-ok {{ background: #eafaf1; border-left: 4px solid #27ae60; color: #1e8449; }}
  .banner-warn {{ background: #fef9e7; border-left: 4px solid #f1c40f; color: #7d6608; }}

  /* Section */
  .section {{ background: #fff; border-radius: 8px; padding: 24px; margin-bottom: 20px;
              box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  .section h2 {{ font-size: 18px; border-bottom: 2px solid #eee; padding-bottom: 8px; margin-bottom: 16px; }}
  .section h3 {{ font-size: 15px; margin: 12px 0 8px; color: #333; }}

  /* Finding card */
  .finding {{ border: 1px solid #e0e0e0; border-radius: 6px; margin-bottom: 12px; overflow: hidden; }}
  .finding-header {{ padding: 12px 16px; cursor: pointer; display: flex; align-items: center; gap: 8px; }}
  .finding-header:hover {{ background: #f8f9fa; }}
  .finding-body {{ padding: 12px 16px; border-top: 1px solid #eee; display: none; }}
  .finding.open .finding-body {{ display: block; }}
  .finding-toggle {{ font-size: 12px; color: #999; width: 16px; text-align: center; }}
  .finding.open .finding-toggle {{ transform: rotate(90deg); }}

  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px;
            font-weight: 600; margin-right: 4px; }}
  .badge-critical {{ background: #fdecea; color: #c0392b; }}
  .badge-major {{ background: #fef3e2; color: #d35400; }}
  .badge-minor {{ background: #fef9e7; color: #b7950b; }}
  .badge-must_fix {{ background: #e8f5e9; color: #27ae60; }}
  .badge-polish {{ background: #e3f2fd; color: #2980b9; }}
  .badge-verify {{ background: #f3e5f5; color: #8e44ad; }}
  .badge-confirmed {{ background: #e8f5e9; color: #27ae60; }}
  .badge-refuted {{ background: #fdecea; color: #c0392b; }}

  .keyword-tag {{ display: inline-block; padding: 1px 6px; border-radius: 3px;
                  font-size: 11px; font-weight: 600; margin-right: 4px; }}
  .keyword-critical {{ background: #fdecea; color: #c0392b; border: 1px solid #e74c3c; }}
  .keyword-high {{ background: #fef3e2; color: #d35400; border: 1px solid #e67e22; }}
  .keyword-monitor {{ background: #fef9e7; color: #b7950b; border: 1px solid #f1c40f; }}

  .current-text {{ background: #fdf2f2; padding: 6px 10px; border-radius: 4px;
                   font-size: 13px; margin: 6px 0; border-left: 3px solid #e74c3c; }}
  .suggested-text {{ background: #f0faf0; padding: 6px 10px; border-radius: 4px;
                     font-size: 13px; margin: 6px 0; border-left: 3px solid #27ae60; }}
  .meta-row {{ font-size: 12px; color: #666; margin: 4px 0; }}
  .meta-row strong {{ color: #333; }}

  /* Source URLs */
  .source-list {{ list-style: none; padding: 0; }}
  .source-list li {{ padding: 2px 0; font-size: 12px; }}
  .source-list a {{ color: #2980b9; text-decoration: none; }}
  .source-list a:hover {{ text-decoration: underline; }}

  /* Dimension scores */
  .dimension-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
                     gap: 8px; margin: 8px 0; }}
  .dimension-item {{ padding: 8px; border-radius: 4px; background: #f8f9fa; font-size: 13px; }}
  .dimension-item .bar {{ height: 4px; border-radius: 2px; margin-top: 4px; }}
  .dimension-item .bar-high {{ background: #e74c3c; }}
  .dimension-item .bar-medium {{ background: #f39c12; }}
  .dimension-item .bar-low {{ background: #27ae60; }}

  /* Table styles */
  table.data-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  table.data-table th {{ background: #f5f6fa; text-align: left; padding: 8px 10px;
                         border-bottom: 2px solid #ddd; }}
  table.data-table td {{ padding: 6px 10px; border-bottom: 1px solid #eee; }}

  /* Score bar */
  .score-row {{ display: flex; align-items: center; gap: 8px; margin: 2px 0; font-size: 12px; }}
  .score-row .bar {{ flex: 1; height: 6px; border-radius: 3px; background: #e0e0e0; overflow: hidden; }}
  .score-row .bar-fill {{ height: 100%; border-radius: 3px; transition: width 0.3s; }}
  .bar-fill-high {{ background: #e74c3c; }}
  .bar-fill-medium {{ background: #f39c12; }}
  .bar-fill-low {{ background: #27ae60; }}

  /* Responsive */
  @media (max-width: 768px) {{
    .stats-grid {{ grid-template-columns: repeat(2, 1fr); }}
    .container {{ padding: 10px; }}
  }}

  /* Print */
  @media print {{
    body {{ background: #fff; }}
    .section {{ box-shadow: none; border: 1px solid #ddd; }}
    .finding-body {{ display: block !important; }}
  }}
</style>
</head>
<body>
<div class="container">
"""]

    # ── Header ──
    html_parts.append(f"""
<div class="report-header">
  <h1>{title}</h1>
  <div class="subtitle">
    扫描段落: {scan_info.get('total_paragraphs', 0)} |
    关键词命中: {total_hits} |
    风险发现: {len(findings)} |
    已验证: {verified_count}
  </div>
</div>
""")

    # ── Verification coverage banner ──
    summary_stats = {}
    summary_path = os.path.join(output_dir, 'results', '_verification_summary.json')
    if os.path.exists(summary_path):
        try:
            summary_stats = load_json(summary_path).get('stats', {})
        except (AttributeError, TypeError):
            summary_stats = {}
    applied = sum(summary_stats.get(k, 0) or 0
                  for k in ('confirmed', 'corrected', 'refuted'))
    rejected = summary_stats.get('rejected_no_source', 0) or 0
    plan_pending = 0
    plan_path = os.path.join(output_dir, '_verification_plan.json')
    if os.path.exists(plan_path):
        try:
            plan_pending = load_json(plan_path).get('pending_targets', 0) or 0
        except (AttributeError, TypeError):
            plan_pending = 0
    if applied or rejected:
        parts = [
            f'✅ 联网核验已回写：确认 {summary_stats.get("confirmed", 0)} / '
            f'更正 {summary_stats.get("corrected", 0)} / '
            f'未确认 {summary_stats.get("refuted", 0)}'
        ]
        if rejected:
            parts.append(f'另有 {rejected} 条因缺 source_urls 被拒'
                         '（按 references/verification-prompt.md 补办）')
        if pending_count:
            parts.append(f'仍 {pending_count} 条待核')
        html_parts.append(
            f'<div class="banner banner-ok">{"；".join(parts)}。</div>')
    elif plan_pending:
        html_parts.append(f"""
<div class="banner banner-warn">
  ⚠ 验证计划存在（{plan_pending} 条待核）但联网核验从未回写：
  results/_verification_summary.json 缺失，或 --apply 全部被拒。
  请按 references/verification-prompt.md 执行 Step 4 后再交付。
</div>""")

    # ── Executive Summary ──
    html_parts.append('<div class="stats-grid">')
    html_parts.append(f"""
  <div class="stat-card critical"><div class="value">{severity_counts['critical']}</div><div class="label">🔴 高风险发现</div></div>
  <div class="stat-card high"><div class="value">{severity_counts['major']}</div><div class="label">🟠 中风险发现</div></div>
  <div class="stat-card medium"><div class="value">{severity_counts['minor']}</div><div class="label">🟡 低风险发现</div></div>
  <div class="stat-card info"><div class="value">{total_hits}</div><div class="label">🔍 关键词总命中</div></div>
  <div class="stat-card"><div class="value">{len(terminology_findings)}</div><div class="label">📋 术语合规问题</div></div>
  <div class="stat-card"><div class="value">{verified_count}</div><div class="label">✅ 已联网核实</div></div>
""")
    html_parts.append('</div>')

    # ── Risk Matrix ──
    html_parts.append("""
<div class="section">
  <h2>📊 风险矩阵</h2>
  <table class="data-table">
    <thead><tr><th>评估维度</th><th>高危</th><th>中危</th><th>低危</th><th>合计</th></tr></thead>
    <tbody>
""")
    for dim_key, dim_label in dim_labels.items():
        c = dim_counts.get(dim_key, 0)
        if c == 0:
            continue
        # Rough sub-breakdown (simplified)
        high_in_dim = sum(1 for f in findings if f.get('dimension', '') == dim_key and f.get('severity') == 'critical')
        med_in_dim = sum(1 for f in findings if f.get('dimension', '') == dim_key and f.get('severity') == 'major')
        low_in_dim = sum(1 for f in findings if f.get('dimension', '') == dim_key and f.get('severity') == 'minor')
        html_parts.append(f'<tr><td>{dim_label}</td><td>{high_in_dim}</td><td>{med_in_dim}</td><td>{low_in_dim}</td><td>{c}</td></tr>')

    html_parts.append("""
    </tbody>
  </table>
</div>
""")

    # ── High Risk Findings ──
    html_parts.append(f"""
<div class="section">
  <h2>🔴 高风险发现（{len(high_risk)}项）</h2>
""")
    for i, f in enumerate(high_risk):
        sev = f.get('severity', 'major')
        fc = f.get('fix_class', 'verify')
        kw = f.get('keyword', '')
        key_risk = 'keyword-critical' if sev == 'critical' else 'keyword-high'
        ver_status = f.get('verification_status', '')
        ver_badge = f'<span class="badge badge-{ver_status}">{ver_status}</span>' if ver_status else ''
        dim = f.get('dimension', '')
        dim_label = dim_labels.get(dim, dim)
        source_urls = f.get('source_urls', [])

        # Dimension scores if available
        dim_scores = f.get('dimension_scores', {})
        score_html = ''
        if dim_scores:
            score_items = []
            for sk, sl in dim_labels.items():
                sv = dim_scores.get(sk, 0)
                if sv > 0:
                    bar_class = 'bar-fill-high' if sv >= 0.7 else ('bar-fill-medium' if sv >= 0.4 else 'bar-fill-low')
                    score_items.append(f'<div class="score-row"><span style="width:100px">{sl}</span><div class="bar"><div class="bar-fill {bar_class}" style="width:{sv*100}%"></div></div><span>{sv:.1f}</span></div>')
            if score_items:
                score_html = '<div style="margin:8px 0">' + ''.join(score_items) + '</div>'

        html_parts.append(f"""
  <div class="finding open">
    <div class="finding-header" onclick="this.parentElement.classList.toggle('open')">
      <span class="finding-toggle">▶</span>
      <span class="badge badge-{sev}">{sev}</span>
      <span class="badge badge-{fc}">{fc}</span>
      <span class="keyword-tag {key_risk}">{esc(kw) if kw else '—'}</span>
      {ver_badge}
      <span style="font-size:13px;flex:1">{esc(f.get('description', f.get('reason', ''))[:80])}</span>
      <span style="font-size:11px;color:#999">{f.get('location', '')}</span>
    </div>
    <div class="finding-body">
      <div class="meta-row"><strong>位置：</strong>{f.get('location', '')}</div>
      <div class="meta-row"><strong>维度：</strong>{dim_label}</div>
      <div class="meta-row"><strong>问题类型：</strong>{f.get('issue_type', '')}</div>
      {score_html}
      <div class="meta-row"><strong>原文：</strong></div>
      <div class="current-text">{esc(f.get('current', ''))}</div>
""")
        if f.get('suggested'):
            html_parts.append(f'      <div class="meta-row"><strong>修改建议：</strong></div>\n      <div class="suggested-text">{esc(f["suggested"])}</div>')
        if f.get('reason'):
            html_parts.append(f'      <div class="meta-row"><strong>依据：</strong>{esc(f["reason"])}</div>')
        if source_urls:
            url_items = ''.join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(u)}</a></li>' for u in source_urls[:5])
            if url_items:
                html_parts.append(f'<div class="meta-row"><strong>官方来源：</strong></div><ul class="source-list">{url_items}</ul>')
        html_parts.append('    </div>\n  </div>')

    html_parts.append('</div>')

    # ── Medium Risk Findings ──
    if medium_risk:
        html_parts.append(f"""
<div class="section">
  <h2>🟠 中风险发现（{len(medium_risk)}项）</h2>
  <table class="data-table">
    <thead><tr><th>位置</th><th>关键词</th><th>问题</th><th>修改建议</th><th>状态</th></tr></thead>
    <tbody>
""")
        for f in medium_risk:
            ver_status = f.get('verification_status', '')
            ver_badge = f'<span class="badge badge-{ver_status}">{ver_status}</span>' if ver_status else ''
            kw = f.get('keyword', '')
            html_parts.append(f"""
      <tr>
        <td>{f.get('location', '')}</td>
        <td><span class="keyword-tag keyword-monitor">{esc(kw) if kw else '—'}</span></td>
        <td style="font-size:12px">{esc(f.get('description', f.get('reason', ''))[:60])}</td>
        <td style="font-size:12px">{esc(f.get('suggested', '')[:60])}</td>
        <td>{ver_badge}</td>
      </tr>
""")
        html_parts.append('</tbody></table></div>')

    # ── Terminology Compliance ──
    if terminology_findings:
        html_parts.append(f"""
<div class="section">
  <h2>📋 术语合规扫描结果（{len(terminology_findings)}项）</h2>
  <table class="data-table">
    <thead><tr><th>位置</th><th>禁词</th><th>规范词</th><th>原文上下文</th></tr></thead>
    <tbody>
""")
        for f in terminology_findings:
            html_parts.append(f"""
      <tr>
        <td>{f.get('location', '')}</td>
        <td><span class="badge badge-critical">{esc(f.get('keyword', ''))}</span></td>
        <td><span class="badge badge-must_fix">{esc(f.get('suggested', '')[:40])}</span></td>
        <td style="font-size:12px;max-width:300px;overflow:hidden;text-overflow:ellipsis">{esc(f.get('current', '')[:60])}</td>
      </tr>
""")
        html_parts.append('</tbody></table></div>')

    # ── Verification Source Index ──
    verified_findings = [f for f in findings if f.get('verification_status') in ('confirmed', 'corrected')]
    if verified_findings:
        html_parts.append("""
<div class="section">
  <h2>🔗 核查来源索引</h2>
  <ul class="source-list">
""")
        for f in verified_findings:
            urls = f.get('source_urls', [])
            for url in urls[:3]:
                html_parts.append(f'    <li><a href="{esc(url)}" target="_blank" rel="noopener">{esc(url)}</a> <span style="color:#999;font-size:11px">— {f.get("location", "")}</span></li>')
        html_parts.append('  </ul></div>')

    # ── Footer ──
    import datetime
    html_parts.append(f"""
<div style="text-align:center;color:#999;font-size:12px;padding:20px">
  <p>报告生成时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
  <p>本报告由 AI 辅助生成，仅供参考，不构成法律意见。最终判断以人工复核为准。</p>
</div>
""")

    # ── End ──
    html_parts.append("""
</div>
<script>
// Toggle finding details on click
document.querySelectorAll('.finding-header').forEach(h => {
  h.addEventListener('click', function() {
    this.parentElement.classList.toggle('open');
  });
});
</script>
</body>
</html>""")

    # Write
    html_path = os.path.join(output_dir, 'political_sensitivity_report.html')
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(html_parts))

    print(f'Report written: {html_path}', file=sys.stderr)
    print(f'  Findings: {len(findings)} (high: {len(high_risk)}, med: {len(medium_risk)}, low: {len(low_risk)})', file=sys.stderr)
    print(f'  Terminology: {len(terminology_findings)} | Verified: {verified_count}/{len(findings)}', file=sys.stderr)


# ── Main ─────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description='Generate political sensitivity HTML report')
    ap.add_argument('output_dir', help='Output directory')
    args = ap.parse_args()
    generate_report(args.output_dir)


if __name__ == '__main__':
    main()
