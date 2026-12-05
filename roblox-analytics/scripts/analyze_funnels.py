#!/usr/bin/env python3
"""Funnel conversion, drop-off, timing and bottleneck ranking.

A funnel is an ordered list of steps. Each step is matched by a `where` clause on event columns
(e.g. {"event": "funnel_step", "funnel": "onboarding", "step": 2}) or by the special
{"special": "returned_another_day", "within_days": 7}. Define funnels in the game profile
(`funnels`) or let the script auto-detect the largest `funnel_step` funnel in the data.

Only players whose observation window is complete are counted, so recent joiners cannot
depress late steps (right-censoring).

Examples:
  python analyze_funnels.py --events data/events.csv --out out/
  python analyze_funnels.py --events data/events.csv --profile game_profile.json --funnel new_player --segment device --out out/
  python analyze_funnels.py --steps-csv dashboard_funnel.csv --out out/      # aggregate: step_name, users[, segment]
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
from ralib.io import DataError, ci_str, emit, load_json, md_table, pct, read_table, to_number  # noqa: E402


def _match(row: dict, where: dict) -> bool:
    for k, want in where.items():
        got = row.get(k)
        if got is None:
            return False
        if isinstance(got, float) or isinstance(want, (int, float)):
            try:
                if float(got) != float(want):
                    return False
            except (TypeError, ValueError):
                return False
        elif str(got) != str(want):
            return False
    return True


def autodetect_funnel(es: EventSet) -> dict:
    counts: dict = defaultdict(int)
    names: dict = {}
    for r in es.rows_of("funnel_step"):
        if r.get("step") is None:
            continue
        f = r.get("funnel") or "onboarding"
        counts[f] += 1
        names.setdefault((f, int(r["step"])), r.get("step_name") or f"Step {int(r['step'])}")
    if not counts:
        raise DataError("No funnel definition supplied and no 'funnel_step' events found. Add a `funnels` entry to the "
                        "game profile (see schemas/game_profile.json) or instrument funnel steps.")
    f = max(counts, key=counts.get)
    steps = sorted(s for (fn, s) in names if fn == f)
    return {"name": f, "window_hours": 24, "autodetected": True,
            "steps": [{"name": names[(f, s)], "where": {"event": "funnel_step", "funnel": f, "step": s}} for s in steps]}


def compute(es: EventSet, funnel: dict, segment: str | None = None, autocomplete_skipped: bool = False) -> dict:
    steps = funnel["steps"]
    if len(steps) < 2:
        raise DataError(f"Funnel '{funnel.get('name')}' needs at least two steps")
    window = timedelta(hours=funnel.get("window_hours", 24))
    ret_days = max((s.get("within_days", 7) for s in steps if s.get("special") == "returned_another_day"), default=0)
    data_end = es.rows[-1]["ts"]
    by_player: dict = defaultdict(list)
    for r in es.rows:
        by_player[r["player_id"]].append(r)

    reached: dict = defaultdict(lambda: [0] * len(steps))
    gaps: dict = defaultdict(lambda: [[] for _ in steps])
    total_time: dict = defaultdict(list)
    excluded = 0
    for pid, rows in by_player.items():
        first = steps[0]
        t0 = next((r["ts"] for r in rows if _match(r, first["where"])), None) if "where" in first else rows[0]["ts"]
        if t0 is None:
            continue
        horizon = max(window, timedelta(days=ret_days + 1))
        if t0 + horizon > data_end + timedelta(seconds=1):
            excluded += 1
            continue
        seg = es.segment_of(es.players[pid], segment)
        times = [t0] + [None] * (len(steps) - 1)
        prev = t0
        for i, st in enumerate(steps[1:], start=1):
            t = None
            if st.get("special") == "returned_another_day":
                d0 = t0.date()
                later = sorted(d for d in es.players[pid].active_dates if d0 < d <= d0 + timedelta(days=st.get("within_days", 7)))
                if later:
                    t = next(r["ts"] for r in rows if r["date"] == later[0])
            else:
                lo = t0 if autocomplete_skipped else prev
                t = next((r["ts"] for r in rows if lo <= r["ts"] <= t0 + window and _match(r, st["where"])), None)
            times[i] = t
            if t is None and not autocomplete_skipped:
                break
            if t is not None:
                prev = t
        if autocomplete_skipped:  # Roblox dashboard semantics: a later step implies the earlier ones
            last = max((i for i, t in enumerate(times) if t is not None), default=0)
            flags = [i <= last for i in range(len(steps))]
        else:
            flags = [t is not None for t in times]
            for i in range(1, len(flags)):
                flags[i] = flags[i] and flags[i - 1]
        for i, ok in enumerate(flags):
            if ok:
                reached[seg][i] += 1
                if i and times[i] is not None and times[i - 1] is not None:
                    gaps[seg][i].append((times[i] - times[i - 1]).total_seconds())
        if flags[-1] and times[-1] is not None:
            total_time[seg].append((times[-1] - t0).total_seconds())
    if not reached:
        raise DataError(f"No players entered funnel '{funnel.get('name')}' (first step never matched, or all entrants "
                        "are too recent for the observation window)")
    return {"reached": {s: v for s, v in reached.items()}, "gaps": gaps, "total_time": total_time, "excluded_recent": excluded}


def build_result(funnel: dict, counts: dict[str, list[float]], gaps=None, total_time=None, *, conf=0.95, min_n=30,
                 period="", source="", segment=None, excluded=0) -> dict:
    steps = funnel["steps"]
    names = [s["name"] for s in steps]
    total = [sum(c[i] for c in counts.values()) for i in range(len(steps))]

    def rows_for(users: list[float], gap_lists=None) -> list[dict]:
        out = []
        for i, name in enumerate(names):
            row = {"step": i + 1, "name": name, "users": users[i], "of_start": (users[i] / users[0]) if users[0] else None,
                   "expected_low": bool(steps[i].get("expected_low"))}
            if i:
                prev = users[i - 1]
                row.update({"step_conversion": (users[i] / prev) if prev else None, "ci": stats.wilson_ci(users[i], prev, conf),
                            "dropped": prev - users[i], "relative_dropoff": (1 - users[i] / prev) if prev else None,
                            "low_sample": prev < min_n})
                g = gap_lists[i] if gap_lists else []
                row["median_seconds_from_previous"] = stats.median(g)
                row["p90_seconds_from_previous"] = stats.percentile(g, 0.9)
            out.append(row)
        return out

    all_gaps = None
    if gaps:
        all_gaps = [[x for seg in gaps.values() for x in seg[i]] for i in range(len(steps))]
    overall = rows_for(total, all_gaps)
    tt = [x for v in (total_time or {}).values() for x in v]
    res = {"funnel": funnel.get("name"), "autodetected": bool(funnel.get("autodetected")), "window_hours": funnel.get("window_hours", 24),
           "period": period, "source": source, "segment": segment, "steps": overall,
           "overall_conversion": (total[-1] / total[0]) if total[0] else None,
           "median_completion_seconds": stats.median(tt), "excluded_recent_players": excluded,
           "note": "Drop-off shows WHERE players leave, not WHY. Treat causes as hypotheses until tested."}

    # bottleneck ranking among ordinary steps
    normal = [r for r in overall[1:] if not r["expected_low"] and r["step_conversion"] is not None and not r["low_sample"]]
    ranked = sorted(normal, key=lambda r: r["step_conversion"])
    res["bottlenecks"] = []
    for r in ranked[:3]:
        others = [o["step_conversion"] for o in normal if o is not r]
        target = stats.median(others) if others else None
        gain = None
        if target and target > r["step_conversion"] and r["step_conversion"] > 0:
            gain = total[-1] * (target / r["step_conversion"] - 1)
        res["bottlenecks"].append({
            "from": names[r["step"] - 2], "to": r["name"], "step_conversion": r["step_conversion"], "ci": r["ci"],
            "users_lost": r["dropped"], "share_of_all_losses": (r["dropped"] / (total[0] - total[-1])) if total[0] > total[-1] else None,
            "median_seconds_before_step": r["median_seconds_from_previous"],
            "if_lifted_to_median_of_other_steps": {"target_conversion": target, "extra_users_completing_funnel": gain,
                                                   "assumption": "later step conversions stay unchanged (often optimistic)"},
        })

    if len(counts) > 1:
        seg_rows, tests = {}, []
        for seg, c in counts.items():
            seg_rows[seg] = rows_for(c, gaps[seg] if gaps else None)
            for i in range(1, len(steps)):
                rest_in = total[i - 1] - c[i - 1]
                rest_out = total[i] - c[i]
                if c[i - 1] >= min_n and rest_in >= min_n:
                    t = stats.two_proportion_test(rest_out, rest_in, c[i], c[i - 1], conf)
                    tests.append({"segment": seg, "step": names[i], "conversion": t["p2"], "rest": t["p1"], "diff": t["diff"],
                                  "diff_ci": t["diff_ci"], "p_value": t["p_value"], "users_in": c[i - 1]})
        for t, adj in zip(tests, stats.holm([t["p_value"] for t in tests])):
            t["p_adjusted"] = adj
            t["significant"] = adj < (1 - conf)
        res["segments"] = seg_rows
        res["segment_differences"] = sorted([t for t in tests if t["significant"]], key=lambda t: t["diff"])
        res["segment_tests_run"] = len(tests)
    return res


def fmt_secs(s) -> str:
    if s is None:
        return "n/a"
    if s < 120:
        return f"{s:.0f}s"
    if s < 7200:
        return f"{s / 60:.1f}m"
    return f"{s / 3600:.1f}h"


def to_markdown(res: dict) -> str:
    L = [f"# Funnel analysis: {res['funnel']}{' by ' + res['segment'] if res.get('segment') else ''}", "",
         f"- Period: {res['period']}  |  Source: {res['source']}  |  Window: {res['window_hours']}h from first step",
         f"- Entrants: {res['steps'][0]['users']:,.0f}; overall conversion {pct(res['overall_conversion'])}; "
         f"median completion time {fmt_secs(res['median_completion_seconds'])}"]
    if res.get("excluded_recent_players"):
        L.append(f"- {res['excluded_recent_players']:,} recent player(s) excluded because their observation window is incomplete")
    if res.get("autodetected"):
        L.append("- Funnel auto-detected from `funnel_step` events; define it in the game profile for control over steps")
    L += ["", md_table(["#", "Step", "Users", "% of start", "Step conv.", "95% CI", "Lost", "Median time from prev.", "Flag"],
                       [[r["step"], r["name"], f"{r['users']:,.0f}", pct(r["of_start"]), pct(r.get("step_conversion")) if r["step"] > 1 else "",
                         ci_str(r.get("ci")) if r["step"] > 1 else "", f"{r.get('dropped', 0):,.0f}" if r["step"] > 1 else "",
                         fmt_secs(r.get("median_seconds_from_previous")) if r["step"] > 1 else "",
                         ("expected-low step" if r["expected_low"] else "") + (" low sample" if r.get("low_sample") else "")]
                        for r in res["steps"]]), ""]
    if res["bottlenecks"]:
        L.append("## Highest-impact bottlenecks (ordinary steps, lowest conversion first)")
        for i, b in enumerate(res["bottlenecks"], 1):
            line = (f"{i}. **{b['from']} → {b['to']}**: {pct(b['step_conversion'])} continue (95% CI {ci_str(b['ci'])}); "
                    f"{b['users_lost']:,.0f} players lost" + (f" = {pct(b['share_of_all_losses'])} of all funnel losses" if b["share_of_all_losses"] is not None else "")
                    + f"; median {fmt_secs(b['median_seconds_before_step'])} spent before this step.")
            g = b["if_lifted_to_median_of_other_steps"]
            if g["extra_users_completing_funnel"]:
                line += (f" Lifting it to {pct(g['target_conversion'])} (median of the other steps) would add about "
                         f"{g['extra_users_completing_funnel']:,.0f} completions if later steps held.")
            L.append(line)
        L.append("")
    if "segment_differences" in res:
        L.append(f"## Segment differences (Holm-adjusted across {res['segment_tests_run']} tests)")
        if res["segment_differences"]:
            L.append(md_table(["Segment", "Step", "Conv.", "Rest", "Diff (pp)", "Adj. p", "Users in"],
                              [[t["segment"], t["step"], pct(t["conversion"]), pct(t["rest"]), f"{t['diff'] * 100:+.1f}",
                                f"{t['p_adjusted']:.4f}", f"{t['users_in']:,.0f}"] for t in res["segment_differences"]]))
        else:
            L.append("No segment converts significantly differently at any step.")
        L.append("")
    L.append(f"_{res['note']}_")
    return "\n".join(L) + "\n"


def run(events_path=None, steps_csv=None, profile=None, funnel_name=None, segment=None, tz=None, last_complete=None,
        out=None, autocomplete_skipped=False, es: EventSet | None = None) -> dict:
    if steps_csv:
        rows = read_table(steps_csv)
        counts: dict = defaultdict(list)
        names: list[str] = []
        for r in rows:
            name = r.get("step_name") or r.get("step") or r.get("name")
            users = to_number(r.get("users") or r.get("count"))
            if name is None or users is None:
                raise DataError(f"{steps_csv}: need columns step_name and users (optional: segment)")
            if name not in names:
                names.append(name)
            counts[r.get("segment") or "all"].append(users)
        funnel = {"name": Path(steps_csv).stem, "steps": [{"name": n} for n in names], "window_hours": "n/a (aggregate)"}
        res = build_result(funnel, dict(counts), period="as exported", source=Path(steps_csv).name,
                           segment="segment" if len(counts) > 1 else None)
    else:
        es = es or load_events(events_path, tz, last_complete)
        funnels = (profile or {}).get("funnels") or []
        if funnel_name:
            funnel = next((f for f in funnels if f["name"] == funnel_name), None)
            if not funnel:
                raise DataError(f"Funnel '{funnel_name}' not in profile; available: {[f['name'] for f in funnels]}")
        else:
            funnel = funnels[0] if funnels else autodetect_funnel(es)
        c = compute(es, funnel, segment, autocomplete_skipped)
        res = build_result(funnel, c["reached"], c["gaps"], c["total_time"], period=f"{es.min_date} to {es.max_date} (UTC)",
                           source=Path(events_path).name if events_path else "events", segment=segment, excluded=c["excluded_recent"])
    if out and charts.available():
        res["charts"] = [charts.funnel_chart(Path(out) / f"funnel_{res['funnel']}.png", f"Funnel: {res['funnel']}",
                                             [s["name"] for s in res["steps"]], [s["users"] for s in res["steps"]],
                                             charts.footer(res["period"], res["source"], f"{res['steps'][0]['users']:,.0f} entrants"))]
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--events")
    ap.add_argument("--steps-csv", help="aggregate funnel: step_name, users[, segment]")
    ap.add_argument("--profile")
    ap.add_argument("--funnel", help="funnel name from the profile (default: first, or auto-detect)")
    ap.add_argument("--segment")
    ap.add_argument("--tz")
    ap.add_argument("--last-complete-date")
    ap.add_argument("--autocomplete-skipped", action="store_true",
                    help="count earlier steps as done when a later one is seen (Roblox dashboard semantics)")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        if not a.events and not a.steps_csv:
            raise DataError("Provide --events or --steps-csv")
        res = run(a.events, a.steps_csv, load_json(a.profile) if a.profile else None, a.funnel, a.segment, a.tz,
                  a.last_complete_date, a.out, a.autocomplete_skipped)
        emit(f"funnel_{res['funnel']}" + (f"_by_{a.segment}" if a.segment else ""), res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
