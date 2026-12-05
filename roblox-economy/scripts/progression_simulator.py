#!/usr/bin/env python3
"""Deterministic progression analysis on a reference player.

  python progression_simulator.py --profile P.json [--minutes 600] [--out progression.json]
  python progression_simulator.py --curve '{"type":"exponential","base":100,"growth":1.15}' --levels 25
  python progression_simulator.py --curve @curve.json --levels 25      (use a file in PowerShell)

Reports time to first reward/purchase, time between upgrades, time to each unlock,
upgrade payback and marginal value, and flags slow onboarding, cliffs, pointless
or dominant upgrades, unreachable content, skips and runaway growth.
The reference player has efficiency 1.0, plays continuously and always takes the
best-payback purchase; use player_simulator.py for behavioural spread.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.curves import Curve, classify_growth  # noqa: E402
from econlib.progression import analyze_progression  # noqa: E402


def curve_table(spec_text, levels, decimal):
    if spec_text.startswith("@"):
        with open(spec_text[1:], "r", encoding="utf-8-sig") as f:
            spec_text = f.read()
    try:
        spec = json.loads(spec_text)
    except ValueError as e:
        raise ValueError("--curve is not valid JSON (%s). In PowerShell, put the JSON in a file and pass --curve @file.json" % e)
    num.set_mode("decimal" if decimal else "float")
    c = Curve(spec)
    vals = [c.at(n) for n in range(levels)]
    label, detail = classify_growth(vals) if levels >= 4 else ("short", {})
    print("%s  -> shape: %s %s" % (c.describe(), label, detail or ""))
    print("%6s %16s %16s %10s" % ("level", "value", "cumulative", "ratio"))
    total = num.N(0)
    for n, v in enumerate(vals):
        total += v
        ratio = num.to_float(v / vals[n - 1]) if n and vals[n - 1] != 0 else None
        print("%6d %16s %16s %10s" % (n, num.fmt(v, 4), num.fmt(total, 4), "%.4f" % ratio if ratio else "-"))
    return 0


def main():
    ap = cli.parser(__doc__, profile=False)
    ap.add_argument("--profile", help="economy profile JSON")
    ap.add_argument("--minutes", type=float, default=600.0, help="minutes of continuous play to simulate (default 600)")
    ap.add_argument("--curve", help="analyse a single curve spec (JSON) instead of a profile")
    ap.add_argument("--levels", type=int, default=25)
    ap.add_argument("--decimal", action="store_true", help="with --curve: use arbitrary-magnitude numbers")
    ap.add_argument("--no-paths", action="store_true", help="skip the exclusive-path comparison")
    args = ap.parse_args()
    if args.curve:
        return curve_table(args.curve, args.levels, args.decimal)
    if not args.profile:
        ap.error("--profile or --curve is required")
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    res = analyze_progression(prof, cat, minutes=args.minutes, targets=cli.load_targets(args), check_paths=not args.no_paths)
    res["warnings"] = warns
    m = res["measurements"]
    f = num.fmt_minutes
    lines = ["%s - progression over %s (%s)" % (prof["meta"]["name"], f(args.minutes), res["reference_player"]),
             "  first reward %s | first purchase %s (%s from income alone, ignoring starting grants) | purchases in first 15 min: %s"
             % (f(m["time_to_first_reward"]), f(m["time_to_first_purchase"]), f(m["first_purchase_from_income_alone"]), m["purchases_first_15_min"]),
             "  typical time between purchases %s | longest forced wait %s (at %s) | typical upgrade payback %s" % (f(m["median_gap"]), f(m["max_gap"]), f(m["max_gap_at"]), f(m["typical_upgrade_payback"])),
             "  all main unlocks: %s | income at end: %s/min" % (f(m["time_to_all_main_unlocks"]), num.fmt(m["final_income_per_minute"]))]
    for s in res["stages"]:
        lines.append("    stage %-22s price %-10s reached %s" % (s["id"], num.fmt(s["cost"]), f(s["reached_minute"])))
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
