#!/usr/bin/env python3
"""Monte Carlo simulation of virtual players (archetypes) through an economy.

  python player_simulator.py --profile P.json --players 10000 --days 30 --seed 42 --workers 6 --out sim.json

Reports distributions (p10/p25/median/p75/p90), never averages alone, for the
first session, first day, first week, first month and the end of the horizon.
Results are reproducible: the same seed gives the same output for any worker count.
Archetype behaviour and Robux spending are explicit assumptions from the
archetype file (default: templates/default_player_profiles.json).
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.runner import default_workers, simulate_population  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--archetypes-file", help="player archetypes JSON (schemas/player_profile.json)")
    ap.add_argument("--archetypes", help="comma-separated archetype ids to include (default: all)")
    ap.add_argument("--players", type=int, default=1000)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=0, help="processes to use (0 = auto)")
    ap.add_argument("--max-play-minutes", type=float, help="stop each player after this much play time (e.g. 15 for onboarding studies)")
    ap.add_argument("--no-spending", action="store_true", help="ignore Robux spending rules (free-to-play baseline)")
    ap.add_argument("--csv", help="also write milestones as CSV to this path")
    args = ap.parse_args()
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    players = P.load_players(args.archetypes_file)
    workers = args.workers or default_workers()
    t = time.time()
    res = simulate_population(prof, cat, players, args.players, args.days, args.seed, workers,
                              archetype_ids=args.archetypes.split(",") if args.archetypes else None,
                              max_play_minutes=args.max_play_minutes, spending=not args.no_spending)
    res["warnings"] = warns
    res["runtime_seconds"] = round(time.time() - t, 2)
    f = num.fmt_minutes
    ov = res["overall"]
    lines = ["%s - %d players x %d days, seed %d, %s mode, %.1fs" % (prof["meta"]["name"], args.players, args.days, args.seed, res["config"]["number_mode"], res["runtime_seconds"]),
             "  %-34s %7s %9s %9s %9s %9s %9s" % ("milestone (play time)", "reached", "p10", "p25", "median", "p75", "p90")]
    ms = ov["milestones"]
    keys = sorted([k for k in ms if k.startswith(("first_purchase", "unlock:", "prestige:", "all_main", "collection_complete"))],
                  key=lambda k: ms[k]["play_minutes"]["p50"] or 0)
    for k in keys[:18]:
        pm = ms[k]["play_minutes"]
        lines.append("  %-34s %6.0f%% %9s %9s %9s %9s %9s" % (k[:34], 100 * ms[k]["reached_share"], f(pm["p10"]), f(pm["p25"]), f(pm["p50"]), f(pm["p75"]), f(pm["p90"])))
    lines.append("  stalled %.1f%% | truncated %.1f%% | simulated payers %.1f%%" % (100 * ov["stalled_share"], 100 * ov["truncated_share"], 100 * ov["payer_share"]))
    lines.append("  by archetype (median): " + "; ".join("%s play %s, longest time between purchases %s" % (a, f(g["play_minutes"]["p50"]), f(g["max_gap"]["p50"]))
                                                         for a, g in res["archetypes"].items() if g.get("n")))
    for a, g in res["archetypes"].items():
        if g.get("spending_assumption"):
            lines.append("  spending assumption [%s]: %s" % (a, g["spending_assumption"]))
    if args.csv:
        rows = []
        for scope, g in [("overall", ov)] + list(res["archetypes"].items()):
            for k, m in (g.get("milestones") or {}).items():
                pm = m["play_minutes"]
                rows.append([scope, k, g.get("n"), m["reached_share"], pm["p10"], pm["p25"], pm["p50"], pm["p75"], pm["p90"]])
        cli.write_csv(args.csv, ["scope", "milestone", "players", "reached_share", "p10", "p25", "p50", "p75", "p90"], rows)
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
