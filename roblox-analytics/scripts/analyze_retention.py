#!/usr/bin/env python3
"""Cohort retention with maturity masking and confidence intervals.

Definition (matches Roblox's dashboard): Dn retention = share of users whose FIRST play was on
cohort date C (UTC) who played again on calendar date C+n. A cohort only counts toward Dn once
date C+n is fully observed; immature cells are reported as missing, never as zero.

Inputs: a normalized events table (--events) or an aggregate cohort table (--cohorts, columns
cohort_date, cohort_size, day, retained | retention [, segment]).

Examples:
  python analyze_retention.py --events data/events.csv --out out/
  python analyze_retention.py --events data/events.csv --segment device --out out/
  python analyze_retention.py --cohorts data/cohorts.csv --last-complete-date 2026-10-05 --out out/
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts, stats  # noqa: E402
from ralib.events import EventSet, load_events  # noqa: E402
from ralib.io import DataError, ci_str, emit, md_table, parse_date, pct, read_table, to_number  # noqa: E402

DEFAULT_DAYS = [1, 3, 7, 14, 30]


def cohort_table_from_events(es: EventSet, days: list[int], segment: str | None = None) -> dict:
    """{segment: {cohort_date: {'size': n, 'retained': {day: count | None}}}}"""
    out: dict = defaultdict(lambda: defaultdict(lambda: {"size": 0, "retained": defaultdict(int)}))
    for p in es.players.values():
        if p.first_date > es.last_complete_date:
            continue
        cell = out[es.segment_of(p, segment)][p.first_date]
        cell["size"] += 1
        for n in days:
            if p.first_date + timedelta(days=n) in p.active_dates:
                cell["retained"][n] += 1
    for seg in out.values():
        for c, cell in seg.items():
            cell["retained"] = {n: (cell["retained"].get(n, 0) if c + timedelta(days=n) <= es.last_complete_date else None)
                                for n in days}
    return {s: dict(v) for s, v in out.items()}


def cohort_table_from_aggregate(rows: list[dict], last_complete: date | None) -> tuple[dict, list[int]]:
    out: dict = defaultdict(dict)
    days: set[int] = set()
    for r in rows:
        c = parse_date(r.get("cohort_date"))
        size = to_number(r.get("cohort_size"))
        if c is None or not size:
            continue
        seg = r.get("segment") or "all"
        cell = out[seg].setdefault(c, {"size": size, "retained": {}})
        pairs = []
        if r.get("day") not in (None, ""):
            n = int(to_number(r["day"]))
            ret = to_number(r.get("retained"))
            if ret is None and to_number(r.get("retention")) is not None:
                ret = to_number(r["retention"]) * size
            pairs.append((n, ret))
        for k, v in r.items():  # wide format: d1, d7, ...
            if k and k.lower().startswith("d") and k[1:].isdigit():
                val = to_number(v)
                pairs.append((int(k[1:]), None if val is None else (val * size if val <= 1 else val)))
        for n, ret in pairs:
            days.add(n)
            mature = last_complete is None or c + timedelta(days=n) <= last_complete
            cell["retained"][n] = ret if (mature and ret is not None) else None
    if not out:
        raise DataError("cohort table has no usable rows (need cohort_date, cohort_size and day/retained or d1..dN columns)")
    return dict(out), sorted(days)


def summarize(table: dict, days: list[int], conf: float = 0.95, min_cohort: int = 30) -> dict:
    """Pooled Dn across mature cohorts, per segment, with Wilson intervals."""
    res = {}
    for seg, cohorts in table.items():
        seg_out = {"cohorts": len(cohorts), "users": sum(c["size"] for c in cohorts.values()), "days": {}}
        for n in days:
            k = sz = m = 0
            for cell in cohorts.values():
                v = cell["retained"].get(n)
                if v is not None:
                    k += v
                    sz += cell["size"]
                    m += 1
            lo, hi = stats.wilson_ci(k, sz, conf)
            seg_out["days"][n] = {
                "retention": (k / sz) if sz else None, "ci": (lo, hi), "retained": k, "users": sz,
                "mature_cohorts": m, "immature_cohorts": len(cohorts) - m,
                "low_sample": sz < min_cohort,
            }
        res[seg] = seg_out
    return res


def trend(table_seg: dict, day: int, split: date | None = None) -> dict | None:
    """Compare Dn of the earlier vs later half of mature cohorts (or before/after `split`)."""
    mature = sorted((c, cell) for c, cell in table_seg.items() if cell["retained"].get(day) is not None)
    if len(mature) < 6:
        return None
    if split is None:
        split = mature[len(mature) // 2][0]
    a = [(cell["retained"][day], cell["size"]) for c, cell in mature if c < split]
    b = [(cell["retained"][day], cell["size"]) for c, cell in mature if c >= split]
    if not a or not b:
        return None
    t = stats.two_proportion_test(sum(k for k, _ in a), sum(n for _, n in a), sum(k for k, _ in b), sum(n for _, n in b))
    t["split_date"] = split.isoformat()
    return t


def interpret(summary_all: dict, benchmarks: dict | None) -> list[dict]:
    """Shape-based observations. These are leads to investigate, not established causes."""
    obs = []
    d = {n: v["retention"] for n, v in summary_all["days"].items() if v["retention"] is not None and not v["low_sample"]}
    for n, v in summary_all["days"].items():
        if v["retention"] is None:
            obs.append({"kind": "immature", "text": f"D{n}: no mature cohort yet; not reported (do not read as 0%)."})
        elif v["low_sample"]:
            obs.append({"kind": "low_sample", "text": f"D{n}: only {v['users']:,.0f} users in mature cohorts; treat as indicative."})
    if 1 in d and 7 in d and d[1] > 0:
        ratio = d[7] / d[1]
        obs.append({"kind": "shape", "d7_over_d1": ratio,
                    "text": f"D7/D1 = {ratio:.2f}: of players who come back once, the share still returning a week later. "
                            "A low ratio with a healthy D1 points at mid-term content/goals; a low D1 itself points at the first session."})
    if 7 in d and 30 in d and d[7] > 0:
        ratio = d[30] / d[7]
        obs.append({"kind": "shape", "d30_over_d7": ratio,
                    "text": f"D30/D7 = {ratio:.2f}: long-term stickiness of week-one survivors (content depth, social ties, live ops)."})
    for n, v in d.items():
        b = (benchmarks or {}).get(f"d{n}_retention")
        if b:
            lo, hi = b.get("weak"), b.get("strong")
            src = b.get("source", "profile benchmark")
            if lo is not None and v < lo:
                obs.append({"kind": "benchmark", "text": f"D{n} {pct(v)} is below the configured weak threshold {pct(lo)} ({src})."})
            elif hi is not None and v >= hi:
                obs.append({"kind": "benchmark", "text": f"D{n} {pct(v)} meets the configured strong threshold {pct(hi)} ({src})."})
    return obs


def analyze(table: dict, days: list[int], *, benchmarks=None, split: date | None = None, conf=0.95,
            period="", source="", segment=None, last_complete=None) -> dict:
    summary = summarize(table, days, conf)
    result = {"definition": "classic calendar-day retention on first-play cohorts, UTC; immature cohorts excluded",
              "period": period, "source": source, "segment": segment, "days": days,
              "last_complete_date": last_complete, "summary": summary, "cohorts": {}}
    for seg, cohorts in table.items():
        result["cohorts"][seg] = [{"cohort_date": c.isoformat(), "size": cell["size"],
                                   **{f"d{n}": (None if cell["retained"].get(n) is None else cell["retained"][n] / cell["size"])
                                      for n in days}} for c, cell in sorted(cohorts.items())]
    if len(table) == 1:
        seg = next(iter(table))
        result["observations"] = interpret(summary[seg], benchmarks)
        result["trend"] = {f"d{n}": trend(table[seg], n, split) for n in days if n in (1, 7)}
    else:
        # each segment vs. all others pooled, Holm-adjusted per day
        comps = []
        for n in days:
            tests = []
            for seg in table:
                a = summary[seg]["days"][n]
                rk = sum(summary[s]["days"][n]["retained"] for s in table if s != seg)
                rn = sum(summary[s]["days"][n]["users"] for s in table if s != seg)
                if a["users"] and rn:
                    t = stats.two_proportion_test(rk, rn, a["retained"], a["users"], conf)
                    tests.append({"day": n, "segment": seg, "retention": a["retention"], "rest": t["p1"],
                                  "diff": t["diff"], "diff_ci": t["diff_ci"], "p_value": t["p_value"], "users": a["users"]})
            for t, adj in zip(tests, stats.holm([t["p_value"] for t in tests])):
                t["p_adjusted"] = adj
                t["significant"] = adj is not None and adj < (1 - conf)
            comps += tests
        result["segment_comparisons"] = comps
    return result


def to_markdown(res: dict) -> str:
    L = [f"# Retention analysis{' by ' + res['segment'] if res.get('segment') else ''}", "",
         f"- Period: {res['period']}  |  Source: {res['source']}",
         f"- Definition: {res['definition']}",
         f"- Last fully observed date: {res.get('last_complete_date')}", ""]
    rows = []
    for seg, s in res["summary"].items():
        for n, v in s["days"].items():
            rows.append([seg, f"D{n}", pct(v["retention"]), ci_str(v["ci"]), f"{v['users']:,.0f}",
                         f"{v['mature_cohorts']} / {v['mature_cohorts'] + v['immature_cohorts']}",
                         "low sample" if v["low_sample"] and v["retention"] is not None else ("immature" if v["retention"] is None else "")])
    L.append(md_table(["Segment", "Day", "Retention", "95% CI", "Users (mature)", "Mature cohorts", "Flag"], rows))
    L.append("")
    for o in res.get("observations", []):
        L.append(f"- {o['text']}")
    for k, t in (res.get("trend") or {}).items():
        if t and t.get("p_value") is not None:
            L.append(f"- {k.upper()} before vs from {t['split_date']}: {pct(t['p1'])} → {pct(t['p2'])} "
                     f"(diff {t['diff'] * 100:+.1f} pp, 95% CI {t['diff_ci'][0] * 100:+.1f} to {t['diff_ci'][1] * 100:+.1f} pp, p = {t['p_value']:.3f}). "
                     "A before/after difference is not proof the change caused it.")
    sig = [c for c in res.get("segment_comparisons", []) if c["significant"]]
    if res.get("segment_comparisons") is not None:
        L.append("")
        L.append("## Segments that differ from the rest (Holm-adjusted)")
        if sig:
            L.append(md_table(["Day", "Segment", "Retention", "Rest", "Diff (pp)", "Adj. p", "Users"],
                              [[f"D{c['day']}", c["segment"], pct(c["retention"]), pct(c["rest"]), f"{c['diff'] * 100:+.1f}",
                                f"{c['p_adjusted']:.4f}", f"{c['users']:,.0f}"] for c in sig]))
        else:
            L.append("No segment differs significantly after correction for multiple comparisons.")
    return "\n".join(L) + "\n"


def make_charts(res: dict, out_dir: str) -> list[str]:
    if not charts.available():
        return []
    made = []
    foot = charts.footer(res["period"], res["source"], note="Shaded = 95% Wilson interval; immature cohorts excluded")
    days = res["days"]
    series, bands = {}, {}
    for seg, s in list(res["summary"].items())[:8]:
        ys = [s["days"][n]["retention"] for n in days]
        if any(y is not None for y in ys):
            series[f"{seg} (n={s['users']:,.0f})"] = [float("nan") if y is None else y for y in ys]
            bands[f"{seg} (n={s['users']:,.0f})"] = ([float("nan") if s["days"][n]["ci"][0] is None else s["days"][n]["ci"][0] for n in days],
                                                     [float("nan") if s["days"][n]["ci"][1] is None else s["days"][n]["ci"][1] for n in days])
    if series:
        made.append(charts.line_chart(Path(out_dir) / "retention_curve.png", "Retention curve (share of cohort returning on day N)",
                                      [f"D{n}" for n in days], series, "Retention", foot, pct_axis=True, bands=bands))
    seg = "all" if "all" in res["cohorts"] else next(iter(res["cohorts"]))
    rows = res["cohorts"][seg]
    if rows:
        made.append(charts.heatmap(Path(out_dir) / "retention_heatmap.png", f"Cohort retention heatmap ({seg})",
                                   [f"{r['cohort_date']} (n={r['size']:,.0f})" for r in rows], [f"D{n}" for n in days],
                                   [[r[f"d{n}"] for n in days] for r in rows], charts.footer(res["period"], res["source"])))
    return [m for m in made if m]


def run(events_path=None, cohorts_path=None, days=None, segment=None, tz=None, last_complete=None, lag=0,
        benchmarks=None, split=None, out=None, source=None) -> dict:
    days = days or DEFAULT_DAYS
    if events_path:
        es = load_events(events_path, tz, last_complete, lag)
        table = cohort_table_from_events(es, days, segment)
        period = f"{es.min_date} to {es.last_complete_date} (UTC)"
        lc = es.last_complete_date.isoformat()
    elif cohorts_path:
        table, found = cohort_table_from_aggregate(read_table(cohorts_path), parse_date(last_complete))
        days = found
        all_dates = [c for seg in table.values() for c in seg]
        period = f"cohorts {min(all_dates)} to {max(all_dates)}"
        lc = last_complete
    else:
        raise DataError("Provide --events or --cohorts")
    res = analyze(table, days, benchmarks=benchmarks, split=parse_date(split), period=period,
                  source=source or Path(events_path or cohorts_path).name, segment=segment, last_complete=lc)
    if out:
        res["charts"] = make_charts(res, out)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events")
    ap.add_argument("--cohorts")
    ap.add_argument("--days", default="1,3,7,14,30")
    ap.add_argument("--segment", help="device | source | version | region | mode | campaign | creative | variant | "
                                      "payer_status | acquisition_type | first_week")
    ap.add_argument("--split-date", help="compare cohorts before vs from this date (e.g. an update)")
    ap.add_argument("--tz", help="zone for timestamps without one (default UTC)")
    ap.add_argument("--last-complete-date", help="last fully observed UTC date (default: inferred)")
    ap.add_argument("--reporting-lag-days", type=int, default=0)
    ap.add_argument("--profile", help="game profile JSON (for benchmarks)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        benchmarks = None
        if a.profile:
            from ralib.io import load_json
            benchmarks = load_json(a.profile).get("benchmarks")
        res = run(a.events, a.cohorts, [int(x) for x in a.days.split(",")], a.segment, a.tz, a.last_complete_date,
                  a.reporting_lag_days, benchmarks, a.split_date, a.out)
        emit("retention" + (f"_by_{a.segment}" if a.segment else ""), res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
