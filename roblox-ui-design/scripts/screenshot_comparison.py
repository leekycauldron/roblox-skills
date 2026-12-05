#!/usr/bin/env python3
"""Screenshot tools: annotate findings, compare before/after, build device sheets.

    # Draw audit findings (numbered boxes + legend) on a real screenshot
    python scripts/screenshot_comparison.py annotate shot.png --results .nrui-out/hud.json -o shot.annotated.png

    # Before / after with a difference map and changed-region boxes
    python scripts/screenshot_comparison.py compare before.png after.png -o compare.png --json compare.json

    # Contact sheet of several devices
    python scripts/screenshot_comparison.py sheet "iPhone 7=a.png" "iPad=b.png" "1080p=c.png" -o devices.png

Inputs must be screenshots that were actually rendered (Studio screen capture,
a device, a player's report). These tools never synthesise an interface: with
no screenshot there is nothing to annotate, and the report must say so.

Screenshots taken through the Studio MCP are often scaled to fit the viewport
widget. Findings are in device pixels, so `annotate` scales them by
image width / audited viewport width.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nrui_common import load_json  # noqa: E402

SEVERITY_COLOR = {"error": (255, 45, 85), "warn": (255, 176, 0), "info": (64, 196, 255)}
ZONE_COLOR = (170, 120, 255)
ORDER = {"error": 0, "warn": 1, "info": 2}


def _pil():
    try:
        from PIL import Image, ImageChops, ImageDraw, ImageFont  # noqa: F401
    except ImportError:
        print("this command needs Pillow: pip install pillow", file=sys.stderr)
        raise SystemExit(2)
    return Image, ImageChops, ImageDraw, ImageFont


def _font(size: int):
    _, _, _, ImageFont = _pil()
    for name in ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _text_w(draw, text: str, font) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if _text_w(draw, trial, font) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def annotate(image_path: str, results: dict, out_path: str, max_items: int = 25, zones: bool = True,
             rules: set[str] | None = None, min_severity: str = "info") -> dict:
    Image, _, ImageDraw, _ = _pil()
    base = Image.open(image_path).convert("RGB")
    vp = results["meta"]["viewport"]
    scale = base.width / vp["w"]
    upscale = 2 if base.width < 900 else 1  # small captures need room for labels
    if upscale > 1:
        base = base.resize((base.width * upscale, base.height * upscale), Image.LANCZOS)
        scale *= upscale
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = _font(max(12, int(13 * max(1.0, scale))))

    def box(rect, color, tag=None, fill_alpha=46):
        x0, y0 = rect["x"] * scale, rect["y"] * scale
        x1, y1 = x0 + max(rect["w"], 6) * scale, y0 + max(rect["h"], 6) * scale
        draw.rectangle([x0, y0, x1, y1], fill=color + (fill_alpha,), outline=color + (255,), width=max(2, int(2 * scale)))
        if tag:
            tw = _text_w(draw, tag, font) + 8
            th = font.size + 4
            ty = y0 - th if y0 - th >= 0 else y0
            draw.rectangle([x0, ty, x0 + tw, ty + th], fill=color + (255,))
            draw.text((x0 + 4, ty + 1), tag, fill=(0, 0, 0, 255), font=font)

    if zones:
        for zone in results.get("audits", {}).get("safe_area", {}).get("zones", []):
            label = zone["kind"] + ("" if zone.get("basis") == "measured" else " (modelled)")
            box(zone["rect"], ZONE_COLOR, label, fill_alpha=26)

    limit = ORDER[min_severity]
    findings = [f for f in results.get("findings", [])
                if f.get("rect") and f["rect"]["w"] + f["rect"]["h"] > 0
                and ORDER.get(f["severity"], 3) <= limit and (not rules or f["rule"] in rules)]
    findings.sort(key=lambda f: (ORDER.get(f["severity"], 3), f["rule"], f.get("path") or ""))
    legend = []
    for i, f in enumerate(findings[:max_items], 1):
        box(f["rect"], SEVERITY_COLOR.get(f["severity"], SEVERITY_COLOR["info"]), str(i))
        legend.append({"n": i, "severity": f["severity"], "rule": f["rule"], "path": f.get("path"), "message": f["message"]})

    composed = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")

    # legend strip under the image
    lfont = _font(14)
    pad, line_h = 12, 19
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = []
    for item in legend:
        text = f"{item['n']}. [{item['severity']}] {item['rule']} - {item['message']}"
        rows.append((item, _wrap(probe, text, lfont, composed.width - 2 * pad - 18)))
    meta = results["meta"]
    header = (f"{meta.get('label') or meta.get('root')}  |  {vp['w']}x{vp['h']}  |  "
              f"{(meta.get('device') or {}).get('name') or 'no simulated device'}  |  mode: {meta.get('mode')}  |  "
              f"{len(findings)} findings with a location ({len(legend)} drawn)")
    height = pad * 2 + line_h + sum(len(lines) for _, lines in rows) * line_h + 6
    sheet = Image.new("RGB", (composed.width, composed.height + height), (18, 20, 28))
    sheet.paste(composed, (0, 0))
    d = ImageDraw.Draw(sheet)
    y = composed.height + pad
    d.text((pad, y), header, fill=(230, 232, 240), font=lfont)
    y += line_h + 6
    for item, lines in rows:
        color = SEVERITY_COLOR.get(item["severity"], SEVERITY_COLOR["info"])
        d.rectangle([pad, y + 3, pad + 10, y + 13], fill=color)
        for line in lines:
            d.text((pad + 18, y), line, fill=(214, 218, 230), font=lfont)
            y += line_h
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return {"output": out_path, "scale": round(scale / upscale, 4), "drawn": len(legend), "withLocation": len(findings), "legend": legend}


def cmd_annotate(args) -> int:
    results = load_json(args.results)
    info = annotate(args.image, results, args.output, args.max, not args.no_zones,
                    set(args.rule) if args.rule else None, args.min_severity)
    print(f"wrote {info['output']}  ({info['drawn']} of {info['withLocation']} located findings drawn, scale {info['scale']})")
    if args.json:
        Path(args.json).write_text(json.dumps(info, indent=2), encoding="utf-8")
    return 0


def _regions(mask, min_area: int = 64) -> list[dict]:
    """Bounding boxes of changed areas, via a coarse grid flood fill."""
    cell = 16
    w, h = mask.size
    cols, rows = (w + cell - 1) // cell, (h + cell - 1) // cell
    px = mask.load()
    grid = [[False] * cols for _ in range(rows)]
    for gy in range(rows):
        for gx in range(cols):
            hit = 0
            for y in range(gy * cell, min(h, (gy + 1) * cell), 2):
                for x in range(gx * cell, min(w, (gx + 1) * cell), 2):
                    if px[x, y]:
                        hit += 1
            grid[gy][gx] = hit >= 3
    seen = [[False] * cols for _ in range(rows)]
    out = []
    for gy in range(rows):
        for gx in range(cols):
            if grid[gy][gx] and not seen[gy][gx]:
                stack, x0, y0, x1, y1 = [(gx, gy)], gx, gy, gx, gy
                seen[gy][gx] = True
                while stack:
                    cx, cy = stack.pop()
                    x0, y0, x1, y1 = min(x0, cx), min(y0, cy), max(x1, cx), max(y1, cy)
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < cols and 0 <= ny < rows and grid[ny][nx] and not seen[ny][nx]:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
                rect = {"x": x0 * cell, "y": y0 * cell, "w": (x1 - x0 + 1) * cell, "h": (y1 - y0 + 1) * cell}
                if rect["w"] * rect["h"] >= min_area:
                    out.append(rect)
    out.sort(key=lambda r: -(r["w"] * r["h"]))
    return out


def compare(before_path: str, after_path: str, out_path: str, threshold: int = 28) -> dict:
    Image, ImageChops, ImageDraw, _ = _pil()
    before = Image.open(before_path).convert("RGB")
    after = Image.open(after_path).convert("RGB")
    resized = False
    if before.size != after.size:
        after = after.resize(before.size, Image.LANCZOS)
        resized = True
    diff = ImageChops.difference(before, after).convert("L")
    mask = diff.point(lambda v: 255 if v >= threshold else 0)
    hist = mask.histogram()
    changed = hist[255] / float(before.width * before.height)
    regions = _regions(mask)

    heat = Image.new("RGB", before.size, (255, 45, 85))
    dimmed = Image.blend(after, Image.new("RGB", after.size, (0, 0, 0)), 0.55)
    diff_view = Image.composite(heat, dimmed, mask)
    d = ImageDraw.Draw(diff_view)
    for r in regions[:20]:
        d.rectangle([r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]], outline=(255, 255, 255), width=2)

    font = _font(16)
    pad, bar = 10, 30
    sheet = Image.new("RGB", (before.width * 3 + pad * 4, before.height + bar + pad * 2), (18, 20, 28))
    d = ImageDraw.Draw(sheet)
    for i, (title, img) in enumerate((("BEFORE", before), ("AFTER", after), (f"CHANGED {changed * 100:.1f}%", diff_view))):
        x = pad + i * (before.width + pad)
        d.text((x, pad), title, fill=(230, 232, 240), font=font)
        sheet.paste(img, (x, pad + bar))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return {
        "output": out_path, "size": list(before.size), "resizedAfterToMatch": resized,
        "changedFraction": round(changed, 4), "threshold": threshold, "regions": regions[:20],
        "note": "Pixel difference includes the 3D scene behind the UI. Take both shots from the same camera and game state, "
                "or the changed area overstates the UI change.",
    }


def cmd_compare(args) -> int:
    info = compare(args.before, args.after, args.output, args.threshold)
    print(f"wrote {info['output']}  changed {info['changedFraction'] * 100:.1f}% of pixels in {len(info['regions'])} regions")
    if info["resizedAfterToMatch"]:
        print("note: the two images had different sizes; AFTER was resized to match")
    if args.json:
        Path(args.json).write_text(json.dumps(info, indent=2), encoding="utf-8")
    return 0


def cmd_sheet(args) -> int:
    Image, _, ImageDraw, _ = _pil()
    items = []
    for spec in args.items:
        label, _, path = spec.partition("=")
        if not path:
            label, path = Path(spec).stem, spec
        items.append((label, Image.open(path).convert("RGB")))
    cell_w = args.width
    font = _font(16)
    scaled = []
    for label, img in items:
        w = min(cell_w, img.width) if img.width >= img.height else int(cell_w * 0.5)
        h = int(img.height * w / img.width)
        scaled.append((f"{label}  ({img.width}x{img.height})", img.resize((w, h), Image.LANCZOS)))
    cols = args.columns
    pad, bar = 12, 26
    rows = [scaled[i:i + cols] for i in range(0, len(scaled), cols)]
    row_heights = [max(im.height for _, im in row) for row in rows]
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, sum(row_heights) + len(rows) * (bar + pad) + pad), (18, 20, 28))
    d = ImageDraw.Draw(sheet)
    y = pad
    for row, rh in zip(rows, row_heights):
        for i, (label, im) in enumerate(row):
            x = pad + i * (cell_w + pad)
            d.text((x, y), label, fill=(230, 232, 240), font=font)
            sheet.paste(im, (x, y + bar))
        y += rh + bar + pad
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.output)
    print(f"wrote {args.output}  ({len(items)} screenshots)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("annotate")
    a.add_argument("image")
    a.add_argument("--results", required=True, help="audit results JSON (roblox.ui_audit/1)")
    a.add_argument("-o", "--output", required=True)
    a.add_argument("--max", type=int, default=25)
    a.add_argument("--rule", action="append", help="only these rule ids (repeatable)")
    a.add_argument("--min-severity", choices=["error", "warn", "info"], default="info")
    a.add_argument("--no-zones", action="store_true")
    a.add_argument("--json")
    a.set_defaults(fn=cmd_annotate)
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    c.add_argument("-o", "--output", required=True)
    c.add_argument("--threshold", type=int, default=28)
    c.add_argument("--json")
    c.set_defaults(fn=cmd_compare)
    s = sub.add_parser("sheet")
    s.add_argument("items", nargs="+", help='"Label=path.png" ...')
    s.add_argument("-o", "--output", required=True)
    s.add_argument("--columns", type=int, default=2)
    s.add_argument("--width", type=int, default=640)
    s.set_defaults(fn=cmd_sheet)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
