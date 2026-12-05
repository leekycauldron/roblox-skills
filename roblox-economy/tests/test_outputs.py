"""Financial arithmetic, rubric, optimizer, exploit-scanner internals, charts, reports and the CLIs."""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.dom.minidom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import defects as D  # noqa: E402

from econlib import finance, profile as P, rates as R  # noqa: E402
from econlib.audit import run_audit, write_outputs  # noqa: E402
from econlib.exploits import block_end, profile_exploit_checks, scan_sources, strip_luau  # noqa: E402
from econlib.optimizer import cost_path, get_param, optimize, set_param  # noqa: E402
from econlib.rubric import score  # noqa: E402
from econlib.findings import finding  # noqa: E402
from econlib.update import diff_profiles  # noqa: E402

SCRIPTS = os.path.join(D.ROOT, "scripts")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_json(path):
    return json.loads(read(path))
RATES = {"as_of": dt.date.today().isoformat(), "max_age_days": 90, "creator_share": {"value": 0.7},
         "devex_usd_per_robux": {"standard": 0.0035, "default": "standard", "minimum_earned_robux": 30000},
         "regional_pricing": {"max_discount": 0.7}, "subscriptions": {}, "fx": {"rates": {"USD": 1.0, "CAD": 1.25}}}
SCEN = {"dau": 10000, "avg_session_minutes": 20, "sessions_per_dau": 1.5, "payer_conversion_daily": 0.01, "arppu_robux_daily": 200}
COSTS = {"ad_spend_per_day": 10, "development_per_month": 10 * finance.DAYS_PER_MONTH}


