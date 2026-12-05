"""Scenario tests: each SYNTHETIC dataset plants one known problem; the tools must find it."""
import functools
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import analyze_advertising  # noqa: E402
import analyze_cohorts  # noqa: E402
import analyze_funnels  # noqa: E402
import analyze_monetization  # noqa: E402
import analyze_retention  # noqa: E402
import detect_anomalies  # noqa: E402
import generate_report  # noqa: E402
import synthetic  # noqa: E402
from ralib import diagnostics  # noqa: E402
from ralib.events import EventSet  # noqa: E402
from ralib.kpis import period_kpis  # noqa: E402


@functools.lru_cache(maxsize=None)
def sim(name):
    s = synthetic.simulate(name)
    s["es"] = EventSet(s["events"], last_complete_date=s["last_complete_date"])
    return s


@functools.lru_cache(maxsize=None)
def report(name):
    s = sim(name)
    tmp = Path(tempfile.mkdtemp(prefix=f"ra_{name}_"))
    synthetic.write_dataset(s, tmp)
    profile = dict(s["profile"], last_complete_date=s["last_complete_date"].isoformat())
    return generate_report.experience_report(profile, tmp, "weekly", None)


def patterns(name):
    return [d["pattern"] for d in report(name)["diagnoses"]]


class DiagnosticScenarioTests(unittest.TestCase):
    def test_healthy_baseline_raises_no_false_alarm(self):
        self.assertEqual(patterns("healthy_baseline"), [])
        r = report("healthy_baseline")
        self.assertEqual(r["recommendations"], [])
        self.assertTrue(r["synthetic"])

    def test_poor_onboarding(self):
        s = sim("poor_onboarding")
        f = analyze_funnels.run(profile=s["profile"], es=s["es"])
        top = f["bottlenecks"][0]
        self.assertEqual((top["from"], top["to"]), ("Joined", "First action"))
        self.assertAlmostEqual(top["step_conversion"], 0.42, delta=0.03)
        self.assertGreater(top["share_of_all_losses"], 0.5)
        self.assertEqual(patterns("poor_onboarding")[0], "poor_onboarding")
        self.assertNotIn("low_first_session_engagement", patterns("poor_onboarding"))
        rec = report("poor_onboarding")["recommendations"][0]
        self.assertIn("first meaningful action", rec["action"])

    def test_low_first_session_engagement(self):
        p = patterns("low_first_session_engagement")
        self.assertIn("low_first_session_engagement", p)
        self.assertNotIn("poor_onboarding", p)  # onboarding steps are completed; the problem is elsewhere

    def test_high_session_duration_but_weak_retention(self):
        p = patterns("high_session_weak_retention")
        self.assertIn("high_session_low_d1", p)
        self.assertNotIn("low_first_session_engagement", p)
        k = report("high_session_weak_retention")["kpis"]["all_data"]
        self.assertGreater(k["median_session_seconds"], 1200)
        self.assertLess(k["d1_retention"], 0.12)

    def test_strong_retention_but_weak_monetization(self):
        # weak monetization also means revenue below the profile's fixed costs, so the profit pattern legitimately follows
        self.assertEqual(patterns("strong_retention_weak_monetization"), ["high_retention_low_payer", "high_revenue_negative_profit"])
        d = report("strong_retention_weak_monetization")["diagnoses"][0]
        self.assertIn("No pressure tactics", d["proposed_intervention"])
        self.assertEqual(d["status"], "hypothesis (untested)")

    def test_high_revenue_but_unprofitable_acquisition(self):
        r = report("unprofitable_acquisition")
        self.assertIn("high_revenue_negative_profit", patterns("unprofitable_acquisition"))
        self.assertGreater(r["financial"]["revenue_usd"], 0)
        self.assertLess(r["financial"]["profit_usd"], 0)
        recs = {g["creative"]: g["recommendation"] for g in r["advertising"]["groups"]}
        self.assertTrue(set(recs.values()) <= {"pause_campaign", "reduce_budget"}, recs)
        for g in r["advertising"]["groups"]:
            self.assertLess(g["roas"], 0.5)

    def test_economy_inflation(self):
        s = sim("economy_inflation")
        eco = analyze_monetization.analyze_events(s["es"], s["profile"])["economy"]["Coins"]
        self.assertTrue(eco["inflation_flag"])
        self.assertGreater(eco["source_sink_ratio"], 1.5)
        self.assertGreater(eco["weekly_balance_growth"], 0.1)
        self.assertIn("economy_inflation", patterns("economy_inflation"))
        healthy = analyze_monetization.analyze_events(sim("healthy_baseline")["es"], sim("healthy_baseline")["profile"])["economy"]["Coins"]
        self.assertFalse(healthy["inflation_flag"])

    def test_strong_launch_then_rapid_decline(self):
        self.assertIn("strong_launch_rapid_decline", patterns("strong_launch_rapid_decline"))

    def test_every_diagnosis_is_complete_and_labelled_a_hypothesis(self):
        for name in ("poor_onboarding", "high_session_weak_retention", "unprofitable_acquisition", "economy_inflation"):
            for d in report(name)["diagnoses"]:
                for key in ("observed_evidence", "competing_explanations", "confidence", "recommended_investigation",
                            "proposed_intervention", "expected_measurable_outcome"):
                    self.assertTrue(d[key], f"{name}/{d['pattern']} lacks {key}")
                self.assertGreaterEqual(len(d["competing_explanations"]), 2)
                self.assertIn("hypothesis", d["status"])

    def test_missing_benchmarks_silence_diagnosis_instead_of_guessing(self):
        s = sim("high_session_weak_retention")
        k = period_kpis(s["es"], s["es"].min_date, s["es"].last_complete_date)
        profile = dict(s["profile"], benchmarks={}, expected_session_minutes=None)
        diags, missing = diagnostics.diagnose(k, profile, {})
        self.assertEqual(diags, [])
        self.assertTrue(any("d1_retention" in m for m in missing))


