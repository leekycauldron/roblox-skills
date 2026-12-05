#!/usr/bin/env python3
"""Revenue, profit and cash-flow forecast with scenarios and sensitivity analysis.

All rates (creator share, DevEx rate, hold and payout times) come from the game profile's
`assumptions`; all behavioural inputs come from `forecast` in the profile (or --forecast file).
Nothing is a universal benchmark: every number in the output traces to an input you supplied.

Money stages kept separate in every row:
  gross_robux -> earned_robux (after platform fee) -> usd_equivalent (DevEx rate) -> cash_in (when paid)

Examples:
  python forecast_revenue.py --profile game_profile.json --out out/
  python forecast_revenue.py --profile game_profile.json --forecast what_if.json --months 18 --out out/
"""
from __future__ import annotations

import argparse
import calendar
import copy
import math
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table, num  # noqa: E402
from ralib.metrics import Assumptions, ltv_curve, payback_day, retention_fn, safe_div  # noqa: E402

DRIVERS = ["dau", "monthly_dau_growth", "payer_conversion_daily", "avg_transaction_robux", "purchases_per_payer_day",
           "creator_rewards_robux_per_dau_day", "ad_spend_usd_monthly", "cpa_usd", "retention", "fixed_costs"]
DEFAULT_SCENARIOS = {  # multipliers on base drivers; proposed defaults, override in forecast.scenarios
    "conservative": {"dau": 0.8, "payer_conversion_daily": 0.8, "avg_transaction_robux": 0.9, "cpa_usd": 1.25, "retention": 0.85, "monthly_dau_growth": 0.5},
    "base": {},
    "optimistic": {"dau": 1.15, "payer_conversion_daily": 1.15, "avg_transaction_robux": 1.05, "cpa_usd": 0.9, "retention": 1.1, "monthly_dau_growth": 1.5},
}


def _need(d: dict, key: str, where: str):
    if d.get(key) is None:
        raise DataError(f"forecast input '{key}' is missing from {where}. See schemas/game_profile.json (forecast).")
    return d[key]


def apply_multipliers(base: dict, mult: dict) -> dict:
    b = copy.deepcopy(base)
    for k, m in mult.items():
        if k == "retention":
            b["retention"] = {d: min(1.0, v * m) for d, v in (b.get("retention") or {}).items()}
        elif k == "fixed_costs":
            b["_fixed_mult"] = m
        elif b.get(k) is not None:
            b[k] = b[k] * m
    return b