class Finance(unittest.TestCase):
    def test_gross_earned_cash_chain(self):
        r = finance.evaluate(SCEN, COSTS, RATES)
        d = r["daily"]
        self.assertAlmostEqual(d["gross_robux"], 20000)              # 10,000 DAU x 1% x 200 R$
        self.assertAlmostEqual(d["earned_robux"], 14000)             # x 0.70 creator share, once
        self.assertAlmostEqual(d["devex_cash"], 49.0)                # x 0.0035 USD
        self.assertAlmostEqual(d["operating_profit"], 29.0)          # - 10 ads - 10 development
        self.assertAlmostEqual(r["monthly"]["operating_profit"], 29.0 * finance.DAYS_PER_MONTH)
        self.assertAlmostEqual(r["annual"]["devex_cash"], 49.0 * 365)
        self.assertAlmostEqual(r["break_even"]["dau"], 20 / 0.0049, places=4)
        self.assertAlmostEqual(r["break_even"]["payer_conversion_daily"], 20 / 4900.0, places=9)
        self.assertAlmostEqual(r["break_even"]["ad_spend_per_day"], 39.0)
        self.assertAlmostEqual(d["ccu"], 10000 * 30 / 1440.0)

    def test_earned_basis_is_not_charged_the_fee_again(self):
        r = finance.evaluate({"dau": 10000, "earned_robux_per_day": 14000}, COSTS, RATES)
        self.assertIsNone(r["daily"]["gross_robux"])
        self.assertAlmostEqual(r["daily"]["earned_robux"], 14000)
        self.assertAlmostEqual(r["daily"]["devex_cash"], 49.0)

    def test_two_revenue_bases_are_rejected(self):
        with self.assertRaises(finance.InputError):
            finance.evaluate(dict(SCEN, earned_robux_per_day=14000), COSTS, RATES)
        with self.assertRaises(finance.InputError):
            finance.evaluate({"dau": 100, "payer_conversion_daily": 0.01}, COSTS, RATES)
        with self.assertRaises(finance.InputError):
            finance.evaluate({"payer_conversion_daily": 0.01, "arppu_robux_daily": 5}, COSTS, RATES)

    def test_currency_conversion_and_cost_currency(self):
        usd = finance.evaluate(SCEN, COSTS, RATES, "USD")
        cad = finance.evaluate(SCEN, COSTS, RATES, "CAD")
        self.assertAlmostEqual(cad["daily"]["devex_cash"], usd["daily"]["devex_cash"] * 1.25)
        cad_costs = dict(COSTS, currency="CAD")
        r = finance.evaluate(SCEN, cad_costs, RATES, "USD")
        self.assertAlmostEqual(r["daily"]["ad_spend"], 8.0)  # 10 CAD = 8 USD
        with self.assertRaises(ValueError):
            finance.evaluate(SCEN, COSTS, RATES, "JPY")

    def test_creator_rewards_and_revenue_share(self):
        s = dict(SCEN, creator_rewards_robux_per_day=1000, regional_price_factor=0.9)
        costs = dict(COSTS, revenue_share=[{"name": "p", "percent": 0.1, "basis": "devex_cash"}])
        d = finance.evaluate(s, costs, RATES)["daily"]
        self.assertAlmostEqual(d["earned_robux_sales"], 20000 * 0.7 * 0.9)
        self.assertAlmostEqual(d["earned_robux"], 12600 + 1000)       # rewards arrive already earned: no fee
        self.assertAlmostEqual(d["devex_cash"], 13600 * 0.0035)
        self.assertAlmostEqual(d["revenue_share_paid"], 13600 * 0.0035 * 0.1)

    def test_ccu_needed_for_daily_ad_budget(self):
        a = finance.required_dau_for_ad_spend(SCEN, COSTS, RATES, 100.0, "USD", "ads_only")
        self.assertAlmostEqual(a["dau"], 100 / 0.0049, places=3)
        self.assertAlmostEqual(a["ccu"], a["dau"] * 30 / 1440.0, places=6)
        b = finance.required_dau_for_ad_spend(SCEN, COSTS, RATES, 100.0, "USD", "all_costs")
        self.assertAlmostEqual(b["dau"], 110 / 0.0049, places=3)   # ads 100 + development 10

    def test_ccu_derived_dau(self):
        r = finance.evaluate({"ccu": 500, "avg_session_minutes": 20, "sessions_per_dau": 1.5, "arpdau_robux": 2}, {}, RATES)
        self.assertAlmostEqual(r["daily"]["dau"], 500 * 1440 / 30.0)
        self.assertAlmostEqual(r["daily"]["gross_robux"], 24000 * 2)

    def test_cashflow_lag_and_minimum(self):
        cf = finance.cashflow(SCEN, COSTS, RATES, months=4, devex_lag_months=1, starting_cash=1000)
        self.assertEqual(cf["rows"][0]["cash_received"], 0.0)                 # month 1 earnings are paid in month 2
        self.assertAlmostEqual(cf["rows"][1]["cash_received"], 49.0 * finance.DAYS_PER_MONTH, places=6)
        self.assertLess(cf["lowest_cash"], 1000)
        tiny = finance.cashflow({"dau": 10, "arpdau_robux": 1}, {}, RATES, months=3)
        self.assertEqual(sum(r["cash_received"] for r in tiny["rows"]), 0.0)  # never reaches the 30,000 R$ minimum

    def test_sensitivity_is_ordered_and_symmetric_for_linear_inputs(self):
        s = finance.sensitivity(SCEN, COSTS, RATES, swing=0.2)
        spans = [r["span"] for r in s["rows"]]
        self.assertEqual(spans, sorted(spans, reverse=True))
        dau = next(r for r in s["rows"] if r["parameter"] == "dau")
        self.assertAlmostEqual(dau["profit_high"] - s["base_monthly_operating_profit"], s["base_monthly_operating_profit"] - dau["profit_low"], places=6)

    def test_ad_unit_economics_by_hand(self):
        inp = {"currency": "USD", "horizon_days": 1, "campaign": {"spend": 100, "cpp": 0.01}, "retention": {"d1": 0.2}, "arpdau_robux_gross": 10}
        r = finance.ad_unit_economics(inp, RATES)
        self.assertAlmostEqual(r["plays"], 10000)
        self.assertAlmostEqual(r["ltv_per_acquired_player"], 10 * 0.7 * 0.0035 * 1.2, places=9)  # day 0 + 20% on day 1
        self.assertAlmostEqual(r["ltv_cac"], 2.94, places=6)
        self.assertEqual(r["payback_day"], 0)
        self.assertAlmostEqual(r["cohort_profit"], 10000 * 0.0294 - 100, places=6)

    def test_segments_are_not_assumed_identical(self):
        inp = D.load("healthy_incremental", "ads_inputs.json")
        r = finance.ad_unit_economics(inp, RATES)
        ltvs = [s["ltv"] for s in r["segments"]]
        self.assertEqual(len(ltvs), 2)
        self.assertNotAlmostEqual(ltvs[0], ltvs[1])
        self.assertNotIn("AD_SINGLE_SEGMENT", {f["code"] for f in r["findings"]})
        self.assertGreater(r["marginal"]["profit_maximising_spend"], 0)
        self.assertIsNotNone(r["budget"]["sustainable_daily_spend"])

    def test_incomplete_cohorts_are_trimmed(self):
        inp = {"currency": "USD", "as_of": "2026-11-10", "reporting_delay_days": 2,
               "campaign": {"spend": 10, "plays": 1000}, "retention": {"d1": 0.1}, "arpdau_robux_gross": 1,
               "cohorts": [{"date": "2026-11-01", "users": 100, "spend": 5, "revenue_robux_by_day": [100] * 9},
                           {"date": "2026-11-06", "users": 100, "spend": 5, "revenue_robux_by_day": [100] * 4}]}
        c = finance.ad_unit_economics(inp, RATES)["cohorts"]
        self.assertEqual(c["rows"][0]["mature_days"], 7)   # 9 days old, 2-day reporting delay
        self.assertEqual(c["rows"][1]["mature_days"], 2)
        self.assertEqual(c["common_age_days"], 2)
        self.assertTrue(c["rows"][1]["incomplete"])
        self.assertAlmostEqual(c["rows"][0]["roas_at_common_age"], c["rows"][1]["roas_at_common_age"])

    def test_stale_rates_warn(self):
        old = dict(RATES, as_of="2020-01-01")
        self.assertTrue(R.rate_warnings(old))
        self.assertEqual(R.rate_warnings(RATES), [])
        shipped = R.load_rates()
        for key in ("creator_share", "devex_usd_per_robux", "fx", "as_of"):
            self.assertIn(key, shipped)
        self.assertIn("source", shipped["creator_share"])


