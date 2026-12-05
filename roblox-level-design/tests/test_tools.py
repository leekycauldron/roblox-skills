"""Configuration handling, error handling, offline pipeline, scoring, comparison, telemetry, Luau bundling."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import fixtures  # noqa: E402
import rld  # noqa: E402
from rldlib import analyze, compare, layoutgen, luau, obby, perf, scoring, telemetry  # noqa: E402
from rldlib.geometry import Element, Scene  # noqa: E402
from rldlib.model import Layout, ProfileError, load_profile, jump_reach  # noqa: E402
from rldlib.nav import build_nav  # noqa: E402

RESULTS = []


def cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = rld.main(list(args))
    return code, out.getvalue(), err.getvalue()


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="rld_test_")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def path(self, *p):
        return os.path.join(self.d, *p)

    def write(self, name, obj):
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
        return self.path(name)


class Geometry(unittest.TestCase):
    def test_ray_hits_rotated_box_at_expected_distance(self):
        sc = Scene([Element({"pos": [10, 5, 0], "size": [2, 10, 20], "yaw": 45})])
        hit = sc.raycast((0, 5, 0), (1, 0, 0), 100)
        self.assertIsNotNone(hit)
        self.assertAlmostEqual(hit[0], 10 - 2 ** 0.5, places=3)

    def test_wedge_surface_height(self):
        sc = Scene([Element({"pos": [0, 5, 0], "size": [10, 10, 20], "shape": "wedge"})])
        ys = [sc.column_surfaces(0, z)[0][0] for z in (-8, 0, 8)]
        self.assertAlmostEqual(ys[0], 1.0, places=3)
        self.assertAlmostEqual(ys[1], 5.0, places=3)
        self.assertAlmostEqual(ys[2], 9.0, places=3)

    def test_non_colliding_and_transparent_parts(self):
        glass = Element({"pos": [5, 5, 0], "size": [1, 10, 10], "transparency": 0.7})
        ghost = Element({"pos": [8, 5, 0], "size": [1, 10, 10], "collide": False})
        sc = Scene([glass, ghost])
        self.assertIsNotNone(sc.raycast((0, 5, 0), (1, 0, 0), 50, "move"))      # glass stops bodies
        self.assertIsNone(sc.raycast((0, 5, 0), (1, 0, 0), 50, "sight"))        # ...but not sight; ghost stops neither
        self.assertAlmostEqual(sc.raycast((0, 5, 0), (1, 0, 0), 50, "move")[0], 4.5, places=3)

    def test_debug_layer_is_excluded_from_analysis(self):
        b = fixtures.arena(None)
        base = analyze.run(b.layout(), fixtures.ARENA_PROFILE, quality="fast")
        b.box("wall", (0, 7, 30), (60, 14, 2), layer="debug", id="debug_marker_wall")
        again = analyze.run(b.layout(), fixtures.ARENA_PROFILE, quality="fast")
        RESULTS.append({"suite": "cleanup", "case": "debug geometry excluded", "expected": "same fingerprint", "detected": base["fingerprint"] == again["fingerprint"]})
        self.assertEqual(base["fingerprint"], again["fingerprint"])


class Kinematics(unittest.TestCase):
    def test_default_jump_reach(self):
        p = load_profile(None)
        r = jump_reach(p["archetypes"][0], 0.0, p["world"]["gravity"])
        self.assertAlmostEqual(r, 8.15, delta=0.05)     # 16 studs/s x 2 * sqrt(2 * 6.37 / 196.2)
        hi = load_profile({"archetypes": [{"jump_height": 7.2}]})
        self.assertAlmostEqual(jump_reach(hi["archetypes"][0], 0.0, hi["world"]["gravity"]), 8.67, delta=0.05)
        self.assertIsNone(jump_reach(p["archetypes"][0], 9.0, p["world"]["gravity"]))

    def test_archetype_jump_height_gates_reachability(self):
        b = fixtures.Builder("ledge")
        b.floor(-20, -10, 20, 10)
        b.box("platform", (10, 4.5, 0), (12, 9, 12), id="ledge")
        b.marker("spawn", (-10, 0.5, 0))
        b.marker("objective", (10, 9.5, 0), id="top")
        low = analyze.run(b.layout(), {"genre": "minigame", "archetypes": [{"name": "base"}]}, quality="fast")
        high = analyze.run(b.layout(), {"genre": "minigame", "archetypes": [{"name": "leaper", "jump_height": 12}]}, quality="fast")
        self.assertTrue(any(f["type"] == "unreachable_marker" for f in low["findings"]))
        self.assertFalse(any(f["type"] == "unreachable_marker" for f in high["findings"]))


class ConfigHandling(Tmp):
    def test_bad_profiles_are_rejected_with_a_reason(self):
        for bad, needle in (({"archetypes": [{"walk_speed": 0}]}, "walk_speed"), ({"world": {"gravity": -1}}, "gravity"),
                            ({"archetypes": ["x"]}, "archetypes[0]")):
            with self.assertRaises(ProfileError) as cm:
                load_profile(bad)
            self.assertIn(needle, str(cm.exception))

    def test_provenance_is_tracked(self):
        p = load_profile({"archetypes": [{"walk_speed": {"value": 20, "source": "measured", "evidence": "probe"}, "jump_height": 9}]})
        prov = p["provenance"]
        self.assertEqual(p["archetypes"][0]["walk_speed"], 20)
        self.assertEqual(prov["archetypes[0].walk_speed"]["source"], "measured")
        self.assertEqual(prov["archetypes[0].jump_height"]["source"], "user")
        self.assertEqual(prov["archetypes[0].step_height"]["source"], "assumed")

    def test_cli_errors_exit_2_with_message(self):
        cases = [
            (("analyze", self.path("missing.json"), "--out", self.path("o")), "not found"),
            (("analyze", self.write("bad.json", "{not json"), "--out", self.path("o")), "cannot read layout"),
            (("analyze", self.write("empty.json", {"foo": 1}), "--out", self.path("o")), "not a layout"),
            (("analyze", self.write("nofloor.json", {"elements": [], "markers": []}), "--out", self.path("o")), "no walkable surface"),
            (("generate", "nope", "--out", self.path("x.json")), "unknown template"),
            (("score", self.write("m.json", {"metrics": {}}), "--rubric", "nope"), "not found"),
            (("telemetry", "summary", self.write("ev.jsonl", ""), "--out", self.path("t")), "no usable events"),
            (("compare", self.write("a.json", {"x": 1}), self.write("b.json", {"x": 1}), "--out", self.path("c")), "not an analysis file"),
            (("luau", "nope"), "unknown Luau tool"),
            (("racing", self.write("notrack.json", {"elements": [{"pos": [0, 0, 0], "size": [1, 1, 1]}], "markers": []}), "--out", self.path("r")), "no track"),
        ]
        for args, needle in cases:
            code, out, err = cli(*args)
            self.assertEqual(code, 2, (args, out, err))
            self.assertIn(needle, err, args)
        RESULTS.append({"suite": "errors", "case": "%d malformed-input cases" % len(cases), "expected": "exit 2 + message", "detected": True})

    def test_thresholds_are_configurable(self):
        lay = fixtures.arena(None).layout()
        strict = dict(fixtures.ARENA_PROFILE, combat=dict(fixtures.ARENA_PROFILE["combat"], max_sightline=60))
        an = analyze.run(lay, strict, quality="fast")
        self.assertGreater(an["metrics"]["sight.over_limit_sightlines"], 0)
        choke = fixtures.arena("narrow_choke").layout()
        default = analyze.run(choke, fixtures.ARENA_PROFILE, quality="fast")
        relaxed = analyze.run(choke, fixtures.ARENA_PROFILE, quality="fast", opts={"spatial": {"choke_width": 2.0}})
        self.assertGreaterEqual(default["metrics"]["space.chokepoints"], 1)
        self.assertEqual(relaxed["metrics"]["space.chokepoints"], 0)

    def test_genre_gates_combat_findings(self):
        lay = fixtures.arena("no_cover").layout()
        sim = analyze.run(lay, dict(fixtures.ARENA_PROFILE, genre="simulator"), quality="fast")
        self.assertFalse(any(f["type"] in ("exposed_crossing", "long_sightline") for f in sim["findings"]))
        self.assertTrue(sim["notes"])


class OfflinePipeline(Tmp):
    def test_generate_analyze_report_compare(self):
        prof = self.write("p.json", fixtures.ARENA_PROFILE)
        before = fixtures.arena("exposed_spawn")
        before.save(self.path("before.json"))
        fixtures.arena(None).save(self.path("after.json"))
        for tag in ("before", "after"):
            code, out, err = cli("analyze", self.path(tag + ".json"), "--profile", prof, "--out", self.path(tag), "--quality", "fast")
            self.assertEqual(code, 0, err)
            for fn in ("analysis.json", "report.md", "report.html", "overview.svg", "exposure.svg", "sightlines.svg", "cover.svg", "width.svg",
                       "routes.svg", "graph.svg", "spawns.svg", "access.svg"):
                self.assertTrue(os.path.getsize(self.path(tag, fn)) > 200, fn)
        with open(self.path("before", "exposure.svg"), encoding="utf-8") as fh:
            svg = fh.read()
        self.assertIn("Legend", svg)
        self.assertIn("studs", svg)
        code, out, err = cli("compare", self.path("before", "analysis.json"), self.path("after", "analysis.json"), "--out", self.path("cmp"),
                             "--rubric", "competitive_shooter", "--layout-before", self.path("before.json"), "--layout-after", self.path("after.json"))
        self.assertEqual(code, 0, err)
        c = rld.load_json(self.path("cmp", "compare.json"))
        RESULTS.append({"suite": "compare", "case": "exposed_spawn -> control", "expected": "fairness improved, spawn finding resolved",
                        "detected": c["competitive_fairness"]["verdict"] == "improved", "serious_resolved": c["summary"]["serious_resolved"],
                        "serious_new": c["summary"]["serious_new"]})
        self.assertEqual(c["competitive_fairness"]["verdict"], "improved")
        self.assertTrue(any(f["type"] == "exposed_spawn" for f in c["findings"]["resolved"]))
        self.assertEqual(c["summary"]["serious_new"], 0)
        self.assertGreater(c["scores"]["after"], c["scores"]["before"])
        # and the reverse direction must be reported as a regression
        r = compare.run(rld.load_json(self.path("after", "analysis.json")), rld.load_json(self.path("before", "analysis.json")))
        self.assertEqual(r["competitive_fairness"]["verdict"], "regressed")
        self.assertTrue(r["summary"]["regressions"])

    def test_fail_on_exit_code(self):
        fixtures.arena("inaccessible_platform").save(self.path("l.json"))
        code, _, _ = cli("analyze", self.path("l.json"), "--profile", self.write("p.json", fixtures.ARENA_PROFILE), "--out", self.path("o"),
                         "--quality", "fast", "--no-figures", "--fail-on", "critical")
        self.assertEqual(code, 1)

    def test_every_template_generates_and_audits(self):
        hero = load_profile(dict(fixtures.HERO_PROFILE, players={"max": 16, "typical": 12}))
        kart = load_profile(fixtures.TRACK_PROFILE)
        for t in sorted(layoutgen.TEMPLATES):
            b = layoutgen.generate(t, kart if t == "circuit" else hero, seed=2)
            lay = Layout(b.d)
            self.assertGreater(len(lay.elements), 5, t)
            if t == "circuit":
                from rldlib import racing
                r = racing.analyse(lay, kart)
                self.assertGreater(r["metrics"]["track.corners"], 3)
            elif t == "obby_linear":
                r = obby.analyse(obby.course_from_layout(lay), hero)
                self.assertEqual(r["metrics"]["obby.impossible"], 0)
                self.assertEqual(r["metrics"]["obby.dead_zone"], 0)
                self.assertGreater(r["metrics"]["obby.ramp_points"], 15)
            else:
                an = analyze.run(lay, hero, quality="fast")
                self.assertEqual(an["metrics"]["access.unreachable_markers"], 0, (t, [f["title"] for f in an["findings"] if f["type"] == "unreachable_marker"]))
        RESULTS.append({"suite": "generation", "case": "%d templates" % len(layoutgen.TEMPLATES), "expected": "valid, all markers reachable", "detected": True})


class Obby(unittest.TestCase):
    def test_bands_and_dead_zone(self):
        p = load_profile(None)
        reach = jump_reach(p["archetypes"][0], 0.0, p["world"]["gravity"])

        def course(gaps):
            plats, x = [{"id": "p0", "pos": [0, 0, 0], "size": [6, 1, 6]}], 0.0
            for k, g in enumerate(gaps):
                x += 6 + g
                plats.append({"id": "p%d" % (k + 1), "pos": [x, 0, 0], "size": [6, 1, 6]})
            return {"platforms": plats}

        r = obby.analyse(course([reach * 0.3, reach * 0.6, reach * 0.85, reach * 1.15, reach * 1.6]), p)
        self.assertEqual([x["band"].split(" ")[0] for x in r["rows"]], ["intro", "routine", "skill", "DEAD", "impossible"])
        types = [f["type"] for f in r["findings"]]
        self.assertIn("obby_dead_zone_jump", types)
        self.assertIn("obby_impossible_jump", types)
        RESULTS.append({"suite": "obby", "case": "band classification + dead-zone jump", "expected": "5 bands, 2 critical findings", "detected": True})


class Perf(unittest.TestCase):
    def test_budgets_and_overrides(self):
        census = {"schema": "rld.census/1", "window": 64, "totals": {"baseparts": 30000, "lights": 10, "shadow_lights": 20}, "cells": []}
        r = perf.analyse(census, "mobile")
        types = {f["type"] for f in r["findings"]}
        self.assertEqual(types, {"perf_instances", "perf_shadows"})
        self.assertEqual(r["metrics"]["perf.textures_large"], None)      # not measured stays not measured
        self.assertFalse(perf.analyse(census, "mobile", {"baseparts": 50000, "shadow_lights": 30})["findings"])
        self.assertIn("No frame rate", r["disclaimer"])


class Scoring(unittest.TestCase):
    def test_no_overall_score_without_evidence(self):
        s = scoring.score({"spawn.visible_share_max": 0.02}, scoring.load_rubric("competitive_shooter"))
        self.assertIsNone(s["overall"])
        self.assertIn("withheld", s["overall_basis"])

    def test_score_orders_control_above_defects(self):
        rub = scoring.load_rubric("competitive_shooter")
        import test_detection as td
        ctl = td.run_arena(None)
        sc = scoring.score(ctl["metrics"], rub, findings=ctl["findings"])
        self.assertIsNotNone(sc["overall"])
        for d in ("exposed_spawn", "no_cover", "narrow_choke", "unequal_traversal"):
            bad = td.run_arena(d)
            sb = scoring.score(bad["metrics"], rub, findings=bad["findings"])
            self.assertLess(sb["overall"], sc["overall"], d)
        RESULTS.append({"suite": "scoring", "case": "control outranks 4 defect maps", "expected": "control score highest", "detected": True, "control_score": sc["overall"]})

    def test_weights_and_human_scores(self):
        rub = scoring.load_rubric("competitive_shooter")
        import test_detection as td
        m = td.run_arena(None)["metrics"]
        a = scoring.score(m, rub)
        b = scoring.score(m, rub, human={"navigation_clarity": 0, "environmental_identity": 0, "visual_composition": 0, "mobile_accessibility": 0})
        self.assertLess(b["overall"], a["overall"])
        self.assertGreater(b["coverage"], a["coverage"])
        c = scoring.score(m, rub, weights={"verticality": 60})
        self.assertNotEqual(c["overall"], a["overall"])

    def test_all_rubrics_valid(self):
        for name in scoring.list_rubrics():
            r = scoring.load_rubric(name)
            self.assertEqual(sum(c["weight"] for c in r["categories"]), 100, name)
        with self.assertRaises(scoring.RubricError):
            scoring.validate_rubric({"categories": [{"id": "x", "weight": 1, "metrics": [{"key": "a", "good": 1, "bad": 1}]}]})


class Telemetry(Tmp):
    def test_simulate_heatmap_explain(self):
        b = fixtures.arena("dead_end")
        lay = b.layout()
        prof = load_profile(fixtures.ARENA_PROFILE)
        an = analyze.run(lay, prof, quality="fast")
        nav = build_nav(lay.scene, prof, cell=2.0, markers=lay.markers)
        ev = telemetry.simulate(nav, lay, prof, bots=8, seconds=200, seed=3, wander=0.0)
        path = self.path("ev.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            for e in ev:
                f.write(json.dumps(e) + "\n")
        events, meta, warns = telemetry.load_events(path)
        self.assertEqual(len(events), len(ev))
        s = telemetry.summary(events)
        self.assertEqual(s["players"], 8)
        self.assertGreater(s["by_type"]["pos"], 1000)
        ex = telemetry.explain(events, an)
        # the planted dead-end corridor (x 40..48, z 50..96) is never on a route, so bots never enter it
        hit = [a for a in ex["areas"] if 36 <= a["centroid"][0] <= 52 and a["centroid"][2] > 52]
        RESULTS.append({"suite": "telemetry", "case": "avoided dead-end corridor explained", "expected": "area found with dead_end / off-route cause",
                        "detected": bool(hit), "events": len(events)})
        self.assertTrue(hit, [a["centroid"] for a in ex["areas"]])
        reasons = {r["reason"] for r in hit[0]["reasons"]}
        self.assertTrue(reasons & {"dead_end", "off_every_route", "far_from_spawn"}, reasons)
        an_path = self.write("an.json", an)
        b.save(self.path("lay.json"))
        code, out, err = cli("telemetry", "all", path, "--layout", self.path("lay.json"), "--analysis", an_path, "--out", self.path("t"))
        self.assertEqual(code, 0, err)
        for fn in ("telemetry_traffic.svg", "telemetry_deaths.svg", "telemetry_avoided.svg", "report.md", "explain.json"):
            self.assertTrue(os.path.exists(self.path("t", fn)), fn)

    def test_personal_fields_are_flagged_and_bad_lines_skipped(self):
        p = self.write("e.jsonl", '{"t":1,"type":"pos","p":[0,0,0],"id":"a","UserId":123}\nnot json\n{"t":2,"type":"death","p":[1,0,1],"id":"a"}\n')
        events, meta, warns = telemetry.load_events(p)
        self.assertEqual(len(events), 2)
        self.assertTrue(any("personal" in w for w in warns))
        self.assertTrue(any("unparseable" in w for w in warns))
        self.assertNotIn("UserId", events[0])


class LuauBundles(Tmp):
    def test_every_tool_bundles(self):
        tools = luau.list_tools()
        self.assertGreaterEqual(len(tools), 14)
        for name, path, doc in tools:
            cfg = {"root": "Workspace.Map", "cell": 4}
            if name == "polish_pass":
                cfg["theme"] = {"name": "t", "surfaces": {}}
            if name == "build_layout":
                continue
            code = luau.bundle(name, cfg)
            self.assertIn('__TOOLS["%s"] = function(__CFG)' % name, code, name)
            self.assertIn('shared.__RLD_TOOLS["%s"]' % name, luau.recall(name, {"page": 2}), name)
            self.assertFalse([ln for ln in code.splitlines() if ln.strip().startswith(("--#include", "--#embed"))], name)
            self.assertIn("function RLD.emit", code, name)
            self.assertIn("return RLD.emit(", code, name)
        RESULTS.append({"suite": "luau", "case": "%d tools bundle" % len(tools), "expected": "bundles with config and includes resolved (NOT executed here)", "detected": True})

    def test_write_tools_are_labelled(self):
        for name, path, doc in luau.list_tools():
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
            writes = any(k in src for k in ("Instance.new(", ":Destroy()", ".Parent = "))
            if writes:
                self.assertTrue(doc.startswith("WRITES") or doc.startswith("PLAY MODE"), "%s creates/destroys instances but is not labelled: %s" % (name, doc))
            else:
                self.assertTrue(doc.startswith("READ-ONLY") or doc.startswith("PLAY MODE"), name)

    def test_build_chunks_and_literals(self):
        b = fixtures.arena(None)
        chunks = luau.build_chunks(b.d, {"parent": "Workspace.Map"}, size=40)
        self.assertEqual(len(chunks), -(-len(b.d["elements"]) // 40))
        self.assertIn("chunks=%d" % len(chunks), chunks[0].replace(" ", ""))
        self.assertIn('markers={{', chunks[0].replace(" ", ""))
        self.assertIn("markers={}", chunks[1].replace(" ", ""))
        self.assertEqual(luau.lua_literal({"a": [1, 2.5, "x\"y", True, None], "b-c": {"k": False}}), '{a={1,2.5,"x\\"y",true,nil},["b-c"]={k=false}}')

    def test_ingest_reassembles_chunks(self):
        doc = {"tool": "export", "elements": [{"id": "e%d" % i, "pos": [i, 0, 0], "size": [1, 1, 1]} for i in range(300)], "markers": []}
        text = json.dumps(doc)
        n = 4
        size = -(-len(text) // n)
        files = []
        for k in range(n):
            files.append(self.write("c%d.txt" % k, json.dumps({"rld": "chunk", "tool": "export", "page": k + 1, "pages": n, "data": text[k * size:(k + 1) * size]})))
        self.assertEqual(luau.ingest(list(reversed(files))), doc)
        with self.assertRaises(ValueError) as cm:
            luau.ingest(files[:2])
        self.assertIn("missing chunk", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
