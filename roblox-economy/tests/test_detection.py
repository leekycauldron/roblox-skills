"""Every planted defect must be detected, and the healthy controls must stay clean."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import defects as D  # noqa: E402  (also puts scripts/ on sys.path)

from econlib import profile as P  # noqa: E402
from econlib.collect import analyze_collection  # noqa: E402
from econlib.exploits import load_sources, profile_exploit_checks, scan_sources  # noqa: E402
from econlib.finance import ad_unit_economics  # noqa: E402
from econlib.flows import analyze_flows  # noqa: E402
from econlib.monetize import monetization_analysis, pricing_analysis  # noqa: E402
from econlib.progression import analyze_progression  # noqa: E402
from econlib.runner import simulate_population  # noqa: E402
from econlib.update import analyze_update  # noqa: E402

PLAYERS = P.load_players()
EX = D.EX


def codes(findings, min_sev=None):
    rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    return {f["code"] for f in findings if min_sev is None or rank[f["severity"]] <= rank[min_sev]}


def valid(profile, catalog=None):
    errors, _ = P.validate_profile(profile, catalog)
    return errors


def flows_for(profile, catalog=None, n=80, days=14):
    sim = simulate_population(profile, catalog, PLAYERS, n_players=n, days=days, seed=11, workers=1)
    return analyze_flows(profile, sim, catalog), sim


class HealthyControls(unittest.TestCase):
    """False-positive checks: none of the planted-defect codes may appear on the controls."""

    DEFECT_CODES = {
        "UPGRADE_NEVER_OPTIMAL", "UPGRADE_OVERPOWERED", "PROGRESSION_CLIFF", "DOMINANT_STRATEGY", "UNBOUNDED_COMPOUNDING",
        "RUNAWAY_PROGRESSION", "INSUFFICIENT_SINKS", "LATE_GAME_SATURATION", "OFFLINE_EXCESSIVE", "OFFLINE_UNCAPPED",
        "UNREACHABLE_NO_INCOME", "UNREACHABLE_IN_PRACTICE", "CURRENCY_NO_SOURCE", "DEAD_CURRENCY", "DEAD_END",
        "ONBOARD_SLOW_FIRST_PURCHASE", "SIMULATION_TRUNCATED",
    }

    def test_incremental_progression_clean(self):
        p = D.healthy_incremental()
        self.assertEqual(valid(p), [])
        res = analyze_progression(p, minutes=600)
        self.assertEqual(codes(res["findings"]) & self.DEFECT_CODES, set())
        self.assertEqual(codes(res["findings"], "High"), set(), "healthy control raised Critical/High progression findings")

    def test_incremental_flows_clean(self):
        p = D.healthy_incremental()
        res, sim = flows_for(p, n=120, days=30)
        self.assertEqual(codes(res["findings"]) & self.DEFECT_CODES, set())
        self.assertEqual(codes(res["findings"], "High"), set())
        self.assertEqual(sim["overall"]["stalled_share"], 0.0)

    def test_incremental_monetization_clean(self):
        p = D.healthy_incremental()
        c = D.load("healthy_incremental", "monetization_catalog.json")
        self.assertEqual(valid(p, c), [])
        f = pricing_analysis(p, c)["findings"] + monetization_analysis(p, c, minutes=600)["findings"]
        self.assertEqual(codes(f, "High"), set())
        self.assertFalse(codes(f) & {"PAY_TO_WIN_DIRECT", "DECEPTIVE_DISCOUNT", "FAKE_SCARCITY", "PAID_RANDOM_ODDS_UNDISCLOSED",
                                     "BUNDLE_NO_SAVING", "PACK_VALUE_INVERTED", "PAID_MULTIPLIER_STACKING", "PAY_TO_PROGRESS_STRONG"})

    def test_competitive_clean(self):
        p, c = D.healthy_competitive()
        self.assertEqual(valid(p, c), [])
        mon = monetization_analysis(p, c, minutes=600)
        fair = [f for f in mon["findings"] if f["category"] == "competitive_fairness"]
        self.assertEqual(fair, [], "healthy competitive control raised fairness findings: %s" % [f["code"] for f in fair])
        self.assertEqual(codes(analyze_progression(p, c, minutes=600)["findings"], "High"), set())

    def test_collection_clean(self):
        p = D.healthy_collection()
        self.assertEqual(valid(p), [])
        res = analyze_collection(p, seed=3)
        self.assertEqual(res["findings"], [], [f["code"] for f in res["findings"]])
        self.assertEqual(codes(analyze_progression(p, minutes=600)["findings"], "High"), set())

    def test_secure_code_clean(self):
        res = scan_sources(load_sources(os.path.join(EX, "luau_secure", "src")))
        self.assertEqual(res["findings"], [], [(f["code"], f["location"]) for f in res["findings"]])
        self.assertGreaterEqual(len(res["handlers"]), 4)

    def test_profitable_ads_clean(self):
        res = ad_unit_economics(D.load("healthy_incremental", "ads_inputs.json"))
        self.assertGreater(res["ltv_cac"], 1.5)
        self.assertFalse(codes(res["findings"]) & {"AD_UNPROFITABLE", "AD_MARGINAL"})

    def test_benign_update_clean(self):
        before = D.healthy_incremental()
        after = D.load("healthy_incremental", "update_benign.json")
        res = analyze_update(before, after, players=PLAYERS, n_players=60, days=7, veteran_days=7, seed=5, workers=1, minutes=480)
        self.assertEqual(res["requires_approval"], [])
        self.assertFalse(codes(res["findings"]) & {"DESTRUCTIVE_MIGRATION", "CONTENT_REMOVED", "LEVEL_CAP_LOWERED", "PURCHASED_BENEFIT_CHANGED",
                                                   "UPDATE_PROGRESSION_SKIP", "UPDATE_INVALIDATES_INVESTMENT"})
        self.assertEqual(codes(res["findings"], "High"), set())


class PlantedDefects(unittest.TestCase):
    def test_01_excessively_expensive_upgrade(self):
        p = D.expensive_upgrade()
        self.assertEqual(valid(p), [])
        res = analyze_progression(p, minutes=600)
        hit = [f for f in res["findings"] if f["code"] == "UPGRADE_NEVER_OPTIMAL"]
        self.assertTrue(hit, codes(res["findings"]))
        self.assertIn("platinum_drill", hit[0]["location"])
        row = next(u for u in res["upgrades"] if u["id"] == "platinum_drill")
        self.assertEqual(row["levels_bought"], 0)

    def test_02_overpowered_income_multiplier(self):
        res = analyze_progression(D.overpowered_multiplier(), minutes=600)
        hit = [f for f in res["findings"] if f["code"] == "UPGRADE_OVERPOWERED"]
        self.assertTrue(hit, codes(res["findings"]))
        self.assertIn("mega_boost", hit[0]["location"])
        self.assertGreaterEqual(hit[0]["evidence"]["gain"], 3.0)

    def test_03_progression_cliff(self):
        res = analyze_progression(D.progression_cliff(), minutes=600)
        hit = [f for f in res["findings"] if f["code"] == "PROGRESSION_CLIFF"]
        self.assertTrue(hit, codes(res["findings"]))
        self.assertGreater(hit[0]["evidence"]["wait_minutes"], hit[0]["evidence"]["allowed_minutes"])
        stage = {s["id"]: s["reached_minute"] for s in res["stages"]}
        self.assertIsNone(stage["area_core"], "the overpriced area should not be reached in the horizon")
        control = {s["id"]: s["reached_minute"] for s in analyze_progression(D.healthy_incremental(), minutes=600)["stages"]}
        self.assertIsNotNone(control["area_core"])

    def test_04_dominant_purchase_strategy(self):
        p = D.dominant_strategy()
        res = analyze_progression(p, minutes=240)
        c = codes(res["findings"])
        self.assertIn("DOMINANT_STRATEGY", c, c)
        dom = next(f for f in res["findings"] if f["code"] == "DOMINANT_STRATEGY")
        self.assertIn("overclock", dom["location"])
        flows, _ = flows_for(p, n=40, days=3)
        self.assertIn("UNBOUNDED_COMPOUNDING", codes(flows["findings"]))

    def test_05_currency_duplication_bug(self):
        res = scan_sources(load_sources(os.path.join(EX, "luau_vulnerable", "src")))
        dup = [f for f in res["findings"] if f["code"] == "CLIENT_CONTROLLED_AMOUNT"]
        self.assertTrue(any("AddCoins" in f["title"] for f in dup), [f["title"] for f in dup])
        self.assertTrue(all(f["status"] == "potential" for f in dup), "static findings must not be reported as confirmed")
        c = codes(res["findings"])
        for expected in ("NEGATIVE_QUANTITY", "CLIENT_SUPPLIED_PRICE", "CLIENT_SUPPLIED_TIME", "REWARD_CLAIM_REPEATABLE", "ADMIN_REMOTE_UNAUTHORIZED",
                         "RECEIPT_NOT_IDEMPOTENT", "GRANT_IN_PROMPT_FINISHED", "DATASTORE_SETASYNC_ONLY", "PASS_CHECK_CLIENT_ONLY"):
            self.assertIn(expected, c)
        self.assertTrue(all(":" in f["location"] for f in dup), "code findings need file:line locations")
        self.assertIn("PURCHASE_GRANTED_TWICE", c)
        loss = next(f for f in res["findings"] if f["code"] == "DATA_LOSS_ON_FAILED_LOAD")
        self.assertTrue(loss["location"].endswith(":10"), loss["location"])   # the GetAsync line, not the GetDataStore line
        throttle = [f for f in res["findings"] if f["code"] == "REMOTE_NO_RATE_LIMIT"]
        self.assertEqual(len(throttle), 1, "unthrottled remotes are reported once per file, not once per remote")
        self.assertGreaterEqual(len(throttle[0]["evidence"]["remotes"]), 5)

    def test_06_insufficient_currency_sink(self):
        p = D.insufficient_sink()
        self.assertEqual(valid(p), [])
        res, _ = flows_for(p, n=80, days=14)
        c = codes(res["findings"])
        self.assertTrue(c & {"INSUFFICIENT_SINKS", "LATE_GAME_SATURATION"}, c)

    def test_07_excessive_offline_income(self):
        res, _ = flows_for(D.excessive_offline(), n=80, days=14)
        c = codes(res["findings"])
        self.assertIn("OFFLINE_EXCESSIVE", c, c)
        self.assertGreater(res["offline"]["offline_to_online_ratio"], 1.0)

    def test_08_unreachable_unlock(self):
        p = D.unreachable_unlock()
        res = analyze_progression(p, minutes=600)
        hit = [f for f in res["findings"] if f["code"] == "UNREACHABLE_NO_INCOME"]
        self.assertTrue(hit, codes(res["findings"]))
        self.assertIn("secret_lab", hit[0]["location"])
        self.assertEqual(hit[0]["severity"], "Critical")
        flows, _ = flows_for(p, n=40, days=5)
        self.assertIn("CURRENCY_NO_SOURCE", codes(flows["findings"]))

    def test_09_unfair_paid_competitive_advantage(self):
        p, c = D.paid_competitive_advantage()
        self.assertEqual(valid(p, c), [])
        res = monetization_analysis(p, c, minutes=300)
        cs = codes(res["findings"])
        self.assertIn("PAY_TO_WIN_DIRECT", cs, cs)
        self.assertIn("PAID_EXCLUSIVE_STRONGEST", cs, cs)
        p2w = next(f for f in res["findings"] if f["code"] == "PAY_TO_WIN_DIRECT")
        self.assertEqual(p2w["severity"], "Critical")

    def test_10_invalid_rarity_distribution(self):
        res = analyze_collection(D.invalid_rarity(), seed=3)
        c = codes(res["findings"])
        self.assertIn("RARITY_ODDS_DO_NOT_SUM", c, c)
        self.assertIn("RARITY_ORDER_INVERTED", c, c)

    def test_10b_percent_like_weights_and_unrecorded_disclosure(self):
        p = D.healthy_collection()
        g = p["collectibles"]["gachas"][0]
        g["pool"] = [{"item": "pup", "weight": 60}, {"item": "fox", "weight": 30}, {"item": "phoenix", "weight": 5}]
        g["robux_priced"] = True
        del g["odds_disclosed"]
        del g["pity"]
        res = analyze_collection(p, seed=3)
        c = codes(res["findings"])
        self.assertIn("RARITY_ODDS_DO_NOT_SUM", c, c)
        und = next(f for f in res["findings"] if f["code"] == "PAID_RANDOM_ODDS_UNDISCLOSED")
        self.assertEqual((und["status"], und["severity"]), ("potential", "High"))   # not recorded is not the same as known-undisclosed
        g["odds_disclosed"] = False
        und = next(f for f in analyze_collection(p, seed=3)["findings"] if f["code"] == "PAID_RANDOM_ODDS_UNDISCLOSED")
        self.assertEqual((und["status"], und["severity"]), ("confirmed", "Critical"))

    def test_11_unprofitable_advertising_campaign(self):
        res = ad_unit_economics(D.unprofitable_ads())
        self.assertIn("AD_UNPROFITABLE", codes(res["findings"]))
        self.assertLess(res["ltv_cac"], 1.0)
        self.assertLess(res["cohort_profit"], 0)
        self.assertIsNone(res["payback_day"])

    def test_12_destructive_content_update(self):
        before, after = D.destructive_update()
        res = analyze_update(before, after, players=PLAYERS, n_players=60, days=7, veteran_days=10, seed=5, workers=1, minutes=480)
        c = codes(res["findings"])
        self.assertIn("LEVEL_CAP_LOWERED", c, c)
        self.assertTrue(c & {"DESTRUCTIVE_MIGRATION", "CONTENT_REMOVED"}, c)
        self.assertTrue(res["requires_approval"], "destructive changes must be listed for explicit approval")
        self.assertIn("UPDATE_PROGRESSION_SKIP", c, c)
        removed = {r["id"] for r in res["diff"]["removed"]}
        self.assertTrue({"tokens", "token_forge"} <= removed)

    def test_broken_example_catalog(self):
        p = D.load("broken_incremental", "economy_profile.json")
        c = D.load("broken_incremental", "monetization_catalog.json")
        f = pricing_analysis(p, c)["findings"] + monetization_analysis(p, c, minutes=300)["findings"] + profile_exploit_checks(p, c)
        cs = codes(f)
        for expected in ("DECEPTIVE_DISCOUNT", "FAKE_SCARCITY", "PAID_RANDOM_ODDS_UNDISCLOSED", "BUNDLE_NO_SAVING", "PACK_VALUE_INVERTED",
                         "PAID_MULTIPLIER_STACKING", "PRICE_UNVERIFIED", "PURCHASE_INTERRUPTIONS", "MULTIPLIER_STACKING_UNBOUNDED"):
            self.assertIn(expected, cs)


if __name__ == "__main__":
    unittest.main()
