#!/usr/bin/env python3
"""Offline source scan: apply schemas/source_rules.json to Luau files on disk.

Use when Studio is not available (a Rojo project, an exported source tree) or
to double-check the in-Studio source_scan. Reads files only.

    python scripts/static_scan.py <source_dir> [--out <run>/raw/static_scan.json]

Findings are heuristic pattern matches: leads to verify by reading the code.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feel_lib  # noqa: E402

SOURCE_SUFFIXES = (".luau", ".lua")
SKIP_DIRS = {".git", "node_modules", "Packages", "_Index", "DevPackages", "ServerPackages", ".vscode"}
CLIENT_HINTS = ("starterplayer", "startergui", "replicatedfirst", "startercharacter", "starterpack", "/client/", "client/")
SERVER_HINTS = ("serverscriptservice", "serverstorage", "/server/", "server/")


def side_of(path_text, name):
    """client, server or shared, from Rojo naming and folder conventions."""
    lower = path_text.replace("\\", "/").lower()
    if name.endswith((".client.luau", ".client.lua")):
        return "client"
    if name.endswith((".server.luau", ".server.lua")):
        return "server"
    if any(hint in lower for hint in CLIENT_HINTS):
        return "client"
    if any(hint in lower for hint in SERVER_HINTS):
        return "server"
    return "shared"


def contains_any(text, needles):
    return any(needle in text for needle in needles)


def is_word_start(line, index):
    if index == 0:
        return True
    prev = line[index - 1]
    return not (prev.isalnum() or prev in "._:")


def scan_file(rule, lines, text):
    """Yield 1-based line numbers where the rule fires in one file."""
    if rule.get("file_any") and not contains_any(text, rule["file_any"]):
        return
    if rule.get("file_none") and contains_any(text, rule["file_none"]):
        return
    before, after = rule.get("before", 0), rule.get("after", 0)
    for index, line in enumerate(lines):
        hit = False
        for anchor in rule["anchor"]:
            at = line.find(anchor)
            while at != -1:
                if not rule.get("anchor_word") or is_word_start(line, at):
                    hit = True
                    break
                at = line.find(anchor, at + 1)
            if hit:
                break
        if not hit:
            continue
        if line.lstrip().startswith("--"):
            continue
        if rule.get("anchor_line_any") and not contains_any(line, rule["anchor_line_any"]):
            continue
        window = "\n".join(lines[max(0, index - before): index + after + 1])
        if rule.get("near_all") and not all(n in window for n in rule["near_all"]):
            continue
        if rule.get("near_any") and not contains_any(window, rule["near_any"]):
            continue
        if rule.get("near_none") and contains_any(window, rule["near_none"]):
            continue
        yield index + 1
        if rule.get("per_file"):
            return


def scan(files, rules):
    """files: list of (display_path, side, text). Returns findings."""
    project_text = "\n".join(text for _, _, text in files)
    findings = []
    for rule in rules:
        if rule.get("project_none") and contains_any(project_text, rule["project_none"]):
            continue
        for path, side, text in files:
            scope = rule.get("scope", "any")
            if scope == "client" and side == "server":
                continue
            if scope == "server" and side != "server":
                continue
            lines = text.split("\n")
            for line_no in scan_file(rule, lines, text):
                findings.append({
                    "id": rule["id"],
                    "category": rule["category"],
                    "severity": rule["severity"],
                    "basis": "heuristic",
                    "confidence": rule.get("confidence", "medium"),
                    "title": rule["title"],
                    "detail": rule["detail"],
                    "evidence": lines[line_no - 1].strip()[:160],
                    "system": f"{path}:{line_no}",
                    "fix": rule["fix"],
                    "effort": rule.get("effort", "M"),
                })
    return findings


def collect_files(root):
    files = []
    root = Path(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file() or not path.name.endswith(SOURCE_SUFFIXES):
            continue
        if SKIP_DIRS & set(path.relative_to(root).parts):
            continue
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
        except OSError:
            continue
        rel = path.relative_to(root).as_posix()
        files.append((rel, side_of(rel, path.name), text))
    return files


def run(source_dir):
    rules = feel_lib.load_json(feel_lib.SCHEMAS / "source_rules.json")["rules"]
    files = collect_files(source_dir)
    findings = scan(files, rules)
    return {
        "tool": "static_scan",
        "version": 1,
        "ok": True,
        "datamodel": "Offline",
        "mode": "source",
        "metrics": {
            "files_scanned": len(files),
            "client_files": sum(1 for _, side, _ in files if side == "client"),
            "server_files": sum(1 for _, side, _ in files if side == "server"),
            "rules_applied": len(rules),
            "heuristic_hits": len(findings),
        },
        "findings": findings,
        "limitations": [
            "Offline source scan only: no instance properties, no runtime measurements.",
            "Pattern matches are leads. Read each flagged location before reporting it as a problem.",
            "Client or server side is guessed from file names and folders.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source_dir")
    parser.add_argument("--out", help="write the tool result here (default: print)")
    args = parser.parse_args(argv)
    if not Path(args.source_dir).is_dir():
        parser.error(f"not a directory: {args.source_dir}")
    result = run(args.source_dir)
    if args.out:
        feel_lib.write_json(args.out, result)
        print(f"{result['metrics']['files_scanned']} files, {len(result['findings'])} heuristic hits -> {args.out}")
    else:
        json.dump(result, sys.stdout, indent=2)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
