"""Tests: experiment design/evaluation, event catalog, opportunity scoring, portfolio, API clients, CLIs."""
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import analyze_experiments  # noqa: E402
import analyze_portfolio  # noqa: E402
import competitor_snapshot  # noqa: E402
import fetch_roblox_analytics  # noqa: E402
import score_opportunities  # noqa: E402
import synthetic  # noqa: E402
import validate_event_catalog  # noqa: E402
from ralib import assignment  # noqa: E402
from ralib.io import DataError, load_json  # noqa: E402
from ralib.schema import SCHEMA_DIR, validate  # noqa: E402


class ExperimentTests(unittest.TestCase):
    def test_design_sample_size_and_duration(self):
        spec, _ = synthetic.experiment_rows("significant")
        self.assertEqual(validate(spec, load_json(SCHEMA_DIR / "experiment_schema.json")), [])
        d = analyze_experiments.design(spec)
        self.assertTrue(3600 <= d["required_users_per_arm"] <= 3900, d["required_users_per_arm"])  # 30% -> 33%
        self.assertEqual(d["planned_duration_days"], 14)  # 7.5k users at 1,200/day = 7 days, raised to the 14-day minimum
        spec["expected_daily_eligible_users"] = 100
        d = analyze_experiments.design(spec)
        self.assertTrue(any("beyond the 42-day cap" in w for w in d["warnings"]))
        self.assertGreater(d["achievable_mde_at_max_duration"], 0.10)

    def test_statistically_significant_experiment(self):
        spec, rows = synthetic.experiment_rows("significant")
        r = analyze_experiments.evaluate(spec, rows)["results"][0]
        self.assertEqual(r["verdict"], "treatment_wins")
        self.assertLess(r["primary"]["p_value"], 0.001)
        self.assertGreater(r["primary"]["relative_lift_ci"][0], 0)
        self.assertAlmostEqual(r["primary"]["relative_lift"], 0.15, delta=0.06)
        self.assertEqual(r["guardrails"][0]["status"], "ok")

    def test_inconclusive_experiment_is_not_called_a_winner(self):
        spec, rows = synthetic.experiment_rows("inconclusive")
        res = analyze_experiments.evaluate(spec, rows)
        r = res["results"][0]
        self.assertEqual(r["verdict"], "inconclusive_keep_running")
        self.assertFalse(r["sample_reached"])
        self.assertLess(r["information_fraction"], 0.5)
        self.assertIn("Planned sample not reached", r["reason"])

    def test_underpowered_but_complete_test_is_inconclusive(self):
        spec, rows = synthetic.experiment_rows("inconclusive")
        spec["primary_metric"]["mde_relative"] = 0.25  # planned for a big effect, so 1,500 per arm is 'enough'
        r = analyze_experiments.evaluate(spec, rows, days_run=15)["results"][0]
        self.assertTrue(r["sample_reached"])
        self.assertIn(r["verdict"], ("inconclusive", "no_meaningful_effect"))
        self.assertNotIn("wins", r["verdict"])

    def test_peeking_is_not_rewarded(self):
        # A lucky early look: p < 0.05 at 20% of the planned sample must not be declared a win.
        spec, _ = synthetic.experiment_rows("significant")
        rows = [{"variant": "control", "users": 750, "d1_returned_successes": 210}, {"variant": "short_tutorial", "users": 750, "d1_returned_successes": 247}]
        res = analyze_experiments.evaluate(spec, rows, interim=True, days_run=3)
        r = res["results"][0]
        self.assertLess(r["primary"]["p_value"], 0.05)
        self.assertEqual(r["verdict"], "inconclusive_keep_running")
        self.assertLess(r["interim_threshold"], 0.001)

    def test_sample_ratio_mismatch_invalidates_result(self):
        spec, rows = synthetic.experiment_rows("srm")
        res = analyze_experiments.evaluate(spec, rows)
        self.assertTrue(res["srm"]["mismatch"])
        self.assertEqual(res["results"][0]["verdict"], "invalid")

    def test_guardrail_breach_blocks_shipping(self):
        spec, rows = synthetic.experiment_rows("guardrail")
        r = analyze_experiments.evaluate(spec, rows)["results"][0]
        self.assertEqual(r["guardrails"][0]["status"], "breached")
        self.assertEqual(r["verdict"], "do_not_ship")

    def test_multiple_treatments_use_stricter_alpha(self):
        spec, rows = synthetic.experiment_rows("significant")
        spec["treatments"] = ["short_tutorial", "no_tutorial"]
        r = analyze_experiments.evaluate(spec, rows)["results"][0]
        self.assertAlmostEqual(r["alpha_primary"], 0.025)

    def test_missing_control_or_metric_is_a_clear_error(self):
        spec, rows = synthetic.experiment_rows("inconclusive")
        with self.assertRaises(DataError):
            analyze_experiments.evaluate(spec, [r for r in rows if r["variant"] != "control"])
        with self.assertRaises(DataError):
            analyze_experiments.evaluate(spec, [{"variant": r["variant"], "player_id": r["player_id"]} for r in rows])

    def test_assignment_matches_luau_reference_values(self):
        # Reference values produced by scripts/experiment_assignment.luau running in Roblox Studio.
        self.assertEqual(assignment.hash32(""), 2872998923)
        self.assertEqual(assignment.hash32("a"), 444641715)
        self.assertEqual(assignment.hash32("onboarding_v2:1001"), 4102147461)
        self.assertEqual(assignment.hash32("exposure:price_test:987654321"), 4028757695)
        v = [("control", 50), ("short_tutorial", 50)]
        got = [assignment.variant(i, "onboarding_v2", v) for i in (1, 2, 3, 1001, 123456789, 987654321, 5550001)]
        self.assertEqual(got, ["control", "control", "short_tutorial", "short_tutorial", "control", "short_tutorial", "control"])
        counts = {"control": 0, "a": 0, "b": 0}
        for i in range(1, 30001):
            counts[assignment.variant(i, "three_way", [("control", 2), ("a", 1), ("b", 1)])] += 1
        self.assertEqual(counts, {"control": 15008, "a": 7401, "b": 7591})
        self.assertEqual(sum(1 for i in range(1, 20001) if assignment.variant(i, "gated", [("control", 1), ("t", 1)], 0.25)), 5019)

    def test_assignment_is_stable_and_balanced(self):
        v = [("control", 1), ("t", 1)]
        self.assertEqual(assignment.variant(42, "x", v), assignment.variant(42, "x", v))
        from ralib import stats
        n = sum(1 for i in range(50000) if assignment.variant(1_000_000 + i, "balance", v) == "control")
        self.assertFalse(stats.srm_test([n, 50000 - n], [1, 1])["mismatch"])


