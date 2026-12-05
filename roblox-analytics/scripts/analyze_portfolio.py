#!/usr/bin/env python3
"""Studio portfolio analysis: profit, concentration and return per development hour across experiences.

Evaluates optional funding criteria for longer-term projects (Track 2). If
`track2_gate.criteria` is absent, the gate is reported as "not evaluable". Criteria marked
"proposed_assumption" are labelled as proposals.

Input: see templates/studio_portfolio.example.json and schemas/studio_portfolio.json.

Example:
  python analyze_portfolio.py --portfolio studio_portfolio.json --out reports/
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts, stats  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table, num, pct  # noqa: E402
from ralib.metrics import Assumptions, earned_robux, safe_div  # noqa: E402
from ralib.schema import SCHEMA_DIR, validate  # noqa: E402


def analyze(doc: dict) -> dict:
    problems = validate(doc, load_json(SCHEMA_DIR / "studio_portfolio.json"))
    if problems:
        raise DataError("Portfolio file does not match schemas/studio_portfolio.json:\n  - " + "\n  - ".join(problems[:20]))
    A = Assumptions(doc.get("assumptions"))
    rate = A.get("devex_usd_per_robux")
    share = A.get("creator_share", required=False)
    rows = []
    for e in doc["experiences"]:
        m = e.get("metrics") or {}
        basis = e.get("revenue_basis", "earned")
        earned = earned_robux(m.get("revenue_robux"), basis, share) if m.get("revenue_robux") is not None else None
        prev = earned_robux(m.get("previous_revenue_robux"), basis, share) if m.get("previous_revenue_robux") is not None else None
        usd = earned * rate if earned is not None else None
        ads, opex = m.get("ad_spend_usd") or 0.0, m.get("operating_costs_usd") or 0.0
        hours = (m.get("dev_hours") or 0) + (m.get("maintenance_hours") or 0)
        profit = None if usd is None else usd - ads - opex
        rows.append({"name": e["name"], "track": e.get("track", 1), "status": e.get("status", "live"),
                     "earned_robux": earned, "revenue_usd": usd, "ad_spend_usd": ads, "operating_costs_usd": opex,
                     "contribution_margin_usd": None if usd is None else usd - ads, "profit_usd": profit,
                     "dev_hours": m.get("dev_hours"), "maintenance_hours": m.get("maintenance_hours"),
                     "profit_per_hour_usd": safe_div(profit, hours) if hours else None,
                     "revenue_growth": safe_div(earned - prev, prev) if (earned is not None and prev) else None,
                     "avg_dau": m.get("avg_dau"), "roas": safe_div(usd, ads) if ads else None})
    live = [r for r in rows if r["revenue_usd"] is not None]
    total_rev = sum(r["revenue_usd"] for r in live)
    shared = doc.get("shared_costs_usd") or 0.0
    total_profit = sum(r["profit_usd"] for r in live) - shared
    for r in rows:
        r["revenue_share"] = safe_div(r["revenue_usd"], total_rev) if r["revenue_usd"] is not None else None
    top_share = max((r["revenue_share"] or 0 for r in rows), default=None) if total_rev else None
    conc = {"top_experience_share": top_share, "hhi": stats.hhi([r["revenue_usd"] for r in live if r["revenue_usd"] > 0]) if total_rev else None}

    gate_cfg = doc.get("track2_gate") or {}
    criteria = gate_cfg.get("criteria") or {}
    label = gate_cfg.get("criteria_status", "proposed_assumption")
    history = gate_cfg.get("monthly_net_profit_history_usd") or []
    cash, burn = gate_cfg.get("cash_usd"), gate_cfg.get("monthly_fixed_costs_usd")
    checks = []
    if not criteria:
        gate = {"status": "not_evaluable", "reason": "No track2_gate.criteria configured. The studio owner must set funding criteria; "
                                                     "this tool does not invent financial thresholds.", "checks": []}
    else:
        def add(name, actual, threshold, ok, unit=""):
            checks.append({"criterion": name, "threshold": threshold, "actual": actual, "met": ok, "unit": unit})
        if "min_consecutive_profitable_months" in criteria:
            n = 0
            for v in reversed(history):
                if v > 0:
                    n += 1
                else:
                    break
            add("consecutive profitable months", n, criteria["min_consecutive_profitable_months"], n >= criteria["min_consecutive_profitable_months"], "months")
        if "min_avg_monthly_net_profit_usd" in criteria:
            w = criteria.get("profit_window_months", 3)
            avg = (sum(history[-w:]) / len(history[-w:])) if len(history) >= w else None
            add(f"average monthly net profit over {w} months", avg, criteria["min_avg_monthly_net_profit_usd"],
                avg is not None and avg >= criteria["min_avg_monthly_net_profit_usd"], "USD")
        if "min_cash_runway_months" in criteria:
            runway = safe_div(cash, burn)
            add("cash runway at current fixed costs", runway, criteria["min_cash_runway_months"],
                runway is not None and runway >= criteria["min_cash_runway_months"], "months")
        if "max_top_experience_revenue_share" in criteria:
            add("largest experience's share of revenue", top_share, criteria["max_top_experience_revenue_share"],
                top_share is not None and top_share <= criteria["max_top_experience_revenue_share"], "share")
        unknown = [c for c in checks if c["actual"] is None]
        met = all(c["met"] for c in checks) and not unknown
        gate = {"status": "met" if met else ("insufficient_data" if unknown and all(c["met"] for c in checks if c["actual"] is not None) else "not_met"),
                "criteria_status": label, "checks": checks,
                "reason": "All configured criteria are met." if met else "One or more criteria are unmet or cannot be evaluated."}
    t2_hours = sum((r["dev_hours"] or 0) for r in rows if r["track"] == 2)
    all_hours = sum((r["dev_hours"] or 0) for r in rows)
    flags = []
    if gate["status"] != "met" and t2_hours > 0:
        flags.append(f"{t2_hours:,.0f} development hours ({safe_div(t2_hours, all_hours):.0%} of the total) went to Track 2 while the funding gate is "
                     f"'{gate['status']}'. Review those hours against the configured funding criteria.")
    if top_share is not None and top_share >= 0.7 and len(live) > 1:
        flags.append(f"{pct(top_share)} of revenue comes from one experience: a single ranking drop or moderation action would remove most income.")
    losers = [r["name"] for r in live if r["profit_usd"] < 0 and r["track"] == 1]
    if losers:
        flags.append(f"Track 1 experiences running at a loss this period: {', '.join(losers)}. Each needs a fix-or-stop decision.")
    return {"synthetic": bool(doc.get("synthetic")), "studio": doc.get("studio"), "period": doc.get("period"), "experiences": sorted(rows, key=lambda r: -(r["revenue_usd"] or 0)),
            "totals": {"revenue_usd": total_rev, "ad_spend_usd": sum(r["ad_spend_usd"] for r in rows),
                       "operating_costs_usd": sum(r["operating_costs_usd"] for r in rows), "shared_costs_usd": shared,
                       "net_operating_profit_usd": total_profit, "dev_hours": all_hours,
                       "profit_per_dev_hour_usd": safe_div(total_profit, all_hours) if all_hours else None},
            "concentration": conc, "track2_gate": gate, "flags": flags,
            "assumptions_as_of": (doc.get("assumptions") or {}).get("as_of"), "stale_warning": A.stale_warning(),
            "notes": ["Revenue is USD-equivalent (earned Robux × DevEx rate), not cash received.",
                      "Return per hour uses the hours logged in the portfolio file; unlogged time makes it look better than it is."]}


def to_markdown(res: dict) -> str:
    t = res["totals"]
    L = (['> **PLACEHOLDER EXAMPLE DATA** — invented numbers to demonstrate the tool. Not real studio figures.', ""] if res.get("synthetic") else []) + [f"# Portfolio report: {res['studio'] or 'studio'} — {res['period'] or 'period not stated'}", "",
         f"- Revenue ${num(t['revenue_usd'])} | ad spend ${num(t['ad_spend_usd'])} | operating costs ${num(t['operating_costs_usd'] + t['shared_costs_usd'])} "
         f"| **net operating profit ${num(t['net_operating_profit_usd'])}**",
         f"- Development hours {num(t['dev_hours'])} | profit per development hour " + ("n/a" if t["profit_per_dev_hour_usd"] is None else f"${num(t['profit_per_dev_hour_usd'], 2)}"), ""]
    L.append(md_table(["Experience", "Track", "Revenue $", "Share", "Growth", "Ads $", "Costs $", "Profit $", "ROAS", "Dev h", "Maint. h", "Profit / h"],
                      [[r["name"], r["track"], num(r["revenue_usd"]), pct(r["revenue_share"]), "n/a" if r["revenue_growth"] is None else f"{r['revenue_growth'] * 100:+.0f}%",
                        num(r["ad_spend_usd"]), num(r["operating_costs_usd"]), num(r["profit_usd"]), "n/a" if r["roas"] is None else f"{r['roas']:.2f}",
                        num(r["dev_hours"]), num(r["maintenance_hours"]), "n/a" if r["profit_per_hour_usd"] is None else num(r["profit_per_hour_usd"], 2)]
                       for r in res["experiences"]]))
    c = res["concentration"]
    L += ["", f"**Concentration:** largest experience {pct(c['top_experience_share'])} of revenue; HHI {num(c['hhi'], 2)}.", ""]
    g = res["track2_gate"]
    L.append(f"## Track 2 funding gate: **{g['status'].upper()}**")
    if g["checks"]:
        L.append(f"Criteria status: _{g['criteria_status']}_" + (" — these thresholds are proposals, not approved policy." if g["criteria_status"] == "proposed_assumption" else "."))
        L.append(md_table(["Criterion", "Required", "Actual", "Met"],
                          [[x["criterion"], pct(x["threshold"]) if x["unit"] == "share" else x["threshold"], "unknown" if x["actual"] is None else (pct(x["actual"]) if x["unit"] == "share" else num(x["actual"], 1)),
                            "yes" if x["met"] else "no"] for x in g["checks"]]))
    L.append(g["reason"])
    if res["flags"]:
        L += ["", "## Flags"] + [f"- {f}" for f in res["flags"]]
    if res["stale_warning"]:
        L += ["", f"_Warning: {res['stale_warning']}_"]
    L += ["", "## Notes"] + [f"- {n}" for n in res["notes"]]
    return "\n".join(L) + "\n"


def make_charts(res: dict, out: str) -> list[str]:
    if not charts.available():
        return []
    rows = [r for r in res["experiences"] if r["profit_usd"] is not None]
    if not rows:
        return []
    c = charts.bar_chart(Path(out) / "portfolio_profit.png", "Operating profit by experience", [f"{r['name']} (T{r['track']})" for r in rows],
                         [r["profit_usd"] for r in rows], "USD (USD-equivalent revenue − ads − operating costs)",
                         charts.footer(res["period"] or "", "portfolio file", note="Shared studio costs not allocated to experiences"),
                         annotations=[f"rev ${r['revenue_usd']:,.0f}" for r in rows])
    return [c] if c else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--portfolio", required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        res = analyze(load_json(a.portfolio))
        if a.out:
            res["charts"] = make_charts(res, a.out)
        emit("portfolio_report", res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
