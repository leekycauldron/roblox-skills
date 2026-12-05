"""Detection accuracy on planted defects, false positives on healthy controls, coordinates, repeatability."""
import math
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import fixtures  # noqa: E402
from rldlib import analyze, racing, perf  # noqa: E402
from rldlib.model import load_profile  # noqa: E402

SERIOUS = ("critical", "major")
_CACHE = {}
RESULTS = []   # rows collected for tests/VALIDATION.md


def run_arena(defect):
    if defect not in _CACHE:
        prof = fixtures.HERO_PROFILE if defect == "mobility_shortcut" else fixtures.ARENA_PROFILE
        lay = fixtures.arena(defect).layout()
        t = time.time()
        an = analyze.run(lay, prof)
        an["_seconds"] = time.time() - t
        an["_layout"] = lay
        if defect == "clutter":
            p = perf.analyse(perf.census_from_layout(lay))
            an["findings"] = an["findings"] + p["findings"]
        _CACHE[defect] = an
    return _CACHE[defect]


def nearest(findings, types, pos):
    best = None
    for f in findings:
        if f["type"] in types and f["pos"]:
            d = math.dist(f["pos"], pos)
            if best is None or d < best[0]:
                best = (d, f)
    return best


class ArenaDefects(unittest.TestCase):
    pass


def _make(defect):
    def test(self):
        types, pos, tol = fixtures.PLANTED[defect]
        an = run_arena(defect)
        hit = nearest(an["findings"], types, pos)
        row = {"suite": "arena", "case": defect, "expected": "/".join(types), "detected": bool(hit),
               "position_error": round(hit[0], 1) if hit else None, "tolerance": tol,
               "severity": hit[1]["severity"] if hit else None, "seconds": round(an["_seconds"], 2)}
        RESULTS.append(row)
        self.assertIsNotNone(hit, "%s: no finding of type %s. Got: %s" % (defect, types, sorted({f["type"] for f in an["findings"]})))
        self.assertLessEqual(hit[0], tol, "%s: nearest %s finding is %.1f studs from the planted defect (tolerance %.1f)" % (defect, types, hit[0], tol))
    return test


for _d in fixtures.ARENA_DEFECTS:
    setattr(ArenaDefects, "test_detects_%s" % _d, _make(_d))


class Controls(unittest.TestCase):
    def test_control_arena_has_no_serious_findings(self):
        an = run_arena(None)
        serious = [f for f in an["findings"] if f["severity"] in SERIOUS]
        RESULTS.append({"suite": "control", "case": "arena_control", "expected": "no critical/major findings", "detected": not serious,
                        "false_positives": len(serious), "minor_or_info": len(an["findings"]) - len(serious), "seconds": round(an["_seconds"], 2)})
        self.assertEqual(serious, [], "false positives on the healthy arena: %s" % [(f["type"], f["pos"]) for f in serious])

    def test_control_arena_is_symmetric(self):
        an = run_arena(None)
        self.assertLess(an["metrics"]["trav.asymmetry_max"], 0.02)
        self.assertEqual(an["metrics"]["spawn.critical"], 0)

    def test_defects_do_not_leak_into_unrelated_cases(self):
        # a defect elsewhere must not produce the collision or trap findings
        for d in ("long_sightline", "dead_end", "unequal_traversal"):
            types = {f["type"] for f in run_arena(d)["findings"]}
            self.assertFalse(types & {"collision_walkthrough", "collision_invisible", "player_trap", "unreachable_marker"}, (d, types))

    def test_multifloor_levels_stay_separate(self):
        lay = fixtures.multifloor().layout()
        an = analyze.run(lay, fixtures.ARENA_PROFILE)
        RESULTS.append({"suite": "control", "case": "multifloor_control", "expected": "2 levels, both objectives reachable", "detected": len(an["levels"]) == 2,
                        "levels": an["levels"], "false_positives": sum(1 for f in an["findings"] if f["type"] == "unreachable_marker")})
        self.assertEqual(len(an["levels"]), 2, an["levels"])
        self.assertAlmostEqual(an["levels"][0], 0.0, delta=0.6)
        self.assertAlmostEqual(an["levels"][1], 14.0, delta=0.6)
        self.assertFalse([f for f in an["findings"] if f["type"] == "unreachable_marker"])
        # the column under the upper deck must hold two distinct cells (ground and deck)
        a = an["cells"]["all"]
        cols = {}
        for i in range(len(a["x"])):
            if a["playable"][i]:
                cols.setdefault((a["x"][i], a["z"][i]), set()).add(a["level"][i])
        stacked = sum(1 for v in cols.values() if len(v) == 2)
        self.assertGreater(stacked, 100, "expected stacked cells under the deck, got %d" % stacked)
        rows = {r["to"]: r["seconds"] for r in an["traversal"]["rows"] if r["from"] == "spawn:A"}
        self.assertGreater(rows["objective:obj_upper"], rows["objective:obj_lower"])


