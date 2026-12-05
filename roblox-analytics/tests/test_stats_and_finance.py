"""Unit tests: statistics, metric formulas, money conversions and the forecast model."""
import math
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import forecast_revenue  # noqa: E402
from ralib import stats  # noqa: E402
from ralib.io import DataError  # noqa: E402
from ralib.metrics import Assumptions, earned_robux, ltv_curve, payback_day, robux_to_usd, safe_div  # noqa: E402


class StatsTests(unittest.TestCase):
    def test_wilson_interval_known_value(self):
        lo, hi = stats.wilson_ci(50, 100)
        self.assertAlmostEqual(lo, 0.4038, places=3)
        self.assertAlmostEqual(hi, 0.5962, places=3)
        self.assertEqual(stats.wilson_ci(0, 0), (None, None))
        lo, hi = stats.wilson_ci(0, 20)
        self.assertAlmostEqual(lo, 0.0)
        self.assertGreater(hi, 0.1)  # zero successes does not mean a zero rate

    def test_two_proportion_test_known_value(self):
        t = stats.two_proportion_test(200, 1000, 250, 1000)
        self.assertAlmostEqual(t["z"], 2.677, places=2)
        self.assertAlmostEqual(t["p_value"], 0.0074, places=3)
        self.assertAlmostEqual(t["relative_lift"], 0.25)
        self.assertLess(t["diff_ci"][0], 0.05)
        self.assertGreater(t["diff_ci"][0], 0)

    def test_two_proportion_handles_empty_and_identical(self):
        self.assertIsNone(stats.two_proportion_test(0, 0, 5, 10)["p_value"])
        self.assertEqual(stats.two_proportion_test(0, 100, 0, 100)["p_value"], 1.0)

    def test_sample_size_matches_textbook(self):
        # 10% -> 12% (20% relative), alpha 0.05 two-sided, power 0.8: ~3,841 per arm
        n = stats.sample_size_proportions(0.10, 0.20)
        self.assertTrue(3800 <= n <= 3900, n)
        self.assertGreater(stats.sample_size_proportions(0.10, 0.20, comparisons=3), n)
        self.assertGreater(stats.sample_size_proportions(0.10, 0.10), 3 * n)
        with self.assertRaises(ValueError):
            stats.sample_size_proportions(0.9, 0.5)

    def test_sample_size_means(self):
        self.assertEqual(stats.sample_size_means(10, 2), math.ceil(2 * (1.959964 + 0.841621) ** 2 * 100 / 4))

    def test_mde_for_sample_inverts_sample_size(self):
        n = stats.sample_size_proportions(0.3, 0.1)
        self.assertAlmostEqual(stats.mde_for_sample(0.3, n), 0.1, places=2)

    def test_distributions(self):
        self.assertAlmostEqual(stats.chi2_sf(3.841, 1), 0.05, places=3)
        self.assertAlmostEqual(stats.chi2_sf(5.991, 2), 0.05, places=3)
        self.assertAlmostEqual(stats.t_ppf(0.95, 10), 2.228, places=2)
        self.assertAlmostEqual(stats.t_sf_two_sided(2.228, 10), 0.05, places=3)
        self.assertAlmostEqual(stats.betainc(2, 3, 0.5), 0.6875, places=6)

    def test_welch(self):
        w = stats.welch_test(10, 2, 50, 11, 2, 50)
        self.assertAlmostEqual(w["t"], 2.5, places=6)
        self.assertLess(w["p_value"], 0.02)
        self.assertIsNone(stats.welch_test(1, 1, 1, 2, 1, 1)["p_value"])

    def test_srm_detects_broken_split(self):
        self.assertFalse(stats.srm_test([5000, 5050], [1, 1])["mismatch"])
        self.assertTrue(stats.srm_test([5000, 4300], [1, 1])["mismatch"])

    def test_holm(self):
        adj = stats.holm([0.01, 0.04, 0.03, None])
        self.assertAlmostEqual(adj[0], 0.03)
        self.assertAlmostEqual(adj[2], 0.06)
        self.assertAlmostEqual(adj[1], 0.06)
        self.assertIsNone(adj[3])

    def test_concentration_measures(self):
        self.assertAlmostEqual(stats.hhi([50, 50]), 0.5)
        self.assertAlmostEqual(stats.hhi([100]), 1.0)
        self.assertAlmostEqual(stats.gini([1, 1, 1, 1]), 0.0)
        self.assertGreater(stats.gini([0, 0, 0, 100]), 0.7)
        self.assertIsNone(stats.gini([]))

    def test_power_law_fit_recovers_parameters(self):
        pts = {n: 0.4 * n ** -0.8 for n in (1, 7, 30)}
        a, b = stats.fit_power_retention(pts)
        self.assertAlmostEqual(a, 0.4, places=6)
        self.assertAlmostEqual(b, 0.8, places=6)
        self.assertIsNone(stats.fit_power_retention({1: 0.3}))

    def test_percentiles(self):
        self.assertEqual(stats.median([3, 1, 2]), 2)
        self.assertEqual(stats.median([]), None)
        self.assertEqual(stats.mad([1, 2, 3, 4, 100]), 1)


