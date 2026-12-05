"""Unit tests for the PerfKit Python tools. Run from the skill directory:

    python -m unittest discover -s tests -p "test_*.py" -v
"""
from __future__ import annotations

import argparse
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))

import bundle  # noqa: E402
import collect_results  # noqa: E402
import compare_benchmarks  # noqa: E402
import generate_report  # noqa: E402
import perf_common  # noqa: E402
import script_audit  # noqa: E402

FIXTURES = SKILL / "tests" / "fixtures"

# Each deliberately broken fixture and the rule(s) that must fire on it.
EXPECTED = {
    "leaking_connections.server.luau": {"connection-leak-risk"},
    "accumulating_projectiles.server.luau": {"clone-without-cleanup"},
    "per_frame_calculations.client.luau": {"per-frame-expensive-call", "ui-write-per-frame"},
    "nested_loops.server.luau": {"nested-loop-scan", "all-pairs-distance"},
    "remote_spam.client.luau": {"remote-in-hot-path", "client-trusted-value"},
    "npc_pathfinding.server.luau": {"pathfinding-in-loop"},
    "unbounded_cache.server.luau": {"unbounded-table-growth"},
    "busy_loop_and_legacy.server.luau": {"busy-loop-no-yield", "legacy-scheduler", "instance-new-parent-arg"},
    "ability_effects.server.luau": {"server-side-cosmetics", "remote-in-hot-path"},
}


def audit_args(**overrides) -> argparse.Namespace:
    base = dict(streaming=False, diff_base=None, max_per_rule=5, min_severity="low")
    base.update(overrides)
    return argparse.Namespace(**base)


def audit_source(source: str, path: str = "x.server.luau", **overrides) -> list[dict]:
    return script_audit.FileAudit(path, source, None, audit_args(**overrides)).run()


class ScriptAuditTests(unittest.TestCase):
    def test_every_bad_fixture_is_detected(self):
        for name, rules in EXPECTED.items():
            source = (FIXTURES / "bad" / name).read_text(encoding="utf-8")
            found = {f["rule"] for f in audit_source(source, name)}
            self.assertTrue(rules <= found, f"{name}: expected {rules}, found {found}")

    def test_good_fixtures_have_no_findings(self):
        for path in sorted((FIXTURES / "good").glob("*.luau")):
            findings = audit_source(path.read_text(encoding="utf-8"), path.name)
            self.assertEqual([], [(f["rule"], f["line"]) for f in findings], path.name)

    def test_every_bad_fixture_has_a_healthy_control(self):
        bad = {p.name for p in (FIXTURES / "bad").glob("*.luau")}
        good = {p.name for p in (FIXTURES / "good").glob("*.luau")}
        self.assertEqual(bad, good)
        self.assertEqual(bad, set(EXPECTED))

    def test_comments_and_strings_are_ignored(self):
        source = '-- while true do end\nlocal s = "RunService.Heartbeat:Connect(function() wait() end)"\nlocal t = [[ spawn( getfenv( ]]\n'
        self.assertEqual([], audit_source(source))

    def test_if_expression_does_not_break_block_tracking(self):
        source = (
            "local RunService = game:GetService('RunService')\n"
            "local function pick(a)\n\tlocal v = if a then 1 else 2\n\treturn v\nend\n"
            "RunService.Heartbeat:Connect(function()\n\tworkspace:GetDescendants()\nend)\n"
            "local function later()\n\tworkspace:GetDescendants()\nend\n"
        )
        findings = audit_source(source)
        self.assertEqual([7], [f["line"] for f in findings if f["rule"] == "per-frame-expensive-call"])

    def test_named_function_connected_to_heartbeat_is_hot(self):
        source = "local function step()\n\tremote:FireAllClients(1)\nend\nRunService.Heartbeat:Connect(step)\n"
        self.assertIn("remote-in-hot-path", {f["rule"] for f in audit_source(source)})

    def test_suppression_comment(self):
        source = "RunService.Heartbeat:Connect(function()\n\tremote:FireServer(x) -- perf-ok: remote-in-hot-path\nend)\n"
        self.assertEqual([], audit_source(source, "x.client.luau"))

    def test_timed_loop_sending_once_per_tick_is_not_flagged(self):
        source = "while true do\n\tremote:FireAllClients(state)\n\ttask.wait(0.5)\nend\n"
        self.assertNotIn("remote-in-hot-path", {f["rule"] for f in audit_source(source)})

    def test_streaming_rule_is_opt_in(self):
        source = "local door = workspace.Map.Doors.Front\n"
        self.assertEqual([], audit_source(source, "x.client.luau"))
        rules = {f["rule"] for f in audit_source(source, "x.client.luau", streaming=True)}
        self.assertEqual({"streaming-unsafe-reference"}, rules)

    def test_cli_on_dump_and_severity_filter(self):
        dump = {"scripts": [{"path": "ServerScriptService.A", "className": "Script", "source": (FIXTURES / "bad" / "busy_loop_and_legacy.server.luau").read_text(encoding="utf-8")}]}
        with tempfile.TemporaryDirectory() as tmp:
            dump_path, out_path = Path(tmp) / "d.json", Path(tmp) / "o.json"
            dump_path.write_text(json.dumps(dump), encoding="utf-8")
            code = script_audit.main(["--dump", str(dump_path), "--json", str(out_path), "--min-severity", "high", "--fail-on", "critical"])
            self.assertEqual(1, code)
            result = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual("perfkit.script_audit/1", result["schema"])
            self.assertEqual({"critical"}, {f["severity"] for f in result["findings"]})
            self.assertTrue(all(f["provenance"] == "static" for f in result["findings"]))


