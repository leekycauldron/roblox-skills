#!/usr/bin/env python3
"""Advertising / user-acquisition analysis with an explicit recommendation per creative or campaign.

Input: a normalized ads table (import_analytics.py --table ads) with at least impressions and
spend; ideally clicks, plays, new_users, d1_retained, d7_retained, attributed_robux and
attribution_method. Optionally the events table, to reconcile claimed attribution against
players actually tagged with the campaign/creative, and to compare paid with organic players.

Recommendations (one of): scale | continue_testing | replace_creative | improve_onboarding |
reduce_budget | pause_campaign | insufficient_data. This script never changes budgets: it only
advises. A high CTR or play rate is not treated as evidence of profit.

Examples:
  python analyze_advertising.py --ads data/ads.csv --profile game_profile.json --out out/
  python analyze_advertising.py --ads data/ads.csv --events data/events.csv --profile game_profile.json --by creative --out out/
  python analyze_advertising.py --ads data/ads.csv --profile game_profile.json --proposed-daily-budget 150 --out out/
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts, stats  # noqa: E402
from ralib.events import EventSet, load_events  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table, num, pct, read_table, to_number  # noqa: E402
from ralib.metrics import Assumptions, earned_robux, ltv_curve, payback_day, safe_div  # noqa: E402

DEFAULTS = {  # proposed decision thresholds - override under profile.thresholds.ads
    "min_impressions": 5000, "min_acquired": 200, "scale_roas": 1.2, "test_roas": 0.8, "pause_roas": 0.3,
    "quality_gap_relative": -0.25, "over_attribution_ratio": 1.5, "cpa_elasticities": [0.0, 0.3, 0.6],
}
SUMS = ("impressions", "clicks", "plays", "spend", "new_users", "d1_retained", "d7_retained", "attributed_robux", "playtime_7d_hours")
VERIFIED_METHODS = ("platform_reported", "cohort_tracked")


def aggregate(rows: list[dict], dim: str) -> dict:
    groups: dict = defaultdict(lambda: {k: None for k in SUMS} | {"methods": set(), "dates": set(), "currencies": set()})
    for r in rows:
        g = groups[str(r.get(dim) or "unknown")]
        for k in SUMS:
            v = to_number(r.get(k))
            if v is not None:
                g[k] = (g[k] or 0) + v
        if r.get("attribution_method"):
            g["methods"].add(str(r["attribution_method"]).lower())
        if r.get("date"):
            g["dates"].add(str(r["date"])[:10])
        g["currencies"].add(str(r.get("spend_currency") or "USD").upper())
    return dict(groups)


def tracked_from_events(es: EventSet, dim: str) -> dict:
    """Per campaign/creative: players actually tagged with it in the event log, and what they did."""
    lc = es.last_complete_date
    out: dict = defaultdict(lambda: {"users": 0, "d1_k": 0, "d1_n": 0, "d7_k": 0, "d7_n": 0, "robux": 0.0, "active_days": 0})
    for p in es.players.values():
        key = p.attrs.get(dim)
        key = key if (key and es.segment_of(p, "acquisition_type") == "paid") else "__organic__"
        t = out[key]
        t["users"] += 1
        t["robux"] += p.revenue
        t["active_days"] += len(p.active_dates)
        for n in (1, 7):
            if p.first_date + timedelta(days=n) <= lc:
                t[f"d{n}_n"] += 1
                t[f"d{n}_k"] += (p.first_date + timedelta(days=n)) in p.active_dates
    return dict(out)


def analyze(ads_rows: list[dict], profile: dict | None = None, by: str = "creative", es: EventSet | None = None,
            proposed_daily_budget: float | None = None) -> dict:
    profile = profile or {}
    th = {**DEFAULTS, **((profile.get("thresholds") or {}).get("ads") or {})}
    A = Assumptions(profile.get("assumptions"))
    basis = profile.get("revenue_basis", "gross")
    if not ads_rows:
        raise DataError("The ads table is empty.")
    if by not in ads_rows[0]:
        raise DataError(f"Column '{by}' is not in the ads table (columns: {list(ads_rows[0])}). Choose another --by.")
    groups = aggregate(ads_rows, by)
    tracked = tracked_from_events(es, by) if es else {}
    organic = tracked.get("__organic__")
    usd_per_robux = A.get("devex_usd_per_robux", required=False)
    share = A.get("creator_share", required=False)
    credit_usd = A.get("ad_credit_usd_value", required=False)
    warnings: list[str] = []
    if w := A.stale_warning():
        warnings.append(w)

    def spend_usd(g) -> float | None:
        if g["spend"] is None:
            return None
        cur = g["currencies"]
        if cur <= {"USD", "$"}:
            return g["spend"]
        if credit_usd is None:
            warnings.append(f"Spend is in {sorted(cur)}; set assumptions.ad_credit_usd_value to compare against USD revenue.")
            return None
        return g["spend"] * credit_usd

    def robux_usd(x):
        if x is None or usd_per_robux is None:
            return None
        return earned_robux(x, basis, share) * usd_per_robux

    results = []
    for name, g in groups.items():
        s_usd = spend_usd(g)
        t = tracked.get(name)
        acquired = g["new_users"] if g["new_users"] is not None else (t["users"] if t else g["plays"])
        acquired_basis = "new_users (reported)" if g["new_users"] is not None else ("players tagged in events" if t else "plays (not unique new users)")
        d1k = g["d1_retained"] if g["d1_retained"] is not None else (t["d1_k"] if t else None)
        d1n = (g["new_users"] if g["d1_retained"] is not None else (t["d1_n"] if t else None))
        d7k = g["d7_retained"] if g["d7_retained"] is not None else (t["d7_k"] if t else None)
        d7n = (g["new_users"] if g["d7_retained"] is not None else (t["d7_n"] if t else None))
        claimed = g["attributed_robux"]
        method = "/".join(sorted(g["methods"])) or ("unspecified" if claimed is not None else None)
        verified = bool(g["methods"]) and g["methods"] <= set(VERIFIED_METHODS)
        tracked_robux = t["robux"] if t else None
        attribution_flags = []
        if claimed is not None and not verified:
            attribution_flags.append(f"attributed revenue rests on '{method}', not on measured attribution: treat ROAS as an assumption")
        if claimed is not None and tracked_robux is not None and claimed > th["over_attribution_ratio"] * max(tracked_robux, 1):
            attribution_flags.append(f"claimed {claimed:,.0f} R$ vs {tracked_robux:,.0f} R$ from players actually tagged with this "
                                     f"{by}: likely counting organic revenue as ad-driven")
        best_robux = tracked_robux if tracked_robux is not None else (claimed if verified else None)
        rev_usd = robux_usd(best_robux)
        roas = safe_div(rev_usd, s_usd)
        r = {
            by: name, "days": len(g["dates"]), "impressions": g["impressions"], "clicks": g["clicks"], "plays": g["plays"],
            "spend_usd": s_usd, "ctr": safe_div(g["clicks"], g["impressions"]), "play_rate": safe_div(g["plays"], g["clicks"]),
            "cpm_usd": safe_div(s_usd, (g["impressions"] or 0) / 1000) if g["impressions"] else None,
            "cpc_usd": safe_div(s_usd, g["clicks"]), "cpp_usd": safe_div(s_usd, g["plays"]),
            "acquired": acquired, "acquired_basis": acquired_basis, "cpa_usd": safe_div(s_usd, acquired),
            "d1": safe_div(d1k, d1n), "d1_ci": stats.wilson_ci(d1k, d1n) if d1n else (None, None), "d1_n": d1n, "d1_k": d1k,
            "d7": safe_div(d7k, d7n), "d7_n": d7n,
            "claimed_attributed_robux": claimed, "attribution_method": method, "tracked_robux": tracked_robux,
            "revenue_usd_used": rev_usd, "revenue_basis_used": ("tracked players" if tracked_robux is not None else ("verified platform/cohort attribution" if verified and claimed is not None else None)),
            "roas": roas, "roas_window": "revenue observed to date (not lifetime)", "attribution_flags": attribution_flags,
            "revenue_per_acquired_usd": safe_div(rev_usd, acquired),
        }
        results.append(r)

    # quality comparison between groups (D1 of acquired), Holm-adjusted
    with_d1 = [r for r in results if r["d1_n"] and r["d1_n"] >= th["min_acquired"]]
    tests = []
    for r in with_d1:
        rk = sum(o["d1_k"] for o in with_d1 if o is not r)
        rn = sum(o["d1_n"] for o in with_d1 if o is not r)
        if rn:
            t = stats.two_proportion_test(rk, rn, r["d1_k"], r["d1_n"])
            tests.append((r, t))
    for (r, t), adj in zip(tests, stats.holm([t["p_value"] for _, t in tests])):
        r["d1_vs_others"] = {"others": t["p1"], "relative": t["relative_lift"], "p_adjusted": adj}
    ctrs = [r["ctr"] for r in results if r["ctr"] is not None]
    med_ctr = stats.median(ctrs)
    org_d1 = safe_div(organic["d1_k"], organic["d1_n"]) if organic and organic["d1_n"] else None
    paid_d1s = [r["d1"] for r in with_d1 if r["d1"] is not None]
    bench = ((profile.get("benchmarks") or {}).get("d1_retention") or {})
    all_paid_weak = bool(paid_d1s) and bench.get("weak") is not None and max(paid_d1s) < bench["weak"]
    organic_also_weak = org_d1 is not None and bench.get("weak") is not None and org_d1 < bench["weak"]

    for r in results:
        why = []
        q = r.get("d1_vs_others")
        low_quality = bool(q and q["p_adjusted"] is not None and q["p_adjusted"] < 0.05 and q["relative"] is not None
                           and q["relative"] <= th["quality_gap_relative"])
        if (r["impressions"] or 0) < th["min_impressions"] or (r["acquired"] or 0) < th["min_acquired"]:
            rec = "insufficient_data"
            why.append(f"needs ≥ {th['min_impressions']:,} impressions and ≥ {th['min_acquired']:,} acquired players "
                       f"(has {num(r['impressions'])} / {num(r['acquired'])})")
        elif low_quality:
            rec = "replace_creative" if by in ("creative", "ad_set") else "reduce_budget"
            why.append(f"D1 of acquired players {pct(r['d1'])} vs {pct(q['others'])} for the others ({q['relative'] * 100:+.0f}%, adj. p {'< 0.001' if q['p_adjusted'] < 0.001 else '= ' + format(q['p_adjusted'], '.3f')})")
            if med_ctr and r["ctr"] and r["ctr"] >= med_ctr:
                why.append(f"CTR {pct(r['ctr'], 2)} is at or above median, so it attracts clicks from players who do not stay: "
                           "check that the thumbnail shows real gameplay")
        elif all_paid_weak and organic_also_weak:
            rec = "improve_onboarding"
            why.append(f"every {by} and organic players all have D1 below the configured weak threshold ({pct(bench['weak'])}): "
                       "the leak is in the experience, not the ads; fix first-session retention before buying more traffic")
        elif r["roas"] is None:
            rec = "continue_testing"
            why.append("no trustworthy attributed revenue: ROAS unknown. Tag acquired players (campaign/creative) or use platform-reported earnings")
        elif r["roas"] >= th["scale_roas"]:
            rec = "scale"
            why.append(f"ROAS {r['roas']:.2f} ≥ {th['scale_roas']} on revenue observed so far; raise budget in steps and re-measure, since cost per player usually rises with spend")
        elif r["roas"] >= th["test_roas"]:
            rec = "continue_testing"
            why.append(f"ROAS {r['roas']:.2f} is near break-even; later revenue from retained players may tip it either way")
        elif r["roas"] < th["pause_roas"]:
            rec = "pause_campaign"
            why.append(f"ROAS {r['roas']:.2f} < {th['pause_roas']}: revenue to date recovers under a third of spend")
        else:
            rec = "reduce_budget"
            why.append(f"ROAS {r['roas']:.2f} is below {th['test_roas']}: spending more loses more unless retention or monetization improves")
        if r["attribution_flags"]:
            if r["tracked_robux"] is not None:
                why.append("the reported attribution was NOT used (ROAS here counts only players tagged with this " + by + "): " + "; ".join(r["attribution_flags"]))
            else:
                why += r["attribution_flags"]
        r["recommendation"], r["rationale"] = rec, why
        r.pop("d1_k", None)

    total_spend = sum(r["spend_usd"] or 0 for r in results)
    total_claimed = sum(r["claimed_attributed_robux"] or 0 for r in results)
    total_tracked = sum(r["tracked_robux"] or 0 for r in results) if es else None
    all_rev = sum(p.revenue for p in es.players.values()) if es else None
    if all_rev is not None and total_claimed > all_rev * 1.02:
        warnings.append(f"Ads claim {total_claimed:,.0f} R$ but the whole experience recorded {all_rev:,.0f} R$ in the same event data: attribution is overstated.")
    paid_vs_organic = None
    if organic:
        paid = [t for k, t in tracked.items() if k != "__organic__"]
        pk, pn = sum(t["d1_k"] for t in paid), sum(t["d1_n"] for t in paid)
        if pn and organic["d1_n"]:
            t = stats.two_proportion_test(organic["d1_k"], organic["d1_n"], pk, pn)
            paid_vs_organic = {"organic_d1": t["p1"], "paid_d1": t["p2"], "diff": t["diff"], "p_value": t["p_value"],
                               "organic_n": organic["d1_n"], "paid_n": pn,
                               "organic_robux_per_user": safe_div(organic["robux"], organic["users"]),
                               "paid_robux_per_user": safe_div(sum(t["robux"] for t in paid), sum(t["users"] for t in paid))}

    res = {"by": by, "period": f"{min(d for g in groups.values() for d in g['dates'] or ['n/a'])} to {max(d for g in groups.values() for d in g['dates'] or ['n/a'])}",
           "source": "ads table" + (" + events" if es else ""), "groups": sorted(results, key=lambda r: -(r["spend_usd"] or 0)),
           "totals": {"spend_usd": total_spend, "claimed_attributed_robux": total_claimed, "tracked_robux": total_tracked},
           "paid_vs_organic": paid_vs_organic, "thresholds": th, "warnings": sorted(set(warnings)),
           "notes": ["ROAS uses revenue observed so far from acquired players, converted to USD-equivalent at the DevEx rate in the profile.",
                     "Organic uplift caused by ads (higher ranking, word of mouth) is not measured here and must not be assumed.",
                     "Recommendations are advice for a human to act on; no budget is changed by this tool."]}
    if proposed_daily_budget is not None:
        res["budget_scenario"] = budget_scenario(results, profile, A, proposed_daily_budget, th)
    return res


def budget_scenario(results: list[dict], profile: dict, A: Assumptions, proposed: float, th: dict) -> dict:
    spend = sum(r["spend_usd"] or 0 for r in results)
    acquired = sum(r["acquired"] or 0 for r in results)
    days = max((r["days"] for r in results), default=0)
    if not spend or not acquired or not days:
        return {"verdict": "insufficient_data", "reason": "need spend, acquired players and dates to model a budget change"}
    current_daily = spend / days
    cpa = spend / acquired
    d1 = safe_div(sum((r["d1"] or 0) * (r["d1_n"] or 0) for r in results), sum(r["d1_n"] or 0 for r in results if r["d1"] is not None))
    d7 = safe_div(sum((r["d7"] or 0) * (r["d7_n"] or 0) for r in results), sum(r["d7_n"] or 0 for r in results if r["d7"] is not None))
    points = {n: v for n, v in ((1, d1), (7, d7)) if v}
    horizon = int(A.get("ltv_horizon_days", required=False, default=90))
    arpdau_usd = A.get("paid_arpdau_usd", required=False)
    if arpdau_usd is None:
        rev = sum(r["revenue_usd_used"] or 0 for r in results)
        note_arpdau = "value per active day derived from revenue-to-date per acquired player ÷ expected active days so far (rough)"
        from ralib.metrics import expected_active_days
        ead = expected_active_days(points, min(days, horizon)) if len(points) >= 2 else None
        arpdau_usd = safe_div(safe_div(rev, acquired), ead)
    else:
        note_arpdau = "assumptions.paid_arpdau_usd"
    cum, curve_note = ltv_curve(points, arpdau_usd, horizon)
    if cum is None:
        return {"verdict": "insufficient_data", "reason": f"cannot estimate value per acquired player: {curve_note}",
                "current_daily_budget_usd": current_daily, "current_cpa_usd": cpa}
    ltv = cum[-1]
    max_payback = ((profile.get("thresholds") or {}).get("max_payback_days"))
    rows = []
    for e in th["cpa_elasticities"]:
        new_cpa = cpa * (proposed / current_daily) ** e if proposed > 0 else cpa
        extra_users = max(0.0, proposed - current_daily) / new_cpa if proposed > current_daily else 0.0
        margin = ltv - new_cpa
        pb = payback_day(cum, new_cpa)
        rows.append({"cpa_elasticity": e, "projected_cpa_usd": new_cpa, "ltv_usd_at_horizon": ltv, "margin_per_user_usd": margin,
                     "payback_day": pb, "extra_users_per_day": extra_users, "extra_daily_profit_at_horizon_usd": extra_users * margin})
    worst = rows[-1]
    ok = worst["margin_per_user_usd"] > 0 and (max_payback is None or (worst["payback_day"] is not None and worst["payback_day"] <= max_payback))
    mid_ok = rows[len(rows) // 2]["margin_per_user_usd"] > 0
    verdict = "justified" if ok else ("marginal: test a smaller step" if mid_ok else "not_justified")
    return {"current_daily_budget_usd": current_daily, "proposed_daily_budget_usd": proposed, "current_cpa_usd": cpa,
            "ltv_horizon_days": horizon, "value_per_active_day_usd": arpdau_usd, "value_basis": note_arpdau, "retention_curve": curve_note,
            "max_payback_days": max_payback, "scenarios": rows, "verdict": verdict,
            "assumptions": ["All rows in the ads table are pooled: to judge scaling one creative or campaign, pass a table filtered to it",
                            "CPA rises with budget as (budget ratio)^elasticity; the true elasticity is unknown until tested",
                            f"LTV is capped at {horizon} days and extrapolated from early retention: an estimate, not a measurement",
                            "Cash is spent on day 0 but returns over the payback period and only after DevEx hold/processing"]}


def to_markdown(res: dict) -> str:
    by = res["by"]
    L = [f"# Advertising analysis by {by}", "", f"- Period: {res['period']}  |  Source: {res['source']}",
         f"- Total spend: ${num(res['totals']['spend_usd'], 2)}", ""]
    L.append(md_table([by, "Impr.", "CTR", "Play rate", "Spend ($)", "Acquired", "CPA ($)", "D1", "D7", "ROAS", "Recommendation"],
                      [[r[by], num(r["impressions"]), pct(r["ctr"], 2), pct(r["play_rate"]), num(r["spend_usd"], 2), num(r["acquired"]),
                        num(r["cpa_usd"], 3), f"{pct(r['d1'])}" + (f" (n={r['d1_n']:,.0f})" if r["d1_n"] else ""), pct(r["d7"]),
                        "unknown" if r["roas"] is None else f"{r['roas']:.2f}", f"**{r['recommendation']}**"] for r in res["groups"]]))
    L += ["", "## Rationale"]
    for r in res["groups"]:
        L.append(f"- **{r[by]} → {r['recommendation']}**: " + "; ".join(r["rationale"]) + f". (Acquired counted as: {r['acquired_basis']}.)")
    p = res.get("paid_vs_organic")
    if p:
        L += ["", "## Paid vs organic players (from event data)",
              f"- D1: paid {pct(p['paid_d1'])} (n={p['paid_n']:,}) vs organic {pct(p['organic_d1'])} (n={p['organic_n']:,}), "
              f"diff {p['diff'] * 100:+.1f} pp, p = {p['p_value']:.4f}",
              f"- Robux per user to date: paid {num(p['paid_robux_per_user'], 2)} vs organic {num(p['organic_robux_per_user'], 2)}"]
    b = res.get("budget_scenario")
    if b:
        L += ["", "## Budget change scenario"]
        if b.get("scenarios"):
            L += [f"- Current ≈ ${num(b['current_daily_budget_usd'], 2)}/day at CPA ${num(b['current_cpa_usd'], 3)}; proposed ${num(b['proposed_daily_budget_usd'], 2)}/day",
                  f"- Value per acquired player over {b['ltv_horizon_days']} days: ${num(b['scenarios'][0]['ltv_usd_at_horizon'], 3)} ({b['retention_curve']}; {b['value_basis']})", "",
                  md_table(["CPA elasticity (assumed)", "Projected CPA ($)", "Margin/user ($)", "Payback day", "Extra users/day", "Extra profit/day at horizon ($)"],
                           [[s["cpa_elasticity"], num(s["projected_cpa_usd"], 3), num(s["margin_per_user_usd"], 3),
                             "beyond horizon" if s["payback_day"] is None else s["payback_day"], num(s["extra_users_per_day"]),
                             num(s["extra_daily_profit_at_horizon_usd"], 2)] for s in b["scenarios"]]),
                  "", f"**Verdict: {b['verdict']}**"] + [f"- Assumption: {a}" for a in b["assumptions"]]
        else:
            L.append(f"**Verdict: {b['verdict']}** — {b['reason']}")
    if res["warnings"]:
        L += ["", "## Warnings"] + [f"- {w}" for w in res["warnings"]]
    L += ["", "## Notes"] + [f"- {n}" for n in res["notes"]]
    return "\n".join(L) + "\n"


def make_charts(res: dict, out: str) -> list[str]:
    if not charts.available():
        return []
    by = res["by"]
    g = [r for r in res["groups"] if r["cpa_usd"] is not None][:12]
    made = []
    foot = charts.footer(res["period"], res["source"], note="CTR is not profitability; read alongside retention and ROAS")
    if g:
        made.append(charts.bar_chart(Path(out) / "ads_cpa.png", f"Cost per acquired player by {by}", [r[by] for r in g],
                                     [r["cpa_usd"] for r in g], "USD per acquired player", foot,
                                     annotations=[f"n={r['acquired']:,.0f}" for r in g]))
    q = [r for r in res["groups"] if r["d1"] is not None][:12]
    if q:
        errs = [[r["d1"] - (r["d1_ci"][0] or r["d1"]) for r in q], [(r["d1_ci"][1] or r["d1"]) - r["d1"] for r in q]]
        made.append(charts.bar_chart(Path(out) / "ads_d1_quality.png", f"D1 retention of acquired players by {by}", [r[by] for r in q],
                                     [r["d1"] for r in q], "D1 retention (95% CI)", foot, errors=errs, pct_axis=True,
                                     annotations=[f"n={r['d1_n']:,.0f}" for r in q]))
    return [m for m in made if m]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ads", required=True)
    ap.add_argument("--events", help="events table, to reconcile attribution and compare with organic players")
    ap.add_argument("--profile")
    ap.add_argument("--by", default="creative", help="creative | campaign | ad_set | audience | device | game_version | date")
    ap.add_argument("--proposed-daily-budget", type=float, help="USD/day to evaluate")
    ap.add_argument("--tz")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        es = load_events(a.events, a.tz) if a.events else None
        res = analyze(read_table(a.ads), load_json(a.profile) if a.profile else None, a.by, es, a.proposed_daily_budget)
        if a.out:
            res["charts"] = make_charts(res, a.out)
        emit(f"advertising_by_{a.by}", res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
