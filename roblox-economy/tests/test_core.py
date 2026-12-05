"""Numerical accuracy, curves, statistics, engine exactness, reproducibility, big numbers, schemas."""
import copy
import math
import os
import random
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import defects as D  # noqa: E402

from econlib import num, stats, profile as P  # noqa: E402
from econlib.collect import expected_completion, sample_completion  # noqa: E402
from econlib.curves import Curve, CurveError, classify_growth  # noqa: E402
from econlib.engine import Economy, reference_run  # noqa: E402
from econlib.jsonschema_lite import validate  # noqa: E402
from econlib.runner import allocate, simulate_population  # noqa: E402

PLAYERS = P.load_players()


def tiny(**over):
    p = {"schema_version": "1.0", "meta": {"name": "tiny", "genre": "other", "profile_version": "1"},
         "currencies": [{"id": "coins"}],
         "sources": [{"id": "work", "currency": "coins", "kind": "active", "rate": 60}],
         "upgrades": [{"id": "tool", "currency": "coins", "cost": 120, "max_level": 1,
                       "effects": [{"stat": "income_mult", "target": "work", "value": 2}]}],
         "unlocks": [{"id": "gate", "currency": "coins", "cost": 600, "order": 1, "requires": ["tool"]}]}
    p.update(over)
    return p


class Curves(unittest.TestCase):
    def setUp(self):
        num.set_mode("float")

    def test_basic_shapes(self):
        self.assertEqual(Curve(5).at(3), 5.0)
        self.assertEqual(Curve({"type": "linear", "base": 10, "step": 2.5}).at(4), 20.0)
        self.assertAlmostEqual(Curve({"type": "exponential", "base": 100, "growth": 1.15}).at(10), 100 * 1.15 ** 10, places=9)
        self.assertEqual(Curve({"type": "polynomial", "base": 1, "coef": 2, "power": 3}).at(3), 55.0)
        self.assertAlmostEqual(Curve({"type": "logarithmic", "base": 2, "coef": 3}).at(9), 2 + 3 * math.log(10), places=12)

    def test_table_and_piecewise(self):
        t = {"type": "table", "values": [1, 2, 4]}
        self.assertEqual([Curve(t).at(n) for n in range(5)], [1, 2, 4, 4, 4])
        self.assertEqual(Curve(dict(t, extrapolate="growth")).at(4), 16.0)
        self.assertEqual(Curve(dict(t, extrapolate="linear")).at(4), 8.0)
        pw = Curve({"type": "piecewise", "segments": [{"from": 0, "curve": {"type": "linear", "base": 0, "step": 1}},
                                                      {"from": 5, "curve": {"type": "constant", "value": 100}}]})
        self.assertEqual([pw.at(4), pw.at(5), pw.at(9)], [4.0, 100.0, 100.0])

    def test_modifiers(self):
        self.assertEqual(Curve({"type": "linear", "base": 0, "step": 10, "max": 35}).at(9), 35.0)
        self.assertEqual(Curve({"type": "linear", "base": 0, "step": 10, "min": 15}).at(0), 15.0)
        soft = Curve({"type": "linear", "base": 0, "step": 100, "soft_cap": {"at": 400, "exponent": 0.5}})
        self.assertEqual(soft.at(4), 400.0)
        self.assertAlmostEqual(soft.at(16), 400 * (1600 / 400) ** 0.5)
        self.assertEqual(Curve({"type": "exponential", "base": 10, "growth": 1.15, "round": "floor"}).at(3), 15.0)

    def test_expr_matches_luau_semantics(self):
        self.assertAlmostEqual(Curve({"type": "expr", "expr": "100 * 1.15^n + 5*n"}).at(4), 100 * 1.15 ** 4 + 20)
        self.assertEqual(Curve({"type": "expr", "expr": "math.floor(25 * 1.5 ^ level)"}).at(2), 56.0)
        self.assertEqual(Curve({"type": "expr", "expr": "-2^2"}).at(0), -4.0)  # Lua: unary minus binds looser than ^
        self.assertEqual(Curve({"type": "expr", "expr": "max(10, min(n*n, 50))"}).at(9), 50.0)

    def test_expr_rejects_unsafe_input(self):
        for bad in ("__import__('os').system('x')", "n.real", "open('f')", "[1,2][0]", "lambda: 1", "foo + 1"):
            with self.assertRaises(CurveError):
                Curve({"type": "expr", "expr": bad})

    def test_total_matches_closed_form(self):
        c = Curve({"type": "exponential", "base": 100, "growth": 1.15})
        b, r, k, n = 100, 1.15, 3, 7
        self.assertAlmostEqual(c.total(k, k + n), b * r ** k * (r ** n - 1) / (r - 1), places=6)

    def test_classify(self):
        self.assertEqual(classify_growth([10 * 1.2 ** i for i in range(10)])[0], "exponential")
        self.assertEqual(classify_growth([5 + 3 * i for i in range(10)])[0], "linear")
        self.assertEqual(classify_growth([7] * 6)[0], "flat")
        self.assertEqual(classify_growth([2 ** (i * i) for i in range(1, 9)])[0], "super-exponential")


