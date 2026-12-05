#!/usr/bin/env python3
"""Design-system tool: validate tokens, check their contrast, generate Luau.

    python scripts/design_system.py validate assets/themes/simulator.json
    python scripts/design_system.py contrast assets/themes/simulator.json
    python scripts/design_system.py luau assets/themes/simulator.json -o components/themes/Simulator.luau
    python scripts/design_system.py new mygame --from simulator -o design/mygame.json

`contrast` checks every pair listed under contrastPairs (must reach 4.5:1) and
outlinedPairs (text must reach 4.5:1 against the text outline colour). It is a
design-time check on token pairs, not a substitute for auditing rendered UI.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nrui_common import ROOT, contrast_ratio, get_path, load_json, parse_color, validate  # noqa: E402


def cmd_validate(args) -> int:
    schema = load_json(ROOT / "schemas" / "design_system.json")
    failed = 0
    for path in args.files:
        errors = validate(load_json(path), schema)
        if errors:
            failed += 1
            print(f"FAIL {path}")
            for e in errors:
                print(f"  {e}")
        else:
            print(f"ok   {path}")
    return 1 if failed else 0


def contrast_report(tokens: dict) -> list[dict]:
    rows = []
    stroke = get_path(tokens, "typography.stroke.color")
    stroke_px = get_path(tokens, "typography.stroke.thickness", 0) or 0
    for fg_path, bg_path in tokens.get("contrastPairs", []):
        fg, bg = get_path(tokens, fg_path), get_path(tokens, bg_path)
        if fg is None or bg is None:
            rows.append({"pair": f"{fg_path} on {bg_path}", "ratio": None, "required": 4.5, "ok": False, "note": "token missing"})
            continue
        ratio = contrast_ratio(parse_color(fg), parse_color(bg))
        rows.append({"pair": f"{fg_path} on {bg_path}", "fg": fg, "bg": bg, "ratio": round(ratio, 2), "required": 4.5, "ok": ratio >= 4.5})
    for fg_path, bg_path in tokens.get("outlinedPairs", []):
        fg, bg = get_path(tokens, fg_path), get_path(tokens, bg_path)
        if fg is None or bg is None or stroke is None or stroke_px <= 0:
            rows.append({"pair": f"{fg_path} on {bg_path} (outlined)", "ratio": None, "required": 4.5, "ok": False,
                         "note": "needs typography.stroke with thickness > 0"})
            continue
        direct = contrast_ratio(parse_color(fg), parse_color(bg))
        outlined = contrast_ratio(parse_color(fg), parse_color(stroke))
        rows.append({"pair": f"{fg_path} on {bg_path} (outlined)", "fg": fg, "bg": bg, "ratio": round(outlined, 2),
                     "required": 4.5, "ok": outlined >= 4.5,
                     "note": f"fill contrast {direct:.2f}:1; legibility relies on the {stroke_px}px {stroke} outline"})
    return rows


def cmd_contrast(args) -> int:
    failed = 0
    for path in args.files:
        tokens = load_json(path)
        rows = contrast_report(tokens)
        print(f"{path} ({tokens.get('name')})")
        if not rows:
            print("  no contrastPairs / outlinedPairs declared")
        for r in rows:
            mark = "ok  " if r["ok"] else "FAIL"
            ratio = f"{r['ratio']:.2f}:1" if r["ratio"] is not None else "n/a"
            note = f"  [{r['note']}]" if r.get("note") else ""
            print(f"  {mark} {ratio:>8}  {r['pair']}{note}")
            failed += 0 if r["ok"] else 1
        if args.json:
            Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 1 if failed else 0


def _luau(value, indent: int = 1) -> str:
    pad = "\t" * indent
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "{ " + ", ".join(_luau(v, indent) for v in value) + " }"
    if isinstance(value, dict):
        lines = []
        for k, v in value.items():
            key = k if k.isidentifier() else f"[{json.dumps(k)}]"
            lines.append(f"{pad}{key} = {_luau(v, indent + 1)},")
        return "{\n" + "\n".join(lines) + "\n" + "\t" * (indent - 1) + "}"
    return "nil"


def to_luau(tokens: dict, source: str) -> str:
    data = {k: v for k, v in tokens.items() if not k.startswith("$")}
    return (
        f"-- Theme '{tokens.get('name')}' generated from {source} by scripts/design_system.py luau.\n"
        "-- Edit the JSON and regenerate; do not hand-edit this file.\n"
        "--   Tokens.register(theme.name, theme)  Tokens.use(theme.name)\n"
        f"return {_luau(data)}\n"
    )


def cmd_luau(args) -> int:
    schema = load_json(ROOT / "schemas" / "design_system.json")
    tokens = load_json(args.file)
    errors = validate(tokens, schema)
    if errors:
        print("refusing to generate: the design system does not validate", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    try:
        source = str(Path(args.file).resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        source = Path(args.file).name
    text = to_luau(tokens, source)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {out}")
    else:
        print(text)
    return 0


def cmd_new(args) -> int:
    base = load_json(ROOT / "assets" / "themes" / f"{args.base}.json")
    base["name"] = args.name
    base["description"] = f"Design system for {args.name} (started from the {args.base} preset). Replace with the game's own direction."
    base["references"] = [{"source": "TODO: corpus note / screenshot / existing art", "principle": "TODO: what was taken from it and why"}]
    out = Path(args.output or f"{args.name}.design_system.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(base, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="validate against schemas/design_system.json")
    v.add_argument("files", nargs="+")
    v.set_defaults(fn=cmd_validate)
    c = sub.add_parser("contrast", help="check declared token pairs")
    c.add_argument("files", nargs="+")
    c.add_argument("--json")
    c.set_defaults(fn=cmd_contrast)
    lu = sub.add_parser("luau", help="generate a Luau theme module")
    lu.add_argument("file")
    lu.add_argument("-o", "--output")
    lu.set_defaults(fn=cmd_luau)
    n = sub.add_parser("new", help="start a project design system from a preset")
    n.add_argument("name")
    n.add_argument("--from", dest="base", default="simulator", choices=["simulator", "competitive", "rpg"])
    n.add_argument("-o", "--output")
    n.set_defaults(fn=cmd_new)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