class RetentionAndCohortTests(unittest.TestCase):
    def test_incomplete_cohorts_are_masked_not_zero(self):
        s = sim("healthy_baseline")
        es = s["es"]
        table = analyze_retention.cohort_table_from_events(es, [1, 7, 30])
        cohorts = table["all"]
        last = es.last_complete_date
        self.assertIsNone(cohorts[last]["retained"][1])  # D1 of the newest cohort is not observable yet
        self.assertIsNone(cohorts[last - timedelta(days=3)]["retained"][7])
        self.assertIsNotNone(cohorts[last - timedelta(days=7)]["retained"][7])
        self.assertNotIn(last + timedelta(days=1), cohorts)  # the partial day never forms a cohort
        res = analyze_retention.analyze(table, [1, 7, 30])
        d30 = res["summary"]["all"]["days"][30]
        self.assertEqual(d30["mature_cohorts"], 4)  # 34 complete days: only the first 4 cohorts have a day 30
        self.assertGreater(d30["immature_cohorts"], 25)
        d1 = res["summary"]["all"]["days"][1]
        self.assertAlmostEqual(d1["retention"], 0.30, delta=0.02)
        self.assertLess(d1["ci"][0], d1["retention"])
        self.assertEqual(d1["immature_cohorts"], 1)

    def test_immature_cohorts_would_bias_naive_average(self):
        es = sim("healthy_baseline")["es"]
        table = analyze_retention.cohort_table_from_events(es, [7])["all"]
        proper = analyze_retention.summarize({"all": table}, [7])["all"]["days"][7]["retention"]
        naive = sum((c["retained"][7] or 0) for c in table.values()) / sum(c["size"] for c in table.values())
        self.assertLess(naive, proper * 0.9)  # treating immature cohorts as zero understates D7

    def test_aggregate_cohort_table(self):
        rows = [{"cohort_date": "2026-09-01", "cohort_size": "1000", "d1": "0.30", "d7": "0.10"},
                {"cohort_date": "2026-09-05", "cohort_size": "1000", "d1": "0.28", "d7": "0.02"}]
        table, days = analyze_retention.cohort_table_from_aggregate(rows, sim("healthy_baseline")["es"].min_date + timedelta(days=9))
        self.assertEqual(days, [1, 7])
        res = analyze_retention.analyze(table, days)
        self.assertAlmostEqual(res["summary"]["all"]["days"][7]["retention"], 0.10)  # second cohort is immature for D7
        self.assertAlmostEqual(res["summary"]["all"]["days"][1]["retention"], 0.29)

    def test_segment_comparison_finds_weak_paid_cohort(self):
        s = sim("misleading_attribution")
        table = analyze_retention.cohort_table_from_events(s["es"], [1, 7], "creative")
        res = analyze_retention.analyze(table, [1, 7], segment="creative")
        sig = [c for c in res["segment_comparisons"] if c["significant"] and c["day"] == 1 and c["segment"] == "thumb_clickbait"]
        self.assertEqual(len(sig), 1)
        self.assertLess(sig[0]["diff"], -0.1)

    def test_successful_update_detected_with_uncertainty(self):
        s = sim("successful_update")
        split = synthetic.START + timedelta(days=18)
        res = analyze_cohorts.analyze(s["es"], split_date=split.isoformat())
        d1 = next(c for c in res["comparisons"] if c["metric"] == "D1 retention")
        self.assertTrue(d1["significant"])
        self.assertAlmostEqual(d1["baseline"], 0.22, delta=0.025)
        self.assertAlmostEqual(d1["value"], 0.34, delta=0.03)
        self.assertGreater(d1["diff_ci"][0], 0.05)
        self.assertTrue(any("same dates" in c for c in res["caveats"]))  # before/after is not proof of cause

    def test_no_update_means_no_significant_split(self):
        s = sim("healthy_baseline")
        res = analyze_cohorts.analyze(s["es"], split_date=(synthetic.START + timedelta(days=18)).isoformat())
        d1 = next(c for c in res["comparisons"] if c["metric"] == "D1 retention")
        self.assertFalse(d1["significant"])