class MoneyTests(unittest.TestCase):
    def test_gross_to_earned_applies_fee_once(self):
        self.assertAlmostEqual(earned_robux(1000, "gross", 0.7), 700)
        # dashboard revenue is already earned: the fee must NOT be deducted again
        self.assertEqual(earned_robux(700, "earned", 0.7), 700)
        with self.assertRaises(DataError):
            earned_robux(1000, "gross", None)
        with self.assertRaises(DataError):
            earned_robux(1000, "net", 0.7)

    def test_currency_conversion(self):
        self.assertAlmostEqual(robux_to_usd(30000, 0.0038), 114.0)
        self.assertIsNone(robux_to_usd(None, 0.0038))
        self.assertIsNone(safe_div(1, 0))

    def test_assumptions_are_never_defaulted(self):
        a = Assumptions({"as_of": "2026-01-01", "creator_share": {"value": 0.7, "source": "x"}})
        self.assertEqual(a.get("creator_share"), 0.7)
        with self.assertRaises(DataError):
            a.get("devex_usd_per_robux")
        self.assertIn("days ago", a.stale_warning(date(2026, 11, 30)))
        self.assertIsNone(Assumptions({"as_of": "2026-11-01"}).stale_warning(date(2026, 11, 30)))
        self.assertIn("not set", Assumptions({}).stale_warning())

    def test_ltv_and_payback(self):
        cum, note = ltv_curve({1: 0.3, 7: 0.1, 30: 0.04}, 0.01, 90)
        self.assertEqual(len(cum), 91)
        self.assertAlmostEqual(cum[0], 0.01)
        self.assertTrue(all(b >= a for a, b in zip(cum, cum[1:])))
        self.assertIn("estimate", note)
        self.assertEqual(payback_day(cum, 0.01), 0)
        self.assertIsNone(payback_day(cum, 99))
        self.assertIsNone(ltv_curve({1: 0.3}, 0.01, 90)[0])  # one point is not a curve


def _profile(**base):
    b = {"dau": 1000, "monthly_dau_growth": 0.0, "payer_conversion_daily": 0.02, "avg_transaction_robux": 100, "purchases_per_payer_day": 1.0}
    b.update(base)
    return {"name": "t", "genre": "x",
            "assumptions": {"as_of": date.today().isoformat(), "creator_share": 0.7, "devex_usd_per_robux": 0.004, "devex_min_robux": 30000,
                            "sales_hold_days": 7, "devex_processing_days": 14, "devex_eligible": True, "ltv_horizon_days": 90},
            "forecast": {"months": 6, "start_month": "2027-01", "inputs_observation_days": 30, "base": b,
                         "costs_usd_monthly": {"maintenance": 100}, "cash": {"starting_cash_usd": 500}}}


