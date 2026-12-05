#!/usr/bin/env python3
"""Collectible and rarity analysis.

  python collection_analyzer.py --profile P.json [--income 5000] [--seed 1]

Checks that odds are valid and sum to 100%, computes expected and percentile
rolls per item and for a full collection, duplicate rates, supply per 1,000
rolls, item dominance, and paid-random-item compliance flags.
--income is the player's income per minute in the gacha currency, used to express
costs as play time; without it a reference run supplies the end-of-horizon income.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.collect import analyze_collection  # noqa: E402
from econlib.progression import analyze_progression  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--income", type=float, help="income per minute in the roll currency")
    ap.add_argument("--minutes", type=float, default=300.0, help="reference horizon used when --income is not given")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--trials", type=int, default=2000)
    args = ap.parse_args()
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    income = None
    gachas = (prof.get("collectibles") or {}).get("gachas", [])
    if args.income is not None:
        income = {g.get("currency"): args.income for g in gachas if g.get("currency")}
    elif gachas:
        prog = analyze_progression(prof, cat, minutes=args.minutes, check_paths=False)
        income = {c: v for c, v in prog["measurements"]["final_income_by_currency"].items() if v}
    res = analyze_collection(prof, cat, cli.load_targets(args), seed=args.seed, trials=args.trials, income_per_minute=income)
    res["warnings"] = warns
    res["income_basis"] = "given" if args.income is not None else "reference player income after %.0f minutes" % args.minutes
    lines = ["%s - collectibles" % prof["meta"]["name"]]
    for g in res["gachas"]:
        cr = g.get("completion_rolls")
        if not cr:
            lines.append("  %s: invalid pool (see findings)" % g["id"])
            continue
        lines.append("  %s: %d items, complete in %s rolls expected (p10 %s, median %s, p90 %s), %.0f%% duplicates" % (
            g["id"], len(g["items"]), num.fmt(cr["expected"]), num.fmt(cr["p10"]), num.fmt(cr["p50"]), num.fmt(cr["p90"]),
            100 * (g.get("duplicate_share_at_completion") or 0)))
        for i in g["items"][:12]:
            lines.append("    %-20s %-10s %8.4g%%  1 in %-8s %s" % (i["item"], i["rarity"], 100 * i["probability"], num.fmt(i["expected_rolls"]),
                                                                  ("~" + num.fmt_minutes(i["expected_minutes"])) if i.get("expected_minutes") else ""))
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