class CatalogTests(unittest.TestCase):
    def good(self):
        return load_json(ROOT / "examples" / "analytics_catalog.example.json")

    def test_example_catalog_is_valid_and_emits_luau(self):
        rep = validate_event_catalog.validate(self.good())
        self.assertTrue(rep["ok"], rep["errors"])
        luau = validate_event_catalog.emit_luau(self.good())
        self.assertTrue(luau.strip().endswith("}"))
        self.assertIn("customEvents = {", luau)
        self.assertIn("return {", luau)

    def test_limits_naming_and_privacy_are_enforced(self):
        c = self.good()
        c["currencies"] = [f"Coin{i:02d}" for i in range(11)]
        c["customEvents"]["player_chat_message"] = {"kind": "counter", "maxPerMinute": 1, "description": "bad idea event"}
        c["customEvents"]["RoundCompleted"]["fields"]["CustomField02"] = {"name": "Username", "maxCardinality": 100000}
        c["customEvents"]["PurchaseCompleted"] = {"kind": "counter", "clientReported": True, "maxPerMinute": 1, "description": "client says it bought"}
        errors = " | ".join(validate_event_catalog.validate(c)["errors"])
        self.assertIn("currencies", errors)
        self.assertIn("PascalCase", errors)
        self.assertIn("personal data", errors)
        self.assertIn("server-authoritative", errors)
        self.assertIn("value combinations", errors)

    def test_built_in_duplicates_and_rate_budget_are_warned(self):
        c = self.good()
        c["customEvents"]["SessionStarted"] = {"kind": "counter", "maxPerMinute": 60, "description": "duplicates the dashboard"}
        warnings = " | ".join(validate_event_catalog.validate(c)["warnings"])
        self.assertIn("built-in dashboards already track", warnings)
        self.assertIn("per player per minute", warnings)

    def test_audit_finds_undeclared_events(self):
        rows = [{"event": "RoundCompleted"}, {"event": "MysteryEvent"}, {"event": "economy", "currency": "Gold", "amount": "-5"}, {"event": "session_start"}]
        au = validate_event_catalog.audit_events(self.good(), rows)
        self.assertEqual(au["logged_but_not_in_catalog"], ["MysteryEvent"])
        self.assertEqual(au["currencies_not_in_catalog"], ["Gold"])
        self.assertEqual(au["economy_rows_with_negative_amount"], 1)
        self.assertIn("ShopOpened", au["in_catalog_but_never_logged"])


