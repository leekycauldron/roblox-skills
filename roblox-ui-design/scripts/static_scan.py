#!/usr/bin/env python3
"""Static scan of UI source code. Works with no Studio at all.

    python scripts/static_scan.py src/                       # a Rojo project
    python scripts/static_scan.py .nrui-out/sources.json     # dumped by run_audit.dumpSources()
    python scripts/static_scan.py src/ --tokens design/game.design_system.json -o scan.json

It reads .luau/.lua files (or a sources dump) and reports patterns that tend to
cause UI performance and consistency problems. Everything here is a
`heuristic` finding from reading code: it shows where to look, not what the
frame rate is. Confirm with the runtime sample (performance_audit) before
calling something a measured problem.

What it cannot do: measure layout, overlap, contrast or anything that depends
on rendering. Those need Studio; a report based only on this scan must say so.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nrui_common import load_json  # noqa: E402

GUI_PROPS = (r"Text|TextColor3|TextTransparency|Position|Size|Visible|BackgroundColor3|BackgroundTransparency|"
             r"ImageColor3|ImageTransparency|Rotation|ZIndex|CanvasPosition|Image|Enabled|Parent")
FRAME_SIGNAL = re.compile(r"\b(RenderStepped|Heartbeat|PreRender|PreSimulation|PostSimulation|Stepped|BindToRenderStep)\b")
ASSIGN = re.compile(r"\.(" + GUI_PROPS + r")\s*[+\-*/]?=[^=]")
LOOP = re.compile(r"^\s*while\b.*\bdo\b")
TWEEN_CREATE = re.compile(r"TweenService\s*:\s*Create\s*\(|\bTweenInfo\.new\s*\(")
REMOTE = re.compile(r":\s*(FireServer|InvokeServer)\s*\(")
INSTANCE_NEW = re.compile(r"Instance\.new\s*\(\s*[\"'](Frame|TextLabel|TextButton|ImageLabel|ImageButton|ScrollingFrame|ViewportFrame|"
                          r"UIStroke|UICorner|UIGradient|CanvasGroup)[\"']")
CONNECT = re.compile(r":\s*Connect\s*\(")
CLEANUP = re.compile(r":\s*Disconnect\s*\(|:\s*Destroy\s*\(|\bMaid\b|\bTrove\b|\bJanitor\b|\.clean\s*\(|:DisconnectAll|\.Destroying\b")
COLOR_LITERAL = re.compile(r"Color3\.(?:fromRGB|new|fromHex|fromHSV)\s*\(([^)]*)\)")
TEXT_SIZE = re.compile(r"\.TextSize\s*=\s*(\d+)")
UDIM_OFFSET = re.compile(r"UDim2\.(?:fromOffset|new)\s*\(([^)]*)\)")
FONT_ENUM = re.compile(r"Enum\.Font\.(\w+)")
PRICE = re.compile(r"(?i)(?:price|cost|robux)\w*\s*=\s*(\d{2,6})\b")
MARKET = re.compile(r"MarketplaceService|PromptProductPurchase|PromptGamePassPurchase")
PROMPT_FINISHED = re.compile(r"PromptProductPurchaseFinished")
STROKE_TWEEN = re.compile(r"Create\s*\([^,]*[Ss]troke[^,]*,.*Thickness")
WAIT_UI = re.compile(r"\b(?:task\.)?wait\s*\(\s*\)|\btask\.wait\s*\(\s*0?\.0\d*\s*\)")
TOKEN_HINT = re.compile(r"\b(Tokens|Theme|DesignSystem|Palette|Style|Colors)\b")


def read_sources(target: Path) -> list[tuple[str, str]]:
    if target.is_file() and target.suffix == ".json":
        data = load_json(target)
        return [(s["path"], s.get("source", "")) for s in data.get("scripts", [])]
    out = []
    for path in sorted(target.rglob("*")):
        if path.suffix in (".luau", ".lua") and path.is_file():
            parts = {p.lower() for p in path.parts}
            if parts & {"packages", "node_modules", "_index", ".git", "dist"}:
                continue
            out.append((path.as_posix(), path.read_text(encoding="utf-8", errors="replace")))
    return out


def strip_comment(line: str) -> str:
    i = line.find("--")
    return line if i < 0 else line[:i]


def is_client_ui(path: str, source: str) -> bool:
    p = path.lower()
    if "serverscriptservice" in p or "serverstorage" in p or ".server." in p:
        return False
    return bool(re.search(r"PlayerGui|ScreenGui|TextLabel|TextButton|ImageLabel|UDim2|StarterGui", source))


def block_after(lines: list[str], start: int, span: int = 30) -> list[tuple[int, str]]:
    """Lines belonging to the function/loop that starts on `start` (by indentation, capped)."""
    indent = len(lines[start]) - len(lines[start].lstrip())
    out = []
    for i in range(start + 1, min(len(lines), start + 1 + span)):
        text = lines[i]
        if text.strip() and (len(text) - len(text.lstrip())) <= indent and re.match(r"\s*(end\b|\))", text):
            break
        out.append((i, text))
    return out


def scan_file(path: str, source: str, tokens: dict | None) -> tuple[list[dict], dict]:
    findings: list[dict] = []
    lines = [strip_comment(line) for line in source.splitlines()]
    stats = {"colors": [], "textSizes": [], "fonts": [], "connects": 0, "uiInstances": 0}

    def add(rule, severity, line_no, message, fix, category="performance"):
        findings.append({"rule": rule, "category": category, "severity": severity, "basis": "heuristic",
                         "path": f"{path}:{line_no + 1}", "message": message, "fix": fix,
                         "snippet": lines[line_no].strip()[:140]})

    for i, line in enumerate(lines):
        if FRAME_SIGNAL.search(line) and ("Connect" in line or "BindToRenderStep" in line):
            body = block_after(lines, i)
            props = sorted({m.group(1) for _, t in body for m in ASSIGN.finditer(t)})
            if props:
                add("perf.per_frame_ui_write", "warn", i,
                    f"A per-frame callback writes GUI properties ({', '.join(props[:5])})",
                    "Update from a change event (attribute / value / remote) instead; if it must animate, tween a UIScale or "
                    "transparency and gate the loop on the element being visible.")
            for j, t in body:
                if TWEEN_CREATE.search(t):
                    add("perf.tween_per_frame", "warn", j, "A tween is created inside a per-frame callback",
                        "Create the tween once on the triggering event; a new Tween every frame allocates constantly and never settles.")
                if REMOTE.search(t):
                    add("perf.remote_per_frame", "warn", j, "A remote is fired inside a per-frame callback",
                        "Send on change, or throttle to a few times per second; UI should read replicated state rather than poll the server.",
                        "performance")
                if INSTANCE_NEW.search(t):
                    add("perf.instance_per_frame", "warn", j, "GUI instances are created inside a per-frame callback",
                        "Pool and reuse instances (damage numbers, list rows, particles).")
        if LOOP.search(line):
            body = block_after(lines, i)
            waits = any(re.search(r"\bwait\s*\(", t) for _, t in body)
            props = sorted({m.group(1) for _, t in body for m in ASSIGN.finditer(t)})
            if waits and props:
                fast = any(WAIT_UI.search(t) for _, t in body)
                add("perf.polling_loop", "warn" if fast else "info", i,
                    f"A polling loop updates GUI properties ({', '.join(props[:5])})" + (" every frame" if fast else ""),
                    "Replace polling with :GetPropertyChangedSignal / .Changed / a signal fired when the value changes.")
        if STROKE_TWEEN.search(line):
            add("perf.stroke_thickness_tween", "warn", i, "UIStroke.Thickness is being tweened",
                "Roblox advises against tweening stroke thickness on text (it re-rasterises glyphs each frame). Animate scale or transparency instead.")
        if PROMPT_FINISHED.search(line):
            add("shop.grant_on_prompt_finished", "warn", i, "PromptProductPurchaseFinished is used",
                "It does not confirm a purchase. Grant developer products only in the server's MarketplaceService.ProcessReceipt and "
                "update the UI from the server's confirmation.", "monetization")
        m = PRICE.search(line)
        if m and MARKET.search(source) and "GetProductInfo" not in source and "GetDeveloperProductsAsync" not in source:
            add("shop.hardcoded_price", "warn", i, f"A price looks hard-coded ({m.group(0).strip()}) in a file that sells Robux items",
                "Prices are regional. Fetch them at runtime with MarketplaceService:GetProductInfoAsync and show a loading state until they arrive.",
                "monetization")
        for cm in COLOR_LITERAL.finditer(line):
            stats["colors"].append((cm.group(0).replace(" ", ""), i))
        for tm in TEXT_SIZE.finditer(line):
            stats["textSizes"].append((int(tm.group(1)), i))
        for fm in FONT_ENUM.finditer(line):
            stats["fonts"].append((fm.group(1), i))
        stats["connects"] += len(CONNECT.findall(line))
        stats["uiInstances"] += len(INSTANCE_NEW.findall(line))

    # connections that are never released, in scripts that build UI repeatedly
    builds_repeatedly = bool(re.search(r":\s*Clone\s*\(", source)) or stats["uiInstances"] >= 8
    if stats["connects"] >= 4 and builds_repeatedly and not CLEANUP.search(source):
        findings.append({
            "rule": "perf.connections_never_released", "category": "performance", "severity": "info", "basis": "heuristic",
            "path": path, "message": f"{stats['connects']} :Connect calls and repeated UI construction, but no Disconnect/Destroy/Maid in the file",
            "fix": "Tie connections to the lifetime of the UI they serve (a maid/trove, or destroy the instance they are connected to).",
        })

    # hard-coded visual values in a file that does not reference any token/theme module
    uses_tokens = bool(TOKEN_HINT.search(source))
    distinct_colors = sorted({c for c, _ in stats["colors"]})
    if len(distinct_colors) >= 6 and not uses_tokens:
        findings.append({
            "rule": "consistency.hardcoded_colors", "category": "consistency", "severity": "warn", "basis": "heuristic",
            "path": f"{path}:{stats['colors'][0][1] + 1}",
            "message": f"{len(distinct_colors)} colour literals and no token/theme module referenced",
            "fix": "Move colours into the design system and read them through one tokens module.",
            "measured": {"colors": distinct_colors[:12]},
        })
    distinct_sizes = sorted({s for s, _ in stats["textSizes"]})
    if len(distinct_sizes) >= 6 and not uses_tokens:
        findings.append({
            "rule": "consistency.hardcoded_text_sizes", "category": "consistency", "severity": "warn", "basis": "heuristic",
            "path": f"{path}:{stats['textSizes'][0][1] + 1}",
            "message": f"{len(distinct_sizes)} different literal TextSize values ({', '.join(map(str, distinct_sizes))})",
            "fix": "Define a 4-6 step type scale as tokens and use the token names.",
        })
    if tokens:
        allowed = {int(v) for v in (tokens.get("typography", {}).get("size", {}) or {}).values()}
        off = sorted({s for s, _ in stats["textSizes"]} - allowed) if allowed else []
        if off:
            findings.append({
                "rule": "consistency.off_token_text_size", "category": "consistency", "severity": "warn", "basis": "heuristic",
                "path": path, "message": f"TextSize values not in the design system's type scale: {', '.join(map(str, off))}",
                "fix": "Snap to the nearest typography size token.",
            })
    return findings, stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="source directory, or a sources.json dump")
    ap.add_argument("--tokens", help="design system JSON to check literals against")
    ap.add_argument("--all", action="store_true", help="scan every script, not only client UI code")
    ap.add_argument("-o", "--output")
    args = ap.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"not found: {target}", file=sys.stderr)
        return 2
    tokens = load_json(args.tokens) if args.tokens else None
    findings: list[dict] = []
    scanned = 0
    fonts: set[str] = set()
    for path, source in read_sources(target):
        if not args.all and not is_client_ui(path, source):
            continue
        scanned += 1
        f, stats = scan_file(path, source, tokens)
        findings += f
        # Enum.Font mixes family and weight (GothamBold, GothamMedium): count families
        fonts |= {re.sub(r"(SemiBold|ExtraBold|Bold|Black|Medium|Light|Italic|Heavy)+$", "", name) or name for name, _ in stats["fonts"]}
    if len(fonts) > 3:
        findings.append({
            "rule": "text.too_many_fonts", "category": "typography", "severity": "warn", "basis": "heuristic", "path": str(target),
            "message": f"{len(fonts)} Enum.Font values across the UI code ({', '.join(sorted(fonts))})",
            "fix": "One display family and one body family.",
        })
    unique: dict[tuple, dict] = {}
    for f in findings:
        unique.setdefault((f["rule"], f["path"]), f)
    findings = list(unique.values())
    order = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (order[f["severity"]], f["rule"], f["path"]))
    summary = {s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warn", "info")}
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    summary["byRule"] = by_rule
    result = {
        "schema": "roblox.ui_audit/1",
        "toolVersion": "1.0.0",
        "meta": {"mode": "static-source", "root": str(target), "label": "static source scan", "viewport": {"w": 0, "h": 0},
                 "counts": {"scripts": scanned}},
        "summary": summary,
        "findings": findings,
        "audits": {},
        "notRun": [{"audit": a, "reason": "needs Roblox Studio (rendered layout)"} for a in
                   ("layout", "overlap", "safe_area", "touch", "typography", "contrast", "composition", "performance sample")],
        "limitations": [
            "Static source scan only: nothing was rendered. Layout, overlap, safe areas, touch targets, contrast and screen-space "
            "use were NOT checked.",
            "Findings are code-pattern heuristics; none is a measured frame-rate or memory result.",
        ],
    }
    for f in findings[:60]:
        print(f"{f['severity']:5} {f['rule']:36} {f['path']}\n      {f['message']}")
    print(f"\nscanned {scanned} UI script(s): {summary['error']} errors, {summary['warn']} warnings, {summary['info']} notes")
    print("Not checked (needs Studio): layout, overlap, safe areas, touch targets, contrast, composition, runtime performance.")
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