class Numbers(unittest.TestCase):
    def tearDown(self):
        num.set_mode("float")

    def test_parse_and_format(self):
        self.assertEqual(num.parse("2.5M"), Decimal("2500000"))
        self.assertEqual(num.parse("1e400"), Decimal("1e400"))
        self.assertEqual(num.parse("1,250"), Decimal("1250"))
        self.assertEqual(num.fmt(1234567), "1.23M")
        self.assertEqual(num.fmt(950), "950")
        self.assertEqual(num.fmt_minutes(0.5), "30s")
        self.assertEqual(num.fmt_minutes(150), "2.5h")
        with self.assertRaises(ValueError):
            num.parse("ten")

    def test_decimal_mode_survives_past_float_range(self):
        num.set_mode("decimal")
        c = Curve({"type": "exponential", "base": "1e300", "growth": 10})
        v = c.at(200)
        self.assertEqual(v, Decimal("1e500"))
        self.assertAlmostEqual(num.log10(v), 500.0)
        self.assertEqual(num.out(v), "1.000000e+500")
        self.assertEqual(num.fmt(v), "1.00e500")
        self.assertTrue(v * 2 > v)

    def test_float_overflow_becomes_inf_not_exception(self):
        num.set_mode("float")
        self.assertEqual(Curve({"type": "exponential", "base": 1, "growth": 10}).at(400), math.inf)


class Statistics(unittest.TestCase):
    def test_percentiles(self):
        v = list(range(1, 101))
        s = stats.summarize([float(x) for x in v])
        self.assertAlmostEqual(s["p50"], 50.5)
        self.assertAlmostEqual(s["p10"], 10.9)
        self.assertAlmostEqual(s["p90"], 90.1)
        self.assertEqual(stats.nearest_rank(v, 90), 90)

    def test_gini(self):
        self.assertAlmostEqual(stats.gini([5, 5, 5, 5]), 0.0)
        self.assertAlmostEqual(stats.gini([0, 0, 0, 10]), 0.75)
        self.assertAlmostEqual(stats.top_share([1] * 9 + [91], 0.1), 0.91)

    def test_retention_fit_recovers_power_law(self):
        a, b = stats.fit_power_retention([(1, 0.4), (7, 0.4 * 7 ** -0.6), (30, 0.4 * 30 ** -0.6)])
        self.assertAlmostEqual(a, 0.4, places=6)
        self.assertAlmostEqual(b, 0.6, places=6)

    def test_coupon_collector(self):
        n = 8
        exact = n * sum(1.0 / k for k in range(1, n + 1))
        self.assertAlmostEqual(expected_completion([1.0 / n] * n), exact, delta=exact * 0.01)
        probs = [0.5, 0.3, 0.15, 0.05]
        # inclusion-exclusion for unequal odds
        from itertools import combinations
        e = 0.0
        for k in range(1, 5):
            for combo in combinations(probs, k):
                e += (-1) ** (k + 1) / sum(combo)
        self.assertAlmostEqual(expected_completion(probs), e, delta=e * 0.01)
        sampled = sample_completion(probs, random.Random(1), 20000)
        self.assertAlmostEqual(sum(sampled) / len(sampled), e, delta=e * 0.03)


