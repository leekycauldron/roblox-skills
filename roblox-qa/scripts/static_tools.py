#!/usr/bin/env python3
"""Run maintained Luau static-analysis tools over sources exported from Studio.

    python scripts/static_tools.py --src <project>/qa/out/src [--out <project>/qa/out/static_tools.json]

`shared.RobloxQA.exportSources()` writes every script in the place to qa/out/src. This wrapper
then runs whichever of these are on PATH:

    selene      lints (std "roblox")           selene --display-style json2 <src>
    luau-lsp    type checks                    luau-lsp analyze --platform roblox --defs=@roblox=globalTypes.d.luau
                                               [--sourcemap=sourcemap.json] --formatter plain <src>
    stylua      formatting check (style only)  stylua --check --output-format summary <src>

A tool that is not installed is reported as "not installed"; it is never treated as a pass.
For a Rojo project, run the tools on the project's own source tree instead of the export so
that selene.toml, .luaurc and the sourcemap apply.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


DEFINITIONS: Path | None = None
TOOL_DIRS: list[Path] = [Path(__file__).resolve().parent.parent / ".tools" / "bin"]


def find(name: str) -> str | None:
    """PATH first, then --tools-dir, then <skill>/.tools/bin."""
    exe = shutil.which(name)
    if exe:
        return exe
    for d in TOOL_DIRS:
        for candidate in (d / name, d / (name + ".exe")):
            if candidate.is_file():
                return str(candidate)
    return None


def run(cmd: list[str], cwd: Path) -> tuple[int | None, str, str]:
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, "", str(exc)


def selene(src: Path) -> dict:
    exe = find("selene")
    if not exe:
        return {"status": "not installed"}
    cfg = src / "selene.toml"
    created = False
    if not cfg.exists():
        cfg.write_text('std = "roblox"\n', encoding="utf-8")
        created = True
    code, out, err = run([exe, "--display-style", "json2", "."], src)
    if created:
        cfg.unlink(missing_ok=True)
    if code is None:
        return {"status": "failed to run", "detail": err}
    items = []
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "Diagnostic" or "severity" in d:
            label = d.get("primary_label") or {}
            items.append({"file": label.get("filename"), "line": ((label.get("span") or {}).get("start_line") or 0) + 1,  # selene lines are 0-based
                          "severity": d.get("severity"), "code": d.get("code"), "message": d.get("message")})
    errors = sum(1 for i in items if str(i.get("severity")).lower() == "error")
    return {"status": "ran", "exitCode": code, "issues": len(items), "errors": errors, "diagnostics": items[:500],
            "note": None if items or code == 0 else (err or out)[:500]}


def luau_lsp(src: Path) -> dict:
    exe = find("luau-lsp")
    if not exe:
        return {"status": "not installed"}
    # luau-lsp analyze does not ship or download Roblox types. Without globalTypes.d.luau every
    # Roblox global is "unknown", so that run would be noise: report it instead of running.
    defs = DEFINITIONS
    if defs is None:
        for d in [Path(exe).parent, *TOOL_DIRS]:
            if (d / "globalTypes.d.luau").is_file():
                defs = d / "globalTypes.d.luau"
                break
    if defs is None:
        return {"status": "needs Roblox definitions",
                "detail": "put globalTypes.d.luau (from the luau-lsp repository, scripts/ folder, same version tag) next to the "
                          "luau-lsp executable or pass --definitions"}
    cmd = [exe, "analyze", "--platform", "roblox", f"--defs=@roblox={defs.resolve()}", "--formatter", "plain", "--no-strict-dm-types"]
    sourcemap = src / "sourcemap.json"
    if sourcemap.is_file():
        cmd.append("--sourcemap=sourcemap.json")
    code, out, err = run(cmd + ["."], src)
    if code is None:
        return {"status": "failed to run", "detail": err}
    pattern = re.compile(r"^(.*?):(\d+):(\d+)-(\d+): \((\w+)\) (\w+): (.*)$")
    items, kinds = [], {}
    for ln in (out + "\n" + err).splitlines():
        m = pattern.match(ln.strip())
        if m:
            items.append({"file": m.group(1), "line": int(m.group(2)), "code": m.group(5), "kind": m.group(6), "message": m.group(7)})
            kinds[m.group(6)] = kinds.get(m.group(6), 0) + 1
    return {"status": "ran", "exitCode": code, "issues": len(items), "byKind": kinds, "sourcemap": sourcemap.is_file(), "diagnostics": items[:500],
            "note": None if sourcemap.is_file() else "No sourcemap.json: requires between scripts are not resolved.",
            "reading": "TypeError on a DataModel path (Key 'X' not found in 'Workspace') means the instance is not in the sourcemap, "
                       "which lists scripts only; it is not evidence of a missing instance."}


def stylua(src: Path) -> dict:
    exe = find("stylua")
    if not exe:
        return {"status": "not installed"}
    code, out, err = run([exe, "--check", "--output-format", "summary", "."], src)
    if code is None:
        return {"status": "failed to run", "detail": err}
    files = [ln for ln in (out + err).splitlines() if ln.strip()]
    return {"status": "ran", "exitCode": code, "issues": 0 if code == 0 else len(files), "class": "style-only", "files": files[:200]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--out")
    ap.add_argument("--definitions", help="Roblox type definitions for luau-lsp (globalTypes.d.luau)")
    ap.add_argument("--tools-dir", help="folder holding selene, luau-lsp and stylua when they are not on PATH")
    args = ap.parse_args()
    if args.tools_dir:
        TOOL_DIRS.insert(0, Path(args.tools_dir))
    if args.definitions:
        global DEFINITIONS
        DEFINITIONS = Path(args.definitions)
    src = Path(args.src)
    if not src.is_dir():
        print(f"source directory not found: {src}", file=sys.stderr)
        return 2
    result = {"schema": "roblox-qa/static-tools@1", "source": str(src),
              "tools": {"selene": selene(src), "luau-lsp": luau_lsp(src), "stylua": stylua(src)}}
    out = Path(args.out) if args.out else src.parent / "static_tools.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for name, r in result["tools"].items():
        print(f"{name}: {r['status']}" + (f" ({r['issues']} issues)" if r.get("issues") is not None else ""))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
