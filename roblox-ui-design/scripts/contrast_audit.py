#!/usr/bin/env python3
"""Contrast audit: static (from audit results) and measured (from a screenshot).

    # WCAG ratio for one pair
    python scripts/contrast_audit.py pair "#FFFFFF" "#2ECC40" --size 20 --bold

    # Table of every text record the in-Studio audit produced
    python scripts/contrast_audit.py static .nrui-out/hud.json

    # Re-measure every record from real pixels (resolves "unknown"/"estimated")
    python scripts/contrast_audit.py measure .nrui-out/hud.json --screenshot shot.png -o contrast.json

`basis` in the output says how far to trust each number:
    measured     solid colours read from the instance tree: exact.
    estimated    gradient / translucency / outline involved: a computed worst case.
    screenshot   sampled from rendered pixels at one moment. Text over a moving
                 3D scene passes or fails only for THAT frame; test more frames.
    unknown      nothing reliable could be determined.

Passing these checks is necessary, not sufficient: it does not make an
interface accessible on its own.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nrui_common import contrast_ratio, load_json, parse_color, required_ratio, to_hex  # noqa: E402


def records_of(results: dict) -> list[dict]:
    contrast = results.get("audits", {}).get("contrast", {})
    return contrast.get("records", [])


def cmd_pair(args) -> int:
    fg, bg = parse_color(args.fg), parse_color(args.bg)
    ratio = contrast_ratio(fg, bg)
    need = required_ratio(args.size, args.bold)
    print(f"{to_hex(fg)} on {to_hex(bg)}: {ratio:.2f}:1  (needs {need}:1 at {args.size:g}px{' bold' if args.bold else ''})  "
          f"{'PASS' if ratio >= need else 'FAIL'}")
    return 0 if ratio >= need else 1


def _table(rows: list[dict]) -> str:
    out = ["| # | Text | Size | Ratio | Needs | Basis | Result | Path |", "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        ratio = f"{r['ratio']:.2f}:1" if r.get("ratio") is not None else "n/a"
        out.append(f"| {i} | {r['text']!r} | {r['sizePx']:g}px | {ratio} | {r['required']}:1 | {r['basis']} | {r['result']} | `{r['path']}` |")
    return "\n".join(out)


def cmd_static(args) -> int:
    results = load_json(args.results)
    rows = []
    for rec in records_of(results):
        ratio = rec.get("ratio")
        need = rec.get("required", 4.5)
        if ratio is None:
            stroke_ratio = rec.get("strokeRatio")
            result = "outline only" if stroke_ratio and stroke_ratio >= need else "UNKNOWN - measure from a screenshot"
        elif ratio >= need:
            result = "pass"
        elif rec.get("strokeRatio", 0) >= need:
            result = "pass (outline)"
        else:
            result = "FAIL"
        rows.append({**rec, "result": result})
    rows.sort(key=lambda r: (r["result"] == "pass", r.get("ratio") or 0))
    print(_table(rows))
    fails = sum(1 for r in rows if r["result"] == "FAIL")
    unknown = sum(1 for r in rows if r["result"].startswith("UNKNOWN"))
    print(f"\n{len(rows)} text elements: {fails} fail, {unknown} unknown (need a screenshot), "
          f"{len(rows) - fails - unknown} pass.")
    return 1 if fails else 0


def _quantize(pixels, step: int = 24):
    buckets: dict[tuple, list] = {}
    for p in pixels:
        key = (p[0] // step, p[1] // step, p[2] // step)
        b = buckets.setdefault(key, [0, 0, 0, 0])
        b[0] += p[0]
        b[1] += p[1]
        b[2] += p[2]
        b[3] += 1
    return [((b[0] / b[3], b[1] / b[3], b[2] / b[3]), b[3]) for b in buckets.values()]


def measure_region(image, rect: dict, scale: float, declared_fg=None):
    """Estimate (fg, bg, ratio) for the text inside rect from pixels.

    Background = the most common colour cluster in the box. Foreground = the
    cluster closest to the declared text colour (when known and present),
    otherwise the sizeable cluster that contrasts most with the background.
    """
    x0, y0 = int(rect["x"] * scale), int(rect["y"] * scale)
    x1, y1 = int((rect["x"] + rect["w"]) * scale), int((rect["y"] + rect["h"]) * scale)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(image.width, x1), min(image.height, y1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    crop = image.crop((x0, y0, x1, y1)).convert("RGB")
    pixels = list(crop.get_flattened_data()) if hasattr(crop, "get_flattened_data") else list(crop.getdata())
    clusters = sorted(_quantize(pixels), key=lambda c: -c[1])
    total = len(pixels)
    bg = clusters[0][0]
    candidates = [c for c in clusters[1:] if c[1] >= max(4, total * 0.01)]
    if not candidates:
        return {"fg": None, "bg": bg, "ratio": None, "bgShare": clusters[0][1] / total}
    fg = None
    if declared_fg is not None:
        def dist(c):
            return sum((c[0][i] - declared_fg[i]) ** 2 for i in range(3)) ** 0.5
        nearest = min(candidates, key=dist)
        if dist(nearest) < 70:
            fg = nearest[0]
    if fg is None:
        fg = max(candidates, key=lambda c: contrast_ratio(c[0], bg))[0]
    # Anti-aliasing and JPEG/downscaled captures smear glyph edges toward the
    # background, so a cluster mean understates the true text colour. Use the
    # most-contrasting fifth of the pixels that belong to the text cluster.
    near = [p for p in pixels if sum((p[i] - fg[i]) ** 2 for i in range(3)) ** 0.5 < 80]
    if len(near) >= 5:
        near.sort(key=lambda p: -contrast_ratio(p, bg))
        core = near[: max(3, len(near) // 5)]
        fg = tuple(sum(p[i] for p in core) / len(core) for i in range(3))
    return {"fg": fg, "bg": bg, "ratio": contrast_ratio(fg, bg), "bgShare": clusters[0][1] / total}


def cmd_measure(args) -> int:
    try:
        from PIL import Image
    except ImportError:
        print("measure needs Pillow: pip install pillow", file=sys.stderr)
        return 2
    results = load_json(args.results)
    image = Image.open(args.screenshot)
    viewport = results["meta"]["viewport"]
    scale = image.width / viewport["w"]
    if abs(image.height / viewport["h"] - scale) > 0.03:
        print(f"warning: screenshot {image.width}x{image.height} does not match the audited viewport "
              f"{viewport['w']}x{viewport['h']}; was it taken on the same device?", file=sys.stderr)
    rows = []
    for rec in records_of(results):
        declared = parse_color(rec["fg"]) if rec.get("fg") else None
        m = measure_region(image, rec["rect"], scale, declared)
        need = rec.get("required", 4.5)
        row = {
            "path": rec["path"], "text": rec["text"], "sizePx": rec["sizePx"], "required": need,
            "staticRatio": rec.get("ratio"), "staticBasis": rec["basis"], "rect": rec["rect"],
        }
        if not m or m["ratio"] is None:
            row.update({"ratio": None, "basis": "unknown", "result": "UNKNOWN - text not found in the screenshot region"})
        else:
            row.update({
                "ratio": round(m["ratio"], 2), "basis": "screenshot",
                "fg": to_hex(m["fg"]), "bg": to_hex(m["bg"]),
                "result": "pass" if m["ratio"] >= need else "FAIL",
                # a busy background means one dominant colour is a weak summary
                "backgroundUniformity": round(m["bgShare"], 2),
            })
            if m["bgShare"] < 0.45:
                row["note"] = "varied background: ratio is against its most common colour only"
        rows.append(row)
    rows.sort(key=lambda r: (r["result"] == "pass", r.get("ratio") or 0))
    print(_table(rows))
    fails = sum(1 for r in rows if r["result"] == "FAIL")
    print(f"\n{len(rows)} text elements measured from {args.screenshot} (scale {scale:.3f}): {fails} below threshold.")
    print("Measured from one frame. Text over the 3D world must be rechecked against bright and dark scenes.")
    if args.output:
        Path(args.output).write_text(json.dumps({"schema": "roblox.ui_contrast/1", "screenshot": str(args.screenshot),
                                                 "scale": scale, "rows": rows}, indent=2), encoding="utf-8")
        print(f"wrote {args.output}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pair")
    p.add_argument("fg")
    p.add_argument("bg")
    p.add_argument("--size", type=float, default=16)
    p.add_argument("--bold", action="store_true")
    p.set_defaults(fn=cmd_pair)
    s = sub.add_parser("static")
    s.add_argument("results")
    s.set_defaults(fn=cmd_static)
    m = sub.add_parser("measure")
    m.add_argument("results")
    m.add_argument("--screenshot", required=True)
    m.add_argument("-o", "--output")
    m.set_defaults(fn=cmd_measure)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
