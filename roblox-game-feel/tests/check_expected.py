#!/usr/bin/env python3
"""Check a Studio fixture run against tests/studio/expected.json.

    python tests/check_expected.py <run_dir> --variant broken|healthy

<run_dir>/raw/<tool>.json must hold the results of running each tool on the
fixture built by tests/studio/build_fixture.luau (see tests/studio/README.md).
Prints one line per expectation and exits 1 if any failed or was not run.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir")
    parser.add_argument("--variant", required=True, choices=["broken", "healthy"])
    args = parser.parse_args(argv)
    expected = json.loads((HERE / "studio" / "expected.json").read_text(encoding="utf-8"))[args.variant]
    raw = Path(args.run_dir) / "raw"
    passed = failed = missing = 0
    for tool, checks in expected.items():
        path = raw / f"{tool}.json"
        if not path.is_file():
            print(f"NOT RUN  {tool}: {path} does not exist")
            missing += 1
            continue
        result = json.loads(path.read_text(encoding="utf-8"))
        if not result.get("ok", True):
            print(f"FAIL     {tool}: tool error: {result.get('error')}")
            failed += 1
            continue
        ids = {f.get("id") for f in result.get("findings") or []}
        metrics = result.get("metrics") or {}
        if not isinstance(metrics, dict):
            metrics = {}
        for fid in checks.get("present", []):
            ok = fid in ids
            print(f"{'pass' if ok else 'FAIL':8} {tool}: reports {fid}")
            passed, failed = passed + ok, failed + (not ok)
        for fid in checks.get("absent", []):
            ok = fid not in ids
            print(f"{'pass' if ok else 'FAIL':8} {tool}: does not report {fid}")
            passed, failed = passed + ok, failed + (not ok)
        for name, bounds in checks.get("metrics", {}).items():
            value = metrics.get(name)
            ok = isinstance(value, (int, float)) and value >= bounds.get("min", float("-inf")) and value <= bounds.get("max", float("inf"))
            print(f"{'pass' if ok else 'FAIL':8} {tool}: {name} = {value} within {bounds}")
            passed, failed = passed + ok, failed + (not ok)
    print(f"\n{args.variant}: {passed} passed, {failed} failed, {missing} tool(s) not run")
    return 0 if failed == 0 and missing == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
