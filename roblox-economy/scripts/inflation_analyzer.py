#!/usr/bin/env python3
"""Sources, sinks and inflation analysis.

  python inflation_analyzer.py --profile P.json [--sim sim.json | --players 1000 --days 30 --seed 1]

Uses a saved player_simulator.py result (--sim) or runs a simulation. Measures
currency created and removed, source and sink shares, balances by stage, wealth
concentration and purchasing power, and separates fixed-price economies from
player-driven trading economies. A growing balance alone is never reported as
inflation; purchasing power has to change.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.flows import analyze_flows  # noqa: E402
from econlib.runner import default_workers, simulate_population  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--sim", help="existing simulation result JSON from player_simulator.py")
    ap.add_argument("--archetypes-file")
    ap.add_argument("--players", type=int, default=1000)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args()
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    if args.sim:
        sim = P.read_json(args.sim)
        if sim.get("profile", {}).get("hash") not in (None, P.profile_hash(prof)):
            warns.append("The simulation file was produced from a different version of this profile.")
    else:
        sim = simulate_population(prof, cat, P.load_players(args.archetypes_file), args.players, args.days, args.seed,
                                  args.workers or default_workers())
    res = analyze_flows(prof, sim, cat, cli.load_targets(args))
    res["warnings"] = warns
    res["simulation_config"] = sim.get("config")
    lines = ["%s - %s" % (prof["meta"]["name"], res["economy_type"])]
    for c, r in res["currencies"].items():
        ratio = r["sink_source_ratio"]
        lines.append("  %-10s in %-10s out %-10s spent/earned %s  offline share %.0f%%  Gini %s" % (
            c, num.fmt(r["total_in"]), num.fmt(r["total_out"]), "%.0f%%" % (100 * ratio) if ratio is not None else "n/a",
            100 * (r["offline_share"] or 0), "%.2f" % r["final_gini"] if r["final_gini"] is not None else "n/a"))
    lines.append("  purchasing power of %s (median player):" % res["primary_currency"])
    for r in res["purchasing_power"]:
        lines.append("    %-14s balance = %-8s of income | next purchase in %-8s | nothing to buy: %.0f%%" % (
            r["checkpoint"], num.fmt_minutes(r["balance_in_minutes_of_income_p50"]), num.fmt_minutes(r["next_purchase_wait_p50"]), 100 * r["nothing_to_buy_share"]))
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