def paid_activity_kernel(retention: dict, months: int) -> list[float]:
    """Average active days contributed in month-offset k by one user acquired at a uniform time in month 0."""
    r, _ = retention_fn({int(k): v for k, v in retention.items()})
    if r is None:
        return [1.0] + [0.0] * (months - 1)  # only the acquisition day is counted when no curve is available
    kernel = [0.0] * months
    for start in range(30):
        for n in range(30 * months - start):
            kernel[(start + n) // 30] += r(n) / 30
    return kernel


def project(base: dict, A: Assumptions, costs: dict, cash: dict, months: int, start: date, one_off=None) -> dict:
    share = A.get("creator_share")
    rate = A.get("devex_usd_per_robux")
    hold = A.get("sales_hold_days", required=False, default=0)
    proc = A.get("devex_processing_days", required=False, default=0)
    minimum = A.get("devex_min_robux", required=False, default=0)
    eligible = A.get("devex_eligible", required=False, default=True)
    lag = max(1, math.ceil((hold + proc) / 30))  # requests are monthly, so cash lands at least one month after the sale

    dau0 = _need(base, "dau", "forecast.base")
    growth = base.get("monthly_dau_growth", 0.0)
    conv = _need(base, "payer_conversion_daily", "forecast.base")
    atv = _need(base, "avg_transaction_robux", "forecast.base")
    freq = base.get("purchases_per_payer_day", 1.0)
    rewards = base.get("creator_rewards_robux_per_dau_day", 0.0)
    ad = base.get("ad_spend_usd_monthly", 0.0)
    cpa = base.get("cpa_usd")
    paid_mult = base.get("paid_user_value_multiplier", 1.0)
    retention = {int(k): v for k, v in (base.get("retention") or {}).items()}
    if ad and not cpa:
        raise DataError("ad_spend_usd_monthly is set but cpa_usd is missing: cost per acquired player is required to model paid growth")
    kernel = paid_activity_kernel(retention, months) if ad else []
    fixed = sum(v for v in costs.values() if isinstance(v, (int, float))) * base.get("_fixed_mult", 1.0)
    gross_per_dau_day = conv * freq * atv
    usd_per_dau_day = (gross_per_dau_day * share + rewards) * rate
    usd_per_paid_dau_day = (gross_per_dau_day * paid_mult * share + rewards) * rate

    rows, pool, pending = [], cash.get("starting_earned_robux", 0.0), {}
    bal = cash.get("starting_cash_usd", 0.0)
    cum_profit, runway_month = 0.0, None
    y, m = start.year, start.month
    for i in range(months):
        days = calendar.monthrange(y, m)[1]
        organic = dau0 * (1 + growth) ** i
        new_paid = (ad / cpa) if ad else 0.0
        # kernel = active days per acquired user in each 30-day block after acquisition; /30 gives average daily actives
        paid_dau = sum(new_paid * kernel[i - j] for j in range(i + 1)) / 30 if ad else 0.0
        gross = (organic + paid_dau * paid_mult) * days * gross_per_dau_day
        earned = gross * share + (organic + paid_dau) * days * rewards
        usd = earned * rate
        extra = sum(o["amount_usd"] for o in (one_off or []) if o.get("month_index") == i)
        contribution = usd - ad
        profit = contribution - fixed - extra
        cum_profit += profit
        pending[i + lag] = pending.get(i + lag, 0.0) + earned
        pool += pending.pop(i, 0.0)
        cash_in = 0.0
        if eligible and pool >= minimum and pool > 0:
            cash_in, pool = pool * rate, 0.0
        bal += cash_in - ad - fixed - extra
        if bal < 0 and runway_month is None:
            runway_month = i
        rows.append({"month": f"{y}-{m:02d}", "days": days, "organic_dau": organic, "paid_dau": paid_dau, "dau": organic + paid_dau,
                     "new_paid_users": new_paid, "gross_robux": gross, "earned_robux": earned, "usd_equivalent": usd,
                     "daily_usd_equivalent": usd / days, "ad_spend_usd": ad, "fixed_costs_usd": fixed, "one_off_costs_usd": extra,
                     "contribution_margin_usd": contribution, "operating_profit_usd": profit, "cumulative_profit_usd": cum_profit,
                     "cash_in_usd": cash_in, "uncashed_earned_robux": pool + sum(pending.values()), "cash_balance_usd": bal})
        m += 1
        if m == 13:
            y, m = y + 1, 1

    horizon = int(A.get("ltv_horizon_days", required=False, default=90))
    cum, curve_note = ltv_curve(retention, usd_per_paid_dau_day, horizon)
    monthly_costs = fixed + ad
    be_dau = safe_div(monthly_costs, usd_per_dau_day * 30.44) if usd_per_dau_day > 0 else None
    return {
        "months": rows,
        "summary": {
            "total_gross_robux": sum(r["gross_robux"] for r in rows), "total_earned_robux": sum(r["earned_robux"] for r in rows),
            "total_usd_equivalent": sum(r["usd_equivalent"] for r in rows), "total_cash_in_usd": sum(r["cash_in_usd"] for r in rows),
            "total_ad_spend_usd": sum(r["ad_spend_usd"] for r in rows), "total_operating_profit_usd": cum_profit,
            "contribution_margin_pct": safe_div(sum(r["contribution_margin_usd"] for r in rows), sum(r["usd_equivalent"] for r in rows)),
            "ending_cash_usd": bal, "lowest_cash_usd": min(r["cash_balance_usd"] for r in rows),
            "cash_negative_in_month": rows[runway_month]["month"] if runway_month is not None else None,
            "runway_months": runway_month, "first_profitable_month": next((r["month"] for r in rows if r["operating_profit_usd"] > 0), None),
            "usd_per_dau_day": usd_per_dau_day, "break_even_dau": be_dau,
            "break_even_dau_note": "DAU at which monthly USD-equivalent revenue covers fixed costs plus ad spend, at these conversion and spend inputs",
            "ltv_usd_per_acquired_user": cum[-1] if cum else None, "ltv_horizon_days": horizon, "ltv_note": curve_note,
            "break_even_cpa_usd": cum[-1] if cum else None, "cpa_usd": cpa,
            "ad_payback_day": payback_day(cum, cpa) if cpa else None,
            "payout_lag_months": lag, "devex_eligible": bool(eligible),
        },
    }


def run(profile: dict, forecast: dict | None = None, months: int | None = None, start: str | None = None) -> dict:
    fc = forecast or profile.get("forecast")
    if not fc:
        raise DataError("No forecast inputs: add a `forecast` block to the game profile or pass --forecast FILE")
    A = Assumptions(profile.get("assumptions"))
    months = months or fc.get("months", 12)
    start_d = date.fromisoformat((start or fc.get("start_month") or date.today().strftime("%Y-%m")) + "-01")
    base = fc.get("base") or {}
    costs = fc.get("costs_usd_monthly") or profile.get("costs_usd_monthly") or {}
    cash = fc.get("cash") or {}
    scen_defs = {**DEFAULT_SCENARIOS, **(fc.get("scenarios") or {})}
    scenarios = {name: project(apply_multipliers(base, mult.get("multipliers", mult)), A, costs, cash, months, start_d, fc.get("one_off_costs"))
                 for name, mult in scen_defs.items()}
    base_profit = scenarios["base"]["summary"]["total_operating_profit_usd"]
    swing = fc.get("sensitivity_swing", 0.2)
    sens = []
    for d in DRIVERS:
        if d not in ("fixed_costs", "retention") and not base.get(d):
            continue
        if d == "retention" and not base.get("retention"):
            continue
        lo = project(apply_multipliers(base, {d: 1 - swing}), A, costs, cash, months, start_d, fc.get("one_off_costs"))["summary"]["total_operating_profit_usd"]
        hi = project(apply_multipliers(base, {d: 1 + swing}), A, costs, cash, months, start_d, fc.get("one_off_costs"))["summary"]["total_operating_profit_usd"]
        sens.append({"driver": d, "low": lo, "high": hi, "range": abs(hi - lo)})
    sens.sort(key=lambda s: -s["range"])
    warnings = []
    if w := A.stale_warning():
        warnings.append(w)
    obs = fc.get("inputs_observation_days")
    if obs is None:
        warnings.append("forecast.inputs_observation_days is not set: state how many days of data the base inputs are averaged over.")
    elif obs < 14:
        warnings.append(f"Base inputs come from only {obs} day(s) of data. A launch spike or a single good day is not a run-rate; "
                        "treat every figure below as illustrative until at least 14 days (two weekly cycles) are observed.")
    if not scenarios["base"]["summary"]["devex_eligible"]:
        warnings.append("assumptions.devex_eligible is false: earned Robux cannot be cashed out, so cash-in is zero in this model.")
    dev = profile.get("development_budget_usd")
    recovery = None
    if dev:
        recovery = next((r["month"] for r in scenarios["base"]["months"] if r["cumulative_profit_usd"] >= dev), None)
    return {
        "experience": profile.get("name"), "start_month": start_d.strftime("%Y-%m"), "horizon_months": months,
        "assumptions_used": {k: A.get(k, required=False) for k in ("creator_share", "devex_usd_per_robux", "sales_hold_days",
                                                                 "devex_processing_days", "devex_min_robux", "devex_eligible", "ltv_horizon_days")},
        "assumptions_as_of": (profile.get("assumptions") or {}).get("as_of"), "base_inputs": base, "costs_usd_monthly": costs,
        "scenarios": scenarios, "sensitivity": {"swing": swing, "base_total_operating_profit_usd": base_profit, "drivers": sens},
        "development_budget_usd": dev, "development_cost_recovered_in": recovery, "warnings": warnings,
        "definitions": {
            "usd_equivalent": "earned Robux × DevEx rate: an accounting equivalent, recognised in the month of sale",
            "cash_in_usd": "USD actually received: earned Robux after the hold, cashed out monthly once above the minimum, if eligible",
            "contribution_margin_usd": "usd_equivalent − ad spend",
            "operating_profit_usd": "contribution margin − fixed monthly costs − one-off costs (taxes and owner pay excluded unless listed as costs)",
        },
        "limitations": [
            "Scenarios are what-ifs, not probabilities. Real outcomes can fall outside the conservative-optimistic band.",
            "Organic growth is a constant monthly rate; real Roblox games often decay after launch unless updated.",
            "Paid users are modelled with the supplied retention curve; viral or ranking uplift from ads is not included.",
            "Ad spend is modelled as USD paid by card. If ads are funded by converting Robux to ad credits, cash-out falls instead.",
        ],
    }


def to_markdown(res: dict) -> str:
    L = [f"# Revenue and profitability forecast: {res['experience'] or 'experience'}", "",
         f"- Horizon: {res['horizon_months']} months from {res['start_month']}",
         f"- Assumptions (verified {res['assumptions_as_of'] or 'date not recorded'}): " + ", ".join(f"{k} = {v}" for k, v in res["assumptions_used"].items() if v is not None), ""]
    if res["warnings"]:
        L += ["## Warnings"] + [f"- {w}" for w in res["warnings"]] + [""]
    names = list(res["scenarios"])
    S = {n: res["scenarios"][n]["summary"] for n in names}

    def row(label, key, digits=0, prefix=""):
        return [label] + [("n/a" if S[n][key] is None else (S[n][key] if isinstance(S[n][key], str) else prefix + num(S[n][key], digits))) for n in names]
    L += ["## Scenario summary", md_table(["Measure"] + names, [
        row("Gross Robux sales", "total_gross_robux"), row("Earned Robux", "total_earned_robux"),
        row("USD-equivalent revenue", "total_usd_equivalent", 0, "$"), row("Cash received (USD)", "total_cash_in_usd", 0, "$"),
        row("Ad spend", "total_ad_spend_usd", 0, "$"), row("Operating profit", "total_operating_profit_usd", 0, "$"),
        ["Contribution margin"] + ["n/a" if S[n]["contribution_margin_pct"] is None else f"{S[n]['contribution_margin_pct']:.0%}" for n in names],
        row("Break-even DAU", "break_even_dau"), row("LTV per acquired user", "ltv_usd_per_acquired_user", 3, "$"),
        row("Break-even CPA", "break_even_cpa_usd", 3, "$"), row("Ad payback (days)", "ad_payback_day"),
        row("First profitable month", "first_profitable_month"), row("Lowest cash balance", "lowest_cash_usd", 0, "$"),
        row("Cash goes negative in", "cash_negative_in_month"), row("Ending cash", "ending_cash_usd", 0, "$")]), ""]
    b = res["scenarios"]["base"]["months"]
    L += ["## Base scenario by month", md_table(
        ["Month", "DAU", "Daily USD-eq.", "Gross R$", "Earned R$", "USD-eq.", "Ads $", "Fixed $", "Op. profit $", "Cash in $", "Cash balance $"],
        [[r["month"], num(r["dau"]), num(r["daily_usd_equivalent"], 2), num(r["gross_robux"]), num(r["earned_robux"]), num(r["usd_equivalent"]),
          num(r["ad_spend_usd"]), num(r["fixed_costs_usd"] + r["one_off_costs_usd"]), num(r["operating_profit_usd"]), num(r["cash_in_usd"]),
          num(r["cash_balance_usd"])] for r in b]), ""]
    s = res["sensitivity"]
    L += [f"## Sensitivity (base scenario, each driver ±{s['swing']:.0%}, total operating profit ${num(s['base_total_operating_profit_usd'])})",
          md_table(["Driver", f"−{s['swing']:.0%}", f"+{s['swing']:.0%}", "Swing"],
                   [[d["driver"], "$" + num(d["low"]), "$" + num(d["high"]), "$" + num(d["range"])] for d in s["drivers"]]), ""]
    if res["development_budget_usd"]:
        L.append(f"Development budget ${num(res['development_budget_usd'])}: " + (f"recovered by cumulative operating profit in {res['development_cost_recovered_in']} (base)."
                                                                                     if res["development_cost_recovered_in"] else "not recovered within the horizon (base)."))
    L += ["", "## Definitions"] + [f"- **{k}**: {v}" for k, v in res["definitions"].items()]
    L += ["", "## Limitations"] + [f"- {x}" for x in res["limitations"]]
    return "\n".join(L) + "\n"


def make_charts(res: dict, out: str) -> list[str]:
    if not charts.available():
        return []
    months = [r["month"] for r in res["scenarios"]["base"]["months"]]
    foot = charts.footer(f"{months[0]} to {months[-1]} (forecast)", "forecast_revenue.py from profile inputs",
                         note="Scenarios are what-ifs, not probabilities")
    made = [charts.line_chart(Path(out) / "forecast_profit.png", "Forecast: monthly operating profit by scenario", months,
                              {n: [r["operating_profit_usd"] for r in s["months"]] for n, s in res["scenarios"].items()},
                              "USD per month", foot, zero_based=False),
            charts.line_chart(Path(out) / "forecast_cash.png", "Forecast: cash balance by scenario (after payout delays)", months,
                              {n: [r["cash_balance_usd"] for r in s["months"]] for n, s in res["scenarios"].items()},
                              "USD", foot, zero_based=False)]
    s = res["sensitivity"]
    if s["drivers"]:
        made.append(charts.tornado_chart(Path(out) / "forecast_sensitivity.png", f"Sensitivity of total operating profit (drivers ±{s['swing']:.0%})",
                                         [d["driver"] for d in s["drivers"]], [d["low"] for d in s["drivers"]], [d["high"] for d in s["drivers"]],
                                         s["base_total_operating_profit_usd"], f"Total operating profit over {res['horizon_months']} months (USD)", foot))
    return [m for m in made if m]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--forecast", help="JSON overriding profile.forecast")
    ap.add_argument("--months", type=int)
    ap.add_argument("--start-month", help="YYYY-MM")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        res = run(load_json(a.profile), load_json(a.forecast) if a.forecast else None, a.months, a.start_month)
        if a.out:
            res["charts"] = make_charts(res, a.out)
        emit("forecast", res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
