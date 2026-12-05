#!/usr/bin/env python3
"""Check an execution plan's task graph: unknown or self dependencies, cycles, wave order.
Prints the waves and the elapsed-time estimates (parallel by wave, and fully sequential).

  validate_dependencies.py planning/execution-plan.json [--json]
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
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    plan = L.load_json(args.plan)
    errors = L.validate_schema(plan, "execution-plan.schema.json")
    info = {}
    if not errors:
        errors, info = L.check_deps(plan)
    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors, "info": info}, indent=2))
    else:
        for e in errors:
            print(f"error: {e}")
        for wave, ids in info.get("waves", {}).items():
            print(f"wave {wave}: {', '.join(ids)}")
        if info:
            print(f"agent time: {info['parallel_minutes']} min if each wave runs in parallel, "
                  f"{info['sequential_minutes']} min sequentially; human time: {info['human_minutes']} min")
        print("OK" if not errors else "FAILED")
    sys.exit(0 if not errors else 1)


if __name__ == "__main__":
    main()
