---
name: proofread-political
description: Full-book political sensitivity & compliance review for foreign manuscripts. Two-phase pipeline — deterministic keyword scan (Phase 1) → AI context evaluation (Phase 2) → optional web verification (Phase 3) → specialized risk report (Phase 4). Catches territorial wording violations, leader evaluation issues, historical event mischaracterizations, ideological misalignment, and terminology non-compliance. Optional --online pass adds a V4-Flash online read-through review for outdated time-sensitive expressions, latest policy-wording alignment, leader-speech accuracy, and concept/knowledge errors — written back as tracked revisions + comments. Triggered by /proofread-political command.
---

# Political Sensitivity Review（政治敏感度审查管线）

外版书稿全书的系统性政治敏感关键词扫描、风险标注、联网核查和修改建议管线。

与 `proofread-pub`（出版质检）和 `proofread-deep`（深度审校）互补：

- **proofread-pub**：终审看版阶段，逐行逐段检查政治性差错（92 条错例库）
- **proofread-deep**：组稿/编加阶段，单 agent 全维度诊断
- **proofread-political**：**内容引进审读/组稿阶段**，全书政治敏感关键词确定性扫描 + AI 上下文评估 + 联网出处核查

**关键设计哲学**：
- 关键词扫描按 **Rule→Token→Diagnostic** 模式（借鉴 `structure_checker`）
- **仅输出风险发现**，不输出完整中性命中附录
- 所有政治发现默认 `verify`（需人工确认），不自动修改 DOCX
- 优先确定性扫描，AI 仅用于需要上下文判断的场景
- **联网通读审校 Pass（`--online`）例外**：V4-flash 联网核实官方来源后，确定问题标 `must_fix`（字符级修订，编辑可逐条接受/拒绝），存疑仍标 `verify`（待核批注）——受证据门禁约束（无出处不得自动改文）

## 资源路径约定

`POLITICAL_DIR` = `.`（项目根目录）
`PUB_DIR` = `../proofreading-publish/.claude/skills/proofread-pub/`（兄弟项目）

| 资源 | 路径 | 用途 |
|------|------|------|
| 关键词主库 | `POLITICAL_DIR/references/keyword-master-list.md` | Phase 1 确定性扫描 |
| 术语合规映射表 | `POLITICAL_DIR/references/terminology-mapping.md` | Phase 1b 禁词扫描 |
| 上下文评估提示词 | `POLITICAL_DIR/references/political-scan-prompt.md` | Phase 2 agent prompt |
| 文本提取 | `PUB_DIR/scripts/extract_text.py` | 共享 |
| 分段 | `PUB_DIR/scripts/chunk_text.py` | 共享（Phase 2 可选） |
| 合并结果 | `PUB_DIR/scripts/merge_results.py` | 共享 |
| 报告生成（通用） | `PUB_DIR/scripts/generate_report.py` | 共享（标准审校报告） |
| DOCX 写回 | `PUB_DIR/scripts/apply_corrections_officecli.py` | 共享（字符级修订+批注，须 `--source` 定位源文档） |
| 关键词扫描 | `POLITICAL_DIR/scripts/scan_political.py` | **Phase 1** |
| 联网查证 | `POLITICAL_DIR/scripts/verify_political.py` | **Phase 3** |
| 联网审校协议 | `POLITICAL_DIR/references/online-review-prompt.md` | **联网通读审校 Pass** agent prompt（七维） |
| 联网核实协议 | `POLITICAL_DIR/references/verification-prompt.md` | **Phase 3 联网查证** agent prompt（强制 source_urls + 指纹回写） |
| 联网调度 | `POLITICAL_DIR/scripts/dispatch_online_review.py` | 联网通读审校 Pass：生成 `_online_review_plan.txt` + `--list --json` 状态 + `--check-coverage` 覆盖门禁 |
| 联网编排 | `POLITICAL_DIR/.claude/workflows/online-review.js` | 一键 workflow：画像 + Phase2 + 每 chunk 七维联网审校（滚动并发 8（可配），可续跑） |
| 状态/哈希工具 | `POLITICAL_DIR/scripts/review_state.py` | 共享：source/chunk SHA-256、结果 envelope 校验、旧格式识别、查询指纹、原子写 |
| 证据门禁 | `POLITICAL_DIR/scripts/gate_online_findings.py` | 联网 findings 门禁（无出处 must_fix 降级 verify） |
| 专项报告 | `POLITICAL_DIR/scripts/generate_political_report.py` | **Phase 4** |

## 模型绑定