class OpportunityTests(unittest.TestCase):
    def doc(self):
        return load_json(ROOT / "templates" / "opportunities.example.json")

    def test_scoring_ranking_and_evidence_checks(self):
        res = score_opportunities.score(self.doc(), today=date(2026, 12, 1))
        names = [r["name"] for r in res["ranking"]]
        self.assertEqual(len(names), 3)
        self.assertTrue(all(1 <= r["weighted_score"] <= 5 for r in res["ranking"]))
        weak = next(r for r in res["ranking"] if r["confidence"] == "low")
        self.assertTrue(any("survivorship" in i or "no evidence" in i or "estimate" in i for i in weak["issues"]))
        self.assertIn(res["robustness"]["verdict"], ("robust", "fragile: the leader depends on the weights"))

    def test_weights_change_the_leader_and_track2_is_noted(self):
        d = self.doc()
        base = score_opportunities.score(d, today=date(2026, 12, 1))["ranking"][0]["name"]
        d["weights"] = {"development_time": 1}
        fast = score_opportunities.score(d, today=date(2026, 12, 1))
        best_dev = max(d["opportunities"], key=lambda o: o["scores"]["development_time"]["score"])["name"]
        self.assertEqual(fast["ranking"][0]["name"], best_dev)
        self.assertTrue(base)
        self.assertTrue(any("Track 2" in n for n in fast["notes"]))

    def test_invalid_scores_rejected(self):
        d = self.doc()
        d["opportunities"][0]["scores"]["market_demand"]["score"] = 9
        with self.assertRaises(DataError):
            score_opportunities.score(d)


class PortfolioTests(unittest.TestCase):
    def doc(self):
        return load_json(ROOT / "templates" / "studio_portfolio.example.json")

    def test_profit_concentration_and_return_per_hour(self):
        res = analyze_portfolio.analyze(self.doc())
        rows = {r["name"]: r for r in res["experiences"]}
        first = self.doc()["experiences"][0]
        m = first["metrics"]
        usd = m["revenue_robux"] * self.doc()["assumptions"]["devex_usd_per_robux"]  # example file uses earned basis
        self.assertAlmostEqual(rows[first["name"]]["revenue_usd"], usd)
        self.assertAlmostEqual(rows[first["name"]]["profit_usd"], usd - m["ad_spend_usd"] - m["operating_costs_usd"])
        self.assertAlmostEqual(sum(r["revenue_share"] for r in res["experiences"] if r["revenue_share"] is not None), 1.0)
        self.assertIsNotNone(res["totals"]["profit_per_dev_hour_usd"])

    def test_track2_gate_blocks_and_flags_hours(self):
        res = analyze_portfolio.analyze(self.doc())
        self.assertEqual(res["track2_gate"]["status"], "not_met")
        self.assertEqual(res["track2_gate"]["criteria_status"], "proposed_assumption")
        self.assertTrue(any("Track 2" in f for f in res["flags"]))
        self.assertIn("proposals, not approved policy", analyze_portfolio.to_markdown(res))

    def test_gate_without_criteria_is_not_invented(self):
        d = self.doc()
        d["track2_gate"] = {}
        res = analyze_portfolio.analyze(d)
        self.assertEqual(res["track2_gate"]["status"], "not_evaluable")
        self.assertIn("does not invent", res["track2_gate"]["reason"])

    def test_gate_met_when_all_criteria_pass(self):
        d = self.doc()
        d["track2_gate"].update(monthly_net_profit_history_usd=[2500, 2600, 2700, 2800], cash_usd=30000, monthly_fixed_costs_usd=1000)
        d["track2_gate"]["criteria"].pop("max_top_experience_revenue_share", None)
        self.assertEqual(analyze_portfolio.analyze(d)["track2_gate"]["status"], "met")


