#!/usr/bin/env python3
"""Render the series in a run's tool results as SVG charts.

    python scripts/generate_charts.py <run_dir> [--baseline <other_run_dir>]

Writes <run_dir>/charts/<tool>__<series>.svg and prints the files written.
With --baseline, line and histogram charts overlay the baseline run's series
of the same name. Standard library only; the SVGs embed in the Markdown report.

Series kinds (see schemas/audit_results.json): line {x, y}, hist {values},
timeline {events: [{t, t2?, lane, label?}]}.
"""
from __future__ import annotations

import argparse
import math
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feel_lib  # noqa: E402

W, H = 720, 320
LEFT, RIGHT, TOP, BOTTOM = 62, 20, 44, 46
SURFACE, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
CURRENT, BASELINE = "#2a78d6", "#eb6834"  # categorical slots 1 and 2, fixed order
LANE_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
FONT = "font-family=\"system-ui, -apple-system, 'Segoe UI', sans-serif\""


def nice_ticks(low, high, count=5):
    if not math.isfinite(low) or not math.isfinite(high):
        return [0.0, 1.0]
    if high <= low:
        high = low + (abs(low) or 1.0)
    raw = (high - low) / max(1, count)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.floor(low / step + 1e-9)
    last = math.ceil(high / step - 1e-9)
    return [round(index * step, 10) for index in range(first, last + 1)]


def fmt(value):
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    return f"{value:.3g}"


def frame(title, subtitle, body, xlabel="", ylabel=""):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{escape(title)}">',
        f'<rect width="{W}" height="{H}" fill="{SURFACE}"/>',
        f'<text x="{LEFT}" y="20" {FONT} font-size="14" font-weight="600" fill="{INK}">{escape(title)}</text>',
    ]
    if subtitle:
        parts.append(f'<text x="{LEFT}" y="36" {FONT} font-size="11" fill="{INK2}">{escape(subtitle)}</text>')
    if xlabel:
        parts.append(f'<text x="{(LEFT + W - RIGHT) / 2}" y="{H - 8}" {FONT} font-size="11" fill="{MUTED}" text-anchor="middle">{escape(xlabel)}</text>')
    if ylabel:
        parts.append(f'<text transform="translate(14 {(TOP + H - BOTTOM) / 2}) rotate(-90)" {FONT} font-size="11" fill="{MUTED}" text-anchor="middle">{escape(ylabel)}</text>')
    parts.append(body)
    parts.append("</svg>")
    return "\n".join(parts)


def axes(xticks, yticks, sx, sy, xfmt=fmt):
    out = []
    for tick in yticks:
        y = sy(tick)
        out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{LEFT - 8}" y="{y + 4:.1f}" {FONT} font-size="11" fill="{MUTED}" text-anchor="end">{fmt(tick)}</text>')
    for tick in xticks:
        x = sx(tick)
        out.append(f'<text x="{x:.1f}" y="{H - BOTTOM + 16}" {FONT} font-size="11" fill="{MUTED}" text-anchor="middle">{xfmt(tick)}</text>')
    out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{H - BOTTOM}" y2="{H - BOTTOM}" stroke="{AXIS}" stroke-width="1"/>')
    return "\n".join(out)


def legend(entries):
    out, x = [], W - RIGHT
    for name, color in reversed(entries):
        width = 14 + 7 * len(name) + 14
        x -= width
        out.append(f'<rect x="{x}" y="12" width="10" height="10" rx="2" fill="{color}"/>')
        out.append(f'<text x="{x + 14}" y="21" {FONT} font-size="11" fill="{INK2}">{escape(name)}</text>')
    return "\n".join(out)


def clean_xy(series):
    xs, ys = series.get("x") or [], series.get("y") or []
    pairs = [(x, y) for x, y in zip(xs, ys)
             if isinstance(x, (int, float)) and isinstance(y, (int, float)) and math.isfinite(x) and math.isfinite(y)]
    return pairs