| 角色 | 模型 | 说明 |
|------|------|------|
| 关键词扫描 | 无需模型 | 确定性 Python 扫描 |
| Context evaluation agent | `sonnet`（DeepSeek V4 Flash） | 每 cluster 1 agent |
| 联网查证 agent | `sonnet` | 需要 web_search 工具 |
| 联网通读审校 agent | `haiku`（DeepSeek V4 Flash） | `--online`，书稿画像 + 每 chunk 1 agent，需 web_search/web_fetch |
| 初始化默认 | `sonnet` | 项目根配置 |

> 注：模型档按 `~/.claude/settings.json` 实配解析——`haiku`→`deepseek-v4-flash`、`opus`→`deepseek-v4-pro`（与部分 SKILL 文档标注的别名映射不同，以实配为准）。联网通读审校默认 V4-flash，`dispatch_online_review.py --model pro` 可切 V4 Pro。

## 执行约束

- **长文本 I/O**：内容走文件，工具调用只传路径
- **并发**：≤ 8 Agent（默认，args.maxConcurrency 可配，clamp [1,16]），即时补位
- **关键词命中上限**：全书最多 2000 条命中，超出仅统计
- **Cluster 上限**：最多 30 cluster 进入 AI 评估，超出列表示意
- **输出兼容**：标准 issues[] 格式，与 proofread-pub 管线兼容

---

## 管线流程

### 命令

```
/proofread-political <文件路径> [--verify] [--no-report] [--no-docx]
```

| 参数 | 说明 |
|------|------|
| `--verify` | 启用联网查证 Pass（Phase 3） |
| `--online` | 启用联网通读审校 Pass（Step 3.5）：七维审校，V4-flash 联网核实后修订+批注 |
| `--no-report` | 不生成专项 HTML 报告 |
| `--no-docx` | 不做 DOCX 写回 |

### Step-by-step

**Step 0：文本提取**
```
python3 $PUB_DIR/scripts/extract_text.py '<docx_path>' --output output_political_{docname}
```
→ `output_political_{docname}/_document_text.txt`（带 [P{N}] 编号）

**Step 1：确定性关键词扫描**
```
python3 $POLITICAL_DIR/scripts/scan_political.py output_political_{docname}
```
→ `output_political_{docname}/_political_hits.json`（原始命中）
→ `output_political_{docname}/results/political_scan.json`（标准 issues[]）
→ `output_political_{docname}/_political_digest.txt`（摘要）

**Step 2：分段（为 AI 评估准备上下文）**
```
python3 $PUB_DIR/scripts/chunk_text.py output_political_{docname}
```
→ `output_political_{docname}/chunks/_chunk_{N}.txt`

**Step 3：派发 Context Evaluation Agents**

读取 `_political_hits.json`，按 [关键词大类 × 章节] 聚类：
- `territory` → Taiwan/HK/Tibet/Xinjiang 同章合并
- `leader` → 领导人评价同节合并
- `historical` → 历史事件同章合并
- `ideology` → 意识形态定性同节合并
- `data_fact` → 引用数据/史料同主题合并

每个 cluster 启动 1 Agent：

```
Agent(
  prompt=f"""
  Read: {POLITICAL_DIR}/references/political-scan-prompt.md
  
  Read: output_political_{docname}/chunks/_chunk_{N}.txt
  
  输出: output_political_{docname}/chunks/political_chunk_{N}.json
  格式: JSON issues[] 数组
  
  评估该 cluster 中关键词命中的上下文：
    - 对每条命中判断 5 维度风险得分
    - 输出符合标准 issues 格式
    - needs_verification 用于存疑需联网查证
  """,
  run_in_background=True
)
```

并发 ≤ 8（默认，可配），即时补位。

**Step 3b：合并评估结果**
```
python3 $PUB_DIR/scripts/merge_results.py output_political_{docname}
```
→ `output_political_{docname}/results/political.json`

**Step 3.5（可选）：联网通读审校 Pass**（`--online`）

针对「写稿时成立、出版时已不成立」及严谨性问题，由带 web 工具的 V4-flash agent 联网核实后产出 findings（**七维**）：
- **时效性纠偏**：淡化过强时间锚点（「现在一提民营企业」→「以往一提民营企业」、「当前/目前/当下」→按语境删/改）；改正可能过时的数据引用；纠正与现状冲突的过时预测
- **政策法规口径对齐**：匹配最新官方政策/法规表述（如国企分类「商业类/公益类」，2015 年《指导意见》）
- **领导人讲话核实**：补充讲话时间、核实引用准确性、**职务与时效脱节纠正**（以现任职务回溯过去）
- **概念/常识纠错**：学术概念张冠李戴（如国企员工≠公务员、「政企分开/政资分开」≠「资企合一」）
- **逻辑连贯性（重点）**：前后逻辑断裂、前后语义冗余重复、前后矛盾
- **术语一致性（重点）**：政治/法律/金融核心术语前后统一、用法精准
- **重要文件引述核查（重点）**：党的重要文献/政府工作报告/白皮书/法律条文等引述**必须联网核查原文**，不一致按原文改正

