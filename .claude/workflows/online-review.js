// 联网通读审校 Pass 一键编排（workflow）
//
// 把 SKILL.md Step 3.5 的人工逐批派发自动化为单个 workflow：
//   Phase Prep   — 书稿画像 agent（读全文 → _online_book_profile.md）
//                  + Phase2 政治敏感上下文评估（仅覆盖 args.p2Chunks）
//   Phase Online — 每个 chunk 一个七维联网审校 agent（需画像，→ political_online_chunk{N}.json）
//
// 产物输出到 <outputDir>，之后仍由调用方跑：
//   merge_results.py → gate_online_findings.py → apply_corrections_officecli.py
//
// 用法（在项目目录 claude 会话内，先跑 extract/chunk/dispatch 拿到 chunk 列表）：
//   Workflow({name: 'online-review',
//             args: {
//               outputDir: 'output_xxx',
//               projectDir: '/Users/kicker114/Developer/proofreading-political',
//               chunks: [1, 2, 3, 4],        // 必填：chunk 编号（dispatch_online_review.py --list 可查）
//               p2Chunks: [1, 2],            // 可选：Phase2 政治敏感评估覆盖的 chunk（有命中者）
//               model: 'flash',              // flash(默认)=V4-flash, pro=V4-Pro
//               phase2: true })              // 是否跑 Phase2 政治敏感上下文评估

export const meta = {
  name: 'online-review',
  description: '联网通读审校 Pass 一键编排：书稿画像 + Phase2 政治敏感评估 + 每 chunk 七维联网审校（V4-flash）',
  phases: [
    { title: 'Prep', detail: '书稿画像 + Phase2 政治敏感上下文评估' },
    { title: 'OnlineReview', detail: '每 chunk 七维联网审校' },
  ],
}

const OUT = args.outputDir || 'output_political'
const PROJECT = args.projectDir || '/Users/kicker114/Developer/proofreading-political'
const CHUNKS = args.chunks || []
const P2_CHUNKS = args.p2Chunks || []
const MODEL = args.model === 'pro' ? 'opus' : 'haiku'   // settings.json: haiku→V4-flash, opus→V4-Pro
const RUN_P2 = args.phase2 !== false

if (!CHUNKS.length) throw new Error('args.chunks 为空（先跑 chunk_text.py + dispatch_online_review.py --list）')

const PROMPT_ONLINE = `${PROJECT}/references/online-review-prompt.md`
const PROMPT_P2 = `${PROJECT}/references/political-scan-prompt.md`

log(`chunks=[${CHUNKS.join(',')}] | Phase2 覆盖=[${(P2_CHUNKS.length ? P2_CHUNKS : ['全部']).join(',')}] | model=${MODEL}`)

// ── Phase 1: profile + phase2 context eval ──
phase('Prep')
const [profile, p2results] = await Promise.all([
  agent(
    `你是政策书稿审校的「书稿画像」分析 agent。
Read: ${PROMPT_ONLINE}
通读全文并输出书稿画像：
Read: ${OUT}/_document_text.txt
输出: ${OUT}/_online_book_profile.md
内容（紧凑要点式，≤40 行）：
- 书稿类型 / 主题
- 写作时间框架与出版时间线索（是否历史文章合集？各篇写作年代？）
- 是否大量使用「当下/目前/当前/近年」等时间点表述（哪些章节最密集）
- 关键时间锚点（书稿提到的具体年份/政策/事件）
- 全书核心术语/称呼要点：同一概念的不同表述（供 chunk agent 做术语一致性对照）
- 领导人称呼与职务线索：书中领导人出现时点与职务（供职务时效核查）
- 引用的重要文件/报告清单：文件名 + 书中引述位置（供原文引述核查）
- 时效性判断注意事项（哪些内容最可能已过时或与现状冲突）
只输出要点，不要摘录全文。用 Write 工具把结果写到指定路径。返回一句话确认。`,
    { label: 'profile', phase: 'Prep', model: MODEL }
  ),
  ...(RUN_P2 && P2_CHUNKS.length ? [() => parallel(P2_CHUNKS.map(n => () =>
    agent(
      `你是外版书稿政治合规审查专家。
Read: ${PROMPT_P2}
本 chunk（含政治敏感关键词命中，需评估上下文）:
Read: ${OUT}/chunks/_chunk_${n}.txt
输出: ${OUT}/chunks/political_chunk${n}.json
格式: {"issues": [...]}，纯 JSON 无代码块
对 chunk 中政治敏感关键词命中的上下文做五维评估（政治敏感度合规）：
- 每条命中判断 5 维度风险得分（historical_event/historical_figure/sensitive_topic/ideology/data_reliability）
- 仅输出有风险/存疑的发现，纯中性提及不报
- needs_verification 用于存疑需联网查证项，写 verification_query
- current 逐字取自原文 ≥6 字符，最多 15 条
用 Write 工具把 JSON 写到指定路径。返回一句话摘要：条数 + 维度分布。`,
      { label: `p2-chunk${n}`, phase: 'Prep', model: MODEL }
    )
  )))] : []),
])
log(`画像完成: ${(profile || '').slice(0, 60)}`)
const p2done = (p2results || []).filter(Boolean).map(r => (r || '').slice(0, 60))
log(`Phase2 上下文评估完成: ${p2done.join(' | ') || '跳过'}`)

// ── Phase 2: online 7-dim chunk agents ──
phase('OnlineReview')
const online = await parallel(CHUNKS.map(n => () =>
  agent(
    `你是政策书稿联网审校专家，专攻七维审校：时效纠偏/政策口径/领导人讲话·职务/概念常识/逻辑连贯/术语一致/重要文件引述。
逻辑连贯性、术语一致性、重要文件引述核查是本次**重点核查项**。
Read: ${PROMPT_ONLINE}
书稿画像（判断时效性语境 + 全书术语/职务/引文要点的依据）:
Read: ${OUT}/_online_book_profile.md
本 chunk:
Read: ${OUT}/chunks/_chunk_${n}.txt
输出: ${OUT}/chunks/political_online_chunk${n}.json
格式: {"issues": [...]}，纯 JSON 无代码块
逐段审校本 chunk，按联网通读审校协议七维框架找问题；
每条候选用 web_search / web_fetch 联网核实官方来源后再定稿；
未查到出处不得标 must_fix（标 verify 并附 verification_query）；
逻辑连贯/术语一致/时效淡化等自证型问题，reason 写明书稿内部对照依据。
用 Write 工具把 JSON 写到指定路径。返回一句话摘要：条数 + 各 fix_class 分布 + 各维度条数。`,
    { label: `online-chunk${n}`, phase: 'OnlineReview', model: MODEL }
  )
))
return { chunks: CHUNKS, p2Chunks: P2_CHUNKS, profile, p2done, online }
