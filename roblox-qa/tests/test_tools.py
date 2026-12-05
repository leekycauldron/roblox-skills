#!/usr/bin/env python3
"""Offline tests for the Python tools (no Studio needed).

    python tests/test_tools.py

Covers the bundle builder, the bridge's path handling and the release-gate decisions.
These tests run without Studio.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_report as gr  # noqa: E402
import qa_bridge  # noqa: E402


def result(tests, findings=(), players=2, run_id="r1"):
    return {
        "schema": "roblox-qa/test-results@1",
        "run": {"id": run_id, "playersAtEnd": players, "playersRequested": players, "seed": 1, "durationSec": 1,
                "environment": "Roblox Studio playtest (StudioTestService)", "verification": f"executed in Studio with {players} real clients",
                "place": {"name": "t", "placeId": 0, "version": 0}, "instrumentation": {"datastoreMock": True, "marketplaceMock": True}},
        "summary": {}, "tests": list(tests), "findings": list(findings), "limitations": [],
    }


def test(tid, status="passed", findings=()):
    return {"id": tid, "suite": tid.split(".")[0], "name": tid, "status": status, "findings": list(findings), "notes": []}


FULL = ["lifecycle.boot_errors", "respawn.respawn_cycle", "multiplayer.simultaneous_join",
        "datastore.load_failure_no_overwrite", "purchases.duplicate_receipt"]


class Gate(unittest.TestCase):
    def run_report(self, results, triage=None, artifacts=True, extra_args=()):
        tmp = Path(tempfile.mkdtemp())
        out = tmp / "qa" / "out"
        out.mkdir(parents=True)
        for i, r in enumerate(results):
            (out / f"results_{i}.json").write_text(json.dumps(r), encoding="utf-8")
        if artifacts:
            (out / "static_analysis.json").write_text(json.dumps({"counts": {}, "findings": [], "scriptsAnalyzed": 1}), encoding="utf-8")
            (out / "remote_audit.json").write_text(json.dumps({"remotes": [], "findings": []}), encoding="utf-8")
            (out / "ui_audit.json").write_text(json.dumps({"devices": [], "issues": []}), encoding="utf-8")
        if triage is not None:
            (tmp / "qa" / "triage.json").write_text(json.dumps(triage), encoding="utf-8")
        p = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_report.py"), "--qa-dir", str(tmp / "qa"), *extra_args],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads((out / "qa_report.json").read_text(encoding="utf-8")), (out / "qa_report.md").read_text(encoding="utf-8"), tmp

    def test_pass_when_everything_required_ran_clean(self):
        rep, md, _ = self.run_report([result([test(t) for t in FULL])])
        self.assertEqual(rep["releaseStatus"], "PASS")
        self.assertIn("not show the game is free of bugs", md)

    def test_confirmed_p0_blocks(self):
        f = {"id": "F-001", "title": "Duplicate developer product fulfilment (product 1001)", "severityHint": "P0", "confidence": "confirmed",
             "system": "monetization", "test": "purchases.duplicate_receipt"}
        tests = [test(t) for t in FULL if t != "purchases.duplicate_receipt"] + [test("purchases.duplicate_receipt", "failed", ["F-001"])]
        rep, _, _ = self.run_report([result(tests, [f])])
        self.assertEqual(rep["releaseStatus"], "BLOCKED")
        self.assertEqual(rep["severityConfirmedOpen"]["P0"], 1)

    def test_suspected_p0_is_conditional_not_blocked(self):
        f = {"id": "F-001", "title": "No save when a player leaves", "severityHint": "P1", "confidence": "suspected", "system": "persistence",
             "test": "datastore.load_failure_no_overwrite"}
        tests = [test(t) for t in FULL if not t.startswith("datastore")] + [test("datastore.load_failure_no_overwrite", "passed", ["F-001"])]
        rep, _, _ = self.run_report([result(tests, [f])])
        self.assertEqual(rep["releaseStatus"], "CONDITIONAL PASS")

    def test_missing_required_area_is_insufficient(self):
        rep, _, _ = self.run_report([result([test("lifecycle.boot_errors"), test("respawn.respawn_cycle")])])
        self.assertEqual(rep["releaseStatus"], "INSUFFICIENT TEST COVERAGE")

    def test_single_client_run_does_not_cover_multiplayer(self):
        rep, _, _ = self.run_report([result([test(t) for t in FULL], players=1)])
        self.assertEqual(rep["releaseStatus"], "INSUFFICIENT TEST COVERAGE")
        self.assertFalse(rep["coverage"]["multiplayer"]["covered"])

    def test_blocked_tests_do_not_count_as_coverage(self):
        tests = [test(t) for t in FULL if not t.startswith("datastore")] + [test("datastore.load_failure_no_overwrite", "blocked")]
        rep, _, _ = self.run_report([result(tests)])
        self.assertEqual(rep["releaseStatus"], "INSUFFICIENT TEST COVERAGE")

    def test_static_only_is_insufficient(self):
        rep, _, _ = self.run_report([])
        self.assertEqual(rep["releaseStatus"], "INSUFFICIENT TEST COVERAGE")

    def test_triage_not_a_bug_clears_block_and_waiver_is_conditional(self):
        f = {"id": "F-001", "title": "Softlock: \"round\" stays in Active", "severityHint": "P0", "confidence": "confirmed", "system": "rounds",
             "test": "lifecycle.boot_errors"}
        tests = [test(t) for t in FULL if t != "lifecycle.boot_errors"] + [test("lifecycle.boot_errors", "failed", ["F-001"])]
        rep, _, _ = self.run_report([result(tests, [f])], triage=[{"match": "softlock", "status": "not-a-bug"}])
        self.assertEqual(rep["releaseStatus"], "PASS")
        rep, _, _ = self.run_report([result(tests, [f])], triage=[{"match": "softlock", "status": "waived", "note": "accepted"}])
        self.assertEqual(rep["releaseStatus"], "CONDITIONAL PASS")

    def test_later_run_supersedes_earlier_result_for_same_test(self):
        f = {"id": "F-001", "title": "Duplicate developer product fulfilment (product 1001)", "severityHint": "P0", "confidence": "confirmed",
             "system": "monetization", "test": "purchases.duplicate_receipt"}
        before = result([test(t) for t in FULL if t != "purchases.duplicate_receipt"] + [test("purchases.duplicate_receipt", "failed", ["F-001"])],
                        [f], run_id="before")
        after = result([test("purchases.duplicate_receipt")], run_id="after")
        rep, _, _ = self.run_report([before, after])
        self.assertEqual(rep["releaseStatus"], "PASS")

    def test_baseline_comparison_lists_resolved(self):
        f = {"id": "F-001", "title": "Duplicate developer product fulfilment (product 1001)", "severityHint": "P0", "confidence": "confirmed",
             "system": "monetization", "test": "purchases.duplicate_receipt"}
        before = result([test("purchases.duplicate_receipt", "failed", ["F-001"])], [f])
        tmp = Path(tempfile.mkdtemp()) / "baseline.json"
        tmp.write_text(json.dumps(before), encoding="utf-8")
        rep, md, _ = self.run_report([result([test(t) for t in FULL])], extra_args=["--baseline", str(tmp)])
        self.assertEqual(len(rep["comparison"]["resolved"]), 1)
        self.assertIn("failed -> passed", md)

    def test_unexplained_failure_is_conditional(self):
        tests = [test(t) for t in FULL if t != "respawn.respawn_cycle"] + [test("respawn.respawn_cycle", "timeout")]
        rep, _, _ = self.run_report([result(tests)])
        self.assertEqual(rep["releaseStatus"], "CONDITIONAL PASS")

    def test_bug_drafts_are_written_and_not_overwritten(self):
        f = {"id": "F-001", "title": "Duplicate developer product fulfilment (product 1001)", "severityHint": "P0", "confidence": "confirmed",
             "system": "monetization", "test": "purchases.duplicate_receipt", "evidence": {"x": 1}}
        tests = [test("purchases.duplicate_receipt", "failed", ["F-001"])]
        _, _, tmp = self.run_report([result(tests, [f])], extra_args=["--bugs"])
        bugs = list((tmp / "qa" / "bugs").glob("BUG-*.json"))
        self.assertEqual(len(bugs), 1)
        bug = json.loads(bugs[0].read_text(encoding="utf-8"))
        self.assertEqual(bug["schema"], "roblox-qa/bug-report@1")
        self.assertEqual(bug["rootCause"]["status"], "unconfirmed")


class Identity(unittest.TestCase):
    def test_finding_key_ignores_volatile_numbers(self):
        a = {"system": "memory", "title": "Leak: Workspace gains 2.0 instances per respawn"}
        b = {"system": "memory", "title": "Leak: Workspace gains 3.0 instances per respawn"}
        self.assertEqual(gr.finding_key(a), gr.finding_key(b))
        self.assertEqual(gr.bug_id(gr.finding_key(a)), gr.bug_id(gr.finding_key(b)))


class Bridge(unittest.TestCase):
    def test_bundle_contains_every_module_and_no_bracket_collision(self):
        bundle = qa_bridge.build_bundle()
        for path in (ROOT / "scripts" / "luau").glob("*.luau"):
            self.assertIn(f'SOURCES["{path.stem}"]', bundle)
        self.assertIn("shared.RobloxQA = QA", bundle)

    def test_source_paths_stay_inside_root(self):
        root = Path(tempfile.mkdtemp())
        ok = qa_bridge.safe_source_path(root, "ServerScriptService.Game.Shop.server.luau")
        self.assertIsNotNone(ok)
        self.assertTrue(str(ok).endswith("Shop.server.luau"))
        self.assertIsNone(qa_bridge.safe_source_path(root, "no_extension"))
        tricky = qa_bridge.safe_source_path(root, "..\\..\\evil.luau")
        if tricky is not None:
            tricky.resolve().relative_to(root.resolve())  # raises if it escaped


if __name__ == "__main__":
    unittest.main(verbosity=1)
