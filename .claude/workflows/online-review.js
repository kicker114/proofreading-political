// 联网通读审校 Pass 一键编排。
//
// 先运行：
//   python3 scripts/dispatch_online_review.py <outputDir> --list --json
// 将返回的 source_sha256、chunk_sha256、profile_cached、online.pending 与
// phase2.pending 传入本 workflow。哈希匹配的画像和 chunk 不会重复执行。

export const meta = {
  name: 'online-review',
  description: '可续跑联网审校：画像缓存 + Phase2 + 七维联网审校（滚动并发，默认 8）',
  phases: [
    { title: 'Prep', detail: '书稿画像 + Phase2 政治敏感上下文评估' },
    { title: 'OnlineReview', detail: '每 chunk 七维联网审校' },
  ],
}

const OUT = args.outputDir || 'output_political'
const PROJECT = args.projectDir || '/Users/kicker114/Developer/proofreading-political'
const CHUNKS = args.pendingOnline || args.chunks || []
const P2_CHUNKS = args.pendingPhase2 || args.p2Chunks || []
const COMPLETED_ONLINE = new Set(args.completedOnline || [])
const COMPLETED_P2 = new Set(args.completedPhase2 || [])
const ONLINE_PENDING = CHUNKS.filter(n => !COMPLETED_ONLINE.has(n))
const P2_PENDING = P2_CHUNKS.filter(n => !COMPLETED_P2.has(n))
const SOURCE_HASH = args.sourceSha256 || ''
const CHUNK_HASHES = args.chunkSha256 || {}
const PROFILE_CACHED = args.profileCached === true
const MODEL = args.model === 'pro' ? 'opus' : 'haiku'
const RUN_P2 = args.phase2 !== false
// 并发：默认 8，clamp [1,16]。2026-08-08 压测 DeepSeek 并发墙 ≥1000 无 429，
// 甜点区 10-30；workflow runtime 硬上限 16。多管线并行时降 4-6，总 subagent ≤32。
const MAX_CONCURRENCY = Math.min(16, Math.max(1, Number(args.maxConcurrency) || 8))

if (!SOURCE_HASH) {
  throw new Error('缺少 args.sourceSha256（先运行 dispatch_online_review.py --list --json）')
}
for (const n of [...ONLINE_PENDING, ...(RUN_P2 ? P2_PENDING : [])]) {
  if (!CHUNK_HASHES[String(n)] && !CHUNK_HASHES[n]) {
    throw new Error(`缺少 chunk ${n} 的 SHA-256（args.chunkSha256）`)
  }
}

const PROMPT_ONLINE = `${PROJECT}/references/online-review-prompt.md`
const PROMPT_P2 = `${PROJECT}/references/political-scan-prompt.md`

function resultContract(reviewType, chunk) {
  return JSON.stringify({
    schema: 'proofreading-political.chunk.v1',
    review_type: reviewType,
    chunk,
    source_sha256: SOURCE_HASH,
    chunk_sha256: CHUNK_HASHES[String(chunk)] || CHUNK_HASHES[chunk],
    issues: [],
  })
}

// 指数退避重试：agent 失败时按 15s/45s(+±30% 抖动) 重试，最多 3 次。
// 对齐 ai-proofread 的 API 重试（DeepSeek 高负载时空响应/慢响应常是时点性抖动，
// 等 15s/45s 跨过典型劣化窗口后重试命中率高；review_state checkpoint 已在哈希绑定）。
const AGENT_RETRIES = 3
const AGENT_RETRY_DELAYS = [15, 45]
function jitter(seconds) { return seconds * (0.7 + Math.random() * 0.6) }

async function agentWithRetry(label, runItem) {
  let lastErr = null
  for (let attempt = 1; attempt <= AGENT_RETRIES; attempt++) {
    try {
      const result = await runItem()
      if (result) return result
      lastErr = 'agent 返回空'
    } catch (err) {
      lastErr = String(err && err.message || err)
    }
    if (attempt < AGENT_RETRIES) {
      const delay = jitter(AGENT_RETRY_DELAYS[Math.min(attempt - 1, AGENT_RETRY_DELAYS.length - 1)])
      log(`${label} 第 ${attempt} 次失败（${lastErr}），${delay.toFixed(0)}s 后重试`)
      await new Promise(resolve => setTimeout(resolve, delay * 1000))
    }
  }
  log(`${label} 重试 ${AGENT_RETRIES} 次仍失败：${lastErr}（可续跑，补跑该 chunk）`)
  return null
}