def bench(context="server", device="pc", stages=None, trials=3, **metrics) -> dict:
    """Minimal benchmark file with one stage."""
    agg = {k: {"mean": v[0], "stdev": v[1], "trials": trials} for k, v in metrics.items()}
    return {
        "schema": "perfkit.benchmark/1",
        "name": "t",
        "startedUtc": "2026-01-01T00:00:00Z",
        "environment": {"context": context, "isStudio": True, "players": 1, "device": device},
        "config": {"trials": trials, "stages": stages or [{"type": "idle", "seconds": 5}]},
        "trials": [],
        "aggregate": [{"name": "idle", "type": "idle", "metrics": agg}],
        "confounders": [],
    }


class CompareTests(unittest.TestCase):
    def compare(self, a, b, threshold=5.0):
        return compare_benchmarks.compare(a, b, None, threshold, 2.0, False)

    def verdicts(self, result):
        return {r["metric"]: r["verdict"] for r in result["stages"][0]["metrics"]}

    def test_improvement_and_regression(self):
        a = bench(frameP95Ms=(30.0, 0.5), fpsMean=(40.0, 0.5), heartbeatTimeMs=(4.0, 0.1))
        b = bench(frameP95Ms=(20.0, 0.5), fpsMean=(30.0, 0.5), heartbeatTimeMs=(4.05, 0.1))
        v = self.verdicts(self.compare(a, b))
        self.assertEqual("improvement", v["frameP95Ms"])
        self.assertEqual("regression", v["fpsMean"])  # higher is better for FPS
        self.assertEqual("no-change", v["heartbeatTimeMs"])

    def test_change_inside_noise_is_not_claimed(self):
        a = bench(frameP99Ms=(30.0, 6.0))
        b = bench(frameP99Ms=(24.0, 6.0))
        self.assertEqual("no-change", self.verdicts(self.compare(a, b))["frameP99Ms"])

    def test_single_trial_is_unverified_unless_large(self):
        a, b = bench(trials=1, frameP95Ms=(20.0, 0.0)), bench(trials=1, frameP95Ms=(18.5, 0.0))
        self.assertEqual("unverified", self.verdicts(self.compare(a, b))["frameP95Ms"])
        c = bench(trials=1, frameP95Ms=(10.0, 0.0))
        self.assertEqual("improvement", self.verdicts(self.compare(a, c))["frameP95Ms"])

    def test_incompatible_environments_are_refused(self):
        a = bench(frameP95Ms=(30.0, 0.5))
        for other in (bench(device="phone", frameP95Ms=(20.0, 0.5)), bench(context="client", frameP95Ms=(20.0, 0.5)),
                      bench(stages=[{"type": "npc", "count": 50}], frameP95Ms=(20.0, 0.5))):
            result = self.compare(a, other)
            self.assertFalse(result["comparable"])
            self.assertEqual({"not-comparable"}, set(self.verdicts(result).values()))
            self.assertIn("NOT comparable", result["summary"])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            pa, pb, pc = (Path(tmp) / n for n in ("a.json", "b.json", "c.json"))
            pa.write_text(json.dumps(bench(frameP95Ms=(18.0, 0.2))), encoding="utf-8")
            pb.write_text(json.dumps(bench(frameP95Ms=(30.0, 0.2))), encoding="utf-8")
            pc.write_text(json.dumps(bench(device="other", frameP95Ms=(18.0, 0.2))), encoding="utf-8")
            run = lambda *a: subprocess.run([sys.executable, str(SKILL / "scripts" / "compare_benchmarks.py"), *a], capture_output=True, text=True)  # noqa: E731
            self.assertEqual(1, run(str(pa), str(pb), "--fail-on-regression").returncode)
            self.assertEqual(0, run(str(pb), str(pa), "--fail-on-regression", "--no-budget").returncode)
            self.assertEqual(2, run(str(pa), str(pc)).returncode)


