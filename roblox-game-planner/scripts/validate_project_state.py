#!/usr/bin/env python3
"""Validate a planning project-state.json: schema, decision consistency, scope classification.

  validate_project_state.py planning/project-state.json [--ready] [--json]

Exit 0 when there are no errors (with --ready: and the readiness gate passes), else 1.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import planner_lib as L  # noqa: E402


def main():
    L.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("state")
    ap.add_argument("--ready", action="store_true", help="also require the readiness gate to pass")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    st = L.load_json(args.state)
    errors, warnings = L.check_state(st)
    rd = L.readiness(st) if not errors else None
    ok = not errors and (not args.ready or rd["ready"])
    if args.json:
        print(json.dumps({"ok": ok, "errors": errors, "warnings": warnings, "readiness": rd}, indent=2))
    else:
        for e in errors:
            print(f"error: {e}")
        for w in warnings:
            print(f"warning: {w}")
        if rd:
            print("readiness: " + ("READY" if rd["ready"] else "NOT READY"))
            for b in rd["blockers"]:
                print(f"  blocker: {b}")
        print("OK" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
