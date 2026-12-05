#!/usr/bin/env python3
"""Pricing analysis of a product catalog.

  python pricing_analyzer.py --catalog catalog.json [--profile P.json] [--rates rates.json]

Evaluates price tiers, currency-pack and bundle value, overlapping benefits,
cannibalisation, repeat purchase options, regional pricing, and converts each
price to earned Robux and USD using the creator share and DevEx rate from the
rates file (templates/platform_rates.json, dated; re-verify before relying on it).
Works on your own catalog or on a competitor's public listings; a listing shows
an asking price, never sales volume.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, num, profile as P  # noqa: E402
from econlib.jsonschema_lite import validate  # noqa: E402
from econlib.monetize import pricing_analysis  # noqa: E402
from econlib.rates import load_rates  # noqa: E402


def main():
    ap = cli.parser(__doc__, profile=False)
    ap.add_argument("--profile", help="economy profile (optional; supplies genre targets and embedded products)")
    ap.add_argument("--rates", help="platform rates JSON (default templates/platform_rates.json)")
    args = ap.parse_args()
    prof, cat = None, None
    if args.profile:
        prof, cat, _ = P.load_profile(args.profile, args.catalog)
    elif args.catalog:
        cat = P.read_json(args.catalog)
        errs = validate(cat, P.load_schema("monetization_catalog.json"))
        if errs:
            raise P.ProfileError(errs)
    else:
        ap.error("--catalog or --profile is required")
    targets = cli.load_targets(args)
    if prof is None:
        base = P.load_template("targets.json")["default"]
        base.update(targets or {})
        targets = base
    res = pricing_analysis(prof, cat, load_rates(args.rates), targets)
    lines = ["Pricing (%d products; creator share %.0f%%, DevEx $%s/R$, rates as of %s)" % (
        len(res["products"]), 100 * res["creator_share"], res["devex_usd_per_robux"], res["rates_as_of"])]
    lines += ["  WARNING: " + w for w in res["rate_warnings"]]
    lines.append("  %-24s %-18s %-14s %8s %-8s %10s" % ("product", "type", "category", "R$", "tier", "USD/sale"))
    for p in res["products"]:
        lines.append("  %-24s %-18s %-14s %8s %-8s %10s" % (p["id"][:24], p["type"], p["category"], num.fmt(p["price_robux"]), p["tier"],
                                                            "%.3f" % p["usd_per_sale"] if p["usd_per_sale"] is not None else "n/a"))
    for b in res["bundles"]:
        lines.append("  bundle %s: %s R$ vs parts %s R$ (%s)" % (b["bundle"], num.fmt(b["price_robux"]), num.fmt(b["parts_total"]),
                                                                "%.0f%% saving" % (100 * b["discount"]) if b["discount"] is not None else "n/a"))
    for s in res["stacking"]:
        if len(s["products"]) > 1:
            lines.append("  stacking on %s %s: %s -> x%.3g combined" % (s["stat"], s["target"], ", ".join(s["products"]), s["combined_multiplier"]))
    cli.emit(args, res, lines)
    return 0


if __name__ == "__main__":
    cli.run(main)
