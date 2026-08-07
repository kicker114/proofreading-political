# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project identity

A **political sensitivity review pipeline** for foreign manuscripts headed for Chinese publication. It scans full books for politically sensitive keywords, evaluates context with AI agents, optionally verifies against official sources via web search, and writes corrections as tracked changes into the original `.docx`.

This is a **skill** (invoked via `/proofread-political`), not a standalone application. It has no build step and no package manager — all scripts are run directly with `python3`. Tests: `python3 -m unittest discover -s tests -p "test_*.py"` (25 tests, pure stdlib, no network).

## Sibling project dependency

This project shares core scripts with `proofreading-publish` (a separate repo at `../proofreading-publish/.claude/skills/proofread-pub/`). The following are **not in this repo** but are required at runtime:

- `extract_text.py` — extracts `.docx` to `_document_text.txt` with `[P{N}]` paragraph markers
- `chunk_text.py` — splits text into `chunks/_chunk_{N}.txt` for agent processing
- `merge_results.py` — merges `chunks/*.json` and `results/*.json` into `results/political.json`
- `generate_report.py` — generic HTML report
- `apply_corrections_officecli.py` — writes findings back to `.docx` as tracked changes + comments

The path is resolved as `PUB_DIR = ../proofreading-publish/.claude/skills/proofread-pub/` from this project root.

## Pipeline architecture (4-phase + online pass)

All output goes into `output_political_{docname}/`. The directory structure:

```
output_political_{docname}/
├── _document_text.txt          # Step 0: extracted text with [P{N}] markers
├── _political_hits.json        # Step 1: raw keyword hits (for Phase 2 clustering)
├── _political_digest.txt       # Step 1: human-readable scan summary
├── results/
│   ├── political_scan.json     # Step 1: deterministic findings (standard issues[])
│   ├── political.json          # Step 3b: merged AI evaluation findings
│   ├── political_online.json   # Step 3.5: merged online review findings
│   └── _verification_summary.json  # Step 4: verification outcome
├── chunks/
│   ├── _chunk_{N}.txt          # Step 2: text chunks
│   ├── political_chunk{N}.json # Step 3: per-chunk AI evaluation output (Phase 2)
│   └── political_online_chunk{N}.json  # Step 3.5: per-chunk online review output
├── _online_book_profile.md     # Step 3.5: book-level profile for online agents
├── _online_book_profile.meta.json     # 画像哈希绑定元数据 (schema + source_sha256)
├── _online_review_plan.txt     # Step 3.5 dispatch plan
├── _online_review_state.json   # Step 3.5 哈希绑定续跑状态 (--list --json 产物)
├── _online_gate_report.json    # Step 3.5 evidence gate audit (NOT in results/)
├── _verification_plan.json     # Step 4: verification clustering plan (含 query fingerprint)
├── _verification_results_{topic}.json  # Step 4: 核验 agent 输出（须带 source_urls + fingerprint）
├── political_sensitivity_report.html  # Step 6
└── {docname}_政治合规修订版.docx      # Step 7
```

### Phase 1 — Deterministic keyword scan (`scan_political.py`)

Rule→Token→Diagnostic pattern. No model — pure regex scanning against two reference tables:
- `references/keyword-master-list.md` — 150+ keywords with risk levels and match modes
- `references/terminology-mapping.md` — 65 forbidden→approved term mappings

Outputs `_political_hits.json` (raw hits for clustering) and `results/political_scan.json` (standard `issues[]` format). Overlapping hits are trimmed with risk-level priority (critical > high > monitor > info).

### Phase 2 — AI context evaluation

Keyword hits are clustered by `category × chapter`, then each cluster is dispatched to an AI agent for 5-dimension risk scoring (historical_event, historical_figure, sensitive_topic, ideology, data_reliability). Agents read `references/political-scan-prompt.md` as their evaluation protocol. Concurrency ≤ 8 (configurable via args.maxConcurrency).

### Phase 3 — Web verification (`verify_political.py`, optional with `--verify`)

Two-subphase design: `--collect` clusters `needs_verification` items by topic, then verification agents follow `references/verification-prompt.md` (output contract: every result MUST carry `source_urls` and a `fingerprint` copied verbatim from `_verification_plan.json`; no authoritative source → emit nothing). `--apply` fans one sourced result out to every same-fingerprint finding; unsourced results are rejected (`rejected_no_source`). `--check --strict` is a hard coverage gate before reporting/write-back: it exits 1 if items are still pending but verification was never applied (missing `_verification_summary.json`) or every result was rejected; the report embeds a coverage banner from the same state.

### Step 3.5 — Online read-through review (optional with `--online`)

Seven-dimension review by V4-Flash agents with web access. Catches issues that were correct at writing time but stale by publication time. Dimensions: timeliness, policy alignment, leader speech accuracy, concept errors, logic coherence, term consistency, quote verification.

Two execution modes:
- **Manual**: `dispatch_online_review.py` generates a plan → human dispatches agents per plan → `dispatch_online_review.py --check-coverage --require-phase2` (default hard gate: every chunk must have a hash-bound result AND political-hit chunks must have Phase 2 coverage; legacy counts as missing, exit 1 on gap; empty Phase 2 candidates pass automatically) → `merge_results.py` → `gate_online_findings.py`
- **Workflow** (recommended): `Workflow({name: 'online-review', args: {...}})` runs `.claude/workflows/online-review.js` which auto-parallelizes the book profile agent + per-chunk agents