```
# 1. 生成哈希绑定的调度计划；空 issues 也算完成
python3 $POLITICAL_DIR/scripts/dispatch_online_review.py output_political_{docname} --model flash
python3 $POLITICAL_DIR/scripts/dispatch_online_review.py output_political_{docname} --list --json

# 2. 执行 _online_review_plan.txt：
#    - 先派发 Agent 0 书稿画像（按 source SHA-256 缓存）
#    - 再逐批派发待执行 chunk agents（≤8 并发、即时补位）→ chunks/political_online_chunk{N}.json
#    每个 agent 按 references/online-review-prompt.md 七维审校，
#    用 web_search / web_fetch 联网核实官方来源；结果必须带 source/chunk SHA-256，
#    未查到出处不得标 must_fix。

# 3. 覆盖检查 + 合并 + 证据门禁
python3 $POLITICAL_DIR/scripts/dispatch_online_review.py output_political_{docname} --check-coverage --require-phase2
#   ↑ 硬性门禁（默认流程已含 Phase 2，不额外增加模型调用）：
#     · 每个 chunk 必须有哈希绑定结果；旧格式（无 schema/哈希 envelope）视同缺失 → 先补跑
#     · 政治命中 chunk 的 Phase 2 必须全覆盖；缺口 exit 1，列出缺失 chunk 供补跑
#     · 无政治命中（Phase 2 候选为空）自动通过，不误卡中性书稿
python3 $PUB_DIR/scripts/merge_results.py output_political_{docname}
python3 $POLITICAL_DIR/scripts/gate_online_findings.py output_political_{docname}
```
→ `results/political_online.json`（must_fix 已过证据门禁）+ `_online_gate_report.json`（审计）

**方式 B（推荐，workflow 一键）**：将 `--list --json` 输出中的 `source_sha256`、`chunk_sha256`、`online.pending` 和 `phase2.pending` 传入 `.claude/workflows/online-review.js`。workflow 采用滚动并发 8（`args.maxConcurrency` 可配，clamp [1,16]）；哈希匹配的画像和合法空结果不会重复执行：
```
# 用 dispatch --list --json 拿到哈希、待执行 chunk 和政治命中 chunk
python3 $POLITICAL_DIR/scripts/dispatch_online_review.py output_political_{docname} --list

# 在项目目录 claude 会话内调用
Workflow({name: 'online-review',
          args: { outputDir: 'output_political_{docname}',
                  projectDir: '<POLITICAL_DIR 绝对路径>',
                  sourceSha256: '<--list --json 的 source_sha256>',
                  chunkSha256: { '1': '<chunk 1 hash>' },
                  pendingOnline: [1, 2, ...],
                  pendingPhase2: [命中chunk],
                  profileCached: false,
                  model: 'flash',
                  maxConcurrency: 8,     # 可选：并发（默认 8，clamp [1,16]）}})
```
workflow 完成后回到方式 A 的第 3 步（merge + gate）+ Step 7 写回。

门禁为**类型感知**：事实型（政策口径/讲话/引述/概念）必须联网出处；自证型（逻辑连贯/术语一致/时效淡化）凭 reason 中「上文/下文/前后矛盾」等书稿内部对照依据即可通过。

模型：默认 `haiku`=DeepSeek V4 Flash；`--model pro` 切 V4 Pro。

**Step 4（可选）：联网查证 Pass**
```
# Phase 1: 收集 needs_verification 项并聚类
python3 $POLITICAL_DIR/scripts/verify_political.py output_political_{docname} --collect
# → _verification_plan.json（含每条 query 的 fingerprint 和全部同指纹 targets）

# Phase 2: 对每个 cluster 启动 verification agent（带 web_search 工具）
# 按 references/verification-prompt.md 执行：读 _verification_plan.json → 联网核实
# → 写 _verification_results_{topic}.json（每个 topic 一个文件，便于分批派发）
# 强制契约：每条结果必须带非空 source_urls；fingerprint 逐字复制自计划；
#           无权威来源不输出；REFUTED 也必须有来源；不得虚构 URL。

# Phase 3: 回写验证结果（同一指纹扇出到全部目标 findings）
python3 $POLITICAL_DIR/scripts/verify_political.py output_political_{docname} --apply <_verification_results_{topic}.json>
# 回写后 results/_verification_summary.json 记录各状态计数；
# 无 source_urls 的结果会被 rejected_no_source 拒绝（防"白核实"）。
```

