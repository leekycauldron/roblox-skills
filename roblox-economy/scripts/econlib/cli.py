"""Shared command-line plumbing for the scripts."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import sys

from . import num
from .findings import SEVERITIES, sort_findings
from .profile import ProfileError, read_json, write_json


def parser(description, profile=True, catalog=True):
    p = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    if profile:
        p.add_argument("--profile", required=True, help="economy profile JSON (schemas/economy_profile.json)")
    if catalog:
        p.add_argument("--catalog", help="monetization catalog JSON (schemas/monetization_catalog.json)")
    p.add_argument("--targets", help="JSON file with design-target overrides (see templates/targets.json)")
    p.add_argument("--out", help="write the full JSON result here")
    p.add_argument("--quiet", action="store_true", help="suppress the text summary")
    return p


def load_targets(args):
    return read_json(args.targets) if getattr(args, "targets", None) else None


def run(main):
    """Run a script's main() with uniform error handling. Exit codes: 0 ok, 2 bad input, 1 unexpected."""
    try:
        code = main()
        sys.exit(code or 0)
    except ProfileError as e:
        print("INPUT ERROR", file=sys.stderr)
        for line in e.errors:
            print("  - " + line, file=sys.stderr)
        sys.exit(2)
    except (ValueError, FileNotFoundError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        sys.exit(2)
    except BrokenPipeError:
        sys.exit(0)


def emit(args, result, summary_lines=()):
    if getattr(args, "out", None):
        write_json(args.out, result)
    if not getattr(args, "quiet", False):
        for line in summary_lines:
            print(line)
        fs = result.get("findings")
        if fs is not None:
            print_findings(fs)
        if getattr(args, "out", None):
            print("\nFull result: %s" % os.path.abspath(args.out))


def print_findings(fs, limit=40):
    fs = sort_findings(fs)
    counts = {s: sum(1 for f in fs if f["severity"] == s) for s in SEVERITIES}
    print("\nFindings: %d (%s)" % (len(fs), ", ".join("%d %s" % (counts[s], s) for s in SEVERITIES)))
    for f in fs[:limit]:
        tag = "" if f.get("status", "confirmed") == "confirmed" else " (%s)" % f["status"]
        print("  [%-8s] %s%s" % (f["severity"], f["title"], tag))
        if f.get("location"):
            print("             at %s" % f["location"])
    if len(fs) > limit:
        print("  ... %d more in the JSON output" % (len(fs) - limit))


def write_csv(path, headers, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        for r in rows:
            w.writerow([num.out(c) if not isinstance(c, (str, int, float, type(None))) else c for c in r])


def findings_csv(path, fs):
    write_csv(path, ["severity", "code", "category", "title", "location", "status", "confidence", "detail", "recommendation"],
              [[f["severity"], f["code"], f["category"], f["title"], f.get("location"), f.get("status"), f.get("confidence"),
                f["detail"], f.get("recommendation")] for f in sort_findings(fs)])


def today():
    return dt.date.today().isoformat()
