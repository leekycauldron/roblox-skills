#!/usr/bin/env python3
"""Generate a decision-oriented performance report for one experience, or a studio portfolio report.

Single experience: reads the game profile and a data folder containing any of
  events.csv   player-level events (import_analytics.py --table events)
  daily.csv    daily aggregates, e.g. Creator Dashboard exports (adds impressions / QPTR)
  ads.csv      advertising report
and runs retention, funnel, monetization, advertising, anomaly and forecast analyses, then
assembles the 14-section report: summary, period, sources, data quality, KPIs, comparison with
the previous period, bottlenecks, diagnostic hypotheses, financial implications, prioritised
recommendations, proposed experiments, confidence, missing information and limitations.

Examples:
  python generate_report.py --profile game_profile.json --data data/ --kind weekly --out reports/
  python generate_report.py --profile game_profile.json --data data/ --kind launch --out reports/
  python generate_report.py --portfolio studio_portfolio.json --out reports/
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_advertising  # noqa: E402
import analyze_funnels  # noqa: E402
import analyze_monetization  # noqa: E402
import analyze_retention  # noqa: E402
import detect_anomalies  # noqa: E402
import forecast_revenue  # noqa: E402
from ralib import charts, diagnostics, stats  # noqa: E402
from ralib.events import load_events  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table, num, pct, read_table, to_number  # noqa: E402
from ralib.kpis import compare_periods, period_kpis  # noqa: E402
from ralib.metrics import Assumptions, earned_robux, safe_div  # noqa: E402
from ralib.schema import SCHEMA_DIR, validate  # noqa: E402

LABELS = {"avg_dau": "Average DAU", "new_users_per_day": "New users / day", "sessions_per_user_day": "Sessions per active user-day",
          "median_session_seconds": "Median session (min)", "median_first_session_seconds": "Median first session (min)",
          "d1_retention": "D1 retention", "d7_retention": "D7 retention", "payer_conversion_daily": "Payer conversion (daily)",
          "arpdau_robux": "ARPDAU (Robux)", "revenue_robux": "Revenue (Robux)", "participation_rate": "Gameplay participation"}


def _fmt(metric: str, v) -> str:
    if v is None:
        return "n/a"
    if metric.endswith("_seconds"):
        return f"{v / 60:.1f}"
    if metric in ("d1_retention", "d7_retention", "participation_rate"):
        return pct(v)
    if metric == "payer_conversion_daily":
        return pct(v, 2)
    if metric in ("arpdau_robux", "sessions_per_user_day"):
        return num(v, 3)
    return num(v, 0 if abs(v) >= 100 else 1)


def data_quality(es, data_dir: Path, daily_rows, ads_rows) -> dict:
    issues = []
    iq = data_dir / "import_quality.json"
    if iq.exists():
        for f in load_json(iq).get("files", []):
            for i in f.get("issues", []):
                if i["severity"] in ("warn", "error"):
                    issues.append(f"[import: {f['table']}] {i['message']}")
    else:
        issues.append("No import_quality.json next to the data: files were not passed through import_analytics.py, so duplicates, "
                      "gaps and time-zone problems were not checked.")
    cov = {}
    if es:
        sig = Counter((r["timestamp"], r["player_id"], r["event"], str(r.get("step")), str(r.get("product_id"))) for r in es.rows)
        dups = sum(c - 1 for c in sig.values() if c > 1)
        if dups / len(es.rows) > 0.001:
            issues.append(f"{dups:,} event rows look like duplicates ({dups / len(es.rows):.1%}); counts and revenue may be inflated. Re-import to de-duplicate.")
        if es.max_date > es.last_complete_date:
            issues.append(f"{es.max_date} is a partial day and is excluded from every metric.")
        n = len(es.players)
        for attr in ("device", "source", "version"):
            cov[attr] = sum(1 for p in es.players.values() if attr in p.attrs) / n
            if cov[attr] < 0.9:
                issues.append(f"Only {cov[attr]:.0%} of players carry a '{attr}' value; breakdowns by {attr} are incomplete.")
        span = (es.last_complete_date - es.min_date).days + 1
        if span < 31:
            issues.append(f"{span} complete days of data: D30 retention cannot be measured yet.")
    grade = "good" if not issues else ("usable with caveats" if len(issues) <= 3 else "poor: read results with caution")
    return {"grade": grade, "issues": issues, "attribute_coverage": cov,
            "tables": {"events": bool(es), "daily": bool(daily_rows), "ads": bool(ads_rows)}}


def proposed_experiments(diags: list[dict], k: dict, funnel: dict | None) -> list[dict]:
    out = []
    daily_new = k.get("new_users_per_day") or 0
    for d in diags[:3]:
        if d["pattern"] in ("high_revenue_negative_profit", "economy_inflation", "strong_launch_rapid_decline"):
            continue
        if d["pattern"] == "poor_onboarding" and funnel and funnel["bottlenecks"]:
            b = funnel["bottlenecks"][0]
            name, base, kind = f"Conversion {b['from']} → {b['to']}", b["step_conversion"], "new players"
        elif d["pattern"] == "high_retention_low_payer":
            name, base, kind = "7-day payer conversion of new players", (k.get("payer_conversion_daily") or 0) * 3, "new players"
        elif d["pattern"] == "high_impressions_low_qptr":
            out.append({"for": d["title"], "design": "Use Roblox thumbnail personalization (up to 5 thumbnails; Roblox allocates traffic). "
                                                     "Judge by QPTR and by first-session length of the players each thumbnail brings.",
                        "primary_metric": "qualified play-through rate", "guardrails": ["median first session", "D1 retention"]})
            continue
        else:
            name, base, kind = "D1 retention of new players", k.get("d1_retention"), "new players"
        if not base or not 0 < base < 1:
            continue
        exp = {"for": d["title"], "hypothesis": d["proposed_intervention"], "randomization_unit": "player", "population": kind,
               "primary_metric": name, "baseline": base, "guardrails": ["D1 retention", "median session length", "payer conversion"],
               "sizes": []}
        for mde in (0.10, 0.20):
            try:
                n = stats.sample_size_proportions(base, mde)
                exp["sizes"].append({"mde_relative": mde, "users_per_arm": n,
                                     "days_at_current_traffic": (max(14, -(-2 * n // max(1, int(daily_new))))) if daily_new else None})
            except ValueError:
                pass
        out.append(exp)
    return out


def experience_report(profile: dict, data_dir: Path, kind: str = "weekly", out: str | None = None) -> dict:
    schema_problems = validate(profile, load_json(SCHEMA_DIR / "game_profile.json"))
    A = Assumptions(profile.get("assumptions"))
    ev_path, daily_path, ads_path = data_dir / "events.csv", data_dir / "daily.csv", data_dir / "ads.csv"
    es = load_events(str(ev_path), last_complete_date=profile.get("last_complete_date")) if ev_path.exists() else None
    daily_rows = read_table(daily_path) if daily_path.exists() else []
    ads_rows = read_table(ads_path) if ads_path.exists() else []
    if not es and not daily_rows:
        raise DataError(f"No events.csv or daily.csv found in {data_dir}. Import data first (import_analytics.py) or see "
                        "references/roblox-analytics.md for how to export it.")
    missing, limitations, sections = [], [], {}
    if schema_problems:
        missing.append("Game profile has schema problems: " + "; ".join(schema_problems[:5]))
    dq = data_quality(es, data_dir, daily_rows, ads_rows)

    # ---- windows
    if es:
        lc = es.last_complete_date
        if kind == "daily":
            cur_w, prev_w = (lc, lc), (lc - timedelta(days=7), lc - timedelta(days=7))
            prev_label = "same weekday last week"
        elif kind == "launch":
            cur_w, prev_w = (max(es.min_date, lc - timedelta(days=6)), lc), (es.min_date, min(lc, es.min_date + timedelta(days=6)))
            prev_label = "first 7 days after launch"
        else:
            cur_w, prev_w = (lc - timedelta(days=6), lc), (lc - timedelta(days=13), lc - timedelta(days=7))
            prev_label = "previous 7 days"
        cur, prev = period_kpis(es, *cur_w), period_kpis(es, *prev_w)
        whole = period_kpis(es, es.min_date, lc)
        comparison = compare_periods(cur, prev) if prev.get("days") else []
        period = {"current": f"{cur_w[0]} to {cur_w[1]}", "comparison": f"{prev_w[0]} to {prev_w[1]} ({prev_label})",
                  "all_data": f"{es.min_date} to {lc}", "time_zone": "UTC", "last_complete_date": lc.isoformat()}
    else:
        cur = prev = whole = {}
        comparison = []
        dates = sorted(str(r["date"])[:10] for r in daily_rows if r.get("date"))
        period = {"current": f"{dates[0]} to {dates[-1]}", "comparison": "n/a", "all_data": f"{dates[0]} to {dates[-1]}", "time_zone": "UTC (assumed)"}
        limitations.append("Only daily aggregates are available: funnels, cohort segmentation and product-level analysis need an event log.")

    # ---- dashboard-only metrics (impressions, QPTR) and aggregate fallbacks
    def daily_avg(col):
        vals = []
        for r in daily_rows:
            try:
                v = to_number(r.get(col))
            except ValueError:
                v = None
            if v is not None:
                vals.append(v)
        return (sum(vals) / len(vals)) if vals else None
    k = dict(whole)
    k["qptr"], k["impressions_per_day"] = daily_avg("qptr"), daily_avg("impressions")
    if not es:
        k.update({"avg_dau": daily_avg("dau"), "d1_retention": daily_avg("d1_retention"), "d7_retention": daily_avg("d7_retention"),
                  "payer_conversion_daily": daily_avg("payer_conversion"), "median_session_seconds": daily_avg("avg_session_seconds"),
                  "arpdau_robux": daily_avg("arpdau"), "revenue_robux": sum(to_number(r.get("revenue_robux")) or 0 for r in daily_rows)})
        limitations.append("Session length from the dashboard is a mean, used here in place of the median.")
    if k["qptr"] is None:
        missing.append("Impressions and qualified play-through rate: export the Acquisition charts from the Creator Dashboard into daily.csv "
                       "(they cannot be measured from in-experience events).")

    # ---- analyses
    extras: dict = {}
    retention = funnel = monet = ads = anomalies = forecast = None
    if es:
        retention = analyze_retention.analyze(analyze_retention.cohort_table_from_events(es, [1, 3, 7, 14, 30]), [1, 3, 7, 14, 30],
                                              benchmarks=profile.get("benchmarks"), period=period["all_data"], source="events.csv",
                                              last_complete=es.last_complete_date.isoformat())
        try:
            funnel = analyze_funnels.run(profile=profile, es=es, events_path=str(ev_path))
            if funnel["bottlenecks"]:
                b = dict(funnel["bottlenecks"][0])
                normal = [s for s in funnel["steps"] if not s["expected_low"]]
                idx = next(i for i, s in enumerate(normal) if s["name"] == b["to"])
                b["is_early"] = idx <= max(1, len(normal) // 2)
                extras["bottleneck"] = b
        except DataError as e:
            missing.append(f"Funnel analysis skipped: {e}")
        monet = analyze_monetization.analyze_events(es, profile)
        extras["economy"] = monet["economy"]
        tracked = [r for r in monet["products"] if r["viewers"] is not None]
        if tracked:
            extras["exposure_note"] = "; ".join(f"{r['name']}: {num(r['viewers'])} viewers, {pct(r['view_to_purchase'], 2)} buy" for r in tracked[:3])
        else:
            missing.append("Product exposure (`shop_impression` events): without it, low payer conversion cannot be split into 'not seen' vs 'not wanted'.")
        span = (es.last_complete_date - es.min_date).days + 1
        if span >= 21:
            early, late = period_kpis(es, es.min_date, es.min_date + timedelta(days=6)), period_kpis(es, es.last_complete_date - timedelta(days=6), es.last_complete_date)
            paid = sum(1 for p in es.players.values() if es.segment_of(p, "acquisition_type") == "paid")
            extras["dau_trend"] = {"early": early["avg_dau"], "late": late["avg_dau"], "decline": safe_div(late["avg_dau"] - early["avg_dau"], early["avg_dau"]),
                                   "paid_share": paid / len(es.players)}
        try:
            anomalies = detect_anomalies.detect(daily_rows or detect_anomalies.daily_from_events(es), profile, es.last_complete_date)
        except DataError as e:
            limitations.append(f"Anomaly scan skipped: {e}")
    elif daily_rows:
        try:
            anomalies = detect_anomalies.detect(daily_rows, profile)
        except DataError as e:
            limitations.append(f"Anomaly scan skipped: {e}")
    if ads_rows:
        by = "creative" if "creative" in ads_rows[0] else "campaign"
        ads = analyze_advertising.analyze(ads_rows, profile, by, es)
        extras["paid_vs_organic"] = ads.get("paid_vs_organic")
    elif profile.get("advertising_budget_usd_monthly"):
        missing.append("The profile lists an advertising budget but no ads.csv was supplied: acquisition cost and ROAS are unknown.")

    # ---- financials for the whole observed period
    fin = None
    rate, share = A.get("devex_usd_per_robux", required=False), A.get("creator_share", required=False)
    basis = profile.get("revenue_basis", "gross")
    rev_robux = k.get("revenue_robux")
    span_days = whole.get("days") or len(daily_rows) or 0
    if rev_robux is not None and rate is not None and (basis == "earned" or share is not None):
        earned = earned_robux(rev_robux, basis, share)
        monthly_costs = sum(v for v in (profile.get("costs_usd_monthly") or {}).values() if isinstance(v, (int, float)))
        other = monthly_costs * span_days / 30.44
        ad_spend = ads["totals"]["spend_usd"] if ads else 0.0
        usd = earned * rate
        fin = {"days": span_days, "gross_or_recorded_robux": rev_robux, "revenue_basis": basis, "earned_robux": earned, "revenue_usd": usd,
               "ad_spend_usd": ad_spend, "other_costs_usd": other, "contribution_margin_usd": usd - ad_spend,
               "profit_usd": usd - ad_spend - other, "roas": safe_div(usd, ad_spend) if ad_spend else None,
               "note": "USD-equivalent at the profile's DevEx rate; not cash received. Blended ROAS divides ALL revenue by ad spend and so overstates what ads earned."}
        extras["financial"] = fin
    else:
        missing.append("assumptions.devex_usd_per_robux" + ("" if basis == "earned" else " and assumptions.creator_share") + ": needed to express revenue in USD and compute profit.")
    if not profile.get("costs_usd_monthly"):
        missing.append("costs_usd_monthly in the profile: without operating costs, profit is overstated.")
    if profile.get("forecast"):
        try:
            forecast = forecast_revenue.run(profile)
        except DataError as e:
            missing.append(f"Forecast skipped: {e}")
    if w := A.stale_warning():
        limitations.append(w)

    diags, missing_bench = diagnostics.diagnose(k, profile, extras)
    for m in missing_bench:
        missing.append(f"Benchmark for {m} in the profile: without it this metric cannot be judged low or high (use your own targets or the "
                       "Creator Dashboard's similar-experience percentiles).")
    recs = diagnostics.prioritise(diags)
    experiments = proposed_experiments(diags, k, funnel)
    handoffs = [diagnostics.handoff(d, k) for d in diags if "roblox-analytics (owner" not in d["owner_skill"]]
    limitations += ["Diagnoses are hypotheses ranked by fit with the data; none has been tested.",
                    "Benchmarks are the profile's own configured thresholds, not universal standards.",
                    "Priority scores use default impact/effort/risk ratings per pattern; adjust them to your team's reality."]

    res = {"experience": profile.get("name"), "kind": kind, "period": period,
           "sources": [s for s, ok in (("events.csv (own instrumentation)", es), ("daily.csv (aggregates)", daily_rows), ("ads.csv (advertising report)", ads_rows)) if ok],
           "data_quality": dq, "kpis": {"current": cur, "previous": prev, "all_data": k}, "comparison": comparison,
           "retention": retention, "funnel": funnel, "monetization": monet, "advertising": ads, "anomalies": anomalies,
           "financial": fin, "forecast_summary": {n: s["summary"] for n, s in forecast["scenarios"].items()} if forecast else None,
           "diagnoses": diags, "recommendations": recs, "experiments": experiments, "handoffs": handoffs,
           "missing_information": missing, "limitations": limitations, "synthetic": bool(profile.get("synthetic"))}
    if out:
        res["charts"] = make_charts(res, es, out)
    return res


def make_charts(res, es, out) -> list[str]:
    made = []
    if not charts.available():
        return made
    p = res["period"]["all_data"]
    if es:
        dau = {d: n for d, n in es.dau().items() if d <= es.last_complete_date}
        made.append(charts.line_chart(Path(out) / "dau.png", "Daily active users", list(dau), {"DAU": list(dau.values())}, "Unique players per day (UTC)",
                                      charts.footer(p, "events.csv", f"{len(es.players):,} players")))
    if res["retention"]:
        made += analyze_retention.make_charts(res["retention"], out)
    if res["funnel"]:
        f = res["funnel"]
        made.append(charts.funnel_chart(Path(out) / "funnel.png", f"Funnel: {f['funnel']}", [s["name"] for s in f["steps"]], [s["users"] for s in f["steps"]],
                                        charts.footer(f["period"], f["source"], f"{f['steps'][0]['users']:,.0f} entrants")))
    if res["monetization"]:
        made += analyze_monetization.make_charts(res["monetization"], out)
    if res["advertising"]:
        made += analyze_advertising.make_charts(res["advertising"], out)
    return [m for m in made if m]


def to_markdown(res: dict) -> str:
    k, cur = res["kpis"]["all_data"], res["kpis"]["current"]
    L = []
    if res["synthetic"]:
        L += ["> **SYNTHETIC DEMONSTRATION DATA** — generated for testing the skill. Not a real experience.", ""]
    L += [f"# {res['kind'].capitalize()} performance report: {res['experience']}", ""]
    # 1 executive summary
    L.append("## 1. Executive summary")
    if res["diagnoses"]:
        top = res["diagnoses"][0]
        L.append(f"- **Most likely problem (hypothesis, {top['confidence']} confidence):** {top['title']}. {top['observed_evidence'][0]}.")
    else:
        L.append("- No diagnostic pattern matched at the configured benchmarks. See Missing information for what would sharpen the analysis.")
    if res["recommendations"]:
        r = res["recommendations"][0]
        L.append(f"- **Do first:** {r['action']} (owner: {r['owner_skill']}; success = {r['success_metric']}).")
    f = res["financial"]
    if f:
        L.append(f"- **Money:** ${num(f['revenue_usd'])} USD-equivalent over {f['days']} days, ad spend ${num(f['ad_spend_usd'])}, other costs ${num(f['other_costs_usd'])} → "
                 f"operating result **${num(f['profit_usd'])}**.")
    movers = [c for c in res["comparison"] if c["change"] is not None and abs(c["change"]) >= 0.1]
    if movers:
        L.append("- **Moved vs comparison period:** " + "; ".join(f"{LABELS[c['metric']]} {c['change'] * 100:+.0f}%" for c in movers[:4]) + ".")
    crit = [a for a in (res["anomalies"] or {}).get("anomalies", [])
            if a["severity"] in ("critical", "high") and a["confidence"] != "low" and a["classification"] != "possibly_noise"]
    if crit:
        L.append(f"- **Anomalies needing a look:** " + "; ".join(f"{a['date']} {a['metric']} {a['change'] * 100:+.0f}% ({a['classification']})" for a in crit[:3]) + ".")
    L.append(f"- **Data quality:** {res['data_quality']['grade']}.")
    # 2-4
    p = res["period"]
    L += ["", "## 2. Reporting period", f"- Current window: {p['current']}", f"- Compared with: {p['comparison']}", f"- All data used for diagnosis: {p['all_data']}",
          f"- Time zone: {p['time_zone']}", "", "## 3. Data sources"] + [f"- {s}" for s in res["sources"]]
    L += ["", f"## 4. Data quality assessment — {res['data_quality']['grade']}"] + ([f"- {i}" for i in res["data_quality"]["issues"]] or ["- No issues found by automated checks."])
    # 5 KPIs
    rows = []
    for m, label in LABELS.items():
        rows.append([label, _fmt(m, cur.get(m)), _fmt(m, k.get(m))])
    rows += [["Qualified play-through rate", "", pct(k.get("qptr"), 2)], ["Impressions / day", "", num(k.get("impressions_per_day"))],
             ["D30 retention", "", pct(k.get("d30_retention"))]]
    L += ["", "## 5. Key performance indicators", md_table(["KPI", "Current window", "All data"], rows)]
    if k.get("d1_n") is not None:
        L.append(f"\nRetention sample: D1 n = {k.get('d1_n', 0):,}, D7 n = {k.get('d7_n', 0):,}, D30 n = {k.get('d30_n', 0):,} (mature cohorts only).")
    # 6 comparison
    L += ["", "## 6. Comparison with the previous period"]
    if res["comparison"]:
        L.append(md_table(["KPI", "Previous", "Current", "Change", "p-value", "Note"],
                          [[LABELS[c["metric"]], _fmt(c["metric"], c["previous"]), _fmt(c["metric"], c["current"]),
                            "n/a" if c["change"] is None else f"{c['change'] * 100:+.1f}%", "" if c["p_value"] is None else f"{c['p_value']:.3f}", c["note"]]
                           for c in res["comparison"]]))
        L.append("\nChanges without a p-value are descriptive; small windows move a lot by chance.")
    else:
        L.append("No comparison window available.")
    # 7 bottlenecks
    L += ["", "## 7. Identified bottlenecks"]
    fn = res["funnel"]
    if fn and fn["bottlenecks"]:
        for b in fn["bottlenecks"]:
            L.append(f"- Funnel '{fn['funnel']}': **{b['from']} → {b['to']}** keeps {pct(b['step_conversion'])}; {b['users_lost']:,.0f} players lost"
                     + (f" ({pct(b['share_of_all_losses'])} of funnel losses)" if b["share_of_all_losses"] is not None else "") + ".")
    else:
        L.append("- No funnel data.")
    m = res["monetization"]
    if m:
        for r in m["products"]:
            if any("rarely converts" in f or "few players see" in f for f in r["flags"]):
                L.append(f"- Product '{r['name']}': " + "; ".join(r["flags"]) + ".")
        if m["concentration"]["risk"]:
            L.append(f"- Revenue concentration: top product is {pct(m['concentration']['top1_share'])} of revenue.")
    ad = res["advertising"]
    if ad:
        for g in ad["groups"]:
            if g["recommendation"] in ("replace_creative", "reduce_budget", "pause_campaign", "improve_onboarding"):
                L.append(f"- Ads, {ad['by']} '{g[ad['by']]}': **{g['recommendation']}** — {g['rationale'][0]}.")
    # 8 diagnoses
    L += ["", "## 8. Diagnostic hypotheses"]
    if not res["diagnoses"]:
        L.append("None matched. This is not a clean bill of health: see Missing information.")
    for i, d in enumerate(res["diagnoses"], 1):
        L += [f"### {i}. {d['title']} — {d['status']}, confidence {d['confidence']}",
              "- **Observed evidence:** " + " ".join(f"{e}." for e in d["observed_evidence"]),
              "- **Competing explanations:** " + "; ".join(d["competing_explanations"]) + ".",
              "- **Recommended investigation:** " + "; ".join(d["recommended_investigation"]) + ".",
              f"- **Proposed intervention:** {d['proposed_intervention']}.",
              f"- **Expected measurable outcome:** {d['expected_measurable_outcome']}.",
              f"- **Owner:** {d['owner_skill']}", ""]
    # 9 financial
    L += ["## 9. Financial implications"]
    if f:
        L += [md_table(["Item", "Value"], [
            [f"Robux recorded ({f['revenue_basis']})", num(f["gross_or_recorded_robux"])], ["Earned Robux (after platform fee)", num(f["earned_robux"])],
            ["USD-equivalent revenue", "$" + num(f["revenue_usd"], 2)], ["Ad spend", "$" + num(f["ad_spend_usd"], 2)],
            ["Contribution margin", "$" + num(f["contribution_margin_usd"], 2)], ["Other operating costs (prorated)", "$" + num(f["other_costs_usd"], 2)],
            ["Operating result", "$" + num(f["profit_usd"], 2)], ["Blended ROAS", "n/a" if f["roas"] is None else f"{f['roas']:.2f}"]]), "", f"_{f['note']}_"]
    else:
        L.append("Not computable: see Missing information.")
    fs = res["forecast_summary"]
    if fs:
        L += ["", md_table(["Forecast scenario", "Operating profit (horizon)", "Break-even DAU", "Break-even CPA", "Cash goes negative"],
                           [[n, "$" + num(s["total_operating_profit_usd"]), num(s["break_even_dau"]), "n/a" if s["break_even_cpa_usd"] is None else "$" + num(s["break_even_cpa_usd"], 3),
                             s["cash_negative_in_month"] or "no"] for n, s in fs.items()]), "", "Scenarios are what-ifs from the profile's forecast inputs, not predictions."]
    # 10 recommendations
    L += ["", "## 10. Prioritised recommendations"]
    if res["recommendations"]:
        L.append(md_table(["#", "Action", "Addresses", "Impact (1-5)", "Effort (1-5)", "Confidence", "Risk (1-5)", "Days to validate", "Owner"],
                          [[r["rank"], r["action"], r["addresses"], r["expected_impact"], r["effort"], r["confidence"], r["risk"], r["days_to_validate"], r["owner_skill"]]
                           for r in res["recommendations"]]))
    else:
        L.append("No recommendation is supported by the evidence yet. Close the gaps under Missing information first.")
    # 11 experiments
    L += ["", "## 11. Proposed experiments"]
    for e in res["experiments"]:
        if "design" in e:
            L.append(f"- **{e['for']}**: {e['design']} Primary metric: {e['primary_metric']}; guardrails: {', '.join(e['guardrails'])}.")
        else:
            sizes = "; ".join(f"±{s['mde_relative']:.0%} needs {s['users_per_arm']:,} users/arm" + (f" (~{s['days_at_current_traffic']} days)" if s["days_at_current_traffic"] else "")
                              for s in e["sizes"])
            L.append(f"- **{e['for']}**: test \"{e['hypothesis']}\" on {e['population']}, randomised by player. Primary metric: {e['primary_metric']} "
                     f"(baseline {pct(e['baseline'], 2)}); guardrails: {', '.join(e['guardrails'])}. Sample: {sizes}. Write the full spec with analyze_experiments.py design.")
    if not res["experiments"]:
        L.append("None proposed.")
    # 12 confidence
    L += ["", "## 12. Confidence levels"]
    L += [f"- {d['title']}: **{d['confidence']}**" for d in res["diagnoses"]] or ["- No diagnoses to rate."]
    L.append("- Confidence reflects sample size and how many independent signals agree. It is not a probability, and no hypothesis has been tested.")
    # 13-14
    L += ["", "## 13. Missing information"] + ([f"- {x}" for x in res["missing_information"]] or ["- Nothing critical."])
    L += ["", "## 14. Limitations"] + [f"- {x}" for x in res["limitations"]]
    if res["handoffs"]:
        L += ["", "## Handoffs to other studio skills"]
        for h in res["handoffs"]:
            L += [f"### → {h['to_skill']}: {h['problem']}", "- Evidence: " + " ".join(f"{e}." for e in h["evidence"]),
                  "- Metrics: " + ", ".join(f"{LABELS.get(a, a)} = {_fmt(a, b)}" for a, b in h["relevant_metrics"].items()),
                  "- Suspected causes (untested): " + "; ".join(h["suspected_causes"]) + ".",
                  "- Acceptance criteria: " + " ".join(f"{c}." for c in h["acceptance_criteria"]), ""]
    if res.get("charts"):
        L += ["", "## Charts"] + [f"![{Path(c).stem}]({Path(c).name})" for c in res["charts"]]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile")
    ap.add_argument("--data", help="folder with events.csv / daily.csv / ads.csv")
    ap.add_argument("--kind", default="weekly", choices=["daily", "weekly", "launch"])
    ap.add_argument("--portfolio", help="studio portfolio JSON (see templates/studio_portfolio.example.json)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        if a.portfolio:
            import analyze_portfolio
            res = analyze_portfolio.analyze(load_json(a.portfolio))
            if a.out:
                res["charts"] = analyze_portfolio.make_charts(res, a.out)
            emit("portfolio_report", res, analyze_portfolio.to_markdown(res), a.out)
            return 0
        if not a.profile or not a.data:
            raise DataError("Provide --profile and --data (or --portfolio)")
        res = experience_report(load_json(a.profile), Path(a.data), a.kind, a.out)
        md = to_markdown(res)
        for key in ("retention", "funnel", "monetization", "advertising", "anomalies"):
            if isinstance(res.get(key), dict):
                res[key].pop("_series", None)
        emit(f"{a.kind}_report", res, md, a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