class EngineExactness(unittest.TestCase):
    def run_ref(self, profile, minutes=60):
        self.assertEqual(P.validate_profile(profile)[0], [])
        num.set_mode(P.detect_number_mode(profile))
        return reference_run(Economy(profile), minutes=minutes)

    def test_hand_computed_timeline(self):
        # 60/min. Buy tool (120) at t=2.0 -> 120/min. Gate costs 600 -> t = 2 + 600/120 = 7.0
        res, sim = self.run_ref(tiny())
        self.assertAlmostEqual(res["milestones"]["upgrade:tool"][0], 2.0, places=9)
        self.assertAlmostEqual(res["milestones"]["unlock:gate"][0], 7.0, places=9)
        self.assertAlmostEqual(res["milestones"]["first_reward"][0], 1 / 60.0, places=9)
        d = res["decisions"][0]
        self.assertAlmostEqual(d["gain"], 1.0)             # income doubles
        self.assertAlmostEqual(d["payback_minutes"], 2.0)  # 120 coins / (60 extra per minute)
        # conservation: earned = spent + balance
        self.assertAlmostEqual(res["earned"]["coins"], res["spent"]["coins"] + res["bal"]["coins"], places=6)
        self.assertAlmostEqual(res["earned"]["coins"], 120 + 58 * 120, places=6)

    def test_forced_wait_spans_checkpoints_and_ignores_voluntary_saving(self):
        # after the tool (t=2, 120/min) nothing is affordable until the gate: 3000/120 = 25 min,
        # crossing the 5- and 15-minute checkpoints. The forced wait must be the whole 25 minutes.
        p = tiny()
        p["unlocks"][0]["cost"] = 3000
        res, _ = self.run_ref(p, 60)
        gate = next(d for d in res["decisions"] if d["id"] == "gate")
        self.assertAlmostEqual(gate["t"], 27.0, places=6)
        self.assertAlmostEqual(gate["min_wait"], 25.0, places=6)
        # with a cheap filler always affordable, the same 25 minutes are voluntary saving, not a forced wait
        p["upgrades"].append({"id": "filler", "currency": "coins", "cost": 1, "requires": ["tool"],
                              "effects": [{"stat": "offline_cap_add", "value": 1}]})
        from econlib.progression import analyze_progression
        prog = analyze_progression(p, minutes=60)
        self.assertNotIn("PROGRESSION_CLIFF", {f["code"] for f in prog["findings"]})
        self.assertAlmostEqual(prog["measurements"]["first_purchase_from_income_alone"], 2.0)

    def test_additive_group_vs_multiplicative(self):
        ups = [{"id": "a", "currency": "coins", "cost": 1, "max_level": 1, "effects": [{"stat": "income_mult", "target": "work", "value": 2, "group": "g"}]},
               {"id": "b", "currency": "coins", "cost": 1, "max_level": 1, "effects": [{"stat": "income_mult", "target": "work", "value": 3, "group": "g"}]}]
        _, sim = self.run_ref(tiny(upgrades=ups, unlocks=[]), 5)
        self.assertAlmostEqual(sim.st.rate["coins"], 60 * (1 + 1 + 2))  # same group adds: 1 + (2-1) + (3-1)
        for u in ups:
            del u["effects"][0]["group"]
        _, sim = self.run_ref(tiny(upgrades=ups, unlocks=[]), 5)
        self.assertAlmostEqual(sim.st.rate["coins"], 60 * 6)  # separate groups multiply

    def test_currency_cap_blocks_and_never_mints(self):
        p = tiny()
        p["currencies"][0]["cap"] = 500
        res, sim = self.run_ref(p, 120)
        self.assertNotIn("unlock:gate", res["milestones"])  # 600 > cap 500
        self.assertLessEqual(sim.st.bal["coins"], 500)
        self.assertGreater(res["wasted"]["coins"], 0)

    def test_prestige_resets_and_grants(self):
        p = tiny(unlocks=[], prestige=[{"id": "rebirth", "currency": "coins", "cost": 1000, "max_count": 1,
                                        "resets": {"currencies": ["coins"], "upgrades": "all"},
                                        "effects": [{"stat": "income_mult", "target": "work", "value": 5}]}])
        res, sim = self.run_ref(p, 30)
        self.assertEqual(sim.st.lv["rebirth"], 1)
        self.assertIn("prestige:rebirth:1", res["milestones"])
        t = res["milestones"]["prestige:rebirth:1"][0]
        self.assertAlmostEqual(t, 2 + 1000 / 120.0, places=6)

    def test_session_scope_resets(self):
        p = tiny(unlocks=[])
        p["upgrades"][0]["scope"] = "session"
        num.set_mode("float")
        from econlib.engine import PlayerSim
        arch = {"id": "x", "session_minutes": 10, "sessions_per_day": 1, "daily_participation": 1.0, "efficiency": 1.0, "policy": "payback"}
        sim = PlayerSim(Economy(p), arch, random.Random(1), days=3)
        sim.run()
        self.assertNotIn("tool", sim.st.lv)  # lost at the end of every session
        self.assertGreaterEqual(sim.n_buys, 3)  # bought again each session

    def test_big_number_profile_runs_in_decimal(self):
        p = tiny(unlocks=[])
        p["upgrades"] = [{"id": "warp", "currency": "coins", "cost": {"type": "exponential", "base": 10, "growth": 1000},
                          "max_level": 200, "effects": [{"stat": "income_mult", "target": "work", "value": {"type": "exponential", "base": 1, "growth": 1500}}]}]
        self.assertEqual(P.detect_number_mode(p), "decimal")
        res, sim = self.run_ref(p, 120)
        self.assertFalse(res["truncated"])
        self.assertGreater(num.log10(sim.st.rate["coins"]), 308)  # beyond the float range
        self.assertEqual(sim.st.lv["warp"], 200)
        num.set_mode("float")