// Three workers pull the next item as soon as they finish: this is rolling,
// rather than fixed batches that wait for the slowest task in each batch.
async function runRolling(items, runItem) {
  if (!items.length) return []
  let cursor = 0
  async function worker() {
    const results = []
    while (true) {
      const index = cursor++
      if (index >= items.length) return results
      const item = items[index]
      results.push(await agentWithRetry(`chunk-${item}`, () => runItem(item)))
    }
  }
  const workers = Array.from(
    { length: Math.min(MAX_CONCURRENCY, items.length) },
    () => worker()
  )
  return (await Promise.all(workers)).flat()
}

log(`online待执行=[${ONLINE_PENDING.join(',')}] | Phase2待执行=[${P2_PENDING.join(',')}] | model=${MODEL}`)

phase('Prep')
// Keep one global cap of three Agent calls: the profile is a prerequisite for
// online review, so it must not occupy a fourth slot beside Phase2 workers.
const profile = PROFILE_CACHED
  ? '哈希匹配，复用画像缓存'
  : await agent(
    `你是政策书稿审校的「书稿画像」分析 agent。
Read: ${PROMPT_ONLINE}
Read: ${OUT}/_document_text.txt
输出画像: ${OUT}/_online_book_profile.md（紧凑要点式，不超过40行）
输出元数据: ${OUT}/_online_book_profile.meta.json
元数据必须精确为: ${JSON.stringify({ schema: 'proofreading-political.profile.v1', source_sha256: SOURCE_HASH })}
画像覆盖书稿类型、时间框架、关键时间锚点、术语、领导人职务、重要文件引述及时效风险。
用 Write 工具写入两个文件，返回一句话确认。`,
    { label: 'profile', phase: 'Prep', model: MODEL }
  )

const p2done = RUN_P2
  ? await runRolling(P2_PENDING, n => agent(
      `你是外版书稿政治合规审查专家。
Read: ${PROMPT_P2}
Read: ${OUT}/chunks/_chunk_${n}.txt
输出: ${OUT}/chunks/political_chunk${n}.json
顶层 JSON 必须为: ${resultContract('phase2', n)}
将发现写入 issues；没有发现也必须写 issues: [] 及全部哈希字段。
对政治敏感关键词上下文做五维评估；仅报告有风险或存疑项；中性提及不报。
存疑项写 needs_verification 和 verification_query；current 逐字取自原文，最多15条。
用 Write 工具写入纯 JSON，返回一句话摘要。`,
      { label: `p2-chunk${n}`, phase: 'Prep', model: MODEL }
    ))
  : []

// The previous implementation accidentally put an uncalled function in
// Promise.all, so Phase2 never ran.
log(`画像: ${(profile || '').slice(0, 80)}`)
log(`Phase2 完成: ${p2done.length}`)

phase('OnlineReview')
const online = await runRolling(ONLINE_PENDING, n => agent(
  `你是政策书稿联网审校专家，执行七维审校：时效纠偏、政策口径、领导人讲话与职务、概念常识、逻辑连贯、术语一致、重要文件引述。
逻辑连贯、术语一致、重要文件引述是重点核查项。
Read: ${PROMPT_ONLINE}
Read: ${OUT}/_online_book_profile.md
Read: ${OUT}/chunks/_chunk_${n}.txt
输出: ${OUT}/chunks/political_online_chunk${n}.json
顶层 JSON 必须为: ${resultContract('online', n)}
将发现写入 issues；没有发现也必须写 issues: [] 及全部哈希字段。
逐段执行七维核查。外部事实候选必须联网核实权威来源；没有权威来源不得标 must_fix，只能标 verify 并附 verification_query。
自证型问题须在 reason 中写明书稿内部对照依据。
用 Write 工具写入纯 JSON，返回一句话摘要。`,
  { label: `online-chunk${n}`, phase: 'OnlineReview', model: MODEL }
))

return {
  sourceSha256: SOURCE_HASH,
  profileCached: PROFILE_CACHED,
  onlineProcessed: ONLINE_PENDING,
  phase2Processed: RUN_P2 ? P2_PENDING : [],
  profile,
  p2done,
  online,
}
