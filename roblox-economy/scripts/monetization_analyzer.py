#!/usr/bin/env python3
"""Monetization assessment: value, progression impact, free alternatives, fairness, compliance.

  python monetization_analyzer.py --profile P.json --catalog C.json [--minutes 600]
  python monetization_analyzer.py --profile P.json --catalog C.json --compare-spending --players 400 --days 30

For each product: what it gives, how much faster it makes the reference player,
how long the same thing takes to earn free, whether it sells competitive power,
and which platform requirements apply. --compare-spending re-runs the paying
archetypes with spending switched off (same seeds) to show free vs paying
progression. Spending rules are stated assumptions, not predicted purchases.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.monetize import compare_spending, monetization_analysis, pricing_analysis  # noqa: E402
from econlib.progression import analyze_progression  # noqa: E402
from econlib.rates import load_rates  # noqa: E402
from econlib.runner import default_workers  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--minutes", type=float, default=600.0)
    ap.add_argument("--rates")
    ap.add_argument("--compare-spending", action="store_true")
    ap.add_argument("--archetypes-file")
    ap.add_argument("--players", type=int, default=400)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=0)
    args = ap.parse_args()
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    targets, rates = cli.load_targets(args), load_rates(args.rates)
    prog = analyze_progression(prof, cat, minutes=args.minutes, targets=targets, check_paths=False)
    res = monetization_analysis(prof, cat, targets, args.minutes, rates, progression=prog)
    pricing = pricing_analysis(prof, cat, rates, targets)
    res["pricing"] = {k: v for k, v in pricing.items() if k != "findings"}
    res["findings"] = res["findings"] + pricing["findings"]
    res["warnings"] = warns
    lines = ["%s - monetization (%s, horizon %s)" % (prof["meta"]["name"], res["genre"], num.fmt_minutes(args.minutes))]
    for p in res["products"]:
        pi = p.get("progression_impact") or {}
        lines.append("  %-22s %6s R$  %s" % (p["id"][:22], num.fmt(p["price_robux"]), p.get("gameplay_benefit") or ""))
        if pi:
            lines.append("      progression: %s in %s paid vs %s free (%.2fx)" % (pi["milestone"], num.fmt_minutes(pi["paid_minutes"]), num.fmt_minutes(pi["free_minutes"]), pi["speedup"]))
        for a in p.get("free_alternative") or []:
            lines.append("      free alternative: %s -> %s" % (a.get("unlock") or a.get("description"), "paid only" if a.get("paid_only") else num.fmt_minutes(a.get("free_minutes"))))
        for v in p.get("pack_value") or []:
            if v["at_minute"] is not None:
                lines.append("      at minute %d the pack equals %s of income" % (v["at_minute"], num.fmt_minutes(v["minutes_of_income"])))
    if args.compare_spending:
        cmp_ = compare_spending(prof, cat, P.load_players(args.archetypes_file), args.players, args.days, args.seed, args.workers or default_workers())
        res["spending_comparison"] = cmp_
        for aid, a in cmp_.get("archetypes", {}).items():
            lines.append("  free vs paying [%s]: median speed-up %s, max %s, median Robux %s" % (
                aid, "%.2fx" % a["median_speedup"] if a["median_speedup"] else "n/a", "%.2fx" % a["max_speedup"] if a["max_speedup"] else "n/a", num.fmt(a["robux_spent_p50"])))
            lines.append("      assumption: %s" % a["assumption"])
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
