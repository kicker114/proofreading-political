# Proofreading-Political（政治敏感度审查管线）

外版书稿全书的系统性**政治敏感关键词扫描、风险标注、联网核查和修改建议**管线。

与 `proofread-pub`（出版质检）和 `proofread-deep`（深度审校）互补：

| 管线 | 阶段 | 定位 |
|------|------|------|
| **proofread-political** | 内容引进审读 / 组稿阶段 | 全书政治敏感关键词确定性扫描 + AI 上下文评估 + 联网出处核查 |
| proofread-pub | 终审看版阶段 | 逐行逐段检查政治性差错（92 条错例库） |
| proofread-deep | 组稿/编加阶段 | 单 agent 全维度诊断 |

## 功能特性

- **Phase 1 确定性关键词扫描**：Rule→Token→Diagnostic 模式，150+ 关键词、65 条禁词→规范词映射，无模型、可复现
- **Phase 2 AI 上下文评估**：按关键词大类×章节聚类，每 cluster 1 个 agent 做五维风险打分
- **Phase 3 联网查证**（`--verify`）：`needs_verification` 项聚类 → 带 web 工具 agent 核实 → CONFIRMED/CORRECTED/REFUTED 回写
- **Step 3.5 联网通读审校 Pass**（`--online`，2026-08-03 新增）：V4-flash 联网核实，把问题写成**修订 + 批注**直接落 docx
- **Step 7 DOCX 写回**：字符级叠加修订（Word 只标变化的字），保留既有修订人痕迹，编辑逐条接受/拒绝；`--revise-classes must_fix,polish` 让 polish 也走字符级修订（2026-08-03 加入）
- **跨管线叠加**（2026-08-03 验证）：`--source` 指向其他管线（如 pub）的审阅版即可继续叠加，新增批注/修订保留前一轮痕迹（实测 99 pub 批注 + 5 政治批注 = 104 条无冲突）

## 快速开始

```
/proofread-political <文件路径> [--verify] [--online] [--no-report] [--no-docx]
```

| 参数 | 说明 |
|------|------|
| `--verify` | 启用联网查证 Pass（Phase 3） |
| `--online` | 启用联网通读审校 Pass（Step 3.5）：V4-flash 联网核实后修订+批注 |
| `--no-report` | 不生成专项 HTML 报告 |
| `--no-docx` | 不做 DOCX 写回 |

## 联网通读审校 Pass（`--online`，七维）

针对「写稿时成立、出版时已不成立」及严谨性问题，由带 web 工具的 V4-flash agent 联网核实后产出 findings，以**修订 + 批注**直接落到原文 docx：

| # | 维度 | issue_type | 核查内容 |
|---|------|-----------|---------|
| 1 | 时效性纠偏 | `timeliness_expression` | 淡化过强时间锚点（「现在一提民营企业」→「以往一提民营企业」、「当前/目前/当下」按语境删/改）；改正可能过时的数据引用；纠正过时预测 |
| 2 | 政策法规口径对齐 | `policy_alignment` | 匹配最新官方政策/法规表述（如国企分类「商业类/公益类」，2015 年《指导意见》） |
| 3 | 领导人讲话核实 | `leader_speech` | 补充讲话时间、核实引用准确性、**职务与时效脱节纠正** |
| 4 | 概念/常识纠错 | `concept_error` | 核心学术概念张冠李戴（如国企员工≠公务员、「政企分开/政资分开」≠「资企合一」） |
| 5 | **逻辑连贯性（重点）** | `logic_coherence` | 前后逻辑断裂、前后语义冗余重复、前后矛盾 |
| 6 | **术语一致性（重点）** | `term_consistency` | 政治/法律/金融核心术语前后统一、用法精准 |
| 7 | **重要文件引述核查（重点）** | `quote_accuracy` | 党的重要文献/政府工作报告/白皮书/法律条文等引述**必须联网核查原文**，不一致按原文改正 |

### 执行流程

```
# 1. 生成调度计划（书稿画像 agent + 每 chunk 联网 agent）
python3 scripts/dispatch_online_review.py output_political_{docname} --model flash

# 2. 执行 _online_review_plan.txt（或方式 B 用 workflow 一键自动派发）：
#    - 先派发 Agent 0 书稿画像（读全文 → _online_book_profile.md，含全书术语/职务/引文要点）
#    - 再逐批派发 chunk agents（≤3 并发）→ chunks/political_online_chunk{N}.json
#    方式 B（推荐）：Workflow({name: 'online-review', args: {outputDir, projectDir, chunks, p2Chunks}})
#      由 .claude/workflows/online-review.js 自动并行画像 + Phase2 + 每 chunk 七维 agent

# 3. 合并 + 证据门禁
python3 ../proofreading-publish/.claude/skills/proofread-pub/scripts/merge_results.py output_political_{docname}
python3 scripts/gate_online_findings.py output_political_{docname}

# 4. DOCX 写回（自动读入 results/political_online.json）
#    --revise-classes must_fix,polish：polish 也走字符级修订（2026-08-03 加入）
python3 ../proofreading-publish/.claude/skills/proofread-pub/scripts/apply_corrections_officecli.py output_political_{docname} \
  --source '<docx_path>' \
  --out "output_political_{docname}/{docname}_政治合规修订版.docx" \
  --author 政治审校 \
  --revise-classes must_fix,polish
```