### Evidence gate (`gate_online_findings.py`)

Type-aware gating before auto-correction. Fact-type findings (policy, leader speech, quotes, concepts) **must** have real `source_urls` — unified with `review_state.has_authoritative_source()` (the same check Phase 3 uses); a `reason` merely mentioning 「官方/部委/新华社」 no longer counts as evidence. Self-evident findings (logic, terminology, timeliness) can pass with internal cross-reference evidence in `reason` (e.g. 「上文P14作X、此处作Y」). Findings that fail the gate are downgraded from `must_fix` to `verify` and marked `needs_verification`. The gate also stamps `verification_fingerprint` on pending items. The gate report writes to `_online_gate_report.json` (at output root, NOT in `results/`) to prevent the DOCX write-back engine from reading it as findings.

### Step 7 — DOCX write-back

Uses the shared `apply_corrections_officecli.py`:
- `must_fix` → character-level tracked changes (only changed characters are marked)
- `polish` → character-level revision + comment (when `--revise-classes must_fix,polish` is passed; amplitude gate may downgrade to comment-only)
- `verify` → comment with "待核" tag (no text change)
- Cross-pipeline stacking: `--source` pointing to another pipeline's reviewed `.docx` preserves all prior revisions

## Commands

### Full pipeline (skill invocation)

```
/proofread-political <file.docx> [--verify] [--online] [--no-report] [--no-docx]
```

### Step-by-step (manual)

```bash
# Step 0: Extract text
python3 ../proofreading-publish/.claude/skills/proofread-pub/scripts/extract_text.py '<docx>' --output output_political_{name}

# Step 1: Keyword scan
python3 scripts/scan_political.py output_political_{name}

# Step 2: Chunk text
python3 ../proofreading-publish/.claude/skills/proofread-pub/scripts/chunk_text.py output_political_{name}

# Step 3.5 online dispatch (if --online):
python3 scripts/dispatch_online_review.py output_political_{name} --model flash
python3 scripts/dispatch_online_review.py output_political_{name} --list --json
#   ↑ 输出 source_sha256 / chunk_sha256 / online.pending / phase2.pending / profile_cached
#     （旧格式结果标为 legacy 视同缺失，不再静默整轮重跑）
# Then execute the plan or use Workflow({name: 'online-review', args: {...}})

# Step 3.5 coverage + merge + gate (if --online):
python3 scripts/dispatch_online_review.py output_political_{name} --check-coverage --require-phase2
#   ↑ 硬性门禁：每个 chunk 须有哈希绑定结果 + 政治命中 chunk 的 Phase 2 全覆盖；缺口 exit 1
python3 ../proofreading-publish/.claude/skills/proofread-pub/scripts/merge_results.py output_political_{name}
python3 scripts/gate_online_findings.py output_political_{name}

# Step 4: Verification (if --verify)
python3 scripts/verify_political.py output_political_{name} --collect
# ... dispatch verification agents per references/verification-prompt.md (强制 source_urls + fingerprint) ...
python3 scripts/verify_political.py output_political_{name} --apply <_verification_results_{topic}.json>
python3 scripts/verify_political.py output_political_{name} --check --strict
#   ↑ 硬性门禁：仍有待核但从未回写/全部被拒 → exit 1

# Step 6: Political report
python3 scripts/generate_political_report.py output_political_{name}

# Step 7: DOCX write-back
python3 ../proofreading-publish/.claude/skills/proofread-pub/scripts/apply_corrections_officecli.py \
  output_political_{name} \
  --source '<original.docx>' \
  --out "output_political_{name}/{name}_政治合规修订版.docx" \
  --author 政治审校 \
  --revise-classes must_fix,polish
```

## Model bindings

Per `~/.claude/settings.json` actual configuration (not Anthropic model aliases):

| Alias | Backend | Used for |
|-------|---------|----------|
| `haiku` | DeepSeek V4 Flash | Online review agents (default) |
| `sonnet` | DeepSeek V4 Pro | Context evaluation / web verification agents |
| `opus` | DeepSeek V4 Pro | Complex review / red-line audit |

Online review defaults to Flash; `dispatch_online_review.py --model pro` switches to V4 Pro.

## Key design constraints

- **Long-text I/O**: Content always passes through files; agent prompts reference file paths, never inline full text
- **Agent concurrency**: ≤ 8 agents at any time (default; args.maxConcurrency, clamp [1,16])
- **Keyword hit cap**: Max 2000 hits per book (beyond that, statistics only)
- **Cluster cap**: Max 30 clusters enter AI evaluation (beyond that, listed but skipped)
- **Output compatibility**: Standard `issues[]` format compatible with the proofread-pub pipeline
- **Default stance**: All political findings default to `verify` (human confirmation required); only `must_fix` items that pass the evidence gate are auto-corrected in DOCX
- **Cross-pipeline stacking**: Findings from multiple pipelines (political + pub + deep) can be layered onto the same DOCX via `--source`
- **Resumability & hard gates**: Per-chunk results are hash-bound envelopes (`review_state.py`); `issues: []` is a valid completion; legacy (non-envelope) results are flagged not silently rerun. Before merge: `--check-coverage --require-phase2`; before report/write-back: `verify_political.py --check --strict`. A report with pending-but-unapplied verification shows a yellow banner.