class FunnelTests(unittest.TestCase):
    def test_autodetect_and_recent_players_excluded(self):
        es = sim("healthy_baseline")["es"]
        f = analyze_funnels.run(es=es)
        self.assertTrue(f["autodetected"])
        self.assertEqual([s["name"] for s in f["steps"]][:2], ["Joined", "First action"])
        self.assertGreater(f["excluded_recent_players"], 0)
        users = [s["users"] for s in f["steps"]]
        self.assertEqual(users, sorted(users, reverse=True))

    def test_expected_low_steps_are_not_called_bottlenecks(self):
        s = sim("healthy_baseline")
        f = analyze_funnels.run(profile=s["profile"], es=s["es"])
        self.assertNotIn("First purchase", [b["to"] for b in f["bottlenecks"]])
        self.assertNotIn("Saw shop", [b["to"] for b in f["bottlenecks"]])

    def test_aggregate_funnel_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "funnel.csv"
            p.write_text("step_name,users\nImpression,100000\nJoin,4000\nFirst race,1500\nSecond race,1200\n", encoding="utf-8")
            f = analyze_funnels.run(steps_csv=str(p))
            self.assertAlmostEqual(f["steps"][1]["step_conversion"], 0.04)
            self.assertEqual(f["bottlenecks"][0]["to"], "Join")
            self.assertAlmostEqual(f["overall_conversion"], 0.012)

    def test_device_segment_difference(self):
        s = synthetic.simulate("healthy_baseline", seed=3)
        # plant a device-specific problem: phone players lose the 'First reward' step
        rows = [e for e in s["events"] if not (e["event"] == "funnel_step" and e["device"] == "phone" and e.get("step", 0) >= 3
                                               and int(e["player_id"][1:]) % 2 == 0)]
        es = EventSet(rows, last_complete_date=s["last_complete_date"])
        f = analyze_funnels.run(profile=s["profile"], es=es, segment="device")
        worst = f["segment_differences"][0]
        self.assertEqual((worst["segment"], worst["step"]), ("phone", "First reward"))
        self.assertLess(worst["diff"], -0.2)


class MonetizationTests(unittest.TestCase):
    def test_kpi_definitions_and_denominators(self):
        s = sim("healthy_baseline")
        m = analyze_monetization.analyze_events(s["es"], s["profile"])
        k = m["kpis"]
        self.assertAlmostEqual(k["arpdau_robux"], k["revenue_robux"] / k["dau_days"])
        self.assertAlmostEqual(k["arppu_period_robux"], k["revenue_robux"] / k["payers"])
        self.assertGreater(k["payer_conversion_period"], k["payer_conversion_daily_avg"])  # different denominators, never interchangeable
        self.assertAlmostEqual(sum(r["revenue_share"] for r in m["products"]), 1.0)
        self.assertEqual(k["revenue_basis"], "gross")
        self.assertGreater(m["retention_by_payer_status"]["payer"]["d1"]["n"], 0)
        self.assertIn("not evidence that purchasing causes retention", m["retention_caveat"])

    def test_products_table_flags_exposed_but_unconverting_product(self):
        rows = [{"product_id": "a", "product_name": "A", "sales": 300, "revenue_robux": 30000, "impressions": 5000},
                {"product_id": "b", "product_name": "B", "sales": 200, "revenue_robux": 9000, "impressions": 4000},
                {"product_id": "c", "product_name": "C", "sales": 4, "revenue_robux": 1600, "impressions": 6000}]
        m = analyze_monetization.analyze_products_table(rows)
        flags = {r["product_id"]: r["flags"] for r in m["products"]}
        self.assertTrue(any("rarely converts" in f for f in flags["c"]))
        self.assertIn("top earner", flags["a"])
        self.assertTrue(m["concentration"]["risk"])


