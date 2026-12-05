#!/usr/bin/env python3
"""Save tool results that were printed inside a playtest.

In the Client and Server datamodels a tool cannot post its result to the
bridge, so the installed tools (scripts/_install.luau) print it to Studio's
output as numbered GAMEFEEL_CHUNK lines. Studio writes its output to a log
file; this script reassembles the pieces from there.

    python scripts/collect_results.py <run_dir> <id>[:name] [<id>[:name] ...]
    python scripts/collect_results.py <run_dir> --list

<id> is the one the tool call returned. The result is saved as
<run_dir>/raw/<tool>.json, or raw/<name>.json when ":name" is given.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import NAME, summarise  # noqa: E402

CHUNK = re.compile(rb"GAMEFEEL_CHUNK (\w+) ([0-9A-Fa-f]{8}) (\d+)/(\d+) (.*)\|\s*$")


def log_dirs():
    local = os.environ.get("LOCALAPPDATA")
    if local:
        yield Path(local) / "Roblox" / "logs"
    yield Path.home() / "Library" / "Logs" / "Roblox"


def recent_logs(limit=12):
    logs = []
    for folder in log_dirs():
        if folder.is_dir():
            logs += [p for p in folder.glob("*.log") if "Studio" in p.name]
    return sorted(logs, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]


def read_chunks(paths):
    """{id: {"tool": str, "total": int, "parts": {index: bytes}}} from the given log files."""
    found = {}
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        for line in data.splitlines():
            if b"GAMEFEEL_CHUNK" not in line:
                continue
            match = CHUNK.search(line)
            if not match:
                continue
            tool, ident, index, total, body = match.groups()
            entry = found.setdefault(ident.decode().lower(), {"tool": tool.decode(), "total": int(total), "parts": {}})
            entry["parts"][int(index)] = body
    return found


def assemble(entry):
    """The decoded result, or None while pieces are missing or damaged."""
    if len(entry["parts"]) != entry["total"]:
        return None
    raw = b"".join(entry["parts"][i] for i in range(1, entry["total"] + 1))
    try:
        result = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return None
    return result if isinstance(result, dict) else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir")
    parser.add_argument("ids", nargs="*", help="id or id:name, as returned by the tool call")
    parser.add_argument("--list", action="store_true", help="list the results found in the logs and save nothing")
    parser.add_argument("--log", action="append", help="log file to read instead of Studio's newest logs")
    args = parser.parse_args(argv)
    paths = [Path(p) for p in args.log] if args.log else recent_logs()
    if not paths:
        print("no Studio log files found; pass one with --log", file=sys.stderr)
        return 2
    found = read_chunks(paths)
    if args.list or not args.ids:
        for ident, entry in found.items():
            print(f"{ident} {entry['tool']} {len(entry['parts'])}/{entry['total']} pieces")
        return 0
    failed = 0
    for spec in args.ids:
        ident, _, label = spec.partition(":")
        entry = found.get(ident.lower())
        if not entry:
            print(f"{ident}: not found in {len(paths)} log file(s)", file=sys.stderr)
            failed += 1
            continue
        result = assemble(entry)
        if result is None:
            print(f"{ident}: incomplete or unreadable ({len(entry['parts'])}/{entry['total']} pieces); nothing saved", file=sys.stderr)
            failed += 1
            continue
        label = label or entry["tool"]
        if not NAME.match(label):
            print(f"{ident}: bad name {label!r}", file=sys.stderr)
            failed += 1
            continue
        out = Path(args.run_dir) / "raw" / f"{label}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"saved {out.as_posix()}\n{summarise(result)}\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
