#!/usr/bin/env python3
"""Validate an economy profile (and optional catalog / player archetypes) against the schemas.

  python validate_profile.py --profile economy_profile.json [--catalog catalog.json] [--players players.json]

Exit code 0 = valid, 2 = invalid. Warnings do not fail validation.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, profile as P  # noqa: E402


def main():
    ap = cli.parser(__doc__)
    ap.add_argument("--players", help="player archetypes JSON to validate as well")
    args = ap.parse_args()
    prof = P.read_json(args.profile)
    cat = P.read_json(args.catalog) if args.catalog else None
    errors, warnings = P.validate_profile(prof, cat)
    if args.players:
        try:
            P.load_players(args.players)
        except P.ProfileError as e:
            errors += ["players: " + x for x in e.errors]
    result = {"valid": not errors, "errors": errors, "warnings": warnings,
              "number_mode": P.detect_number_mode(prof) if not errors else None,
              "hash": P.profile_hash(prof)}
    if args.out:
        P.write_json(args.out, result)
    if not args.quiet:
        print("VALID" if not errors else "INVALID: %d error(s)" % len(errors))
        for e in errors:
            print("  error: " + e)
        for w in warnings:
            print("  warning: " + w)
        if not errors:
            print("  number mode: %s, profile hash: %s" % (result["number_mode"], result["hash"]))
    return 0 if not errors else 2


if __name__ == "__main__":
    cli.run(main)