class AdvertisingTests(unittest.TestCase):
    def test_high_ctr_creative_is_not_treated_as_profitable(self):
        s = sim("misleading_attribution")
        res = analyze_advertising.analyze(s["ads"], s["profile"], "creative", s["es"])
        g = {r["creative"]: r for r in res["groups"]}
        self.assertGreater(g["thumb_clickbait"]["ctr"], 2.5 * g["thumb_gameplay"]["ctr"])
        self.assertEqual(g["thumb_clickbait"]["recommendation"], "replace_creative")
        self.assertNotEqual(g["thumb_gameplay"]["recommendation"], "replace_creative")
        self.assertLess(g["thumb_clickbait"]["d1"], 0.5 * g["thumb_gameplay"]["d1"])

    def test_misleading_attribution_is_flagged_and_not_used(self):
        s = sim("misleading_attribution")
        res = analyze_advertising.analyze(s["ads"], s["profile"], "creative", s["es"])
        clickbait = next(r for r in res["groups"] if r["creative"] == "thumb_clickbait")
        self.assertGreater(clickbait["claimed_attributed_robux"], 3 * clickbait["tracked_robux"])
        self.assertTrue(any("organic revenue" in f for f in clickbait["attribution_flags"]))
        self.assertTrue(any("assumed_all_revenue" in f for f in clickbait["attribution_flags"]))
        self.assertEqual(clickbait["revenue_basis_used"], "tracked players")
        self.assertTrue(any("attribution is overstated" in w for w in res["warnings"]))
        # without event data the assumed attribution must not produce a ROAS at all
        blind = analyze_advertising.analyze(s["ads"], s["profile"], "creative", None)
        self.assertTrue(all(r["roas"] is None for r in blind["groups"]))

    def test_insufficient_data_is_said_plainly(self):
        rows = [{"creative": "tiny", "impressions": 800, "clicks": 20, "plays": 12, "spend": 3, "new_users": 10, "d1_retained": 3}]
        res = analyze_advertising.analyze(rows, sim("healthy_baseline")["profile"])
        self.assertEqual(res["groups"][0]["recommendation"], "insufficient_data")

    def test_budget_increase_verdict(self):
        s = sim("unprofitable_acquisition")
        res = analyze_advertising.analyze(s["ads"], s["profile"], "creative", s["es"], proposed_daily_budget=400)
        self.assertEqual(res["budget_scenario"]["verdict"], "not_justified")
        self.assertLess(res["budget_scenario"]["scenarios"][0]["margin_per_user_usd"], 0)
        cheap = sim("misleading_attribution")
        ok = analyze_advertising.analyze([r for r in cheap["ads"] if r["creative"] == "thumb_gameplay"], cheap["profile"], "creative",
                                         cheap["es"], proposed_daily_budget=5)
        self.assertIn(ok["budget_scenario"]["verdict"], ("justified", "marginal: test a smaller step"))
        self.assertTrue(any("elasticity" in a for a in ok["budget_scenario"]["assumptions"]))