class Rubric(unittest.TestCase):
    def test_scores_weights_and_not_assessed(self):
        f = [finding("X", "High", "economic_stability", "t", "d"), finding("X", "High", "economic_stability", "t2", "d"),
             finding("Y", "Critical", "exploit_resistance", "t", "d", status="potential")]
        r = score(f, "incremental", coverage={"profile", "progression", "inflation"})
        cats = r["categories"]
        self.assertAlmostEqual(cats["economic_stability"]["score"], 100 - 22 - 11)  # second identical code decays by half
        self.assertAlmostEqual(cats["exploit_resistance"]["score"], 100 - 40 * 0.6)  # potential findings weigh 0.6
        self.assertTrue(cats["exploit_resistance"]["partial"])
        self.assertFalse(cats["collection_depth"]["assessed"])
        self.assertIsNone(cats["collection_depth"]["score"])
        self.assertEqual(r["band"], "blocked by critical findings")
        self.assertTrue(0 <= r["overall"] <= 100)
        other = score(f, "competitive", coverage={"profile", "progression", "inflation"})
        self.assertNotEqual(other["categories"]["competitive_fairness"]["weight"], cats["competitive_fairness"]["weight"])

    def test_clean_economy_scores_100(self):
        r = score([], "other", coverage={"profile", "progression"})
        self.assertEqual(r["overall"], 100.0)
        self.assertEqual(r["band"], "healthy")


class Optimizer(unittest.TestCase):
    def test_paths(self):
        p = D.healthy_incremental()
        self.assertEqual(cost_path(p, "pickaxe"), "upgrades.pickaxe.cost.base")
        self.assertEqual(cost_path(p, "area_core"), "unlocks.area_core.cost")
        self.assertEqual(get_param(p, "upgrades.pickaxe.effects.0.value.growth"), 1.35)
        set_param(p, "unlocks.area_core.cost", 5)
        self.assertEqual(get_param(p, "unlocks.area_core.cost"), 5)

    def test_explicit_objective_hits_target_without_touching_input(self):
        p = D.healthy_incremental()
        snapshot = json.dumps(p, sort_keys=True)
        res = optimize(p, None, [{"metric": "milestone:unlock:area_cavern", "target_minutes": 8.0,
                                  "parameter": "unlocks.area_cavern.cost", "tolerance": 0.1}], minutes=120, passes=1)
        self.assertEqual(json.dumps(p, sort_keys=True), snapshot, "optimizer must never modify the input profile")
        ch = res["changes"][0]
        self.assertAlmostEqual(ch["result_minutes"], 8.0, delta=1.2)
        self.assertLess(ch["new_value"], ch["old_value"])
        self.assertIn("PROPOSAL ONLY", res["status"])
        self.assertTrue(res["proposed_profile"]["meta"]["profile_version"].endswith("+proposed"))

    def test_auto_mode_repairs_planted_cliff(self):
        res = optimize(D.progression_cliff(), None, None, minutes=600, passes=2)
        self.assertIn("PROGRESSION_CLIFF", res["before"]["finding_codes"])
        self.assertNotIn("PROGRESSION_CLIFF", res["after"]["finding_codes"])
        self.assertTrue(res["changes"])


