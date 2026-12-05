#!/usr/bin/env python3
"""Detect unusual days in daily metrics, robust to weekday patterns, trend and small samples.

Method (per metric): compare each day with the median of the previous 7 days on a log scale,
remove the usual effect of that weekday (learned from earlier history), and scale by a robust
spread (MAD). Days beyond the threshold are flagged with severity (size of the move and
importance of the metric) and confidence (strength of evidence, sample size, history length).
Incomplete final days are excluded. Known events (updates, ad changes) are attached as context,
not as causes. Patterns across metrics separate likely instrumentation faults from real changes.

Input: a daily table (import_analytics.py --table daily), or --events to derive one.

Examples:
  python detect_anomalies.py --daily data/daily.csv --profile game_profile.json --out out/
  python detect_anomalies.py --events data/events.csv --out out/
"""
from __future__ import annotations

import argparse
import math
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts, stats  # noqa: E402
from ralib.events import EventSet, load_events  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table, num, parse_date, read_table, to_number  # noqa: E402

# metric -> (importance 1-3, denominator column for small-sample checks, source: 'platform' or 'instrumented')
METRICS = {
    "dau": (3, None, "platform"), "new_users": (2, None, "platform"), "sessions": (1, None, "platform"),
    "avg_session_seconds": (2, "sessions", "platform"), "peak_ccu": (2, None, "platform"), "avg_ccu": (2, None, "platform"),
    "d1_retention": (3, "new_users", "platform"), "payer_conversion": (3, "dau", "platform"),
    "revenue_robux": (3, "paying_users", "platform"), "arpdau": (2, "dau", "platform"), "qptr": (2, "impressions", "platform"),
    "impressions": (1, None, "platform"), "funnel_completion_rate": (2, "new_users", "instrumented"),
    "participation_rate": (2, "dau", "instrumented"), "economy_source_per_dau": (2, "dau", "instrumented"),
    "economy_sink_per_dau": (1, "dau", "instrumented"), "cost_per_play": (2, None, "platform"),
    "ad_spend": (1, None, "platform"), "errors": (2, None, "instrumented"), "error_rate": (2, "sessions", "instrumented"),
}
DEFAULTS = {"z_threshold": 3.5, "z_high": 6.0, "min_history_days": 14, "min_denominator": 100, "min_change": 0.15}


def daily_from_events(es: EventSet) -> list[dict]:
    d: dict = defaultdict(lambda: defaultdict(float))
    seen: dict = defaultdict(lambda: defaultdict(set))
    last_step = max((r["step"] for r in es.rows_of("funnel_step") if r.get("step") is not None), default=None)
    for r in es.rows:
        day, ev = r["date"], r["event"]
        seen[day]["dau"].add(r["player_id"])
        if ev == "session_start":
            d[day]["sessions"] += 1
        elif ev == "session_end" and r.get("value") is not None:
            d[day]["_dur"] += r["value"]
            d[day]["_dur_n"] += 1
        elif ev == "purchase" and r.get("robux"):
            d[day]["revenue_robux"] += r["robux"]
            seen[day]["payers"].add(r["player_id"])
        elif ev == "economy" and r.get("amount") is not None:
            d[day]["_src" if str(r.get("flow", "")).lower().startswith("so") else "_snk"] += r["amount"]
        elif ev == "error":
            d[day]["errors"] += 1
        elif ev in ("round_start", "round_complete"):
            seen[day]["participants"].add(r["player_id"])
        elif ev == "funnel_step" and last_step is not None and r.get("step") == last_step:
            seen[day]["completers"].add(r["player_id"])
    firsts: dict = defaultdict(int)
    d1: dict = defaultdict(int)
    for p in es.players.values():
        firsts[p.first_date] += 1
        if p.first_date + timedelta(days=1) in p.active_dates:
            d1[p.first_date] += 1
    rows = []
    for day in es.complete_dates():
        dau = len(seen[day]["dau"])
        v = d[day]
        row = {"date": day.isoformat(), "dau": dau, "new_users": firsts.get(day, 0), "sessions": v.get("sessions"),
               "avg_session_seconds": (v["_dur"] / v["_dur_n"]) if v.get("_dur_n") else None,
               "revenue_robux": v.get("revenue_robux", 0.0), "paying_users": len(seen[day]["payers"]),
               "payer_conversion": len(seen[day]["payers"]) / dau if dau else None,
               "arpdau": v.get("revenue_robux", 0.0) / dau if dau else None,
               "d1_retention": (d1.get(day, 0) / firsts[day]) if firsts.get(day) and day + timedelta(days=1) <= es.last_complete_date else None,
               "economy_source_per_dau": (v["_src"] / dau) if dau and "_src" in v else None,
               "economy_sink_per_dau": (v["_snk"] / dau) if dau and "_snk" in v else None,
               "participation_rate": (len(seen[day]["participants"]) / dau) if dau and any(seen[x]["participants"] for x in seen) else None,
               "funnel_completion_rate": (len(seen[day]["completers"]) / firsts[day]) if firsts.get(day) and last_step else None,
               "errors": v.get("errors") if any("errors" in d[x] for x in d) else None}
        rows.append(row)
    return rows


