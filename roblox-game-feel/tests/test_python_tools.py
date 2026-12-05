"""Tests for the Python side of the skill. Standard library only.

    python -m unittest discover -s tests -v

Covers: the offline source scan against the deliberately broken and healthy
fixtures, scoring, profile targets, suppression, before/after comparison,
chart rendering, the full report, and that the Luau tools' shared blocks are
in sync with their sources.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import feel_lib  # noqa: E402
import generate_charts  # noqa: E402
import generate_report  # noqa: E402
import static_scan  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "src"

# Which rule each broken fixture file exists to trigger.
EXPECTED_BAD = {
    "FRAME_DEP_MOTION": "FrameDependentMover.client.luau",
    "CONSTANT_LERP_SMOOTHING": "FrameDependentMover.client.luau",
    "INPUT_HANDLER_YIELDS": "DelayedInput.client.luau",
    "KEYBOARD_ONLY_ACTION": "DelayedInput.client.luau",
    "CLIENT_APPLIES_DAMAGE": "ClientDamage.client.luau",
    "SERVER_TRUSTS_CLIENT_DAMAGE": "TrustingDamage.server.luau",
    "REMOTE_FIRED_EVERY_FRAME": "AimSpam.client.luau",
    "TOUCHED_DAMAGE_NO_DEBOUNCE": "SwordTouched.server.luau",
    "ACTION_ANIM_LOW_PRIORITY": "AttackAnim.client.luau",
    "DEPRECATED_HUMANOID_LOADANIMATION": "AttackAnim.client.luau",
    "SOUND_NO_VARIATION": "Footsteps.client.luau",
    "RUNTIME_EFFECT_INSTANCING": "Footsteps.client.luau",
    "CAMERA_SHAKE_NO_SETTING": "ShakyCamera.client.luau",
    "UNBOUNDED_RANDOM_SHAKE": "ShakyCamera.client.luau",
    "SERVER_DRIVEN_COSMETICS": "ServerVfx.server.luau",
    "LEGACY_WAIT": "ServerVfx.server.luau",
}


def tool_result(tool, metrics=None, findings=None, datamodel="Client", series=None):
    return {"tool": tool, "version": 1, "ok": True, "datamodel": datamodel, "mode": "test",
            "metrics": metrics or {}, "findings": findings or [], "series": series or {}, "limitations": []}


def finding(fid, category, severity="major", basis="measured", confidence="high", system=None):
    out = {"id": fid, "category": category, "severity": severity, "basis": basis, "confidence": confidence, "title": fid}
    if system:
        out["system"] = system
    return out


class RunDir:
    """A temporary run folder with raw/ results written into it."""

    def __init__(self, results, feel_profile=None):
        self.path = Path(tempfile.mkdtemp(prefix="gamefeel_"))
        (self.path / "raw").mkdir()
        for index, result in enumerate(results):
            feel_lib.write_json(self.path / "raw" / f"{index:02d}_{result['tool']}.json", result)
        if feel_profile:
            feel_lib.write_json(self.path / "feel_profile.json", feel_profile)

    def __enter__(self):
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.path, ignore_errors=True)


class StaticScanTests(unittest.TestCase):
    def test_every_rule_fires_on_its_broken_fixture(self):
        result = static_scan.run(FIXTURES / "bad")
        hits = {(f["id"], f["system"].split(":")[0]) for f in result["findings"]}
        for rule_id, file_name in EXPECTED_BAD.items():
            self.assertIn((rule_id, file_name), hits, f"{rule_id} did not fire on {file_name}")

    def test_every_rule_has_a_broken_fixture(self):
        rules = feel_lib.load_json(feel_lib.SCHEMAS / "source_rules.json")["rules"]
        untested = {rule["id"] for rule in rules} - set(EXPECTED_BAD) - {"ANIM_PRIORITY_NOT_SET"}
        self.assertEqual(untested, set(), "rules with no fixture proving they fire")

    def test_healthy_controls_produce_no_findings(self):
        result = static_scan.run(FIXTURES / "healthy")
        self.assertGreater(result["metrics"]["files_scanned"], 5)
        self.assertEqual([(f["id"], f["system"]) for f in result["findings"]], [])

    def test_findings_are_marked_heuristic_with_location(self):
        for item in static_scan.run(FIXTURES / "bad")["findings"]:
            self.assertEqual(item["basis"], "heuristic")
            self.assertRegex(item["system"], r"\.luau:\d+$")
            self.assertTrue(item["fix"])

    def test_commented_out_code_is_ignored(self):
        rules = feel_lib.load_json(feel_lib.SCHEMAS / "source_rules.json")["rules"]
        text = "local h = script.Parent\n-- h:TakeDamage(5)\n"
        self.assertEqual(static_scan.scan([("a.client.luau", "client", text)], rules), [])

    def test_scope_keeps_server_rules_off_client_files(self):
        rules = feel_lib.load_json(feel_lib.SCHEMAS / "source_rules.json")["rules"]
        text = (FIXTURES / "bad" / "TrustingDamage.server.luau").read_text(encoding="utf-8")
        as_client = static_scan.scan([("x.client.luau", "client", text)], rules)
        self.assertNotIn("SERVER_TRUSTS_CLIENT_DAMAGE", {f["id"] for f in as_client})

    def test_side_detection(self):
        self.assertEqual(static_scan.side_of("src/client/Input.luau", "Input.luau"), "client")
        self.assertEqual(static_scan.side_of("src/ServerScriptService/A.luau", "A.luau"), "server")
        self.assertEqual(static_scan.side_of("src/shared/Util.luau", "Util.luau"), "shared")
        self.assertEqual(static_scan.side_of("x/Thing.server.luau", "Thing.server.luau"), "server")


class ProfileTests(unittest.TestCase):
    def test_every_genre_weights_sum_to_100_and_cover_all_categories(self):
        profiles = feel_lib.genre_profiles()
        for name, genre in profiles["genres"].items():
            self.assertEqual(set(genre["weights"]), set(profiles["categories"]), name)
            self.assertAlmostEqual(sum(genre["weights"].values()), 100, msg=name)

    def test_weights_differ_by_genre_as_intended(self):
        racing = feel_lib.resolve_profile({"genre": "racing"})["weights"]
        shooter = feel_lib.resolve_profile({"genre": "shooters"})["weights"]
        self.assertGreater(racing["movement"], shooter["movement"])
        self.assertGreater(shooter["combat"], racing["combat"])
        self.assertEqual(racing["combat"], 0)

    def test_weight_override_renormalises(self):
        profile = feel_lib.resolve_profile({"genre": "shooters", "weights": {"mobile": 0}})
        self.assertEqual(profile["weights"]["mobile"], 0)
        self.assertAlmostEqual(sum(profile["weights"].values()), 100)

    def test_target_can_be_switched_off(self):
        on = feel_lib.resolve_profile({"genre": "platformers"})
        off = feel_lib.resolve_profile({"genre": "platformers", "targets": {"movement_audit.time_to_max_speed_s": None}})
        self.assertIn("movement_audit.time_to_max_speed_s", on["targets"])
        self.assertNotIn("movement_audit.time_to_max_speed_s", off["targets"])

    def test_unknown_genre_falls_back_to_default(self):
        self.assertEqual(feel_lib.resolve_profile({"genre": "mystery"})["genre"], "default")

    def test_target_keys_name_real_tools(self):
        profiles = feel_lib.genre_profiles()
        keys = set(profiles["universal_targets"])
        for genre in profiles["genres"].values():
            keys |= set(genre.get("targets", {}))
        for key in keys:
            tool, _, metric = key.partition(".")
            self.assertIn(tool, feel_lib.TOOL_CATEGORY, key)
            source = (ROOT / "scripts" / f"{tool}.luau").read_text(encoding="utf-8")
            base = metric.replace("_p50", "").replace("_p95", "")
            self.assertTrue(f'"{base}' in source, f"{key}: metric is not produced by {tool}.luau")


class ScoringTests(unittest.TestCase):
    def audit(self, results, feel_profile=None):
        with RunDir(results, feel_profile) as run:
            return generate_report.build_audit(run, feel_profile)

    def test_clean_run_scores_100_for_assessed_categories(self):
        audit = self.audit([tool_result("movement_audit", {"jump_height_studs": 7.2})], {"schema_version": 1, "genre": "platformers"})
        self.assertEqual(audit["scores"]["categories"]["movement"]["score"], 100)
        self.assertEqual(audit["scores"]["overall"], 100)

    def test_unassessed_categories_are_excluded_and_reported_as_coverage(self):
        audit = self.audit([tool_result("movement_audit")], {"schema_version": 1, "genre": "platformers"})
        cats = audit["scores"]["categories"]
        self.assertIsNone(cats["combat"]["score"])
        self.assertFalse(cats["combat"]["assessed"])
        self.assertAlmostEqual(audit["scores"]["coverage_pct"], 24.0)

    def test_severity_orders_penalties(self):
        scores = {}
        for severity in ("critical", "major", "minor", "info"):
            audit = self.audit([tool_result("combat_audit", findings=[finding("X", "combat", severity)])])
            scores[severity] = audit["scores"]["categories"]["combat"]["score"]
        self.assertLess(scores["critical"], scores["major"])
        self.assertLess(scores["major"], scores["minor"])
        self.assertEqual(scores["info"], 100)

    def test_heuristic_findings_weigh_less_and_are_capped(self):
        measured = self.audit([tool_result("combat_audit", findings=[finding("X", "combat", "major", "measured")])])
        heuristic = self.audit([tool_result("combat_audit", findings=[finding("X", "combat", "major", "heuristic")])])
        self.assertGreater(heuristic["scores"]["categories"]["combat"]["score"], measured["scores"]["categories"]["combat"]["score"])
        many = [finding(f"H{i}", "combat", "critical", "heuristic") for i in range(12)]
        flooded = self.audit([tool_result("source_scan", findings=many, datamodel="Edit")])
        self.assertEqual(flooded["scores"]["categories"]["combat"]["score"], 100 - feel_lib.HEURISTIC_CAP)

    def test_repeats_of_one_finding_diminish(self):
        one = self.audit([tool_result("audio_audit", findings=[finding("R", "audio")])])
        three = self.audit([tool_result("audio_audit", findings=[finding("R", "audio", system=f"s{i}") for i in range(3)])])
        lost_one = 100 - one["scores"]["categories"]["audio"]["score"]
        lost_three = 100 - three["scores"]["categories"]["audio"]["score"]
        self.assertGreater(lost_three, lost_one)
        self.assertLess(lost_three, lost_one * 2)

    def test_measured_and_heuristic_counts_are_separate(self):
        audit = self.audit([tool_result("combat_audit", findings=[
            finding("A", "combat", basis="measured"), finding("B", "combat", basis="heuristic"), finding("C", "combat", basis="static")])])
        entry = audit["scores"]["categories"]["combat"]
        self.assertEqual((entry["measured_findings"], entry["heuristic_findings"]), (2, 1))

    def test_metric_outside_target_becomes_a_finding(self):
        audit = self.audit([tool_result("movement_audit", {"jump_height_cv_pct": 9.0})], {"schema_version": 1, "genre": "platformers"})
        ids = {f["id"]: f for f in audit["findings"]}
        self.assertIn("TARGET_JUMP_HEIGHT_CV_PCT", ids)
        self.assertEqual(ids["TARGET_JUMP_HEIGHT_CV_PCT"]["basis"], "target")
        self.assertLess(audit["scores"]["categories"]["movement"]["score"], 100)

    def test_metric_inside_target_is_quiet(self):
        audit = self.audit([tool_result("movement_audit", {"jump_height_cv_pct": 1.0})], {"schema_version": 1, "genre": "platformers"})
        self.assertEqual([f for f in audit["findings"] if f["id"].startswith("TARGET_")], [])

    def test_genre_changes_the_verdict_on_the_same_measurement(self):
        results = [tool_result("movement_audit", {"time_to_max_speed_s": 0.8})]
        platformer = self.audit(results, {"schema_version": 1, "genre": "platformers"})
        racing = self.audit(results, {"schema_version": 1, "genre": "racing"})
        self.assertTrue(any(f["id"] == "TARGET_TIME_TO_MAX_SPEED_S" for f in platformer["findings"]))
        self.assertFalse(any(f["id"] == "TARGET_TIME_TO_MAX_SPEED_S" for f in racing["findings"]))

    def test_suppressed_finding_is_listed_but_not_scored(self):
        profile = {"schema_version": 1, "genre": "default", "suppress": [{"id": "CAMERA_SHAKE_EXCESSIVE", "reason": "boss intro, approved"}]}
        audit = self.audit([tool_result("camera_audit", findings=[finding("CAMERA_SHAKE_EXCESSIVE", "camera")])], profile)
        self.assertEqual(audit["scores"]["categories"]["camera"]["score"], 100)
        self.assertEqual(audit["findings"][0]["suppressed"], "boss intro, approved")

    def test_subjective_assessment_is_bounded_and_labelled(self):
        profile = {"schema_version": 1, "genre": "default", "assessments": {
            "camera": {"adjust": -40, "rationale": "feels stiff"},
            "coherence": {"score": 70, "rationale": "audio and visuals disagree on impact weight"}}}
        audit = self.audit([tool_result("camera_audit")], profile)
        cats = audit["scores"]["categories"]
        self.assertEqual(cats["camera"]["score"], 100 - feel_lib.MAX_SUBJECTIVE_ADJUST)
        self.assertEqual(cats["coherence"]["coverage"], "subjective")
        self.assertEqual(cats["coherence"]["score"], 70)

    def test_static_only_run_is_labelled_static(self):
        audit = self.audit([tool_result("vfx_audit", datamodel="Edit")])
        self.assertEqual(audit["scores"]["categories"]["visual"]["coverage"], "static")
        self.assertTrue(any("No runtime measurements" in note for note in audit["limitations"]))

    def test_failed_tool_is_reported_and_does_not_count_as_coverage(self):
        failed = tool_result("movement_audit")
        failed.update(ok=False, error="must run in the Client datamodel")
        audit = self.audit([failed])
        self.assertFalse(audit["scores"]["categories"]["movement"]["assessed"])
        self.assertTrue(any("tool reported failure" in note for note in audit["limitations"]))

    def test_empty_luau_tables_encoded_as_arrays_are_tolerated(self):
        raw = tool_result("vfx_audit")
        raw["metrics"], raw["series"] = [], []
        audit = self.audit([raw])
        self.assertEqual(audit["metrics"], {})


class CompareTests(unittest.TestCase):
    def test_before_after(self):
        before = [tool_result("input_latency_audit", {"input_to_any_feedback_ms_p50": 250.0, "inputs_recorded": 20},
                              [finding("FEEDBACK_WAITS_FOR_SERVER", "input")]),
                  tool_result("movement_audit", {"max_speed_studs_s": 16.0, "jump_height_studs": 7.2})]
        after = [tool_result("input_latency_audit", {"input_to_any_feedback_ms_p50": 17.0, "inputs_recorded": 20}),
                 tool_result("movement_audit", {"max_speed_studs_s": 20.0, "jump_height_studs": 7.25}),
                 tool_result("performance_audit", {"frame_ms_p95": 18.0})]
        with RunDir(before) as a, RunDir(after) as b:
            comparison = feel_lib.compare(generate_report.build_audit(a), generate_report.build_audit(b))
        verdicts = {row["metric"]: row["verdict"] for row in comparison["metrics"]}
        self.assertEqual(verdicts["input_latency_audit.input_to_any_feedback_ms_p50"], "better")
        self.assertEqual(verdicts["movement_audit.max_speed_studs_s"], "changed")  # a design choice, not better or worse
        self.assertEqual(verdicts["movement_audit.jump_height_studs"], "same")  # inside noise
        self.assertNotIn("performance_audit.frame_ms_p95", verdicts)  # not in the baseline
        self.assertEqual(comparison["resolved"], ["FEEDBACK_WAITS_FOR_SERVER"])
        self.assertGreater(comparison["overall"]["after"], comparison["overall"]["before"])

    def test_regression_is_flagged(self):
        with RunDir([tool_result("performance_audit", {"frame_ms_p95": 16.0})]) as a, \
                RunDir([tool_result("performance_audit", {"frame_ms_p95": 30.0})]) as b:
            comparison = feel_lib.compare(generate_report.build_audit(a), generate_report.build_audit(b))
        self.assertEqual(comparison["regressions"], ["performance_audit.frame_ms_p95"])


class ChartTests(unittest.TestCase):
    def test_each_series_kind_renders_valid_svg(self):
        import xml.etree.ElementTree as ET
        series = {
            "accel": {"kind": "line", "title": "Acceleration", "xlabel": "s", "ylabel": "studs/s", "x": [0, 0.1, 0.2, 0.3], "y": [0, 8, 14, 16]},
            "latency": {"kind": "hist", "title": "Latency", "xlabel": "ms", "values": [16, 17, 33, 18, 250, 16, 20]},
            "attack": {"kind": "timeline", "title": "Attack", "xlabel": "s", "events": [
                {"t": 0, "lane": "input", "label": "MouseButton1"}, {"t": 0.02, "t2": 0.5, "lane": "animation", "label": "Slash <1>"},
                {"t": 0.2, "lane": "damage", "label": "12"}]},
        }
        with RunDir([tool_result("movement_audit", series=series)]) as run:
            written = generate_charts.render_run(run)
            self.assertEqual(len(written), 3)
            for _, _, rel, _ in written:
                root = ET.parse(run / rel).getroot()  # raises if the SVG is malformed
                self.assertTrue(root.tag.endswith("svg"))

    def test_baseline_overlay_and_bad_data(self):
        cur = {"s": {"kind": "line", "title": "T", "x": [0, 1, 2], "y": [1, float("nan"), 3]},
               "empty": {"kind": "hist", "title": "E", "values": []}}
        old = {"s": {"kind": "line", "title": "T", "x": [0, 1, 2], "y": [2, 2, 2]}}
        with RunDir([tool_result("camera_audit", series=old)]) as a, RunDir([tool_result("camera_audit", series=cur)]) as b:
            # NaN cannot be written as strict JSON by Luau; emulate a null instead.
            raw = json.loads((b / "raw" / "00_camera_audit.json").read_text().replace("NaN", "null"))
            feel_lib.write_json(b / "raw" / "00_camera_audit.json", raw)
            written = generate_charts.render_run(b, a)
            self.assertEqual([name for _, name, _, _ in written], ["s"])
            svg = (b / written[0][2]).read_text(encoding="utf-8")
            self.assertIn("baseline", svg)
            self.assertIn(generate_charts.BASELINE, svg)

    def test_nice_ticks_are_monotonic_and_cover_range(self):
        for low, high in ((0, 1), (0, 16.3), (3, 3), (-5, 250), (0, 0.004)):
            ticks = generate_charts.nice_ticks(low, high)
            self.assertEqual(ticks, sorted(ticks))
            self.assertLessEqual(ticks[0], low)
            self.assertGreaterEqual(ticks[-1], high)


class ReportTests(unittest.TestCase):
    def test_cli_end_to_end_with_baseline(self):
        before = [static_scan.run(FIXTURES / "bad"),
                  tool_result("input_latency_audit", {"input_to_any_feedback_ms_p95": 260.0, "unanswered_inputs_pct": 0.0})]
        after = [static_scan.run(FIXTURES / "healthy"),
                 tool_result("input_latency_audit", {"input_to_any_feedback_ms_p95": 20.0, "unanswered_inputs_pct": 0.0},
                             series={"latency": {"kind": "hist", "title": "Latency", "values": [16, 17, 18, 20]}})]
        profile = {"schema_version": 1, "genre": "battlegrounds", "game_name": "Fixture Arena", "intended_experience": "snappy melee"}
        with RunDir(before, profile) as a, RunDir(after, profile) as b:
            (b / "summary.md").write_text("Agent-written summary line.\n", encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_report.py"), str(b), "--baseline", str(a)],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            report = (b / "report.md").read_text(encoding="utf-8")
            audit = json.loads((b / "audit_results.json").read_text(encoding="utf-8"))
            for heading in ("## Executive summary", "## Game-feel profile", "## Scores", "## Before and after",
                            "## Findings", "## Measurements", "## Limitations and untested assumptions"):
                self.assertIn(heading, report)
            self.assertIn("Agent-written summary line.", report)
            self.assertIn("not a validated predictor", report)
            self.assertIn("charts/input_latency_audit__latency.svg", report)
            self.assertTrue((b / "charts" / "input_latency_audit__latency.svg").is_file())
            self.assertEqual(audit["genre"], "battlegrounds")
            self.assertIn("comparison", audit)
            self.assertNotIn("_labels", audit)
            self.assertIn("SERVER_TRUSTS_CLIENT_DAMAGE TrustingDamage.server.luau:5", audit["comparison"]["resolved"])

    def test_traversal_export_for_level_design(self):
        results = [tool_result("movement_audit", {"max_speed_studs_s": 16.0, "jump_height_studs": 7.2, "jump_air_time_s": 0.54,
                                                  "jump_distance_studs": 8.5, "time_to_max_speed_s": 0.1, "stop_distance_studs": 0.8})]
        with RunDir(results) as run:
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_report.py"), str(run)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            exported = json.loads((run / "traversal_capabilities.json").read_text(encoding="utf-8"))
            self.assertEqual(exported["character"]["jump_height_studs"]["value"], 7.2)
            self.assertEqual(exported["character"]["jump_height_studs"]["source"], "measured")
            self.assertEqual(exported["character"]["walk_speed_studs_s"]["value"], 16.0)

    def test_missing_raw_folder_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as empty:
            done = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_report.py"), empty], capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("raw/", done.stderr)


class RepoConsistencyTests(unittest.TestCase):
    def test_luau_tools_embed_current_shared_blocks(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_embeds.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_every_tool_declares_config_before_the_prelude_and_returns_json(self):
        for path in sorted((ROOT / "scripts").glob("*.luau")):
            if path.name.startswith("_"):
                continue
            text = path.read_text(encoding="utf-8")
            self.assertLess(text.index("local CONFIG = {"), text.index("--#region prelude"), path.name)
            self.assertIn("print = false", text, path.name)
            self.assertRegex(text.rstrip().splitlines()[-1], r"^return ", path.name)

    def test_finding_ids_in_tools_are_upper_snake_and_categorised(self):
        import re
        categories = set(feel_lib.genre_profiles()["categories"])
        for path in sorted((ROOT / "scripts").glob("*.luau")):
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r'category = "(\w+)"', text):
                self.assertIn(match.group(1), categories, f"{path.name}: unknown category {match.group(1)}")

    def test_schemas_are_valid_json(self):
        for path in (ROOT / "schemas").glob("*.json"):
            feel_lib.load_json(path)


class CollectResultsTests(unittest.TestCase):
    """Results printed inside a playtest are reassembled from Studio's log."""

    RESULT = {"tool": "movement_audit", "ok": True, "metrics": {"max_speed_studs_s": 16}, "findings": [],
              "info": {"note": "pipes | and trailing spaces  "}, "limitations": ["x" * 1500]}

    def write_log(self, folder, ident, drop=None):
        import collect_results  # noqa: F401  (import check)
        raw = json.dumps(self.RESULT)
        size = 700
        count = -(-len(raw) // size)
        lines = ["2026-12-01T04:35:36.964Z,175.96,5700,6,Info [FLog::Output] unrelated line"]
        for i in range(1, count + 1):
            if i == drop:
                continue
            piece = raw[(i - 1) * size:i * size]
            lines.append(f"2026-12-01T04:35:37.1Z,176.1,5700,6,Info [FLog::CreatorOutput] GAMEFEEL_CHUNK movement_audit {ident} {i}/{count} {piece}|")
        log = Path(folder) / "studio.log"
        log.write_bytes((chr(13) + chr(10)).join(lines).encode("utf-8") + bytes([13, 10]))
        return log

    def test_complete_result_is_saved_under_tool_or_given_name(self):
        import collect_results
        with tempfile.TemporaryDirectory() as tmp:
            log = self.write_log(tmp, "ab12cd34")
            run = Path(tmp) / "run"
            self.assertEqual(collect_results.main([str(run), "AB12CD34", "ab12cd34:movement_again", "--log", str(log)]), 0)
            for name in ("movement_audit", "movement_again"):
                self.assertEqual(json.loads((run / "raw" / f"{name}.json").read_text(encoding="utf-8")), self.RESULT)

    def test_incomplete_or_unknown_result_saves_nothing_and_fails(self):
        import collect_results
        with tempfile.TemporaryDirectory() as tmp:
            log = self.write_log(tmp, "ab12cd34", drop=2)
            run = Path(tmp) / "run"
            self.assertEqual(collect_results.main([str(run), "ab12cd34", "--log", str(log)]), 1)
            self.assertEqual(collect_results.main([str(run), "ffffffff", "--log", str(log)]), 1)
            self.assertFalse((run / "raw" / "movement_audit.json").exists())

    def test_installer_names_only_real_tools(self):
        source = (ROOT / "scripts" / "_install.luau").read_text(encoding="utf-8")
        block = source.split("local DEFAULT_TOOLS = {", 1)[1].split("}", 1)[0]
        names = [n.strip().strip('"') for n in " ".join(block.split()).split(",") if n.strip()]
        self.assertGreaterEqual(len(names), 10)
        for name in names:
            self.assertTrue((ROOT / "scripts" / f"{name}.luau").is_file(), name)


if __name__ == "__main__":
    unittest.main()
