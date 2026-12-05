#!/usr/bin/env python3
"""Build the audit report (Markdown + self-contained HTML) from saved results.

  python generate_report.py --profile P.json --out-dir report_out [--audit audit.json]
        [--progression p.json] [--simulation s.json] [--inflation i.json] [--collection c.json]
        [--pricing pr.json] [--monetization m.json] [--exploits e.json] [--forecast f.json]
        [--ads a.json] [--update u.json] [--optimization o.json] [--mode AUDIT]

Use this to assemble a report from individually run analyzers (economy_simulator.py
already writes one). Findings from every supplied result are merged, scored with
the rubric, and rendered with every required section: executive summary, current
assessment, flow diagram, progression, monetization, simulation, risks, exploits,
recommendations, expected benefits, calculations, sources, confidence,
assumptions and limitations.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, profile as P  # noqa: E402
from econlib.audit import LIMITATIONS, write_outputs  # noqa: E402
from econlib.findings import sort_findings  # noqa: E402
from econlib.rubric import maintenance_findings, score  # noqa: E402

KINDS = ("progression", "simulation", "inflation", "collection", "pricing", "monetization", "exploits", "forecast", "ads", "update", "optimization")
COVER = {"progression": "progression", "inflation": "inflation", "collection": "collection", "monetization": "monetization",
         "pricing": "monetization", "exploits": "exploit_code", "ads": "ads", "update": "update"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--catalog")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--audit", help="existing audit.json to re-render or extend")
    ap.add_argument("--mode", default=None)
    for k in KINDS:
        ap.add_argument("--" + k)
    args = ap.parse_args()
    prof, cat, warns = P.load_profile(args.profile, args.catalog)
    bundle = P.read_json(args.audit) if args.audit else {"schema_version": "1.0", "kind": "audit", "warnings": warns}
    bundle["profile_data"] = prof
    bundle.setdefault("generated", cli.today())
    bundle["mode"] = (args.mode or bundle.get("mode") or "AUDIT").upper()
    bundle["profile"] = {"name": prof["meta"]["name"], "version": prof["meta"].get("profile_version"),
                         "genre": prof["meta"].get("genre"), "hash": P.profile_hash(prof)}
    added = False
    for k in KINDS:
        if getattr(args, k):
            bundle[k] = P.read_json(getattr(args, k))
            added = True
    if added or "findings" not in bundle:
        F, seen = [], set()
        cover = {"profile"}
        for k in KINDS:
            r = bundle.get(k)
            if isinstance(r, dict):
                if k in COVER and (k != "exploits" or r.get("files_scanned")):
                    cover.add(COVER[k])
                for f in r.get("findings", []) or []:
                    key = (f["code"], f.get("location"), f["title"])
                    if key not in seen:
                        seen.add(key)
                        F.append(f)
        for f in maintenance_findings(prof, cat):
            key = (f["code"], f.get("location"), f["title"])
            if key not in seen:
                seen.add(key)
                F.append(f)
        bundle["findings"] = sort_findings(F)
        bundle["rubric"] = score(bundle["findings"], prof["meta"].get("genre", "other"), cover)
        bundle.setdefault("limitations", list(LIMITATIONS))
        bundle.setdefault("assumptions", (bundle.get("simulation") or {}).get("assumptions", []))
    paths = write_outputs(bundle, args.out_dir)
    print("Report:  %s\nHTML:    %s\nCharts:  %s" % (os.path.abspath(paths["markdown"]), os.path.abspath(paths["html"]), os.path.abspath(paths["charts"])))
    return 0


if __name__ == "__main__":
    cli.run(main)
