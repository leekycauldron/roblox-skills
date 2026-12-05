#!/usr/bin/env python3
"""Collect PerfKit results that were printed to the Roblox Studio log.

During a playtest, results cannot be POSTed to the bridge, so PerfKit.log /
PerfKit.runAndLog print them as marked chunks:

    @@PERFKIT <name> <id> <i>/<n> <json chunk>

This script scans the most recent Studio log files, reassembles each result
and writes <out>/<name>.json. The newest complete emission of a name wins.
It only reads log files; it never modifies or uploads them.

    python collect_results.py --out perf-out            # default log directory
    python collect_results.py --out perf-out --hours 2 --names bench_server,tap
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

MARK = re.compile(r"@@PERFKIT (\S+) (\S+) (\d+)/(\d+) (.*)$")


def default_log_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "logs"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "Roblox"
    return Path.home() / ".local" / "share" / "Roblox" / "logs"


def scan(log_dir: Path, hours: float) -> dict[str, tuple[float, str, dict[int, str], int]]:
    cutoff = time.time() - hours * 3600
    found: dict[tuple[str, str], dict] = {}
    for path in sorted(log_dir.glob("*.log"), key=lambda p: p.stat().st_mtime):
        if path.stat().st_mtime < cutoff:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for order, line in enumerate(text.splitlines()):
            m = MARK.search(line)
            if not m:
                continue
            name, run_id, i, n, chunk = m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), m.group(5)
            entry = found.setdefault((name, run_id), {"chunks": {}, "total": n, "when": (path.stat().st_mtime, order)})
            entry["chunks"][i] = chunk
            entry["when"] = (path.stat().st_mtime, order)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="perf-out")
    parser.add_argument("--logs", help="Studio log directory (default: the platform's Roblox logs folder)")
    parser.add_argument("--hours", type=float, default=6, help="only read logs modified this recently")
    parser.add_argument("--names", help="comma-separated result names to collect (default: all)")
    args = parser.parse_args(argv)

    log_dir = Path(args.logs) if args.logs else default_log_dir()
    if not log_dir.is_dir():
        print(f"error: log directory not found: {log_dir}", file=sys.stderr)
        return 2
    wanted = set(args.names.split(",")) if args.names else None
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    latest: dict[str, dict] = {}
    for (name, _run), entry in scan(log_dir, args.hours).items():
        if wanted and name not in wanted:
            continue
        complete = len(entry["chunks"]) == entry["total"]
        entry["complete"] = complete
        if complete and (name not in latest or entry["when"] > latest[name]["when"]):
            latest[name] = entry
    incomplete = 0
    for name, entry in sorted(latest.items()):
        text = "".join(entry["chunks"][i] for i in range(1, entry["total"] + 1))
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            print(f"warning: {name}: reassembled text is not valid JSON ({exc}); skipped", file=sys.stderr)
            incomplete += 1
            continue
        if isinstance(data, dict) and data.get("status") == "done" and "result" in data:
            data = data["result"]
        path = out / f"{name}.json"
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        print(f"{name}: {len(text)} bytes -> {path}")
    if not latest:
        print("no complete PerfKit results found in recent Studio logs")
        return 1
    return 0 if not incomplete else 1


if __name__ == "__main__":
    raise SystemExit(main())
