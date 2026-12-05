"""Tests for the Python side of the skill and for repository consistency.

    python -m unittest discover -s tests -v

Stdlib only (Pillow is needed for the screenshot tests; they are skipped
without it). The Luau audits are tested inside Roblox Studio: see
tests/README.md and the recorded runs in tests/results/.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_report  # noqa: E402
import make_bundle  # noqa: E402
import nrui_common as common  # noqa: E402
import static_scan  # noqa: E402
from design_system import contrast_report, to_luau  # noqa: E402

try:
    from PIL import Image, ImageDraw

    HAVE_PIL = True
except ImportError:  # pragma: no cover
    HAVE_PIL = False


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)


class ContrastMaths(unittest.TestCase):
    def test_extremes(self):
        self.assertAlmostEqual(common.contrast_ratio((0, 0, 0), (255, 255, 255)), 21.0, places=2)
        self.assertAlmostEqual(common.contrast_ratio((120, 120, 120), (120, 120, 120)), 1.0, places=6)

    def test_known_pair(self):
        # #777777 on white is the classic 4.48:1 near-miss
        self.assertAlmostEqual(common.contrast_ratio(common.parse_color("#777777"), (255, 255, 255)), 4.48, places=2)

    def test_symmetry(self):
        a, b = common.parse_color("#1E9E36"), common.parse_color("#FFFFFF")
        self.assertAlmostEqual(common.contrast_ratio(a, b), common.contrast_ratio(b, a))

    def test_large_text_threshold(self):
        self.assertEqual(common.required_ratio(16), 4.5)
        self.assertEqual(common.required_ratio(24), 3.0)
        self.assertEqual(common.required_ratio(19, bold=True), 3.0)
        self.assertEqual(common.required_ratio(19, bold=False), 4.5)

    def test_cli_pair_exit_codes(self):
        self.assertEqual(run("scripts/contrast_audit.py", "pair", "#FFFFFF", "#000000").returncode, 0)
        self.assertEqual(run("scripts/contrast_audit.py", "pair", "#888888", "#777777").returncode, 1)


class DesignSystem(unittest.TestCase):
    schema = common.load_json(ROOT / "schemas" / "design_system.json")
    themes = sorted((ROOT / "assets" / "themes").glob("*.json"))

    def test_presets_validate(self):
        self.assertGreaterEqual(len(self.themes), 3)
        for path in self.themes:
            with self.subTest(theme=path.name):
                self.assertEqual(common.validate(common.load_json(path), self.schema), [])

    def test_presets_pass_their_declared_contrast_pairs(self):
        for path in self.themes:
            with self.subTest(theme=path.name):
                rows = contrast_report(common.load_json(path))
                self.assertTrue(rows, "theme declares no contrast pairs")
                self.assertEqual([r["pair"] for r in rows if not r["ok"]], [])

    def test_validator_rejects_bad_values(self):
        bad = {"name": "Bad Name", "color": {"primary": "red", "primaryText": "#FFFFFF", "surface": "#000000"}}
        errors = common.validate(bad, self.schema)
        joined = " ".join(errors)
        self.assertIn("$.name", joined)
        self.assertIn("$.color.primary", joined)
        self.assertIn("missing required 'text'", joined)

    def test_generated_luau_is_current(self):
        for path in self.themes:
            module = ROOT / "components" / "themes" / (path.stem.capitalize() + ".luau")
            with self.subTest(theme=path.name):
                self.assertTrue(module.exists(), f"{module} missing; run design_system.py luau")
                expected = to_luau(common.load_json(path), f"assets/themes/{path.name}")
                self.assertEqual(module.read_text(encoding="utf-8"), expected, "regenerate with design_system.py luau")


class Bundle(unittest.TestCase):
    def test_audit_bundle_fits_a_modulescript(self):
        text = make_bundle.build("audits", as_module=True)
        self.assertLess(len(text), 200_000, "a ModuleScript.Source holds at most 200,000 characters")
        self.assertTrue(text.rstrip().endswith("return NRUI"))

    def test_every_module_is_registered_once(self):
        text = make_bundle.build()
        names = re.findall(r"^loaders\['([A-Za-z_0-9]+)'\] = function\(\)$", text, re.M)
        self.assertEqual(len(names), len(set(names)), "two files share a stem")
        for required in ("nrui_core", "ui_inspector", "run_audit", "Tokens", "Button", "Panel", "ShopCard"):
            self.assertIn(required, names)

    def test_component_stems_are_unique(self):
        stems = [p.stem for p in (ROOT / "components").rglob("*.luau")] + [p.stem for p in (ROOT / "scripts").glob("*.luau")]
        self.assertEqual(len(stems), len(set(stems)), "use() resolves modules by name, so names must be unique")

    def test_no_literal_colors_in_components(self):
        offenders = []
        for path in (ROOT / "components").rglob("*.luau"):
            if path.parent.name in ("core", "themes", "chunky"):  # chunky carries its own tokens (Chunky.Style)
                continue
            for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("--")[0]
                if re.search(r"Color3\.fromRGB\(|Color3\.fromHex\(", code):
                    offenders.append(f"{path.relative_to(ROOT)}:{i}")
        self.assertEqual(offenders, [], "components must read colours from Tokens")


class RuleDocumentation(unittest.TestCase):
    def test_every_emitted_rule_is_documented(self):
        doc = (ROOT / "references" / "audit-rules.md").read_text(encoding="utf-8")
        rules: set[str] = set()
        for path in list((ROOT / "scripts").glob("*.luau")) + [ROOT / "scripts" / "static_scan.py"]:
            text = path.read_text(encoding="utf-8")
            rules |= set(re.findall(r'"((?:layout|overlap|safe|touch|text|contrast|a11y|consistency|composition|perf|feedback|shop)\.[a-z_]+)"', text))
        self.assertGreater(len(rules), 60)
        missing = sorted(r for r in rules if f"`{r}`" not in doc and not self._covered_by_group(r, doc))
        self.assertEqual(missing, [], "add these rules to references/audit-rules.md")

    @staticmethod
    def _covered_by_group(rule: str, doc: str) -> bool:
        # e.g. `consistency.off_token_color` / `_text_size` / `_radius` / `_font`
        suffix = rule.rsplit("_", 1)[-1]
        return f"`_{suffix}`" in doc or f"`_{rule.split('off_token_')[-1]}`" in doc

    def test_scoring_categories_reference_real_rule_prefixes(self):
        scoring = common.load_json(ROOT / "schemas" / "scoring.json")
        self.assertEqual(len(scoring["categories"]), 12)
        for genre, weights in scoring["weights"].items():
            with self.subTest(genre=genre):
                self.assertEqual(sum(weights.values()), 100)
                self.assertEqual(set(weights), set(scoring["categories"]))


class StaticScan(unittest.TestCase):
    def scan(self, name: str):
        path = ROOT / "tests" / "fixtures" / "src" / name / "HudClient.client.luau"
        findings, _ = static_scan.scan_file(str(path), path.read_text(encoding="utf-8"), None)
        return {f["rule"] for f in findings}

    def test_planted_source_defects_are_found(self):
        rules = self.scan("bad")
        for expected in (
            "perf.per_frame_ui_write", "perf.tween_per_frame", "perf.remote_per_frame", "perf.instance_per_frame",
            "perf.polling_loop", "perf.stroke_thickness_tween", "shop.grant_on_prompt_finished", "shop.hardcoded_price",
            "consistency.hardcoded_colors", "consistency.hardcoded_text_sizes",
        ):
            with self.subTest(rule=expected):
                self.assertIn(expected, rules)

    def test_healthy_source_is_clean(self):
        self.assertEqual(self.scan("healthy"), set())

    def test_output_says_what_was_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "scan.json"
            proc = run("scripts/static_scan.py", "tests/fixtures/src", "-o", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(common.validate(data, common.load_json(ROOT / "schemas" / "audit_results.json")), [])
            self.assertTrue(any("layout" == n["audit"] for n in data["notRun"]))
            self.assertIn("nothing was rendered", data["limitations"][0])


class Reports(unittest.TestCase):
    data = ROOT / "examples" / "reports" / "data"
    scoring = common.load_json(ROOT / "schemas" / "scoring.json")

    @unittest.skipUnless(data.is_dir(), "Local example audit captures are absent")
    def test_recorded_audit_results_match_the_schema(self):
        schema = common.load_json(ROOT / "schemas" / "audit_results.json")
        for name in ("sim_before_iphone13.json", "sim_after_iphone13.json", "competitive_iphone13.json", "rpg_inventory_iphone13.json"):
            with self.subTest(file=name):
                self.assertEqual(common.validate(common.load_json(self.data / name), schema), [])

    @unittest.skipUnless(data.is_dir(), "Local example audit captures are absent")
    def test_redesign_scores_higher_than_the_flawed_version(self):
        before = generate_report.load_inputs([str(self.data / "sim_before_matrix.json"), str(self.data / "sim_before_iphone13.json")])
        after = generate_report.load_inputs([str(self.data / "sim_after_matrix.json"), str(self.data / "sim_after_iphone13.json")])
        b = generate_report.score(before, self.scoring, "simulator", {})
        a = generate_report.score(after, self.scoring, "simulator", {})
        self.assertGreater(a["overall"], b["overall"] + 25)
        self.assertEqual(sum(1 for f in after["findings"] if f["severity"] == "error"), 0)
        self.assertGreaterEqual(sum(1 for f in before["findings"] if f["severity"] == "error"), 8)

    @unittest.skipUnless(data.is_dir(), "Local example audit captures are absent")
    def test_unassessed_categories_are_excluded_not_guessed(self):
        inputs = generate_report.load_inputs([str(self.data / "sim_after_iphone13.json")])
        result = generate_report.score(inputs, self.scoring, "simulator", {})
        rows = {r["key"]: r for r in result["rows"]}
        self.assertIsNone(rows["visual_hierarchy"]["score"])
        self.assertIsNone(rows["runtime_performance"]["score"])
        self.assertLess(result["coverage"], 100)

    def test_categories_are_not_scored_when_their_audits_did_not_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            scan = Path(tmp) / "scan.json"
            run("scripts/static_scan.py", "tests/fixtures/src/healthy", "-o", str(scan))
            inputs = generate_report.load_inputs([str(scan)])
            rows = {r["key"]: r for r in generate_report.score(inputs, self.scoring, "default", {})["rows"]}
            for key in ("readability", "mobile_responsiveness", "touch_accessibility", "screen_space_efficiency"):
                with self.subTest(category=key):
                    self.assertIsNone(rows[key]["score"], "a source-only scan must not produce a layout score")

    @unittest.skipUnless(data.is_dir(), "Local example audit captures are absent")
    def test_report_cli_writes_disclaimers(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.md"
            proc = run("scripts/generate_report.py", "--results", str(self.data / "sim_before_iphone13.json"), "-o", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            text = out.read_text(encoding="utf-8")
            self.assertIn("not validated predictors", text)
            self.assertIn("No screenshots were supplied", text)
            self.assertIn("Limitations of this audit", text)


@unittest.skipUnless(HAVE_PIL, "Pillow not installed")
class Screenshots(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _image(self, name: str, text_color, bg, extra_box=None) -> Path:
        img = Image.new("RGB", (400, 200), (90, 120, 90))
        d = ImageDraw.Draw(img)
        d.rectangle([40, 40, 240, 100], fill=bg)
        d.rectangle([60, 60, 220, 80], fill=text_color)  # a solid "glyph" block
        if extra_box:
            d.rectangle(extra_box, fill=(255, 0, 0))
        path = self.dir / name
        img.save(path)
        return path

    def _results(self) -> Path:
        results = {
            "schema": "roblox.ui_audit/1",
            "meta": {"mode": "edit", "viewport": {"w": 800, "h": 400}, "label": "synthetic", "counts": {}},
            "summary": {"error": 1, "warn": 0, "info": 0},
            "findings": [{"rule": "touch.target_too_small", "category": "touch", "severity": "error", "path": "Gui.Close",
                          "rect": {"x": 80, "y": 80, "w": 400, "h": 120}, "message": "Close is tiny"}],
            "audits": {"contrast": {"records": [{"path": "Gui.Label", "text": "Hi", "rect": {"x": 80, "y": 80, "w": 400, "h": 120},
                                                 "fg": [255, 255, 255], "sizePx": 16, "required": 4.5, "basis": "unknown"}]}},
        }
        path = self.dir / "results.json"
        path.write_text(json.dumps(results), encoding="utf-8")
        return path

    def test_annotate_scales_findings_to_the_image(self):
        shot = self._image("shot.png", (255, 255, 255), (20, 20, 20))
        out = self.dir / "annotated.png"
        info_path = self.dir / "info.json"
        proc = run("scripts/screenshot_comparison.py", "annotate", str(shot), "--results", str(self._results()), "-o", str(out), "--json", str(info_path))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        info = json.loads(info_path.read_text(encoding="utf-8"))
        self.assertEqual(info["drawn"], 1)
        self.assertAlmostEqual(info["scale"], 0.5, places=3)  # 400 px image / 800 px viewport
        annotated = Image.open(out)
        self.assertGreater(annotated.height, 400)  # upscaled image plus a legend strip

    def test_measured_contrast_passes_and_fails_correctly(self):
        good = self._image("good.png", (255, 255, 255), (20, 20, 20))
        bad = self._image("bad.png", (120, 120, 120), (100, 100, 100))
        self.assertEqual(run("scripts/contrast_audit.py", "measure", str(self._results()), "--screenshot", str(good)).returncode, 0)
        self.assertEqual(run("scripts/contrast_audit.py", "measure", str(self._results()), "--screenshot", str(bad)).returncode, 1)

    def test_compare_finds_the_changed_region(self):
        before = self._image("before.png", (255, 255, 255), (20, 20, 20))
        after = self._image("after.png", (255, 255, 255), (20, 20, 20), extra_box=[300, 120, 380, 180])
        info_path = self.dir / "cmp.json"
        proc = run("scripts/screenshot_comparison.py", "compare", str(before), str(after), "-o", str(self.dir / "cmp.png"), "--json", str(info_path))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        info = json.loads(info_path.read_text(encoding="utf-8"))
        self.assertGreater(info["changedFraction"], 0.03)
        self.assertLess(info["changedFraction"], 0.12)
        r = info["regions"][0]
        self.assertTrue(r["x"] <= 300 and r["x"] + r["w"] >= 380 and r["y"] <= 120 and r["y"] + r["h"] >= 180)

    def test_identical_images_report_no_change(self):
        a = self._image("a.png", (255, 255, 255), (20, 20, 20))
        info_path = self.dir / "same.json"
        run("scripts/screenshot_comparison.py", "compare", str(a), str(a), "-o", str(self.dir / "same.png"), "--json", str(info_path))
        self.assertEqual(json.loads(info_path.read_text(encoding="utf-8"))["changedFraction"], 0)


class RecordedStudioRuns(unittest.TestCase):
    """The Luau audits can only run in Studio. These check the recorded runs."""

    results = ROOT / "tests" / "results"

    @unittest.skipUnless((results / "fixtures_edit.json").is_file(), "Local Studio capture is absent")
    def test_edit_fixture_suite_was_recorded_green(self):
        data = common.load_json(self.results / "fixtures_edit.json")
        self.assertEqual(data["failed"], 0)
        self.assertGreaterEqual(data["passed"], 26)

    @unittest.skipUnless((results / "fixtures_play_client.json").is_file(), "Local Studio capture is absent")
    def test_play_fixture_suite_was_recorded_green(self):
        data = common.load_json(self.results / "fixtures_play_client.json")
        self.assertEqual(data["failed"], 0)
        self.assertTrue(data["touchEnabled"])
        self.assertTrue(any(n["kind"] == "jump" and n["basis"] == "measured" for n in data["native"]))

    def test_fixture_cases_cover_the_required_defects(self):
        source = (ROOT / "tests" / "fixtures" / "fixtures.luau").read_text(encoding="utf-8")
        cases = set(re.findall(r'^case\("([a-z_]+)"', source, re.M))
        for required in (
            "overlapping_buttons", "offscreen_control", "clipped_text", "tiny_touch_target", "low_contrast_text", "incorrect_anchor",
            "broken_scrolling", "modal_layering", "joystick_obstruction", "safe_area_violation", "inconsistent_tokens",
            "excessive_runtime_updates", "healthy_hud", "healthy_modal", "intentional_overlap",
        ):
            with self.subTest(case=required):
                self.assertIn(required, cases)


class SkillPackage(unittest.TestCase):
    def test_frontmatter_follows_the_agent_skills_spec(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---", 2)[1]
        name = re.search(r"^name: (.+)$", front, re.M).group(1).strip()
        description = re.search(r"^description: (.+)$", front, re.M).group(1).strip()
        self.assertEqual(name, "roblox-ui-design")
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(description), 500, "keep within Codex's reported limit")
        top_keys = set(re.findall(r"^([a-z-]+):", front, re.M))
        self.assertLessEqual(top_keys, {"name", "description", "license", "compatibility", "metadata", "allowed-tools"})
        self.assertLess(len(text.splitlines()), 500)

    def test_every_reference_linked_from_skill_md_exists(self):
        text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for rel in set(re.findall(r"`((?:references|scripts|schemas|components|examples|tests)/[A-Za-z0-9_./-]+\.[a-z]+)`", text)):
            with self.subTest(path=rel):
                self.assertTrue((ROOT / rel).exists(), f"SKILL.md points at a missing file: {rel}")


if __name__ == "__main__":
    unittest.main()