def line_chart(series, baseline=None):
    layers = [("this run", CURRENT, clean_xy(series))]
    if baseline:
        layers.insert(0, ("baseline", BASELINE, clean_xy(baseline)))
    layers = [layer for layer in layers if layer[2]]
    if not layers:
        return None
    all_x = [p[0] for _, _, pts in layers for p in pts]
    all_y = [p[1] for _, _, pts in layers for p in pts]
    xticks = nice_ticks(min(all_x), max(all_x), 6)
    yticks = nice_ticks(min(0.0, min(all_y)), max(all_y), 5)
    x0, x1, y0, y1 = xticks[0], xticks[-1], yticks[0], yticks[-1]
    sx = lambda v: LEFT + (v - x0) / (x1 - x0) * (W - LEFT - RIGHT)
    sy = lambda v: H - BOTTOM - (v - y0) / (y1 - y0) * (H - TOP - BOTTOM)
    body = [axes(xticks, yticks, sx, sy)]
    for name, color, pts in layers:
        path = " ".join(f"{'M' if i == 0 else 'L'}{sx(x):.1f},{sy(y):.1f}" for i, (x, y) in enumerate(pts))
        body.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        if len(pts) <= 80:  # hover targets carrying the exact values
            for x, y in pts:
                body.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="6" fill="{color}" fill-opacity="0"><title>{name}: {fmt(x)}, {fmt(y)}</title></circle>')
        peak = max(pts, key=lambda p: p[1])
        body.append(f'<circle cx="{sx(peak[0]):.1f}" cy="{sy(peak[1]):.1f}" r="4" fill="{color}" stroke="{SURFACE}" stroke-width="2"/>')
        body.append(f'<text x="{min(sx(peak[0]) + 8, W - RIGHT - 40):.1f}" y="{max(sy(peak[1]) - 8, TOP + 10):.1f}" {FONT} font-size="11" fill="{INK2}">{fmt(peak[1])}</text>')
    if len(layers) > 1:
        body.append(legend([(name, color) for name, color, _ in layers]))
    return frame(series.get("title", ""), series.get("subtitle", ""), "\n".join(body),
                 series.get("xlabel", ""), series.get("ylabel", ""))