class ApiClientTests(unittest.TestCase):
    def test_analytics_query_api_client_polls_and_maps_metrics(self):
        calls = []

        def transport(method, url, key, body):
            calls.append((method, url, body))
            self.assertEqual(key, "k")
            if method == "POST" and body["metric"] == "DailyActiveUsers":
                return 202, {"path": "v1/universes/1/operations/metrics/op1", "done": False}
            if method == "GET":
                return 200, {"done": True, "response": {"values": [{"breakdowns": [], "dataPoints": [
                    {"time": "2026-10-01T00:00:00Z", "value": 100}, {"time": "2026-10-02T00:00:00Z", "value": 120, "status": "Projected"}]}]}}
            if body["metric"] == "ForwardD1Retention":
                return 200, {"done": True, "response": {"values": [{"breakdowns": [], "dataPoints": [
                    {"time": "2026-10-01T00:00:00Z", "value": 0.31}, {"time": "2026-10-02T00:00:00Z", "value": 0.9, "status": "NotStatisticallySignificant"}]}]}}
            return 400, {"done": True, "error": {"code": 2001, "message": "unsupported"}}

        rows, notes = fetch_roblox_analytics.fetch_daily("1", "k", "2026-10-01", "2026-10-03",
                                                         {"DailyActiveUsers": "dau", "ForwardD1Retention": "d1_retention", "Bogus": "x"},
                                                         transport=transport, sleep=lambda s: None)
        self.assertEqual(rows[0], {"date": "2026-10-01", "dau": 100, "d1_retention": 0.31})
        self.assertIsNone(rows[1]["d1_retention"])  # not statistically significant -> missing, not a number
        self.assertIn("Projected", notes["status_flags"])
        self.assertIn("Bogus", notes["failed"])
        self.assertEqual(calls[0][2]["endTime"], "2026-10-03T00:00:00Z")
        self.assertTrue(calls[1][1].endswith("/analytics-query-api/v1/universes/1/operations/metrics/op1"))

    def test_unauthorised_key_is_explained_and_missing_key_never_proceeds(self):
        with self.assertRaises(fetch_roblox_analytics.ApiError) as cm:
            fetch_roblox_analytics.fetch_daily("1", "bad", "2026-10-01", "2026-10-02", {"DailyActiveUsers": "dau"},
                                               transport=lambda *a: (401, {}), sleep=lambda s: None)
        self.assertIn("universe.analytics:read", str(cm.exception))
        import os
        old = os.environ.pop("ROBLOX_ANALYTICS_API_KEY", None)
        try:
            self.assertEqual(fetch_roblox_analytics.main(["--universe-id", "1", "--start", "2026-10-01", "--end", "2026-10-02", "--out", "x.csv"]), 1)
        finally:
            if old is not None:
                os.environ["ROBLOX_ANALYTICS_API_KEY"] = old

    def test_competitor_snapshot_parses_public_payloads_and_backs_off(self):
        attempts = {"n": 0}

        class Resp:
            def __init__(self, payload):
                self.payload = payload

            def read(self):
                return json.dumps(self.payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=30):
            url = req.full_url
            if "votes" in url:
                return Resp({"data": [{"id": 7, "upVotes": 900, "downVotes": 100}]})
            if "game-passes" in url:
                return Resp({"gamePasses": [{"isForSale": True, "price": 199}, {"isForSale": False, "price": None}, {"isForSale": True, "price": 49}]})
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
            return Resp({"data": [{"id": 7, "name": "Game", "creator": {"name": "Studio"}, "genre_l1": "Racing", "playing": 1234, "visits": 99,
                                   "favoritedCount": 5, "maxPlayers": 20, "created": "2026-01-01T00:00:00Z", "updated": "2026-11-20T00:00:00Z"}]})

        orig_sleep = competitor_snapshot.time.sleep
        competitor_snapshot.time.sleep = lambda s: None
        try:
            rows = competitor_snapshot.snapshot([7], with_passes=True, delay=0, opener=opener, now=datetime(2026, 11, 30, tzinfo=timezone.utc))
        finally:
            competitor_snapshot.time.sleep = orig_sleep
        r = rows[0]
        self.assertEqual((r["playing"], r["like_ratio"], r["days_since_update"], r["passes_for_sale"], r["pass_prices_robux"]), (1234, 0.9, 10, 2, "49 199"))
        self.assertEqual(attempts["n"], 2)
        self.assertNotIn("revenue", " ".join(competitor_snapshot.COLUMNS))  # never pretends to know revenue