class AnomalyTests(unittest.TestCase):
    def test_revenue_spike_detected_on_the_right_day(self):
        s = sim("revenue_anomaly")
        res = detect_anomalies.detect(detect_anomalies.daily_from_events(s["es"]), s["profile"], s["es"].last_complete_date)
        spike_day = (synthetic.START + timedelta(days=26)).isoformat()
        hits = [a for a in res["anomalies"] if a["metric"] == "revenue_robux" and a["date"] == spike_day]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["direction"], "up")
        self.assertIn(hits[0]["severity"], ("high", "critical"))
        self.assertGreater(hits[0]["change"], 2)

    def test_quiet_series_and_weekend_pattern_do_not_alarm(self):
        import random
        from datetime import date
        rng = random.Random(1)
        rows = []
        for i in range(56):
            d = date(2026, 9, 1) + timedelta(days=i)
            weekend = 1.6 if d.weekday() >= 5 else 1.0
            rows.append({"date": d.isoformat(), "dau": round(1000 * weekend * rng.uniform(0.95, 1.05)), "revenue_robux": round(5000 * weekend * rng.uniform(0.9, 1.1))})
        res = detect_anomalies.detect(rows)
        late = [a for a in res["anomalies"] if a["date"] >= "2026-09-29"]
        self.assertEqual(late, [])  # once weekday effects are learned, weekends are not anomalies

    def test_instrumentation_fault_distinguished_from_real_drop(self):
        from datetime import date
        rows = []
        for i in range(30):
            d = date(2026, 9, 1) + timedelta(days=i)
            rows.append({"date": d.isoformat(), "dau": 1000 + (i % 3), "sessions": 1500, "revenue_robux": 5000 + i,
                         "funnel_completion_rate": 0.02 if i == 27 else 0.6, "new_users": 300})
        res = detect_anomalies.detect(rows)
        a = next(x for x in res["anomalies"] if x["metric"] == "funnel_completion_rate" and x["date"] == "2026-09-28")
        self.assertEqual(a["classification"], "likely_instrumentation")
        broad = [dict(r) for r in rows]
        for r in broad:
            r["funnel_completion_rate"] = 0.6
        broad[27].update(dau=300, sessions=420, revenue_robux=1200)
        res2 = detect_anomalies.detect(broad)
        cls = {x["classification"] for x in res2["anomalies"] if x["date"] == "2026-09-28"}
        self.assertEqual(cls, {"broad_drop"})

    def test_known_update_attached_as_context_and_partial_day_excluded(self):
        from datetime import date
        rows = [{"date": (date(2026, 9, 1) + timedelta(days=i)).isoformat(), "dau": 1000 if i < 24 else 1900} for i in range(30)]
        rows.append({"date": "2026-10-01", "dau": 200})  # partial final day
        profile = {"update_history": [{"date": "2026-09-25", "label": "Season 2"}]}
        res = detect_anomalies.detect(rows, profile, date(2026, 9, 30))
        self.assertEqual(res["excluded_incomplete_dates"], ["2026-10-01"])
        a = next(x for x in res["anomalies"] if x["date"] == "2026-09-25")
        self.assertEqual(a["classification"], "coincides_with_known_event")
        self.assertFalse(any(x["date"] == "2026-10-01" for x in res["anomalies"]))


class ReportTests(unittest.TestCase):
    def test_report_has_all_fourteen_sections_and_synthetic_label(self):
        md = generate_report.to_markdown(report("poor_onboarding"))
        for n, title in enumerate(["Executive summary", "Reporting period", "Data sources", "Data quality assessment", "Key performance indicators",
                                   "Comparison with the previous period", "Identified bottlenecks", "Diagnostic hypotheses", "Financial implications",
                                   "Prioritised recommendations", "Proposed experiments", "Confidence levels", "Missing information", "Limitations"], 1):
            self.assertIn(f"## {n}. {title}", md)
        self.assertIn("SYNTHETIC DEMONSTRATION DATA", md)
        self.assertIn("Handoffs to other studio skills", md)

    def test_report_lists_missing_information(self):
        r = report("healthy_baseline")
        self.assertTrue(any("qualified play-through" in m for m in r["missing_information"]))

    def test_proposed_experiment_has_sample_size(self):
        exps = report("poor_onboarding")["experiments"]
        self.assertTrue(exps and exps[0]["sizes"][0]["users_per_arm"] > 100)

    def test_daily_only_data_still_produces_a_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            lines = ["date,dau,d1_retention,avg_session_seconds,payer_conversion,revenue_robux,qptr,impressions"]
            for i in range(21):
                lines.append(f"2026-09-{i + 1:02d},900,0.12,1400,0.03,4000,0.08,50000")
            (t / "daily.csv").write_text("\n".join(lines), encoding="utf-8")
            profile = dict(sim("healthy_baseline")["profile"], revenue_basis="earned")
            r = generate_report.experience_report(profile, t, "weekly", None)
            self.assertIn("high_session_low_d1", [d["pattern"] for d in r["diagnoses"]])
            self.assertTrue(any("Only daily aggregates" in x for x in r["limitations"]))
            self.assertAlmostEqual(r["financial"]["earned_robux"], 84000)  # earned basis: no second fee deduction

    def test_no_data_is_a_clear_error(self):
        from ralib.io import DataError
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DataError):
                generate_report.experience_report(sim("healthy_baseline")["profile"], Path(tmp))


if __name__ == "__main__":
    unittest.main()
