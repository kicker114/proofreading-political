from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import dispatch_online_review as dispatch
import gate_online_findings as gate_module
import generate_political_report as report_module
import review_state
import verify_political


class ReviewFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.output = Path(self.temporary.name) / "output_test"
        (self.output / "chunks").mkdir(parents=True)
        (self.output / "results").mkdir()
        (self.output / "_document_text.txt").write_text(
            "[P1] 第一段事实\n[P2] 第二段事实\n", encoding="utf-8"
        )
        (self.output / "chunks" / "_chunk_1.txt").write_text(
            "[P1] 第一段事实\n", encoding="utf-8"
        )
        (self.output / "chunks" / "_chunk_2.txt").write_text(
            "[P2] 第二段事实\n", encoding="utf-8"
        )
        (self.output / "chunks" / "_chunks.txt").write_text(
            "chunk 1: P1-P1 (1 paragraphs)\nchunk 2: P2-P2 (1 paragraphs)\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def envelope(self, review_type: str, chunk: int, issues=None) -> dict:
        return {
            "schema": review_state.CHUNK_RESULT_SCHEMA,
            "review_type": review_type,
            "chunk": chunk,
            "source_sha256": review_state.source_sha256(self.output),
            "chunk_sha256": review_state.chunk_sha256(self.output, chunk),
            "issues": [] if issues is None else issues,
        }


class ReviewStateTests(ReviewFixture):
    def test_empty_hash_bound_result_is_complete(self) -> None:
        path = review_state.chunk_result_path(self.output, "online", 1)
        review_state.write_json_atomic(path, self.envelope("online", 1))

        self.assertTrue(dispatch.check_completed(self.output, 1))
        data = json.loads(path.read_text(encoding="utf-8"))
        data["chunk_sha256"] = "wrong"
        review_state.write_json_atomic(path, data)
        self.assertFalse(dispatch.check_completed(self.output, 1))

    def test_legacy_bare_result_is_detected_but_not_complete(self) -> None:
        # Bare {"issues": [...]} predates the hash-bound envelope.
        path = review_state.chunk_result_path(self.output, "online", 2)
        review_state.write_json_atomic(path, {"issues": []})

        self.assertTrue(review_state.chunk_result_legacy_format(path))
        self.assertFalse(dispatch.check_completed(self.output, 2))
        # A full envelope is not legacy.
        good = review_state.chunk_result_path(self.output, "online", 1)
        review_state.write_json_atomic(good, self.envelope("online", 1))
        self.assertFalse(review_state.chunk_result_legacy_format(good))

    def test_profile_cache_is_bound_to_source_hash(self) -> None:
        source_hash = review_state.source_sha256(self.output)
        (self.output / "_online_book_profile.md").write_text("画像", encoding="utf-8")
        review_state.write_json_atomic(
            self.output / "_online_book_profile.meta.json",
            {"schema": review_state.PROFILE_SCHEMA, "source_sha256": source_hash},
        )
        self.assertTrue(review_state.profile_cache_is_valid(self.output, source_hash))

        (self.output / "_document_text.txt").write_text("[P1] 新版本\n", encoding="utf-8")
        self.assertFalse(
            review_state.profile_cache_is_valid(
                self.output, review_state.source_sha256(self.output)
            )
        )


class DispatchTests(ReviewFixture):
    def setUp(self) -> None:
        super().setUp()
        (self.output / "_political_hits.json").write_text(
            json.dumps(
                {
                    "hits": [
                        {"pn": 1, "risk_level": "high"},
                        {"pn": 2, "risk_level": "trigger_only"},
                    ]
                }
            ),
            encoding="utf-8",
        )

    def test_status_skips_only_qualified_results(self) -> None:
        review_state.write_json_atomic(
            review_state.chunk_result_path(self.output, "online", 1),
            self.envelope("online", 1),
        )
        review_state.write_json_atomic(
            review_state.chunk_result_path(self.output, "phase2", 1),
            self.envelope("phase2", 1),
        )
        review_state.write_json_atomic(
            review_state.chunk_result_path(self.output, "online", 2),
            {"issues": []},
        )

        status = dispatch.build_status(self.output)
        self.assertEqual(status["online"]["completed"], [1])
        self.assertEqual(status["online"]["pending"], [2])
        self.assertEqual(status["online"]["legacy"], [2])
        self.assertEqual(status["phase2"]["completed"], [1])
        self.assertEqual(status["phase2"]["pending"], [])

        plan = dispatch.build_plan(self.output)
        self.assertNotIn("### Chunk 1 —", plan)
        self.assertIn("### Chunk 2 —", plan)
        self.assertIn(status["source_sha256"], plan)
        self.assertIn(status["chunk_sha256"]["2"], plan)

    def test_list_json_cli_is_implemented(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "dispatch_online_review.py"),
                str(self.output),
                "--list",
                "--json",
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        status = json.loads(result.stdout)
        self.assertEqual(status["schema"], "proofreading-political.dispatch.v1")
        self.assertEqual(status["online"]["pending"], [1, 2])
        self.assertEqual(status["phase2"]["pending"], [1])


class CoverageCheckTests(ReviewFixture):
    def setUp(self) -> None:
        super().setUp()
        (self.output / "_political_hits.json").write_text(
            json.dumps(
                {
                    "hits": [
                        {"pn": 1, "risk_level": "high"},
                        {"pn": 2, "risk_level": "trigger_only"},
                    ]
                }
            ),
            encoding="utf-8",
        )

    def _cover_online(self) -> None:
        for n in (1, 2):
            review_state.write_json_atomic(
                review_state.chunk_result_path(self.output, "online", n),
                self.envelope("online", n),
            )

    def test_passes_when_all_chunks_bound(self) -> None:
        self._cover_online()
        self.assertTrue(dispatch.check_coverage(str(self.output)))

    def test_fails_when_chunk_missing(self) -> None:
        review_state.write_json_atomic(
            review_state.chunk_result_path(self.output, "online", 1),
            self.envelope("online", 1),
        )
        self.assertFalse(dispatch.check_coverage(str(self.output)))

    def test_legacy_result_counts_as_missing(self) -> None:
        # Legacy (bare issues dict) is not a hash-bound completion.
        review_state.write_json_atomic(
            review_state.chunk_result_path(self.output, "online", 1), {"issues": []}
        )
        review_state.write_json_atomic(
            review_state.chunk_result_path(self.output, "online", 2),
            self.envelope("online", 2),
        )
        self.assertFalse(dispatch.check_coverage(str(self.output)))

    def test_phase2_required_only_with_flag(self) -> None:
        # Phase 2 candidates = [1] (only the high hit); not covered by default.
        self._cover_online()
        self.assertTrue(dispatch.check_coverage(str(self.output)))
        self.assertFalse(
            dispatch.check_coverage(str(self.output), require_phase2=True)
        )

    def test_require_phase2_passes_when_no_political_hits(self) -> None:
        # Neutral manuscript (only info/trigger_only hits) → Phase 2 candidates
        # empty → --require-phase2 must NOT block. Guards the "no misconceptions"
        # requirement for the default SKILL.md gate.
        (self.output / "_political_hits.json").write_text(
            json.dumps(
                {
                    "hits": [
                        {"pn": 1, "risk_level": "info"},
                        {"pn": 2, "risk_level": "trigger_only"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        self._cover_online()
        self.assertTrue(
            dispatch.check_coverage(str(self.output), require_phase2=True)
        )

    def test_check_coverage_cli_exit_code(self) -> None:
        # Missing chunk → non-zero exit.
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "dispatch_online_review.py"),
                str(self.output),
                "--check-coverage",
            ],
            check=False,
            text=True,
            capture_output=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("覆盖检查", result.stdout)
        self.assertIn("未全覆盖", result.stdout)


class VerificationTests(ReviewFixture):
    def _write_findings(self) -> str:
        query = "中国 GDP 2025？"
        issue_a = {
            "category": "政策口径对齐",
            "current": "第一段事实",
            "suggested": "旧建议",
            "reason": "待核",
            "fix_class": "verify",
            "needs_verification": True,
            "verification_query": query,
        }
        issue_b = dict(issue_a, current="第二段事实", verification_query="中国GDP2025")
        sourced = dict(
            issue_a,
            current="已有来源",
            source_urls=["https://www.gov.cn/example"],
        )
        review_state.write_json_atomic(self.output / "results" / "a.json", {"issues": [issue_a]})
        review_state.write_json_atomic(self.output / "results" / "b.json", {"issues": [issue_b]})
        review_state.write_json_atomic(self.output / "results" / "c.json", {"issues": [sourced]})
        return query

    def test_collect_groups_all_targets_and_skips_sourced(self) -> None:
        query = self._write_findings()
        self.assertEqual(verify_political.collect(str(self.output)), 1)
        plan = json.loads((self.output / "_verification_plan.json").read_text(encoding="utf-8"))
        self.assertEqual(plan["unique_queries"], 1)
        self.assertEqual(plan["pending_targets"], 2)
        self.assertEqual(plan["skipped_authoritatively_sourced"], 1)
        entry = next(iter(plan["clusters"].values()))[0]
        self.assertEqual(entry["fingerprint"], review_state.query_fingerprint(query))
        self.assertEqual(len(entry["targets"]), 2)

    def test_one_verification_updates_every_same_query_target(self) -> None:
        query = self._write_findings()
        verification = self.output / "verification_results.json"
        review_state.write_json_atomic(
            verification,
            {
                "verifications": [
                    {
                        "query": query,
                        "status": "CORRECTED",
                        "corrected_text": "新建议",
                        "evidence": "国家统计局发布",
                        "source_url": "https://www.stats.gov.cn/example",
                    }
                ]
            },
        )
        stats = verify_political.apply_results(str(self.output), str(verification))
        self.assertEqual(stats["corrected"], 2)
        for filename in ("a.json", "b.json"):
            issue = json.loads((self.output / "results" / filename).read_text(encoding="utf-8"))["issues"][0]
            self.assertFalse(issue["needs_verification"])
            self.assertEqual(issue["suggested"], "新建议")
            self.assertEqual(issue["source_urls"], ["https://www.stats.gov.cn/example"])
        sourced = json.loads((self.output / "results" / "c.json").read_text(encoding="utf-8"))["issues"][0]
        self.assertTrue(sourced["needs_verification"])

    def test_fingerprint_keyed_verification_matches_plan_targets(self) -> None:
        # verification-prompt.md contract: fingerprint copied verbatim from the
        # plan drives the --apply fan-out, not a fuzzy query match.
        query = self._write_findings()
        fingerprint = review_state.query_fingerprint(query)
        verification = self.output / "verification_results.json"
        review_state.write_json_atomic(
            verification,
            {
                "verifications": [
                    {
                        "fingerprint": fingerprint,
                        "query": query,
                        "status": "CONFIRMED",
                        "evidence": "国家统计局数据",
                        "source_urls": ["https://www.stats.gov.cn/example"],
                    }
                ]
            },
        )
        stats = verify_political.apply_results(str(self.output), str(verification))
        self.assertEqual(stats["confirmed"], 2)
        for filename in ("a.json", "b.json"):
            issue = json.loads(
                (self.output / "results" / filename).read_text(encoding="utf-8")
            )["issues"][0]
            self.assertFalse(issue["needs_verification"])
            self.assertEqual(issue["verification_status"], "confirmed")

    def test_unsourced_verification_is_rejected(self) -> None:
        query = self._write_findings()
        verification = self.output / "verification_results.json"
        review_state.write_json_atomic(
            verification,
            {"verifications": [{"query": query, "status": "CONFIRMED", "evidence": "据称正确"}]},
        )
        stats = verify_political.apply_results(str(self.output), str(verification))
        self.assertEqual(stats["rejected_no_source"], 2)
        issue = json.loads((self.output / "results" / "a.json").read_text(encoding="utf-8"))["issues"][0]
        self.assertTrue(issue["needs_verification"])


    def _write_plan(self) -> None:
        review_state.write_json_atomic(
            self.output / "_verification_plan.json",
            {
                "schema": "proofreading-political.verification-plan.v2",
                "unique_queries": 1,
                "pending_targets": 2,
            },
        )

    def _write_unverified_finding(self) -> None:
        review_state.write_json_atomic(
            self.output / "results" / "a.json",
            {
                "issues": [
                    {
                        "category": "政策口径对齐",
                        "issue_type": "policy_alignment",
                        "fix_class": "verify",
                        "location": "P1",
                        "current": "第一段事实",
                        "reason": "待核",
                        "needs_verification": True,
                        "verification_query": "中国 GDP 2025",
                    }
                ]
            },
        )

    def test_check_reports_unapplied_gap(self) -> None:
        self._write_plan()
        self._write_unverified_finding()
        # Plan exists, summary missing → hard gap, check fails.
        self.assertFalse(verify_political.check(str(self.output)))

    def test_check_passes_when_verification_applied(self) -> None:
        self._write_plan()
        review_state.write_json_atomic(
            self.output / "results" / "a.json",
            {
                "issues": [
                    {
                        "category": "政策口径对齐",
                        "issue_type": "policy_alignment",
                        "fix_class": "verify",
                        "location": "P1",
                        "current": "第一段事实",
                        "reason": "核实：国家统计局发布",
                        "needs_verification": False,
                        "verification_status": "confirmed",
                        "source_urls": ["https://www.stats.gov.cn/example"],
                    }
                ]
            },
        )
        review_state.write_json_atomic(
            self.output / "results" / "_verification_summary.json",
            {"stats": {"confirmed": 1, "corrected": 0, "refuted": 0,
                       "rejected_no_source": 0}},
        )
        self.assertTrue(verify_political.check(str(self.output)))

    def test_check_flags_all_rejected_results(self) -> None:
        self._write_plan()
        self._write_unverified_finding()
        # Summary exists but every result was rejected for missing source_urls.
        review_state.write_json_atomic(
            self.output / "results" / "_verification_summary.json",
            {"stats": {"confirmed": 0, "corrected": 0, "refuted": 0,
                       "rejected_no_source": 2}},
        )
        self.assertFalse(verify_political.check(str(self.output)))

    def test_check_strict_cli_exits_nonzero_only_on_gap(self) -> None:
        self._write_plan()
        self._write_unverified_finding()
        # Hard gap present: strict exits 1, non-strict exits 0.
        strict = subprocess.run(
            [sys.executable, str(SCRIPTS / "verify_political.py"),
             str(self.output), "--check", "--strict"],
            check=False, text=True, capture_output=True,
        )
        self.assertNotEqual(strict.returncode, 0)
        relaxed = subprocess.run(
            [sys.executable, str(SCRIPTS / "verify_political.py"),
             str(self.output), "--check"],
            check=False, text=True, capture_output=True,
        )
        self.assertEqual(relaxed.returncode, 0)


class ReportBannerTests(ReviewFixture):
    def _seed_finding(self, needs_verification: bool, source_urls=None) -> None:
        issue = {
            "category": "政策口径对齐",
            "issue_type": "policy_alignment",
            "fix_class": "verify",
            "severity": "major",
            "location": "P1",
            "current": "第一段事实",
            "suggested": "",
            "reason": "待核",
            "needs_verification": needs_verification,
        }
        if source_urls:
            issue["source_urls"] = source_urls
        review_state.write_json_atomic(
            self.output / "results" / "political_online.json", {"issues": [issue]}
        )
        review_state.write_json_atomic(
            self.output / "_political_hits.json",
            {"scan_info": {"total_hits": 0}, "hits": []},
        )

    def test_report_banner_warns_when_never_applied(self) -> None:
        self._seed_finding(needs_verification=True)
        review_state.write_json_atomic(
            self.output / "_verification_plan.json", {"pending_targets": 1}
        )
        report_module.generate_report(str(self.output))
        html = (self.output / "political_sensitivity_report.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("banner-warn", html)
        self.assertIn("验证计划存在", html)
        self.assertIn("从未回写", html)

    def test_report_banner_shows_applied_coverage(self) -> None:
        self._seed_finding(
            needs_verification=False, source_urls=["https://www.gov.cn/example"]
        )
        review_state.write_json_atomic(
            self.output / "results" / "_verification_summary.json",
            {"stats": {"confirmed": 1, "corrected": 0, "refuted": 0}},
        )
        report_module.generate_report(str(self.output))
        html = (self.output / "political_sensitivity_report.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("banner-ok", html)
        self.assertIn("联网核验已回写", html)


class GateAndWorkflowTests(ReviewFixture):
    def test_gate_keeps_evidence_rules_and_stamps_shared_fingerprint(self) -> None:
        query = "核查第一段事实"
        issues = [
            {
                "fix_class": "must_fix",
                "issue_type": "policy_alignment",
                "location": "P1",
                "current": "第一段事实",
                "reason": "没有来源",
                "needs_verification": False,
            },
            {
                "fix_class": "verify",
                "issue_type": "policy_alignment",
                "location": "P2",
                "current": "第二段事实",
                "reason": "待核",
                "needs_verification": True,
                "verification_query": query,
            },
        ]
        review_state.write_json_atomic(
            self.output / "results" / "political_online.json", {"issues": issues}
        )
        gate_module.gate(str(self.output))
        gated = json.loads(
            (self.output / "results" / "political_online.json").read_text(encoding="utf-8")
        )["issues"]
        self.assertEqual(gated[0]["fix_class"], "verify")
        self.assertTrue(gated[0]["needs_verification"])
        self.assertEqual(
            gated[1]["verification_fingerprint"], review_state.query_fingerprint(query)
        )

    def test_gate_downgrades_fact_type_without_real_url(self) -> None:
        # Reason mentioning "官方/部委" but with NO real URL must NOT clear the
        # evidence gate for fact-type issues (unified with verify-side check).
        issues = [
            {
                "fix_class": "must_fix",
                "issue_type": "policy_alignment",
                "location": "P1",
                "current": "第一段事实",
                "reason": "与官方口径不符，应按部委发布的标准表述修正",
                "needs_verification": False,
            },
            {
                "fix_class": "must_fix",
                "issue_type": "concept_error",
                "location": "P2",
                "current": "第二段事实",
                "reason": "经新华社报道核实",
                "source_urls": ["https://www.gov.cn/example"],
                "needs_verification": False,
            },
        ]
        review_state.write_json_atomic(
            self.output / "results" / "political_online.json", {"issues": issues}
        )
        gate_module.gate(str(self.output))
        gated = json.loads(
            (self.output / "results" / "political_online.json").read_text(
                encoding="utf-8"
            )
        )["issues"]
        # No URL → downgraded to verify and marked for human confirmation.
        self.assertEqual(gated[0]["fix_class"], "verify")
        self.assertTrue(gated[0]["needs_verification"])
        # Real URL → stays must_fix.
        self.assertEqual(gated[1]["fix_class"], "must_fix")

    def test_gate_keeps_self_evident_with_internal_reference(self) -> None:
        issues = [
            {
                "fix_class": "must_fix",
                "issue_type": "logic_coherence",
                "location": "P1",
                "current": "第一段事实",
                "reason": "上文P2作X，此处作Y，前后矛盾",
                "needs_verification": False,
            }
        ]
        review_state.write_json_atomic(
            self.output / "results" / "political_online.json", {"issues": issues}
        )
        gate_module.gate(str(self.output))
        gated = json.loads(
            (self.output / "results" / "political_online.json").read_text(
                encoding="utf-8"
            )
        )["issues"]
        # Self-evident type passes on internal cross-reference without a URL.
        self.assertEqual(gated[0]["fix_class"], "must_fix")

    def test_workflow_has_real_phase2_call_and_rolling_limit(self) -> None:
        source = (ROOT / ".claude" / "workflows" / "online-review.js").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("[() => parallel", source)
        # 并发可配：默认 8，clamp [1,16]（2026-08-08 压测 DeepSeek 并发墙 ≥1000）
        self.assertIn("Math.min(16, Math.max(1, Number(args.maxConcurrency) || 8))", source)
        self.assertIn("runRolling(P2_PENDING", source)
        self.assertIn("source_sha256: SOURCE_HASH", source)
        self.assertIn("chunk_sha256:", source)


if __name__ == "__main__":
    unittest.main()