class Reproducibility(unittest.TestCase):
    def test_same_seed_same_result_any_worker_count(self):
        p = D.healthy_incremental()
        a = simulate_population(p, None, PLAYERS, n_players=240, days=5, seed=42, workers=1)
        b = simulate_population(p, None, PLAYERS, n_players=240, days=5, seed=42, workers=2)
        c = simulate_population(p, None, PLAYERS, n_players=240, days=5, seed=43, workers=1)
        for x in (a, b, c):
            x["config"].pop("workers")
        self.assertEqual(a["overall"], b["overall"])
        self.assertEqual(a["archetypes"], b["archetypes"])
        self.assertNotEqual(a["overall"]["milestones"], c["overall"]["milestones"])

    def test_allocation_is_proportional_and_deterministic(self):
        arch = [{"weight": 0.5}, {"weight": 0.3}, {"weight": 0.2}]
        al = allocate(arch, 10)
        self.assertEqual([al.count(i) for i in range(3)], [5, 3, 2])
        self.assertEqual(al, allocate(arch, 10))
        self.assertEqual(len(allocate(arch, 7)), 7)

    def test_distributions_are_reported(self):
        p = D.healthy_incremental()
        r = simulate_population(p, None, PLAYERS, n_players=100, days=7, seed=3, workers=1)
        m = r["overall"]["milestones"]["unlock:area_cavern"]["play_minutes"]
        for k in ("p10", "p25", "p50", "p75", "p90"):
            self.assertIn(k, m)
        self.assertLessEqual(m["p10"], m["p25"])
        self.assertLessEqual(m["p25"], m["p50"])
        self.assertLessEqual(m["p50"], m["p75"])
        self.assertLessEqual(m["p75"], m["p90"])
        self.assertIn("first_session", r["overall"]["checkpoints"])
        self.assertIn("day_1", r["overall"]["checkpoints"])
        self.assertIn("day_7", r["overall"]["checkpoints"])
        self.assertEqual(sum(g["n"] for g in r["archetypes"].values()), 100)
        import json
        clean = json.loads(json.dumps(r, default=P._json_default))
        self.assertEqual(validate(clean, P.load_schema("simulation_results.json")), [])

    def test_spending_is_labelled_as_assumption(self):
        p = D.healthy_incremental()
        c = D.load("healthy_incremental", "monetization_catalog.json")
        r = simulate_population(p, c, PLAYERS, n_players=100, days=5, seed=3, workers=1, archetype_ids=["frequent_purchaser", "free_to_play"])
        fp = r["archetypes"]["frequent_purchaser"]
        self.assertIn("ASSUMPTION", fp["spending_assumption"])
        self.assertGreater(fp["robux_total"], 0)
        self.assertEqual(r["archetypes"]["free_to_play"]["robux_total"], 0)
        off = simulate_population(p, c, PLAYERS, n_players=100, days=5, seed=3, workers=1, archetype_ids=["frequent_purchaser", "free_to_play"], spending=False)
        self.assertEqual(off["overall"]["robux_total"], 0)


