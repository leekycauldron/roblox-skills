#!/usr/bin/env python3
"""Validate an execution plan: schema, dependencies, ownership conflicts, Studio contention,
required task kinds, and (with --state) coverage of launch features and use of unapproved ones.

  validate_execution_plan.py planning/execution-plan.json [--state planning/project-state.json] [--json]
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
    ap.add_argument("plan")
    ap.add_argument("--state")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    plan = L.load_json(args.plan)
    st = L.load_json(args.state) if args.state else None
    errors, warnings, info = L.check_plan(plan, st)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors, "warnings": warnings, "info": info}, indent=2))
    else:
        for e in errors:
            print(f"error: {e}")
        for w in warnings:
            print(f"warning: {w}")
        if info:
            print(f"{info['task_count']} task(s) in {len(info['waves'])} wave(s); agent time {info['parallel_minutes']} min "
                  f"parallel / {info['sequential_minutes']} min sequential; human {info['human_minutes']} min")
        if st is None:
            print("note: no --state given, feature coverage not checked")
        print("OK" if not errors else "FAILED")
    sys.exit(0 if not errors else 1)


if __name__ == "__main__":
    main()