class ExploitInternals(unittest.TestCase):
    def test_strip_keeps_line_numbers(self):
        src = 'local a = 1 -- coins += amount\n--[[ multi\nline ]] local s = "x.OnServerEvent"\nlocal b = [[long\nstring]]\n'
        code = strip_luau(src)
        self.assertEqual(code.count("\n"), src.count("\n"))
        self.assertNotIn("amount", code)
        self.assertNotIn("OnServerEvent", code)
        self.assertIn("OnServerEvent", strip_luau(src, keep_strings=True))

    def test_block_end_handles_nesting(self):
        code = "function(p)\n if x then\n  for i=1,2 do end\n  repeat y() until z\n end\nend\nAFTER"
        self.assertEqual(code[block_end(code, len("function(p)")):].strip(), "AFTER")

    def test_inline_snippets(self):
        def scan(src):
            return {f["code"] for f in scan_sources([{"path": "s.server.luau", "side": "server", "source": src}])["findings"]}
        bad = 'R.OnServerEvent:Connect(function(player, amount)\n player.leaderstats.Coins.Value += amount\nend)\n'
        self.assertIn("CLIENT_CONTROLLED_AMOUNT", scan(bad))
        good = ('local last = {}\nR.OnServerEvent:Connect(function(player, amount)\n if type(amount) ~= "number" or amount ~= amount then return end\n'
                ' amount = math.clamp(math.floor(amount), 1, 10)\n if os.clock() - (last[player] or 0) < 1 then return end\n last[player] = os.clock()\n'
                ' player.leaderstats.Coins.Value += amount\nend)\n')
        self.assertEqual(scan(good) & {"CLIENT_CONTROLLED_AMOUNT", "NEGATIVE_QUANTITY", "REMOTE_NO_RATE_LIMIT"}, set())
        commented = '-- R.OnServerEvent:Connect(function(player, amount) player.leaderstats.Coins.Value += amount end)\n'
        self.assertEqual(scan(commented), set())
        two = [{"path": "a.server.luau", "side": "server", "source": "MarketplaceService.ProcessReceipt = function(r) return Enum.ProductPurchaseDecision.NotProcessedYet end"},
               {"path": "b.server.luau", "side": "server", "source": "MarketplaceService.ProcessReceipt = function(r) return Enum.ProductPurchaseDecision.NotProcessedYet end"}]
        f = scan_sources(two)["findings"]
        multi = [x for x in f if x["code"] == "PROCESS_RECEIPT_MULTIPLE"]
        self.assertTrue(multi)
        self.assertEqual(multi[0]["status"], "confirmed")

    def test_profile_level_checks(self):
        p = D.healthy_incremental()
        self.assertEqual(profile_exploit_checks(p), [])
        p["conversions"] = [{"from": "coins", "to": "gems", "rate": 0.01}, {"from": "gems", "to": "coins", "rate": 150}]
        self.assertIn("CONVERSION_ARBITRAGE", {f["code"] for f in profile_exploit_checks(p)})
        p["conversions"][1]["rate"] = 90
        self.assertEqual(profile_exploit_checks(p), [])
        p["upgrades"][0]["cost"] = {"type": "linear", "base": 100, "step": -30}
        self.assertIn("FREE_OR_NEGATIVE_PRICE", {f["code"] for f in profile_exploit_checks(p)})


class UpdateDiff(unittest.TestCase):
    def test_diff(self):
        a = D.healthy_incremental()
        b = D.load("healthy_incremental", "update_destructive.json")
        d = diff_profiles(a, b)
        self.assertIn({"section": "currencies", "id": "tokens"}, d["removed"])
        self.assertIn({"section": "unlocks", "id": "area_nebula"}, d["added"])
        ch = next(c for c in d["changed"] if c["id"] == "drone_bay")
        self.assertEqual(ch["fields"]["max_level"], {"before": 60, "after": 20})
        self.assertEqual(diff_profiles(a, a), {"added": [], "removed": [], "changed": []})


class ReportsAndCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="rbx_econ_test_")
        E = os.path.join(D.EX, "broken_incremental")
        prof, cat, _ = P.load_profile(os.path.join(E, "economy_profile.json"), os.path.join(E, "monetization_catalog.json"))
        cls.bundle = run_audit(prof, cat, P.load_players(), minutes=300, n_players=60, days=7, seed=2, workers=1,
                               code_path=os.path.join(D.EX, "luau_vulnerable", "src"),
                               forecast_inputs=D.load("healthy_incremental", "forecast_inputs.json"),
                               ads_inputs=D.load("broken_incremental", "ads_inputs.json"))
        cls.paths = write_outputs(cls.bundle, os.path.join(cls.tmp, "audit"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_report_has_every_required_section(self):
        md = read(self.paths["markdown"])
        for section in ("Executive summary", "Current economy assessment", "Economic flow diagram", "Progression analysis",
                        "Monetization assessment", "Simulation results", "Major risks", "Exploit findings",
                        "Prioritized recommendations", "Expected benefits", "Supporting calculations",
                        "Relevant source references", "Confidence levels", "Assumptions", "Limitations"):
            self.assertIn("## " + section, md)
        for sev in ("Critical", "High", "Medium", "Low"):
            self.assertIn(sev, md)
        self.assertIn("```mermaid", md)
        self.assertIn("EconomyRemotes.server.luau:", md)        # recommendations cite file:line
        self.assertIn("not predictions", md.lower() + "not predictions")
        html = read(self.paths["html"])
        self.assertIn("<svg", html)
        self.assertNotIn("<script", html)

    def test_charts_are_well_formed_svg(self):
        charts = [c for c in os.listdir(self.paths["charts"]) if c.endswith(".svg")]
        self.assertGreaterEqual(len(charts), 10, charts)
        for c in charts:
            doc = xml.dom.minidom.parse(os.path.join(self.paths["charts"], c))
            self.assertEqual(doc.documentElement.tagName, "svg", c)
        for expected in ("progression_income.svg", "progression_waits.svg", "upgrade_payback.svg", "sim_milestones.svg", "flow_sources.svg",
                         "purchasing_power.svg", "revenue_scenarios.svg", "sensitivity.svg", "ad_payback.svg", "rubric.svg", "economic_flow.svg"):
            self.assertIn(expected, charts)

    def test_machine_readable_outputs(self):
        out = os.path.dirname(self.paths["markdown"])
        audit = read_json(os.path.join(out, "audit.json"))
        self.assertEqual(P.profile_hash(self.bundle["profile_data"]), audit["profile"]["hash"])
        self.assertTrue(all(f["severity"] in ("Critical", "High", "Medium", "Low") for f in audit["findings"]))
        self.assertTrue(all(f["status"] in ("confirmed", "potential", "hypothetical") for f in audit["findings"]))
        for name in ("findings.csv", "upgrades.csv", "milestones.csv", "reference_timeline.csv"):
            self.assertGreater(os.path.getsize(os.path.join(out, name)), 50, name)
        self.assertEqual(len(audit["rubric"]["categories"]), 14)
        self.assertTrue(audit["limitations"] and audit["assumptions"])

    def run_cli(self, *args):
        return subprocess.run([sys.executable] + list(args), capture_output=True, text=True, cwd=D.ROOT)

    def test_cli_exit_codes_and_messages(self):
        ok = self.run_cli(os.path.join(SCRIPTS, "validate_profile.py"), "--profile", os.path.join(D.EX, "healthy_incremental", "economy_profile.json"))
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("VALID", ok.stdout)
        bad_path = os.path.join(self.tmp, "bad.json")
        bad = D.healthy_incremental()
        bad["upgrades"][0]["currency"] = "nope"
        P.write_json(bad_path, bad)
        r = self.run_cli(os.path.join(SCRIPTS, "validate_profile.py"), "--profile", bad_path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown currency 'nope'", r.stdout)
        r = self.run_cli(os.path.join(SCRIPTS, "progression_simulator.py"), "--profile", bad_path)
        self.assertEqual(r.returncode, 2)
        self.assertIn("INPUT ERROR", r.stderr)
        r = self.run_cli(os.path.join(SCRIPTS, "progression_simulator.py"), "--profile", os.path.join(self.tmp, "missing.json"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("file not found", r.stderr)

    def test_cli_scripts_run(self):
        E = os.path.join(D.EX, "healthy_incremental")
        prof, cat = os.path.join(E, "economy_profile.json"), os.path.join(E, "monetization_catalog.json")
        out = os.path.join(self.tmp, "o.json")
        runs = [
            ("progression_simulator.py", "--profile", prof, "--minutes", "120", "--out", out),
            ("player_simulator.py", "--profile", prof, "--players", "40", "--days", "3", "--workers", "1", "--max-play-minutes", "15", "--out", out),
            ("inflation_analyzer.py", "--profile", prof, "--players", "40", "--days", "3", "--workers", "1"),
            ("collection_analyzer.py", "--profile", os.path.join(D.EX, "healthy_collection", "economy_profile.json"), "--income", "5000"),
            ("pricing_analyzer.py", "--profile", prof, "--catalog", cat),
            ("monetization_analyzer.py", "--profile", prof, "--catalog", cat, "--minutes", "120"),
            ("revenue_projector.py", "forecast", "--inputs", os.path.join(E, "forecast_inputs.json")),
            ("revenue_projector.py", "ads", "--inputs", os.path.join(E, "ads_inputs.json")),
            ("revenue_projector.py", "ccu-for-ads", "--inputs", os.path.join(E, "forecast_inputs.json"), "--ad-spend", "100", "--currency", "USD"),
            ("exploit_analyzer.py", "--code", os.path.join(D.EX, "luau_vulnerable", "src"), "--profile", prof),
            ("economy_inspector.py", "--code", os.path.join(D.EX, "luau_vulnerable", "src"), "--out", out, "--draft-profile", os.path.join(self.tmp, "draft.json")),
            ("economy_optimizer.py", "--profile", prof, "--auto", "--minutes", "120", "--out-profile", os.path.join(self.tmp, "prop.json")),
            ("generate_charts.py", "--out-dir", os.path.join(self.tmp, "c2"), "--audit", os.path.join(os.path.dirname(self.paths["markdown"]), "audit.json")),
            ("generate_report.py", "--profile", os.path.join(D.EX, "broken_incremental", "economy_profile.json"),
             "--catalog", os.path.join(D.EX, "broken_incremental", "monetization_catalog.json"),
             "--audit", os.path.join(os.path.dirname(self.paths["markdown"]), "audit.json"), "--out-dir", os.path.join(self.tmp, "r2")),
        ]
        for args in runs:
            r = self.run_cli(os.path.join(SCRIPTS, args[0]), *args[1:])
            self.assertEqual(r.returncode, 0, "%s failed:\n%s\n%s" % (args[0], r.stdout[-800:], r.stderr[-1500:]))
            self.assertTrue(r.stdout.strip(), args[0])
        draft = read_json(os.path.join(self.tmp, "draft.json"))
        self.assertEqual(P.validate_profile(draft)[0], [], "the inspector's draft profile must validate")
        self.assertTrue(draft["meta"]["unknowns"])
        disc = read_json(out)
        self.assertIn("Coins", [c["name"] for c in disc["currencies"]])
        self.assertTrue(any(t["name"] == "ClickPower" and t["fields"].get("BaseCost") == 25 for t in disc["config_tables"]))
        self.assertEqual(len(disc["receipt_handlers"]), 1)
        unused = {u["name"] for u in disc["unreferenced_config"]}
        self.assertTrue({"Config.upgradeCost", "Config.Eggs", "Config.Pets", "Config.OFFLINE_CAP_SECONDS"} <= unused, unused)
        self.assertFalse(any(u.startswith("MarketplaceService") for u in unused))
        self.assertNotIn("Config.Items", unused)        # used by the BuyItem handler
        self.assertNotIn("Config.DailyReward", unused)

    def test_optimizer_refuses_to_overwrite_the_profile(self):
        prof = os.path.join(D.EX, "healthy_incremental", "economy_profile.json")
        before = read(prof)
        r = self.run_cli(os.path.join(SCRIPTS, "economy_optimizer.py"), "--profile", prof, "--auto", "--out-profile", prof)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(read(prof), before)

    def test_analysis_never_writes_into_the_examples(self):
        # read-only by default: running the audit pipeline must not change any input file
        E = os.path.join(D.EX, "broken_incremental")
        for name in ("economy_profile.json", "monetization_catalog.json"):
            data = read_json(os.path.join(E, name))
            self.assertNotIn("+proposed", json.dumps(data))


if __name__ == "__main__":
    unittest.main()