### 证据门禁（类型感知）

防 V4-flash 联网幻觉直接自动改文，同时保证逻辑/术语/时效类可「直接修订」：

- **事实型**（政策口径/讲话/引述/概念）：`must_fix` 必须有 `source_urls` 或 reason 含官方来源标记（新华社/人民日报/政府白皮书/外交部/国新办）；否则降级 `verify`（待核批注）
- **自证型**（逻辑连贯/术语一致/时效淡化）：证据来自书稿内部前后文，reason 写明「上文P14作X、此处作Y，前后矛盾」等对照依据即可通过
- 审计报告写 `_online_gate_report.json`（不入 results/，避免被写回引擎误读）

## 模型绑定

按 `~/.claude/settings.json` **实配**解析（与部分 SKILL 文档标注的别名映射不同，以实配为准）：

| 别名 | 后端模型 | 用途 |
|------|---------|------|
| `haiku` | **DeepSeek V4 Flash** | 联网通读审校 agent（默认档） |
| `sonnet` | DeepSeek V4 Pro | Context evaluation / 联网查证 agent |
| `opus` | DeepSeek V4 Pro | 复杂审校/红线审核 |

联网通读审校默认 V4-flash；`dispatch_online_review.py --model pro` 可切 V4 Pro。

## 资源文件

| 资源 | 路径 | 用途 |
|------|------|------|
| 关键词主库 | `references/keyword-master-list.md` | Phase 1 确定性扫描 |
| 术语合规映射表 | `references/terminology-mapping.md` | Phase 1b 禁词扫描 |
| 上下文评估提示词 | `references/political-scan-prompt.md` | Phase 2 agent prompt |
| **联网审校协议** | `references/online-review-prompt.md` | **联网通读审校 Pass** agent prompt（七维） |
| 关键词扫描 | `scripts/scan_political.py` | Phase 1 |
| 联网查证 | `scripts/verify_political.py` | Phase 3 |
| **联网调度** | `scripts/dispatch_online_review.py` | 联网通读审校 Pass：生成 `_online_review_plan.txt` |
| **联网编排** | `.claude/workflows/online-review.js` | 一键 workflow：画像 + Phase2 + 每 chunk 七维联网审校（自动并行） |
| **证据门禁** | `scripts/gate_online_findings.py` | 联网 findings 门禁 |
| 专项报告 | `scripts/generate_political_report.py` | Phase 4 |

共享脚本（兄弟项目 `proofreading-publish`）：`extract_text.py` / `chunk_text.py` / `merge_results.py` / `generate_report.py` / `apply_corrections_officecli.py`（`PUB_DIR = ../proofreading-publish/.claude/skills/proofread-pub/`）。

## 设计哲学

- 关键词扫描按 **Rule→Token→Diagnostic** 模式（借鉴 `structure_checker`）
- **仅输出风险发现**，不输出完整中性命中附录
- 所有政治发现默认 `verify`（需人工确认），不自动修改 DOCX
- 优先确定性扫描，AI 仅用于需要上下文判断的场景
- **联网通读审校 Pass（`--online`）例外**：V4-flash 联网核实官方来源后，确定问题标 `must_fix`（字符级修订，编辑可逐条接受/拒绝），存疑仍标 `verify`（待核批注）——受证据门禁约束（无出处不得自动改文）

## 变更记录

### 2026-08-03 — 联网通读审校 Pass（`--online`）

- 新增 `references/online-review-prompt.md`：七维联网审校协议（时效纠偏/政策口径/讲话·职务/概念常识/逻辑连贯/术语一致/引述核查）
- 新增 `scripts/dispatch_online_review.py`：书稿画像 agent + 每 chunk 联网 agent 调度计划
- 新增 `scripts/gate_online_findings.py`：类型感知证据门禁（事实型须出处，自证型凭内部对照）
- `scripts/generate_political_report.py`：支持七维维度渲染
- 写回引擎 `apply_corrections_officecli.py`（publish 共享）**零改动**——findings 放入 `results/` 即被自动读入写回
- 真实回归：48 findings（14 must_fix / 15 verify / 17 polish），七维全覆盖；14 修订 + 33 批注落 docx，寇艺明 2526 处既有修订零丢失，validate 无新增错误