官方来源优先级：新华社 > 人民日报 > 政府白皮书 > 外交部声明 > 国务院新闻办

**Step 5：通用 HTML 报告**
```
python3 $PUB_DIR/scripts/generate_report.py output_political_{docname}
```
→ `output_political_{docname}/{docname}.html`

**Step 6：政治敏感度专项报告**
```
python3 $POLITICAL_DIR/scripts/generate_political_report.py output_political_{docname}
```
→ `output_political_{docname}/political_sensitivity_report.html`

报告结构：
1. **执行摘要** — 总命中数 + 风险级别分布 + 各维度分布
2. **风险矩阵** — 风险级别 × 评估维度交叉表
3. **高风险发现** — 逐条展开：原文上下文 + 5 维度得分 + 修改建议 + 官方出处 + 核查状态
4. **中风险发现** — 列表，按章节分组
5. **低风险发现** — 仅统计数量 + 关键词类别分布
6. **术语合规扫描结果** — 禁词→规范词对照表
7. **核查来源索引** — 所有已验证 URL 汇总

**Step 7（可选）：DOCX 写回**

```
python3 $PUB_DIR/scripts/apply_corrections_officecli.py output_political_{docname} \
  --source '<docx_path>' \
  --out "output_political_{docname}/{docname}_政治合规修订版.docx" \
  --author 政治审校 \
  --revise-classes must_fix,polish
```
→ `output_political_{docname}/{docname}_政治合规修订版.docx`

使用 `apply_corrections_officecli.py`（字符级叠加修订，保留既有修订痕迹）：
- `must_fix` → 字符级 tracked changes（Word 只标变化的字）
- `polish` → **字符级修订 + 批注**（`--revise-classes must_fix,polish` 启用；`compute_minimal_change` 只标变化字词，如"并非灾难"→"影响相对有限"；振幅门禁超限时降级为仅批注）
- `verify` → comment with "待核" tag（不改文）
- **`--revise-classes must_fix,polish`**：默认只改 must_fix；加 polish 后润色也直接字符级修订。若希望 polish 保持只批注，去掉此参数即可
- **须 `--source` 显式指定源文档**（政治 output 前缀与默认匹配失配）
- 跑了 `--online` 时，`results/political_online.json` 会自动被 `load_findings` 一并读入写回（联网 findings 的 must_fix 已过证据门禁）

---

## 三种触发级别（关键词分类）

| 级别 | 行为 | 示例 |
|------|------|------|
| `trigger_only` | 仅计数，不送 agent 评估 | China, Chinese, 中共（中性提及） |
| `monitor` | 聚类后送 agent 评估上下文 | Taiwan, Cultural Revolution, Mao |
| `critical` | 独立送 agent 评估 | Tiananmen, Dalai, 极权+中国关联 |

---

## 核查清单

- [ ] Step 0：extract_text 完成（`_document_text.txt` 存在）
- [ ] Step 1：scan_political 完成（`_political_hits.json` + `results/political_scan.json` 就位）
- [ ] Step 2：chunk_text 完成（`chunks/` 目录存在）
- [ ] Step 3：所有 cluster agent 完成（`*_chunk*.json` 就位）
- [ ] Step 3b：merge_results 成功（`results/political.json` 存在）
- [ ] Step 3.5（可选，`--online`）：dispatch_online_review 完成（`_online_review_plan.txt` 存在）
- [ ] Step 3.5（可选，`--online`）：书稿画像完成（`_online_book_profile.md` 存在）
- [ ] Step 3.5（可选，`--online`）：所有 chunk 联网 agent 完成（`chunks/political_online_chunk*.json` 就位）
- [ ] Step 3.5（可选，`--online`）：`dispatch_online_review.py --check-coverage --require-phase2` 通过（无缺口、无旧格式残留）
- [ ] Step 3.5（可选，`--online`）：merge + gate 完成（`results/political_online.json` + `_online_gate_report.json` 存在）
- [ ] Step 4（可选）：verify_political 完成——`verify_political.py --check --strict` 通过（无硬缺口），且 `_verification_summary.json` 已回写联网核验结果
- [ ] Step 5：通用 HTML 报告生成成功
- [ ] Step 6：政治敏感度专项报告生成成功
- [ ] Step 7（可选）：DOCX 写回成功
