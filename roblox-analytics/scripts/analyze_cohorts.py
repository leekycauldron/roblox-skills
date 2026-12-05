#!/usr/bin/env python3
"""Compare player cohorts: retention, early engagement, payer conversion and revenue per user.

Cohorts are groups of players defined by a segment (acquisition source, paid vs organic, device,
game version, region, experiment variant, first-play week, payer status) or by a split date
(before vs after an update). Every metric uses only cohorts mature enough to have been observed
for the full window, and comparisons are corrected for multiple testing.

Examples:
  python analyze_cohorts.py --events data/events.csv --segment acquisition_type --out out/
  python analyze_cohorts.py --events data/events.csv --split-date 2026-09-20 --out out/     # update impact
  python analyze_cohorts.py --events data/events.csv --segment device --baseline desktop --out out/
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
from ralib.io import DataError, ci_str, emit, md_table, num, parse_date, pct  # noqa: E402

REV_DAYS = [0, 1, 3, 7, 14, 30]


def analyze(es: EventSet, segment: str | None = "acquisition_type", split_date=None, baseline: str | None = None,
            conf: float = 0.95, min_n: int = 50) -> dict:
    split = parse_date(split_date)
    lc = es.last_complete_date

    def seg_of(p):
        if split:
            return f"from_{split.isoformat()}" if p.first_date >= split else f"before_{split.isoformat()}"
        return es.segment_of(p, segment)

    groups: dict = defaultdict(list)
    for p in es.players.values():
        if p.first_date <= lc:
            groups[seg_of(p)].append(p)
    if len(groups) < 2:
        raise DataError(f"Only one cohort group found ({list(groups)}); nothing to compare. Check the segment column is populated.")

    out = {}
    for seg, players in groups.items():
        m: dict = {"users": len(players)}
        for n in (1, 7, 30):
            mature = [p for p in players if p.first_date + timedelta(days=n) <= lc]
            k = sum(1 for p in mature if p.first_date + timedelta(days=n) in p.active_dates)
            m[f"d{n}"] = {"k": k, "n": len(mature), "rate": k / len(mature) if mature else None, "ci": stats.wilson_ci(k, len(mature), conf)}
        mature7 = [p for p in players if p.first_date + timedelta(days=7) <= lc]
        k = sum(1 for p in mature7 if any(ts.date() <= p.first_date + timedelta(days=7) for ts, _, _ in p.purchases))
        m["payer_conversion_7d"] = {"k": k, "n": len(mature7), "rate": k / len(mature7) if mature7 else None,
                                    "ci": stats.wilson_ci(k, len(mature7), conf)}
        first_sessions = [p.session_seconds[0] for p in players if p.session_seconds]
        m["median_first_session_seconds"] = stats.median(first_sessions)
        m["active_days_first_7"] = (sum(sum(1 for d in p.active_dates if d <= p.first_date + timedelta(days=6)) for p in mature7) / len(mature7)
                                    if mature7 else None)
        m["revenue_per_user"] = {}
        for n in REV_DAYS:
            mat = [p for p in players if p.first_date + timedelta(days=n) <= lc]
            vals = [sum(rbx for ts, _, rbx in p.purchases if ts.date() <= p.first_date + timedelta(days=n)) for p in mat]
            m["revenue_per_user"][n] = {"mean_robux": (sum(vals) / len(vals)) if vals else None, "n": len(vals), "_values": vals}
        out[seg] = m

    if baseline is None:
        baseline = (next((s for s in out if s.startswith("before_")), None) if split
                    else ("organic" if "organic" in out else max(out, key=lambda s: out[s]["users"])))
    if baseline not in out:
        raise DataError(f"Baseline '{baseline}' not found among {sorted(out)}")
    tests = []
    for seg, m in out.items():
        if seg == baseline:
            continue
        b = out[baseline]
        for key, label in (("d1", "D1 retention"), ("d7", "D7 retention"), ("d30", "D30 retention"), ("payer_conversion_7d", "7-day payer conversion")):
            if m[key]["n"] >= min_n and b[key]["n"] >= min_n:
                t = stats.two_proportion_test(b[key]["k"], b[key]["n"], m[key]["k"], m[key]["n"], conf)
                tests.append({"segment": seg, "metric": label, "baseline": t["p1"], "value": t["p2"], "diff": t["diff"],
                              "diff_ci": t["diff_ci"], "relative_lift": t["relative_lift"], "p_value": t["p_value"],
                              "n_segment": m[key]["n"], "n_baseline": b[key]["n"]})
        a_vals, b_vals = m["revenue_per_user"][7]["_values"], b["revenue_per_user"][7]["_values"]
        if len(a_vals) >= min_n and len(b_vals) >= min_n:
            ma, sa = stats.mean_sd(a_vals)
            mb, sb = stats.mean_sd(b_vals)
            w = stats.welch_test(mb, sb, len(b_vals), ma, sa, len(a_vals), conf)
            tests.append({"segment": seg, "metric": "7-day revenue per user (Robux)", "baseline": mb, "value": ma, "diff": w.get("diff"),
                          "diff_ci": stats.bootstrap_mean_diff_ci(b_vals, a_vals, conf, 1000), "relative_lift": w.get("relative_lift"),
                          "p_value": w.get("p_value"), "n_segment": len(a_vals), "n_baseline": len(b_vals), "ci_method": "bootstrap"})
    for t, adj in zip(tests, stats.holm([t["p_value"] for t in tests])):
        t["p_adjusted"] = adj
        t["significant"] = adj is not None and adj < (1 - conf)
    for m in out.values():
        for v in m["revenue_per_user"].values():
            v.pop("_values")
    caveats = ["Cohort differences are observational: groups can differ in who they contain (device mix, intent, "
               "time of year), not only in the factor that names them."]
    if split:
        caveats.append("Before/after comparisons also pick up anything else that changed on the same dates (ads, seasonality, "
                       "platform events). Confirm with a controlled experiment where possible.")
    return {"segment": f"split at {split}" if split else segment, "baseline": baseline, "last_complete_date": lc.isoformat(),
            "period": f"{es.min_date} to {lc} (UTC)", "groups": out, "comparisons": tests, "caveats": caveats}


def to_markdown(res: dict) -> str:
    L = [f"# Cohort comparison by {res['segment']}", "", f"- Period: {res['period']}  |  Baseline: `{res['baseline']}`", ""]
    L.append(md_table(["Cohort", "Users", "D1", "D7", "D30", "7d payer conv.", "Median first session", "Active days (first 7)", "Rev/user D7 (R$)"],
                      [[s, f"{m['users']:,}", f"{pct(m['d1']['rate'])} (n={m['d1']['n']:,})", f"{pct(m['d7']['rate'])} (n={m['d7']['n']:,})",
                        f"{pct(m['d30']['rate'])} (n={m['d30']['n']:,})" if m['d30']['n'] else "immature",
                        f"{pct(m['payer_conversion_7d']['rate'], 2)}",
                        "n/a" if m["median_first_session_seconds"] is None else f"{m['median_first_session_seconds'] / 60:.1f} min",
                        num(m["active_days_first_7"], 2), num(m["revenue_per_user"][7]["mean_robux"], 2)]
                       for s, m in sorted(res["groups"].items())]))
    L += ["", "## Differences vs baseline (Holm-adjusted)"]
    if res["comparisons"]:
        rows = []
        for t in res["comparisons"]:
            is_rate = "Robux" not in t["metric"]
            f = (lambda x: pct(x, 2)) if is_rate else (lambda x: num(x, 2))
            ci = t["diff_ci"]
            ci_txt = "n/a" if not ci or ci[0] is None else (f"{ci[0] * 100:+.2f} to {ci[1] * 100:+.2f} pp" if is_rate else f"{ci[0]:+.2f} to {ci[1]:+.2f}")
            rows.append([t["segment"], t["metric"], f(t["baseline"]), f(t["value"]),
                         "n/a" if t["relative_lift"] is None else f"{t['relative_lift'] * 100:+.1f}%", ci_txt,
                         "n/a" if t["p_adjusted"] is None else f"{t['p_adjusted']:.4f}", "yes" if t["significant"] else "no",
                         f"{t['n_segment']:,} / {t['n_baseline']:,}"])
        L.append(md_table(["Cohort", "Metric", "Baseline", "Cohort value", "Rel. change", "95% CI of diff", "Adj. p", "Significant", "n cohort / baseline"], rows))
    else:
        L.append("No comparison had enough mature users on both sides.")
    L.append("")
    L += [f"- {c}" for c in res["caveats"]]
    return "\n".join(L) + "\n"


def make_charts(res: dict, out: str) -> list[str]:
    if not charts.available():
        return []
    series = {}
    for s, m in sorted(res["groups"].items())[:8]:
        series[f"{s} (n={m['users']:,})"] = [float("nan") if m["revenue_per_user"][n]["mean_robux"] is None else m["revenue_per_user"][n]["mean_robux"]
                                             for n in REV_DAYS]
    c = charts.line_chart(Path(out) / "cohort_revenue_per_user.png", "Cumulative revenue per user by days since first play",
                          [f"D{n}" for n in REV_DAYS], series, "Robux per user (as recorded in events)",
                          charts.footer(res["period"], "events", note="Only cohorts observed for the full window are included at each point"))
    return [c] if c else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events", required=True)
    ap.add_argument("--segment", default="acquisition_type")
    ap.add_argument("--split-date", help="compare players first seen before vs from this date")
    ap.add_argument("--baseline")
    ap.add_argument("--tz")
    ap.add_argument("--last-complete-date")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        es = load_events(a.events, a.tz, a.last_complete_date)
        res = analyze(es, a.segment, a.split_date, a.baseline)
        if a.out:
            res["charts"] = make_charts(res, a.out)
        emit("cohorts", res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