class CommonTests(unittest.TestCase):
    def test_budget_resolution_and_checks(self):
        base = perf_common.load_budget(None, None, "low_mobile")
        hero = perf_common.load_budget(None, "hero_shooter", "desktop")
        self.assertEqual(29, base["client"]["fpsMean"]["min"])
        self.assertEqual(350, base["client"]["sceneDrawcalls"]["max"])  # tier overrides shared
        self.assertEqual(7, hero["server"]["heartbeatTimeMs"]["max"])  # genre overrides base
        self.assertEqual(25, hero["client"]["frameP99Ms"]["max"])
        checks = perf_common.check_budget({"fpsMean": 25, "frameP95Ms": 35}, base["client"])
        self.assertEqual({"fpsMean": False, "frameP95Ms": True}, {c["metric"]: c["pass"] for c in checks})
        with self.assertRaises(SystemExit):
            perf_common.load_budget(None, "no_such_genre", "desktop")

    def test_schema_validation(self):
        self.assertEqual([], perf_common.validate_file(perf_common.load_json(perf_common.DEFAULT_BUDGETS), "performance_budget.json"))
        sample = bench(frameP95Ms=(30.0, 0.5))
        self.assertEqual([], perf_common.validate_file(sample, "benchmark_results.json"))
        broken = bench(frameP95Ms=(30.0, 0.5))
        del broken["environment"]["context"]
        broken["config"]["trials"] = 0
        errors = perf_common.validate_file(broken, "benchmark_results.json")
        self.assertEqual(2, len(errors), errors)


class ReportTests(unittest.TestCase):
    def run_report(self, inputs, tier="desktop", notes=None):
        with tempfile.TemporaryDirectory() as tmp:
            args = [*map(str, inputs), "--out", str(Path(tmp) / "r.md"), "--html", str(Path(tmp) / "r.html"), "--json", str(Path(tmp) / "r.json"), "--tier", tier]
            if notes:
                (Path(tmp) / "n.json").write_text(json.dumps(notes), encoding="utf-8")
                args += ["--notes", str(Path(tmp) / "n.json")]
            self.assertEqual(0, generate_report.main(args))
            return ((Path(tmp) / "r.md").read_text(encoding="utf-8"), (Path(tmp) / "r.html").read_text(encoding="utf-8"),
                    json.loads((Path(tmp) / "r.json").read_text(encoding="utf-8")))

    def test_score_is_withheld_without_measurements(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "script_audit.json"
            sample.write_text(json.dumps({"schema": "perfkit.script_audit/1", "findings": []}), encoding="utf-8")
            md, _html, data = self.run_report([sample])
        self.assertIsNone(data["scores"]["overall"])
        self.assertIn("Overall score withheld", md)
        self.assertIn("No benchmark was supplied", md)


class PackagingTests(unittest.TestCase):
    def test_bundle_contains_every_module_and_chunks_are_bounded(self):
        modules = bundle.collect(include_runtime=True, extra_dirs=[SKILL / "tests" / "studio"])
        names = {m["name"] for m in modules}
        self.assertTrue({"PerfKit", "RuntimeProfiler", "MemoryAudit", "HostServer", "HostClient", "QualityManager", "PerfKitTests"} <= names)
        hosts = {m["name"]: (m["className"], m["runContext"]) for m in modules if m["className"] == "Script"}
        self.assertEqual({"HostServer": ("Script", "Server"), "HostClient": ("Script", "Client")}, hosts)
        chunks = bundle.chunk_snippets(modules, 40000)
        self.assertGreater(len(chunks), 1)
        for m in modules:
            self.assertEqual(1, sum(f'name = "{m["name"]}"' in c for c in chunks), m["name"])
        for chunk in chunks:
            self.assertIn("PerfKitTemp", chunk)

    def test_long_string_bracket_level_avoids_collisions(self):
        text = "local s = [[a]] .. [=[b]=]"
        wrapped = bundle._long_string(text)
        self.assertTrue(wrapped.startswith("[==[\n") and wrapped.endswith("]==]"))

    def test_collect_results_reassembles_chunks_and_prefers_newest(self):
        payload = json.dumps({"schema": "perfkit.profile/1", "text": "x" * 1500})
        old = json.dumps({"schema": "perfkit.profile/1", "text": "old"})
        with tempfile.TemporaryDirectory() as tmp:
            logs, out = Path(tmp) / "logs", Path(tmp) / "out"
            logs.mkdir()
            lines = [f"2026-01-01T00:00:00Z,1,2,6,Info [FLog::Output] @@PERFKIT run aaa 1/1 {old}"]
            parts = [payload[i : i + 700] for i in range(0, len(payload), 700)]
            for i, part in enumerate(parts, 1):
                lines.append(f"2026-01-01T00:00:01Z,1,2,6,Info [FLog::Output] @@PERFKIT run bbb {i}/{len(parts)} {part}")
            lines.append("2026-01-01T00:00:02Z,1,2,6,Info [FLog::Output] @@PERFKIT partial ccc 1/3 {\"a\":")
            (logs / "studio.log").write_text("\n".join(lines), encoding="utf-8")
            self.assertEqual(0, collect_results.main(["--logs", str(logs), "--out", str(out)]))
            self.assertEqual(json.loads(payload), json.loads((out / "run.json").read_text(encoding="utf-8")))
            self.assertFalse((out / "partial.json").exists())


if __name__ == "__main__":
    unittest.main()
