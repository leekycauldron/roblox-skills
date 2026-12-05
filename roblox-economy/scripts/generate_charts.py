#!/usr/bin/env python3
"""Generate SVG charts from saved analysis results.

  python generate_charts.py --out-dir charts [--audit audit.json] [--progression p.json] [--simulation s.json]
        [--inflation i.json] [--collection c.json] [--forecast f.json] [--ads a.json] [--update u.json] [--profile P.json]

Each input is the JSON written by the matching script. Charts are dependency-free
SVG (light and dark aware) with units in the titles and assumptions in the
captions; an index.json listing every chart and its caption is written alongside.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, profile as P  # noqa: E402
from econlib.charts import build_all  # noqa: E402

KINDS = ("progression", "simulation", "inflation", "collection", "forecast", "ads", "update", "rubric")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--audit", help="audit.json from economy_simulator.py (contains every section)")
    ap.add_argument("--profile", help="economy profile, enables the upgrade cost chart")
    for k in KINDS:
        ap.add_argument("--" + k)
    args = ap.parse_args()
    bundle = P.read_json(args.audit) if args.audit else {}
    for k in KINDS:
        if getattr(args, k):
            bundle[k] = P.read_json(getattr(args, k))
    if args.profile:
        bundle["profile_data"] = P.read_json(args.profile)
    if not any(bundle.get(k) for k in KINDS):
        ap.error("no results given")
    charts = build_all(bundle, args.out_dir)
    P.write_json(os.path.join(args.out_dir, "index.json"), [{k: c[k] for k in ("file", "title", "caption", "section")} for c in charts])
    print("%d chart(s) written to %s" % (len(charts), os.path.abspath(args.out_dir)))
    for c in charts:
        print("  %-28s %s" % (c["file"], c["title"]))
    return 0


if __name__ == "__main__":
    cli.run(main)
