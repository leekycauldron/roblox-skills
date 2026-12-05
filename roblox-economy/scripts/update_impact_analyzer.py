#!/usr/bin/env python3
"""Compare the current economy with a proposed update before it ships.

  python update_impact_analyzer.py --before current.json --after proposed.json [--players 300 --days 14 --veteran-days 14]
  python update_impact_analyzer.py --after with_event.json --strip-events      (event analysis: before = same profile without events)

Simulates both versions with identical archetypes and seeds for new players, and
for veterans who played the current version first. Reports progression-time and
income changes, purchasing power, winners and losers, inflation risk, skips,
monetization conflicts and anything that takes value away from existing players.
Destructive migrations, removed content and changes to purchased products are
listed under 'requires approval' and must be signed off by a human.
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.runner import default_workers  # noqa: E402
from econlib.update import analyze_update  # noqa: E402


def main():
    ap = cli.parser(__doc__, profile=False, catalog=False)
    ap.add_argument("--before", help="current economy profile")
    ap.add_argument("--after", required=True, help="proposed economy profile")
    ap.add_argument("--catalog-before")
    ap.add_argument("--catalog-after")
    ap.add_argument("--strip-events", action="store_true", help="use --after without its events as the 'before' version")
    ap.add_argument("--archetypes-file")
    ap.add_argument("--players", type=int, default=300)
    ap.add_argument("--days", type=int, default=14, help="days simulated after the update (and for new players)")
    ap.add_argument("--veteran-days", type=int, default=14, help="days veterans played before the update")
    ap.add_argument("--minutes", type=float, default=480.0, help="reference-player horizon")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args()
    after, cat_after, w2 = P.load_profile(args.after, args.catalog_after)
    if args.strip_events:
        before = copy.deepcopy(after)
        before.pop("events", None)
        cat_before, w1 = cat_after, []
    elif args.before:
        before, cat_before, w1 = P.load_profile(args.before, args.catalog_before)
    else:
        ap.error("--before is required unless --strip-events is used")
    res = analyze_update(before, after, cat_before, cat_after, P.load_players(args.archetypes_file), args.players, args.days,
                         args.veteran_days, args.seed, args.workers or default_workers(), args.minutes, cli.load_targets(args))
    res["warnings"] = w1 + w2
    f = num.fmt_minutes
    d = res["diff"]
    lines = ["Update impact: %s -> %s" % (before["meta"].get("profile_version", "current"), after["meta"].get("profile_version", "proposed")),
             "  changes: +%d added, -%d removed, %d changed" % (len(d["added"]), len(d["removed"]), len(d["changed"])),
             "  new players, median time to milestone (current -> proposed):"]
    for r in res["new_players"]["milestones"][:12]:
        lines.append("    %-32s %9s -> %-9s %s" % (r["milestone"][:32], f(r["before_p50"]), f(r["after_p50"]), "x%.2f" % r["ratio"] if r["ratio"] else ""))
    ve = res["veterans"]["end"]
    if ve:
        lines.append("  veterans %d days after the update: income x%s, wait for next purchase %s -> %s, spent/earned %s -> %s" % (
            args.days, "%.2f" % ve["income_ratio"] if ve.get("income_ratio") else "n/a", f(ve.get("next_wait_before")), f(ve.get("next_wait_after")),
            "%.0f%%" % (100 * ve["sink_source_before"]) if ve.get("sink_source_before") is not None else "n/a",
            "%.0f%%" % (100 * ve["sink_source_after"]) if ve.get("sink_source_after") is not None else "n/a"))
    if res.get("winners_losers"):
        wl = res["winners_losers"]
        lines.append("  biggest winner: %s | biggest loser: %s" % (wl["biggest_winner"], wl["biggest_loser"]))
    if res.get("requires_approval"):
        lines.append("  REQUIRES EXPLICIT APPROVAL:")
        lines += ["    - " + t for t in res["requires_approval"]]
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