def detect_series(dates: list[date], values: list, cfg: dict) -> list[dict]:
    """Return anomaly candidates for one metric. values may contain None."""
    out = []
    resid: list = [None] * len(values)
    for i, v in enumerate(values):
        prev = [x for x in values[max(0, i - 7):i] if x is not None and x > 0]
        if v is None or len(prev) < 4:
            continue
        base = stats.median(prev)
        resid[i] = (math.log(max(v, 1e-9) / base), base)
    for i, v in enumerate(values):
        if resid[i] is None:
            continue
        hist = [(dates[j].weekday(), resid[j][0]) for j in range(i) if resid[j] is not None]
        if len(hist) < cfg["min_history_days"] - 7:
            continue
        same = [r for wd, r in hist if wd == dates[i].weekday()]
        weekday_effect = stats.median(same) if len(same) >= 2 else 0.0
        effects = {}
        for wd in range(7):
            s = [r for w, r in hist if w == wd]
            effects[wd] = stats.median(s) if len(s) >= 2 else 0.0
        adj_hist = [r - effects[wd] for wd, r in hist]
        scale = max(1.4826 * (stats.mad(adj_hist) or 0.0), 0.03)
        adj = resid[i][0] - weekday_effect
        z = adj / scale
        change = math.exp(adj) - 1
        if abs(z) >= cfg["z_threshold"] and abs(change) >= cfg["min_change"]:
            out.append({"index": i, "date": dates[i].isoformat(), "value": v, "expected": resid[i][1] * math.exp(weekday_effect),
                        "change": change, "z": z, "history_days": len(hist), "weekday_adjusted": len(same) >= 2})
    return out


def detect(rows: list[dict], profile: dict | None = None, last_complete: date | None = None, cfg: dict | None = None) -> dict:
    cfg = {**DEFAULTS, **((profile or {}).get("thresholds") or {}).get("anomalies", {}), **(cfg or {})}
    rows = sorted((r for r in rows if r.get("date")), key=lambda r: str(r["date"]))
    if len(rows) < cfg["min_history_days"] + 1:
        raise DataError(f"Need at least {cfg['min_history_days'] + 1} days of daily data to judge what is unusual; got {len(rows)}.")
    dates = [parse_date(r["date"]) for r in rows]
    excluded = []
    if last_complete:
        keep = [i for i, d in enumerate(dates) if d <= last_complete]
        excluded = [dates[i].isoformat() for i in range(len(dates)) if i not in keep]
        rows, dates = [rows[i] for i in keep], [dates[i] for i in keep]
    # fill calendar gaps with None so weekday alignment holds
    full = [dates[0] + timedelta(days=i) for i in range((dates[-1] - dates[0]).days + 1)]
    by_date = {d: r for d, r in zip(dates, rows)}
    missing_days = [d.isoformat() for d in full if d not in by_date]
    known = []
    for u in (profile or {}).get("update_history", []):
        known.append((parse_date(u.get("date")), f"update: {u.get('label') or u.get('version') or 'unnamed'}"))
    for u in (profile or {}).get("ad_changes", []):
        known.append((parse_date(u.get("date")), f"ad change: {u.get('label', 'unnamed')}"))
    for u in (profile or {}).get("known_incidents", []):
        known.append((parse_date(u.get("date")), f"incident: {u.get('label', 'unnamed')}"))

    anomalies, tested = [], []
    for metric, (importance, denom, origin) in METRICS.items():
        vals = []
        for d in full:
            r = by_date.get(d)
            try:
                vals.append(to_number(r.get(metric)) if r else None)
            except ValueError:
                vals.append(None)
        if sum(v is not None for v in vals) < cfg["min_history_days"]:
            continue
        tested.append(metric)
        for a in detect_series(full, vals, cfg):
            r = by_date[full[a["index"]]]
            n = to_number(r.get(denom)) if denom else None
            small = n is not None and n < cfg["min_denominator"]
            mag = abs(a["change"])
            sev_score = importance * (1 if mag < 0.3 else 2 if mag < 0.6 else 3)
            severity = "critical" if sev_score >= 8 else "high" if sev_score >= 6 else "medium" if sev_score >= 3 else "low"
            conf = "high" if (abs(a["z"]) >= cfg["z_high"] and not small and a["history_days"] >= 21) else ("low" if small or a["history_days"] < 14 else "medium")
            ctx = [label for kd, label in known if kd and 0 <= (full[a["index"]] - kd).days <= 2]
            anomalies.append({**a, "metric": metric, "origin": origin, "direction": "up" if a["change"] > 0 else "down", "severity": severity,
                              "confidence": conf, "denominator": n, "small_sample": small, "context": ctx})
    # cross-metric classification per date
    by_day: dict = defaultdict(list)
    for a in anomalies:
        by_day[a["date"]].append(a)
    for day, items in by_day.items():
        platform = [a for a in items if a["origin"] == "platform"]
        instrumented = [a for a in items if a["origin"] == "instrumented"]
        down_platform = [a for a in platform if a["direction"] == "down"]
        for a in items:
            if a["origin"] == "instrumented" and not platform and a["direction"] == "down" and a["change"] <= -0.8:
                a["classification"] = "likely_instrumentation"
                a["classification_reason"] = ("an instrumented metric collapsed while platform-reported activity (DAU, sessions, revenue) stayed normal: "
                                              "check that the event still fires (renamed event, removed call, rate limit, failed publish) before treating it as player behaviour")
            elif len({x["metric"] for x in down_platform}) >= 3 and a["direction"] == "down":
                a["classification"] = "broad_drop"
                a["classification_reason"] = ("several platform metrics fell together: check for a Roblox platform incident (status.roblox.com), "
                                              "an outage or a broken release before diagnosing game design")
            elif a["context"]:
                a["classification"] = "coincides_with_known_event"
                a["classification_reason"] = "timing matches " + "; ".join(a["context"]) + " (a lead to test, not proof of cause)"
            elif a["small_sample"]:
                a["classification"] = "possibly_noise"
                a["classification_reason"] = f"denominator only {a['denominator']:.0f}; rates on few users swing widely"
            else:
                a["classification"] = "unexplained"
                a["classification_reason"] = "no known event on or just before this date"
        _ = instrumented
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    anomalies.sort(key=lambda a: (order[a["severity"]], a["date"]))
    for a in anomalies:
        a.pop("index", None)
    series = {m: [(d.isoformat(), to_number(by_date[d].get(m)) if d in by_date else None) for d in full] for m in tested}
    return {"period": f"{full[0]} to {full[-1]}", "metrics_tested": tested, "anomalies": anomalies, "days": len(full),
            "excluded_incomplete_dates": excluded, "missing_dates": missing_days, "config": cfg, "_series": series,
            "notes": ["Weekday effects are learned from history; with under ~4 weeks of data, weekend moves can still be flagged.",
                      "Seasonal effects (school holidays, platform events) are not modelled: add them to known_incidents in the profile.",
                      "An anomaly is a prompt to investigate, not a diagnosis."]}


