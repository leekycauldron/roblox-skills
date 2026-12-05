#!/usr/bin/env python3
"""Full economy audit: runs every analyzer on one profile and writes a report.

  python economy_simulator.py --profile P.json [--catalog C.json] [--code src/] --out-dir audit_out
        [--players 1000 --days 30 --seed 1 --workers 0] [--minutes 600]
        [--forecast forecast_inputs.json] [--ads ads_inputs.json] [--compare-spending]

Pipeline: validate -> reference progression -> population simulation ->
sources/sinks/inflation -> collectibles -> pricing and monetization ->
exploit checks (profile, plus Luau source with --code) -> optional forecast and
advertising economics -> rubric score -> charts, CSV, JSON, Markdown and HTML.

Outputs in --out-dir: report.md, report.html, audit.json, findings.csv,
upgrades.csv, milestones.csv, reference_timeline.csv, charts/*.svg.
Read-only: the profile and the game are never modified.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, profile as P  # noqa: E402
from econlib.audit import headline, run_audit, write_outputs  # noqa: E402
from econlib.rates import load_rates  # noqa: E402
from econlib.rubric import load_weights  # noqa: E402
from econlib.runner import default_workers  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--code", help="Luau source directory or script dump for the exploit scan")
    ap.add_argument("--archetypes-file")
    ap.add_argument("--players", type=int, default=1000, help="virtual players (0 skips the population simulation)")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=600.0, help="reference-player horizon in minutes of play")
    ap.add_argument("--forecast", help="forecast inputs JSON")
    ap.add_argument("--ads", help="advertising inputs JSON")
    ap.add_argument("--rates")
    ap.add_argument("--weights", help="rubric weights JSON")
    ap.add_argument("--compare-spending", action="store_true")
    ap.add_argument("--mode", default="AUDIT", help="label for the report title (AUDIT, DESIGN, BALANCE, ...)")
    args = ap.parse_args()
    prof, cat, _ = P.load_profile(args.profile, args.catalog)
    t = time.time()
    bundle = run_audit(prof, cat, P.load_players(args.archetypes_file), args.minutes, args.players, args.days, args.seed,
                       args.workers or default_workers(), cli.load_targets(args), args.code,
                       P.read_json(args.forecast) if args.forecast else None, P.read_json(args.ads) if args.ads else None,
                       load_rates(args.rates), args.compare_spending, args.mode.upper(), load_weights(args.weights))
    bundle["runtime_seconds"] = round(time.time() - t, 1)
    paths = write_outputs(bundle, args.out_dir)
    if not args.quiet:
        for line in headline(bundle):
            print(line)
        for w in bundle["warnings"]:
            print("  warning: " + w)
        cli.print_findings(bundle["findings"], limit=25)
        r = bundle["rubric"]
        print("\nRubric (heuristic):")
        for c in r["categories"].values():
            print("  %-28s %s" % (c["label"], c["score"] if c["assessed"] else "not assessed"))
        print("\nReport: %s\nHTML:   %s\nJSON:   %s\n(%.1fs)" % (os.path.abspath(paths["markdown"]), os.path.abspath(paths["html"]),
                                                             os.path.abspath(paths["json"]), bundle["runtime_seconds"]))
    if args.out:
        P.write_json(args.out, {k: v for k, v in bundle.items() if k != "profile_data"})
    return 0


if __name__ == "__main__":
    cli.run(main)