class ForecastTests(unittest.TestCase):
    def test_revenue_chain_by_hand(self):
        res = forecast_revenue.run(_profile())
        jan = res["scenarios"]["base"]["months"][0]
        gross = 1000 * 31 * 0.02 * 100  # DAU x days x conversion x robux
        self.assertAlmostEqual(jan["gross_robux"], gross)
        self.assertAlmostEqual(jan["earned_robux"], gross * 0.7)
        self.assertAlmostEqual(jan["usd_equivalent"], gross * 0.7 * 0.004)
        self.assertAlmostEqual(jan["operating_profit_usd"], gross * 0.7 * 0.004 - 100)

    def test_break_even_dau(self):
        s = forecast_revenue.run(_profile())["scenarios"]["base"]["summary"]
        usd_per_dau_day = 0.02 * 100 * 0.7 * 0.004
        self.assertAlmostEqual(s["usd_per_dau_day"], usd_per_dau_day)
        self.assertAlmostEqual(s["break_even_dau"], 100 / (usd_per_dau_day * 30.44))

    def test_cash_arrives_after_payout_lag_and_minimum(self):
        res = forecast_revenue.run(_profile())
        months = res["scenarios"]["base"]["months"]
        self.assertEqual(res["scenarios"]["base"]["summary"]["payout_lag_months"], 1)
        self.assertEqual(months[0]["cash_in_usd"], 0)  # accounting revenue exists, cash does not yet
        self.assertGreater(months[0]["usd_equivalent"], 0)
        self.assertAlmostEqual(months[1]["cash_in_usd"], months[0]["usd_equivalent"])
        small = forecast_revenue.run(_profile(dau=100))  # ~4,300 earned Robux a month: below the 30,000 minimum for months
        m = small["scenarios"]["base"]["months"]
        self.assertEqual(m[1]["cash_in_usd"], 0)
        self.assertGreater(m[1]["uncashed_earned_robux"], 0)

    def test_ineligible_studio_receives_no_cash(self):
        p = _profile()
        p["assumptions"]["devex_eligible"] = False
        res = forecast_revenue.run(p)
        self.assertEqual(res["scenarios"]["base"]["summary"]["total_cash_in_usd"], 0)
        self.assertTrue(any("cannot be cashed out" in w for w in res["warnings"]))

    def test_scenarios_are_ordered_and_sensitivity_reported(self):
        res = forecast_revenue.run(_profile(ad_spend_usd_monthly=200, cpa_usd=0.1, retention={"1": 0.3, "7": 0.1, "30": 0.04}))
        s = res["scenarios"]
        self.assertLess(s["conservative"]["summary"]["total_operating_profit_usd"], s["base"]["summary"]["total_operating_profit_usd"])
        self.assertLess(s["base"]["summary"]["total_operating_profit_usd"], s["optimistic"]["summary"]["total_operating_profit_usd"])
        drivers = {d["driver"] for d in res["sensitivity"]["drivers"]}
        self.assertTrue({"dau", "payer_conversion_daily", "cpa_usd", "retention"} <= drivers)
        self.assertGreater(s["base"]["months"][2]["paid_dau"], 0)
        self.assertIsNotNone(s["base"]["summary"]["break_even_cpa_usd"])

    def test_negative_profit_runs_down_cash(self):
        p = _profile(dau=50)
        p["forecast"]["costs_usd_monthly"] = {"contractors": 400}
        s = forecast_revenue.run(p)["scenarios"]["base"]["summary"]
        self.assertLess(s["total_operating_profit_usd"], 0)
        self.assertEqual(s["cash_negative_in_month"], "2027-02")

    def test_single_day_inputs_trigger_warning(self):
        p = _profile()
        p["forecast"]["inputs_observation_days"] = 1
        self.assertTrue(any("not a run-rate" in w for w in forecast_revenue.run(p)["warnings"]))

    def test_missing_inputs_fail_loudly(self):
        p = _profile()
        del p["forecast"]["base"]["payer_conversion_daily"]
        with self.assertRaises(DataError):
            forecast_revenue.run(p)
        p = _profile()
        del p["assumptions"]["devex_usd_per_robux"]
        with self.assertRaises(DataError):
            forecast_revenue.run(p)
        with self.assertRaises(DataError):
            forecast_revenue.run(_profile(ad_spend_usd_monthly=100))  # ad spend without a CPA


if __name__ == "__main__":
    unittest.main()