def percentile(values, p):
    ordered = sorted(values)
    if not ordered:
        return float("nan")
    k = (len(ordered) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def hist_chart(series, baseline=None):
    values = [v for v in series.get("values") or [] if isinstance(v, (int, float)) and math.isfinite(v)]
    if not values:
        return None
    base = [v for v in (baseline or {}).get("values") or [] if isinstance(v, (int, float)) and math.isfinite(v)]
    xticks = nice_ticks(min(0.0, min(values + base)), max(values + base), 8)
    x0, x1 = xticks[0], xticks[-1]
    bins = 24
    width = (x1 - x0) / bins

    def counts(data):
        out = [0] * bins
        for v in data:
            out[min(bins - 1, max(0, int((v - x0) / width)))] += 1
        return out

    cur, old = counts(values), counts(base) if base else None
    top = max(cur + (old or [0]))
    yticks = nice_ticks(0, top, 4)
    y1 = yticks[-1]
    sx = lambda v: LEFT + (v - x0) / (x1 - x0) * (W - LEFT - RIGHT)
    sy = lambda v: H - BOTTOM - v / y1 * (H - TOP - BOTTOM)
    body = [axes(xticks, yticks, sx, sy)]
    bar = (W - LEFT - RIGHT) / bins
    for i in range(bins):
        left = LEFT + i * bar
        lo, hi = x0 + i * width, x0 + (i + 1) * width
        if old and old[i]:
            y = sy(old[i])
            body.append(f'<rect x="{left + 1:.1f}" y="{y:.1f}" width="{bar / 2 - 1.5:.1f}" height="{H - BOTTOM - y:.1f}" fill="{BASELINE}"><title>baseline {fmt(lo)} to {fmt(hi)}: {old[i]}</title></rect>')
        if cur[i]:
            y = sy(cur[i])
            x = left + (bar / 2 + 0.5 if old else 1)
            w = bar / 2 - 1.5 if old else bar - 2
            body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{H - BOTTOM - y:.1f}" fill="{CURRENT}"><title>{fmt(lo)} to {fmt(hi)}: {cur[i]}</title></rect>')
    for label, p in (("median", 0.5), ("p95", 0.95)):
        value = percentile(values, p)
        x = sx(value)
        body.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{H - BOTTOM}" stroke="{INK2}" stroke-width="1" stroke-dasharray="3 3"/>')
        anchor = "end" if p == 0.5 else "start"
        body.append(f'<text x="{x + (-4 if p == 0.5 else 4):.1f}" y="{TOP + 10}" {FONT} font-size="11" fill="{INK2}" text-anchor="{anchor}">{label} {fmt(value)}</text>')
    if old:
        body.append(legend([("baseline", BASELINE), ("this run", CURRENT)]))
    subtitle = series.get("subtitle") or f"n = {len(values)}"
    return frame(series.get("title", ""), subtitle, "\n".join(body), series.get("xlabel", ""), series.get("ylabel", "count"))


def timeline_chart(series, baseline=None):
    events = [e for e in series.get("events") or [] if isinstance(e.get("t"), (int, float))]
    if not events:
        return None
    lanes = []
    for event in events:
        if event.get("lane") not in lanes:
            lanes.append(event.get("lane"))
    lanes = lanes[:8]
    end = max(e.get("t2", e["t"]) for e in events)
    xticks = nice_ticks(min(0.0, min(e["t"] for e in events)), end, 8)
    x0, x1 = xticks[0], xticks[-1]
    left = 130
    sx = lambda v: left + (v - x0) / (x1 - x0) * (W - left - RIGHT)
    height = TOP + 26 * len(lanes) + BOTTOM
    body = []
    for tick in xticks:
        x = sx(tick)
        body.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{height - BOTTOM}" stroke="{GRID}" stroke-width="1"/>')
        body.append(f'<text x="{x:.1f}" y="{height - BOTTOM + 16}" {FONT} font-size="11" fill="{MUTED}" text-anchor="middle">{fmt(tick)}</text>')
    for row, lane in enumerate(lanes):
        y = TOP + 26 * row + 13
        color = LANE_COLORS[row]
        body.append(f'<text x="{left - 10}" y="{y + 4}" {FONT} font-size="11" fill="{INK2}" text-anchor="end">{escape(str(lane))}</text>')
        for event in events:
            if event.get("lane") != lane:
                continue
            x = sx(event["t"])
            tip = escape(f"{lane}: {event.get('label') or ''} at {fmt(event['t'])}".replace(":  at", " at"))
            if isinstance(event.get("t2"), (int, float)) and event["t2"] > event["t"]:
                w = max(3.0, sx(event["t2"]) - x)
                body.append(f'<rect x="{x:.1f}" y="{y - 7}" width="{w:.1f}" height="14" rx="4" fill="{color}"><title>{tip} to {fmt(event["t2"])}</title></rect>')
            else:
                body.append(f'<circle cx="{x:.1f}" cy="{y}" r="4.5" fill="{color}" stroke="{SURFACE}" stroke-width="2"><title>{tip}</title></circle>')
    svg = frame(series.get("title", ""), series.get("subtitle", ""), "\n".join(body), series.get("xlabel", ""), "")
    # The frame assumes the standard height; a timeline grows with its lanes.
    return (svg.replace(f'viewBox="0 0 {W} {H}" width="{W}" height="{H}"', f'viewBox="0 0 {W} {height}" width="{W}" height="{height}"')
            .replace(f'<rect width="{W}" height="{H}"', f'<rect width="{W}" height="{height}"')
            .replace(f'y="{H - 8}"', f'y="{height - 8}"'))


RENDERERS = {"line": line_chart, "hist": hist_chart, "timeline": timeline_chart}


def render_run(run_dir, baseline_dir=None):
    """Write charts for every series. Returns [(tool, series_name, relative_path, title)]."""
    results, _ = feel_lib.load_raw_results(run_dir)
    baseline_series = {}
    if baseline_dir:
        for result in feel_lib.load_raw_results(baseline_dir)[0]:
            for name, series in (result.get("series") or {}).items():
                baseline_series[(result["tool"], name)] = series
    out_dir = Path(run_dir) / "charts"
    written = []
    for result in results:
        series_map = result.get("series") or {}
        if not isinstance(series_map, dict):
            continue
        for name, series in sorted(series_map.items()):
            renderer = RENDERERS.get(series.get("kind"))
            if not renderer:
                continue
            svg = renderer(series, baseline_series.get((result["tool"], name)))
            if not svg:
                continue
            out_dir.mkdir(parents=True, exist_ok=True)
            file_name = f"{result['tool']}__{name}.svg"
            (out_dir / file_name).write_text(svg, encoding="utf-8")
            written.append((result["tool"], name, f"charts/{file_name}", series.get("title", name)))
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir")
    parser.add_argument("--baseline", help="baseline run directory to overlay")
    args = parser.parse_args(argv)
    written = render_run(args.run_dir, args.baseline)
    for _, _, path, title in written:
        print(f"{path}  {title}")
    if not written:
        print("no chartable series found in raw/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