class Repeatability(unittest.TestCase):
    def test_same_input_same_fingerprint(self):
        a = analyze.run(fixtures.arena("exposed_spawn").layout(), fixtures.ARENA_PROFILE)
        b = analyze.run(fixtures.arena("exposed_spawn").layout(), fixtures.ARENA_PROFILE)
        RESULTS.append({"suite": "repeatability", "case": "fingerprint", "expected": "identical", "detected": a["fingerprint"] == b["fingerprint"]})
        self.assertEqual(a["fingerprint"], b["fingerprint"])
        self.assertEqual([f["pos"] for f in a["findings"]], [f["pos"] for f in b["findings"]])

    def test_quality_levels_agree_on_the_planted_defect(self):
        types, pos, tol = fixtures.PLANTED["narrow_choke"]
        for q in ("fast", "high"):
            an = analyze.run(fixtures.arena("narrow_choke").layout(), fixtures.ARENA_PROFILE, quality=q)
            hit = nearest(an["findings"], types, pos)
            RESULTS.append({"suite": "repeatability", "case": "narrow_choke@%s" % q, "expected": "chokepoint", "detected": bool(hit),
                            "position_error": round(hit[0], 1) if hit else None})
            self.assertIsNotNone(hit, q)


class Runtime(unittest.TestCase):
    def test_arena_audit_runtime(self):
        an = run_arena(None)
        RESULTS.append({"suite": "runtime", "case": "200x100 arena, normal quality", "expected": "< 30 s", "detected": an["_seconds"] < 30,
                        "seconds": round(an["_seconds"], 2), "cells": an["nav"]["cells"]})
        self.assertLess(an["_seconds"], 30.0)


class Tracks(unittest.TestCase):
    def setUp(self):
        self.p = load_profile(fixtures.TRACK_PROFILE)

    def test_control_track_clean(self):
        r = racing.analyse(fixtures.track(None).layout(), self.p)
        serious = [f for f in r["findings"] if f["severity"] in SERIOUS]
        RESULTS.append({"suite": "control", "case": "track_control", "expected": "no critical/major findings", "detected": not serious, "false_positives": len(serious)})
        self.assertEqual(serious, [], [(f["type"], f["title"]) for f in serious])
        self.assertGreaterEqual(r["metrics"]["track.overtaking_zones"], 1)

    def _check(self, defect):
        types, pos, tol = fixtures.TRACK_PLANTED[defect]
        r = racing.analyse(fixtures.track(defect).layout(), self.p)
        hit = nearest(r["findings"], types, pos)
        RESULTS.append({"suite": "racing", "case": defect, "expected": "/".join(types), "detected": bool(hit),
                        "position_error": round(hit[0], 1) if hit else None, "tolerance": tol, "severity": hit[1]["severity"] if hit else None})
        self.assertIsNotNone(hit, "%s: got %s" % (defect, sorted({f["type"] for f in r["findings"]})))
        self.assertLessEqual(hit[0], tol)
        return r

    def test_detects_unsafe_ramp(self):
        r = self._check("unsafe_ramp")
        probs = r["jumps"][0]["problems"]
        self.assertTrue(any("short of the landing zone" in p for p in probs), probs)
        self.assertTrue(any("clear after landing" in p for p in probs), probs)

    def test_detects_invalid_checkpoints(self):
        r = self._check("invalid_checkpoint")
        types = {f["type"] for f in r["findings"]}
        self.assertTrue({"checkpoint_order", "checkpoint_off_track", "checkpoint_narrow"} <= types, types)

    def test_detects_unintended_shortcut(self):
        r = self._check("unintended_shortcut")
        self.assertGreaterEqual(r["metrics"]["track.shortcuts_unprotected"], 1)


if __name__ == "__main__":
    unittest.main()
