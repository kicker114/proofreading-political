# HANDOFF — 交接记录

> 最近一次：2026-08-06。本文件记录需要跨会话/跨人交接的**非自明**信息：排查结论、修复内容、未完成事项、已知边界。仓库/代码能自明的内容（结构、命令、参数）不重复，见 CLAUDE.md / README.md / SKILL.md。

## 上次会话发生了什么

对 `全部书稿_审阅版.docx`（已有多人修订的 1267 段书稿）跑完整政治合规审校管线，含联网通读审校（七维）与联网查证。交付：

- `output_political_全部书稿_审阅版/` — 报告（467 findings）、`_政治合规修订版.docx`（74 字符级修订 + 666 批注）
- 关键产出：138 must_fix / 157 polish / 175 verify；11 critical / 144 major / 315 minor

随后按 Codex《三条审校管线性能诊断与安全优化计划》逐条排查政治管线，并据真实书稿数据实证，发现并修复 6 个遗漏点（见下）。

## 本批修复（全部已测试，`tests/test_online_review.py` 25 项通过）

| # | 问题 | 修复 | 关键位置 |
|---|------|------|---------|
| 1 | 断点续跑无法识别旧格式结果，升级即静默整轮重跑 | 旧格式识别为 `legacy` 视同缺失，`--list` 明确提示 | `review_state.chunk_result_legacy_format` / `dispatch.print_status` |
| 2 | Phase 4 验证 agent 无输出契约 → 33 条核验结果全无 URL 无法回写 | 新建 `verification-prompt.md` 强制 `source_urls` + `fingerprint`；`--apply` 按指纹扇出、无来源拒绝 | `references/verification-prompt.md` / `verify_political._verification_fingerprint` |
| 3a | 验证回写无强制检查 | `verify_political.py --check --strict`：待核未回写/全部被拒 → exit 1 | `verify_political.check` |
| 3b | 报告不显示核验覆盖状态 | 报告头部加横幅：绿=已回写计数，黄=未回写警告 | `generate_political_report.py`（`banner-ok`/`banner-warn`） |
| 4 | merge 无每 chunk 覆盖检查（政治目录无 `_dispatch_tasks.json`） | `dispatch --check-coverage --require-phase2`：哈希绑定全覆盖 + Phase 2 全覆盖，缺口 exit 1 | `dispatch.check_coverage` |
| 5 | 门禁证据标记过宽（reason 含「官方/部委」即算证据） | 事实型只认真实 URL，与 Phase 3 侧 `has_authoritative_source` 统一 | `gate_online_findings.has_evidence` |
| 6 | Phase 2 覆盖缺口（本轮书只跑 4/17 命中 chunk） | 代码已解（新版自动推导 17 候选）；**旧书数据需补跑**（见未完成） | `dispatch.political_hit_chunks` |

## 未完成事项（下次接续）

1. **旧书 Phase 3 核验回补**（重要）：交付轮的 33 条核验（含 4 REFUTED、6 CORRECTED）因历史 agent 无契约全部无 URL，无法 `--apply` 回写。`verify --check --strict` 如实报「74 条待核从未回写」，报告横幅黄警。已交付 DOCX 未错改（该等条目是 verify 批注）。**要消掉黄警**：按 `verification-prompt.md` 派发新核验 agent（必须带 source_urls + fingerprint）→ `--apply` → 重新生成报告。
2. **旧书 Phase 2 补跑**：`output_political_全部书稿_审阅版` 的 Phase 2 只覆盖 chunks 1-4，命中 chunk 候选 17 个。源文本未变时可直接补跑缺的 13 个（`dispatch --list --json` 给 `phase2.pending`），不影响已有结果。
3. **门禁/覆盖阈值调优**：`--check-coverage --require-phase2` 已写入默认流程；若想对中性书稿放宽，去掉 `--require-phase2` 即可（空候选自动通过，无需手动）。

## 关键设计决策（防"重蹈覆辙"）

- **"完成"的判定**：不是"文件存在"，而是 `schema + review_type + chunk + source_sha256 + chunk_sha256` 全匹配的 envelope，`issues: []` 是合法完成。**任何新格式结果都必须带 envelope**，否则升级后会被视同缺失重跑。
- **两套证据标准已统一**：门禁（gate）与核验跳过（verify collect）都调 `review_state.has_authoritative_source()`——只认真实 `https?://` URL，不认"官方/部委/新华社"文字。改门禁时不要再引入宽松子串，否则会造成"门禁放行、核验不认"的裂缝。
- **核验回写键 = fingerprint**：`verify_political --apply` 用 `_verification_plan.json` 的 fingerprint（query 归一化后 SHA-256 截 24 位）匹配目标 findings，一次核验扇出到全部同指纹项。核验 agent 必须逐字复制 fingerprint，不要自行重算。
- **merge 对政治管线无每 chunk 校验**（依赖 publish 的 `_dispatch_tasks.json`），所以覆盖检查在 `dispatch --check-coverage`（政治侧自检）实现，置于 merge 之前。

## 已知边界（沿用 Codex 计划 §9）

- `.doc` 需先转 `.docx`；纯扫描 PDF 需先 OCR。
- 重复文本无法消歧时，不自动落批注。
- DeepSeek pipeline 的联网事实核验不是自动保证——需要明确联网入口、证据门禁和查询统计（本轮已补契约与门禁，但**核验结果的正确性仍依赖 agent 实际联网**）。
- 质量回归（chunk-size 200 vs 600/800/1200）与真实全书串行验收尚未执行，默认值保持保守。

## 测试与验证命令

```bash
# 全量单测（纯 stdlib，无网络）
python3 -m unittest discover -s tests -p "test_*.py"

# 真实输出目录的状态/门禁实证
python3 scripts/dispatch_online_review.py <output_dir> --list --json      # 待跑/完成/legacy
python3 scripts/dispatch_online_review.py <output_dir> --check-coverage --require-phase2  # merge 前门禁
python3 scripts/verify_political.py <output_dir> --check --strict         # 报告/写回前门禁
```
