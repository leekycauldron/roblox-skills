#!/usr/bin/env python3
"""Revenue, profitability and advertising unit economics.

  python revenue_projector.py forecast --inputs forecast_inputs.json [--currency CAD]
  python revenue_projector.py ads      --inputs ads_inputs.json
  python revenue_projector.py ccu-for-ads --inputs forecast_inputs.json --ad-spend 100 [--scenario base]

forecast     daily/monthly/annual revenue, gross and operating profit, break-even
             DAU / payer conversion / ad spend, cash flow with the DevEx delay, and
             sensitivity, for conservative/base/optimistic scenarios.
ads          CPA, cost per qualified player, LTV, LTV:CAC, ROAS by day, payback,
             break-even cost per play, sustainable budget, marginal returns, cohorts.
ccu-for-ads  the DAU and CCU needed to pay for a daily ad budget.

Templates: templates/forecast_inputs.template.json, templates/ads_inputs.template.json.
Gross Robux, earned Robux and DevEx cash are reported separately and the platform
share is applied exactly once. All output is scenario arithmetic, not a prediction.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, finance, profile as P  # noqa: E402
from econlib.rates import load_rates  # noqa: E402


def money(v, cur=""):
    return "n/a" if v is None else ("{:,.2f}".format(v) if abs(v) < 1000 else "{:,.0f}".format(v)) + (" " + cur if cur else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("forecast", "ads", "ccu-for-ads"))
    ap.add_argument("--inputs", required=True)
    ap.add_argument("--rates", help="platform rates JSON (default templates/platform_rates.json)")
    ap.add_argument("--currency", help="reporting currency, overrides the inputs file (needs an fx rate in the rates file)")
    ap.add_argument("--ad-spend", type=float, help="ccu-for-ads: daily ad budget in the reporting currency")
    ap.add_argument("--scenario", help="ccu-for-ads: scenario name (default: all)")
    ap.add_argument("--targets")
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    inputs = P.read_json(args.inputs)
    rates = load_rates(args.rates)
    if args.currency:
        inputs["currency"] = args.currency
    cur = inputs.get("currency", "USD")
    try:
        if args.command == "forecast":
            res = finance.forecast(inputs, rates)
            lines = ["Revenue scenarios in %s (rates as of %s)" % (cur, res["rates_as_of"]), "  " + res["disclaimer"]]
            lines += ["  WARNING: " + w for w in res["rate_warnings"]]
            for name, s in res["scenarios"].items():
                d, m, be = s["daily"], s["monthly"], s["break_even"]
                lines.append("  [%s] DAU %s (%s)" % (name, "{:,.0f}".format(d["dau"]), s["dau_source"]))
                lines.append("      per day : gross %s R$ -> earned %s R$ -> cash %s" % (
                    "{:,.0f}".format(d["gross_robux"]) if d["gross_robux"] is not None else "n/a", "{:,.0f}".format(d["earned_robux"]), money(d["devex_cash"], cur)))
                lines.append("      monthly : cash %s | gross profit %s | operating profit %s" % (money(m["devex_cash"], cur), money(m["gross_profit"], cur), money(m["operating_profit"], cur)))
                lines.append("      annual  : operating profit %s" % money(s["annual"]["operating_profit"], cur))
                lines.append("      break-even: DAU %s%s | payer conversion %s | max ad spend/day %s" % (
                    "{:,.0f}".format(be["dau"]) if be.get("dau") is not None else "n/a",
                    " (CCU %s)" % "{:,.0f}".format(be["ccu"]) if be.get("ccu") else "",
                    "%.3f%%" % (100 * be["payer_conversion_daily"]) if be.get("payer_conversion_daily") is not None else "n/a", money(be["ad_spend_per_day"], cur)))
                cf = res["cashflow"][name]
                lines.append("      cash flow: lowest cash %s over %d months; starting cash recovered in month %s" % (money(cf["lowest_cash"], cur), cf["months"], cf["months_to_recover_starting_cash"] or "n/a"))
            lines.append("  sensitivity (+/-%.0f%% on base, monthly operating profit):" % (100 * res["sensitivity"]["swing"]))
            for r in res["sensitivity"]["rows"][:6]:
                lines.append("      %-32s %s .. %s" % (r["parameter"], money(r["profit_low"]), money(r["profit_high"])))
        elif args.command == "ads":
            res = finance.ad_unit_economics(inputs, rates, P.read_json(args.targets) if args.targets else None)
            lines = ["Advertising unit economics in %s (rates as of %s)" % (cur, res["rates_as_of"]), "  " + res["disclaimer"],
                     "  spend %s -> %s plays | cost per play %.4f | cost per qualified player %s" % (
                         money(res["spend"], cur), "{:,.0f}".format(res["plays"]), res["cost_per_play"],
                         "%.4f" % res["cost_per_qualified_player"] if res["cost_per_qualified_player"] else "n/a"),
                     "  LTV per acquired player over %d days: %.4f | LTV:CAC %.2f | payback day %s" % (
                         res["horizon_days"], res["ltv_per_acquired_player"], res["ltv_cac"], res["payback_day"] if res["payback_day"] is not None else "never"),
                     "  ROAS: " + ", ".join("%s %.0f%%" % (k, 100 * v) for k, v in res["roas"].items()),
                     "  break-even cost per play %.4f | cohort profit %s" % (res["break_even_cost_per_play"], money(res["cohort_profit"], cur)),
                     "  marginal ROAS at current spend %.2f. %s" % (res["marginal"]["marginal_roas_at_current_spend"], res["marginal"]["note"]),
                     "  budget: %s" % res["budget"]["note"]]
            if res["budget"].get("sustainable_daily_spend"):
                lines.append("  sustainable daily spend for a max drawdown of %s: %s" % (money(res["budget"]["max_drawdown"], cur), money(res["budget"]["sustainable_daily_spend"], cur)))
            for s in res["segments"]:
                lines.append("    segment %-24s share %3.0f%%  LTV %.4f  active days %.1f" % (s["name"], 100 * s["share"], s["ltv"], s["active_days"]))
            if res.get("cohorts"):
                c = res["cohorts"]
                lines.append("  cohorts compared at age %d days (reporting delay %d days):" % (c["common_age_days"], c["reporting_delay_days"]))
                for r in c["rows"]:
                    lines.append("    %s %-12s ROAS at common age %s%s" % (r["date"], r.get("source") or "", "%.0f%%" % (100 * r["roas_at_common_age"]) if r["roas_at_common_age"] is not None else "n/a",
                                                                         " (incomplete)" if r["incomplete"] else ""))
        else:
            if args.ad_spend is None:
                ap.error("ccu-for-ads needs --ad-spend")
            res = {"kind": "ccu_for_ads", "currency": cur, "ad_spend_per_day": args.ad_spend, "scenarios": {}, "rates_as_of": rates.get("as_of")}
            lines = ["Audience needed to fund %s of advertising per day" % money(args.ad_spend, cur)]
            for name, s in inputs.get("scenarios", {}).items():
                if args.scenario and name != args.scenario:
                    continue
                a = finance.required_dau_for_ad_spend(s, inputs.get("costs", {}), rates, args.ad_spend, cur, "ads_only", inputs.get("devex_tier"))
                b = finance.required_dau_for_ad_spend(s, inputs.get("costs", {}), rates, args.ad_spend, cur, "all_costs", inputs.get("devex_tier"))
                res["scenarios"][name] = {"ads_only": a, "all_costs": b}
                if a.get("dau") is None:
                    lines.append("  [%s] %s" % (name, a["note"]))
                    continue
                lines.append("  [%s] cash per DAU per day %.5f %s" % (name, a["cash_per_dau_per_day"], cur))
                lines.append("      to cover the ads alone : DAU %s, CCU %s" % ("{:,.0f}".format(a["dau"]), "{:,.0f}".format(a["ccu"]) if a["ccu"] else "n/a (give avg_session_minutes)"))
                lines.append("      to cover ads + all costs: DAU %s, CCU %s" % ("{:,.0f}".format(b["dau"]), "{:,.0f}".format(b["ccu"]) if b["ccu"] else "n/a"))
            lines.append("  " + (next(iter(res["scenarios"].values()))["ads_only"].get("note", "") if res["scenarios"] else ""))
    except finance.InputError as e:
        raise P.ProfileError([str(e)])
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