def to_markdown(res: dict) -> str:
    L = ["# Anomaly scan", "", f"- Period: {res['period']} ({res['days']} days)  |  Metrics tested: {', '.join(res['metrics_tested'])}"]
    if res["excluded_incomplete_dates"]:
        L.append(f"- Excluded as incomplete: {', '.join(res['excluded_incomplete_dates'])}")
    if res["missing_dates"]:
        L.append(f"- Dates missing from the data: {', '.join(res['missing_dates'][:10])}")
    L.append("")
    if not res["anomalies"]:
        L.append("No anomalies at the configured thresholds.")
    else:
        L.append(md_table(["Date", "Metric", "Value", "Expected", "Change", "Severity", "Confidence", "Classification"],
                          [[a["date"], a["metric"], num(a["value"], 2 if a["value"] < 10 else 0), num(a["expected"], 2 if a["expected"] < 10 else 0),
                            f"{a['change'] * 100:+.0f}%", a["severity"], a["confidence"], a["classification"]] for a in res["anomalies"]]))
        L += ["", "## Detail"]
        for a in res["anomalies"]:
            L.append(f"- **{a['date']} {a['metric']} {a['direction']} {abs(a['change']) * 100:.0f}%** ({a['severity']}, {a['confidence']} confidence): {a['classification_reason']}.")
    L += ["", "## Notes"] + [f"- {n}" for n in res["notes"]]
    return "\n".join(L) + "\n"


def make_charts(res: dict, out: str, top: int = 4) -> list[str]:
    if not charts.available():
        return []
    metrics = []
    for a in res["anomalies"]:
        if a["metric"] not in metrics:
            metrics.append(a["metric"])
    made = []
    for m in (metrics or res["metrics_tested"][:1])[:top]:
        pts = res["_series"][m]
        xs = [date.fromisoformat(d) for d, _ in pts]
        ys = [float("nan") if v is None else v for _, v in pts]
        marks = {date.fromisoformat(a["date"]): f"{a['change'] * 100:+.0f}% ({a['severity']})" for a in res["anomalies"] if a["metric"] == m}
        made.append(charts.line_chart(Path(out) / f"anomaly_{m}.png", f"{m}: daily values with flagged days", xs, {m: ys}, m,
                                      charts.footer(res["period"], "daily metrics", note="Dashed lines = flagged days"), markers=marks))
    return [x for x in made if x]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--daily")
    ap.add_argument("--events")
    ap.add_argument("--profile")
    ap.add_argument("--last-complete-date")
    ap.add_argument("--z-threshold", type=float)
    ap.add_argument("--tz")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        if a.daily:
            rows = read_table(a.daily)
        elif a.events:
            rows = daily_from_events(load_events(a.events, a.tz, a.last_complete_date))
        else:
            raise DataError("Provide --daily or --events")
        res = detect(rows, load_json(a.profile) if a.profile else None, parse_date(a.last_complete_date),
                     {"z_threshold": a.z_threshold} if a.z_threshold else None)
        if a.out:
            res["charts"] = make_charts(res, a.out)
        series = res.pop("_series")
        emit("anomalies", res, to_markdown(res), a.out)
        res["_series"] = series
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