class Schemas(unittest.TestCase):
    def test_bundled_examples_and_templates_validate(self):
        for folder in ("healthy_incremental", "broken_incremental", "healthy_competitive", "healthy_collection"):
            prof = D.load(folder, "economy_profile.json")
            cat = D.load(folder, "monetization_catalog.json") if os.path.exists(os.path.join(D.EX, folder, "monetization_catalog.json")) else None
            self.assertEqual(P.validate_profile(prof, cat)[0], [], folder)
        self.assertEqual(P.validate_profile(P.load_template("economy_profile.template.json"), P.load_template("monetization_catalog.template.json"))[0], [])
        P.load_players()

    def test_schema_errors_are_specific(self):
        p = tiny()
        p["meta"]["genre"] = "mmo"
        p["currencies"][0]["bogus"] = 1
        errs = P.validate_profile(p)[0]
        self.assertTrue(any("genre" in e for e in errs), errs)
        self.assertTrue(any("bogus" in e for e in errs), errs)

    def test_semantic_errors(self):
        p = tiny()
        p["upgrades"][0]["currency"] = "gold"
        p["unlocks"][0]["requires"] = ["nothing"]
        errs = P.validate_profile(p)[0]
        self.assertTrue(any("unknown currency 'gold'" in e for e in errs), errs)
        self.assertTrue(any("requires unknown id 'nothing'" in e for e in errs), errs)
        p = tiny()
        p["upgrades"][0]["requires"] = ["gate"]
        self.assertTrue(any("requirement cycle" in e for e in P.validate_profile(p)[0]))
        p = tiny()
        p["upgrades"].append(copy.deepcopy(p["upgrades"][0]))
        self.assertTrue(any("duplicate id" in e for e in P.validate_profile(p)[0]))
        p = tiny()
        p["upgrades"][0]["cost"] = {"type": "expr", "expr": "os.remove(n)"}
        self.assertTrue(any("cost" in e for e in P.validate_profile(p)[0]))

    def test_archetype_spending_requires_stated_assumption(self):
        bad = {"schema_version": "1.0", "archetypes": [{"id": "a", "spending": {"rules": [{"product": "x"}]}}]}
        path = os.path.join(os.path.dirname(__file__), "_tmp_players.json")
        P.write_json(path, bad)
        try:
            with self.assertRaises(P.ProfileError):
                P.load_players(path)
        finally:
            os.remove(path)

    def test_validator_keywords(self):
        s = {"type": "object", "required": ["a"], "additionalProperties": False,
             "properties": {"a": {"type": "integer", "minimum": 1}, "b": {"enum": ["x", "y"]}, "c": {"type": "array", "items": {"type": "string"}, "minItems": 1}}}
        self.assertEqual(validate({"a": 2, "b": "x", "c": ["k"]}, s), [])
        self.assertEqual(len(validate({"a": 0, "b": "z", "c": [], "d": 1}, s)), 4)
        self.assertEqual(len(validate({}, s)), 1)


if __name__ == "__main__":
    unittest.main()