class CliSmokeTests(unittest.TestCase):
    """Run the real command lines end to end on a SYNTHETIC dataset written to disk."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="ra_cli_"))
        sim = synthetic.simulate("misleading_attribution", days=24, organic_per_day=60)
        synthetic.write_dataset(sim, cls.tmp / "data")
        spec, rows = synthetic.experiment_rows("significant")
        (cls.tmp / "exp.json").write_text(json.dumps(spec), encoding="utf-8")
        from ralib.io import write_csv
        write_csv(cls.tmp / "exp.csv", rows)
        profile = load_json(cls.tmp / "data" / "game_profile.json")
        profile["forecast"] = {"months": 6, "inputs_observation_days": 23, "base": {"dau": 400, "payer_conversion_daily": 0.05, "avg_transaction_robux": 90}}
        (cls.tmp / "data" / "game_profile.json").write_text(json.dumps(profile), encoding="utf-8")

    def run_cli(self, script, *args):
        p = subprocess.run([sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(p.returncode, 0, f"{script} failed:\n{p.stderr[-2000:]}")
        return p.stdout

    def test_every_cli_runs_and_writes_outputs(self):
        d, out = self.tmp / "data", self.tmp / "out"
        ev, prof = str(d / "events.csv"), str(d / "game_profile.json")
        self.assertIn("Retention analysis", self.run_cli("analyze_retention.py", "--events", ev, "--profile", prof, "--out", str(out)))
        self.run_cli("analyze_retention.py", "--events", ev, "--segment", "device", "--out", str(out))
        self.assertIn("Highest-impact bottlenecks", self.run_cli("analyze_funnels.py", "--events", ev, "--profile", prof, "--out", str(out)))
        self.assertIn("Differences vs baseline", self.run_cli("analyze_cohorts.py", "--events", ev, "--out", str(out)))
        self.assertIn("Revenue concentration", self.run_cli("analyze_monetization.py", "--events", ev, "--profile", prof, "--out", str(out)))
        self.assertIn("replace_creative", self.run_cli("analyze_advertising.py", "--ads", str(d / "ads.csv"), "--events", ev, "--profile", prof, "--out", str(out)))
        self.assertIn("Anomaly scan", self.run_cli("detect_anomalies.py", "--events", ev, "--out", str(out)))
        self.assertIn("Break-even DAU", self.run_cli("forecast_revenue.py", "--profile", prof, "--out", str(out)))
        self.assertIn("Users required per arm", self.run_cli("analyze_experiments.py", "design", "--spec", str(self.tmp / "exp.json"), "--out", str(out)))
        self.assertIn("treatment_wins", self.run_cli("analyze_experiments.py", "evaluate", "--spec", str(self.tmp / "exp.json"), "--data", str(self.tmp / "exp.csv"), "--out", str(out)))
        self.assertIn("## 14. Limitations", self.run_cli("generate_report.py", "--profile", prof, "--data", str(d), "--kind", "weekly", "--out", str(out)))
        self.assertIn("Track 2 funding gate", self.run_cli("generate_report.py", "--portfolio", str(ROOT / "templates" / "studio_portfolio.example.json"), "--out", str(out)))
        self.assertIn("Opportunity ranking", self.run_cli("score_opportunities.py", "--in", str(ROOT / "templates" / "opportunities.example.json"), "--out", str(out)))
        self.assertIn("Catalog OK", self.run_cli("validate_event_catalog.py", "--catalog", str(ROOT / "examples" / "analytics_catalog.example.json"),
                                                 "--emit-luau", str(out / "AnalyticsCatalog.luau")))
        for name in ("retention.json", "retention_by_device.md", "funnel_new_player.json", "cohorts.md", "monetization.json", "advertising_by_creative.md",
                     "anomalies.json", "forecast.md", "weekly_report.md", "portfolio_report.md", "opportunities.json", "AnalyticsCatalog.luau"):
            self.assertTrue((out / name).exists(), name)
        json.loads((out / "weekly_report.json").read_text(encoding="utf-8"))
        from ralib import charts
        if charts.available():
            for png in ("retention_curve.png", "retention_heatmap.png", "funnel.png", "product_revenue.png", "ads_cpa.png", "forecast_sensitivity.png", "dau.png"):
                self.assertGreater((out / png).stat().st_size, 5000, png)

    def test_bad_input_gives_message_not_traceback(self):
        p = subprocess.run([sys.executable, str(SCRIPTS / "analyze_retention.py"), "--events", str(self.tmp / "missing.csv")], capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("ERROR: File not found", p.stderr)
        self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
