#!/usr/bin/env python3
"""Propose parameter changes that hit measurable progression targets.

  python economy_optimizer.py --profile P.json --auto [--fix onboarding,cliffs] --out-profile proposed.json
  python economy_optimizer.py --profile P.json --objectives objectives.json --out-profile proposed.json

--auto derives objectives from the detectors (pull each cliff and a slow first
purchase back to its target). An objectives file lists explicit targets:
  [{"metric": "milestone:unlock:area_core", "target_minutes": 60,
    "parameter": "unlocks.area_core.cost", "tolerance": 0.1}]
Metrics: milestone:<key>, gap_before:<item id> (longest forced wait while saving for it),
first_purchase, max_forced_wait_ratio (worst forced wait / allowed wait; target below 1).
Parameter paths: <section>.<id>.<field>[.<subfield>], e.g. upgrades.pickaxe.cost.base or
upgrades.pickaxe.effects.0.value.growth (list items by index).

PROPOSAL ONLY. The original profile and the game are never modified; the proposed
profile is written to --out-profile for review, re-simulation and, after explicit
authorization, manual application to the game's configuration.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.optimizer import optimize  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--minutes", type=float, default=600.0)
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--fix", default="onboarding,cliffs", help="with --auto: comma list of onboarding, cliffs")
    ap.add_argument("--objectives", help="JSON list of explicit objectives")
    ap.add_argument("--out-profile", help="write the proposed profile here (never overwrites --profile)")
    ap.add_argument("--passes", type=int, default=2)
    args = ap.parse_args()
    if not args.auto and not args.objectives:
        ap.error("give --auto or --objectives")
    if args.out_profile and os.path.abspath(args.out_profile) == os.path.abspath(args.profile):
        ap.error("--out-profile must differ from --profile; the original is never overwritten")
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    objectives = P.read_json(args.objectives) if args.objectives else None
    res = optimize(prof, cat, objectives, args.minutes, cli.load_targets(args), args.passes, tuple(x.strip() for x in args.fix.split(",") if x.strip()))
    if args.out_profile:
        P.write_json(args.out_profile, res["proposed_profile"])
    f = num.fmt_minutes
    lines = [res["status"], "%d change(s) proposed:" % len(res["changes"])]
    for c in res["changes"]:
        lines.append("  %-40s %s -> %s  (x%s)  %s: target %s, result %s [%s]" % (
            c["parameter"], num.fmt(c["old_value"]), num.fmt(c["new_value"]), "%.3g" % c["scale"] if c.get("scale") else "?",
            c["metric"], f(c["target_minutes"]) if c["metric"] != "max_forced_wait_ratio" else "%.2f" % c["target_minutes"],
            f(c["result_minutes"]) if c["metric"] != "max_forced_wait_ratio" else ("%.2f" % c["result_minutes"] if c["result_minutes"] is not None else "n/a"), c["status"]))
    for rec in res["log"]:
        if rec["status"].startswith(("error", "target not reachable")):
            lines.append("  could not solve %s via %s: %s" % (rec["metric"], rec.get("parameter"), rec["status"]))
    b, a = res["before"]["measurements"], res["after"]["measurements"]
    lines += ["before -> after (reference player):",
              "  first purchase %s -> %s" % (f(b["time_to_first_purchase"]), f(a["time_to_first_purchase"])),
              "  longest wait   %s -> %s" % (f(b["max_gap"]), f(a["max_gap"])),
              "  all main unlocks %s -> %s" % (f(b["time_to_all_main_unlocks"]), f(a["time_to_all_main_unlocks"])),
              "  findings %s -> %s" % (res["before"]["findings_by_severity"], res["after"]["findings_by_severity"]),
              "  resolved: %s" % (", ".join(res["resolved_codes"]) or "none"), "  newly raised: %s" % (", ".join(res["new_codes"]) or "none")]
    if args.out_profile:
        lines.append("Proposed profile: %s" % os.path.abspath(args.out_profile))
    cli.emit(args, {k: v for k, v in res.items() if k != "proposed_profile"} if args.out_profile else res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
