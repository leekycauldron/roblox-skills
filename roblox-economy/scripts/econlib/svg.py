"""Dependency-free SVG charts (line, bar, range, tornado).

Static files with native <title> tooltips. Colours are CSS variables with a dark
variant, so the same file reads on light and dark pages. Categorical colours are
assigned in a fixed order and never cycled: a ninth series is refused.
"""
from __future__ import annotations

import math
from xml.sax.saxutils import escape

from . import num

SERIES_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SERIES_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"]
STATUS = {"good": "#0ca30c", "warning": "#fab219", "serious": "#ec835a", "critical": "#d03b3b"}
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

_STYLE = """<style>
.rbx{--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--grid:#e1e0d9;--axis:#c3c2b7;%s}
@media (prefers-color-scheme: dark){.rbx{--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--axis:#383835;%s}}
.rbx text{font-family:%s;fill:var(--ink2);font-size:11px}
.rbx .t{fill:var(--ink);font-size:14px;font-weight:600}
.rbx .st{fill:var(--muted);font-size:11px}
.rbx .ax{fill:var(--muted);font-size:10.5px;font-variant-numeric:tabular-nums}
.rbx .lb{fill:var(--ink2);font-size:11px}
.rbx .v{fill:var(--ink);font-size:10.5px;font-variant-numeric:tabular-nums}
.rbx .g{stroke:var(--grid);stroke-width:1}
.rbx .b{stroke:var(--axis);stroke-width:1}
</style>""" % (
    "".join("--s%d:%s;" % (i + 1, c) for i, c in enumerate(SERIES_LIGHT)),
    "".join("--s%d:%s;" % (i + 1, c) for i, c in enumerate(SERIES_DARK)),
    FONT,
)


def _c(i):
    if i >= 8:
        raise ValueError("at most 8 series per chart; fold the rest into 'Other' or split the chart")
    return "var(--s%d)" % (i + 1)


def fmt_value(v):
    if v is None:
        return "n/a"
    return num.fmt(v)


def fmt_minutes(v):
    return num.fmt_minutes(v)


def fmt_pct(v):
    return "%.0f%%" % (100 * v) if abs(v) >= 0.1 or v == 0 else "%.2g%%" % (100 * v)


def fmt_pow10(v):
    """Tick label for a log10 axis value."""
    return num.fmt(10 ** v) if v < 300 else "1e%d" % round(v)


def nice_ticks(lo, hi, n=5):
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return [0.0, 1.0]
    if hi <= lo:
        hi = lo + (abs(lo) if lo else 1.0)
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = math.floor(lo / step) * step
    ticks, t = [], start
    while t <= hi + step * 0.5 and len(ticks) < 20:
        ticks.append(round(t, 10))
        t += step
    return ticks


def _frame(w, h, title, subtitle, body, legend=None, desc=None):
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" class="rbx" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s">'
             % (w, h, w, h, escape(title or "chart", {'"': "&quot;"})), _STYLE,
             '<rect width="%d" height="%d" fill="var(--surface)"/>' % (w, h)]
    if desc:
        parts.append("<desc>%s</desc>" % escape(desc))
    if title:
        parts.append('<text class="t" x="16" y="24">%s</text>' % escape(title))
    if subtitle:
        parts.append('<text class="st" x="16" y="40">%s</text>' % escape(subtitle))
    if legend:
        x = 16
        y = 58 if subtitle else 44
        for i, name in enumerate(legend):
            parts.append('<rect x="%d" y="%d" width="10" height="10" rx="2" fill="%s"/>' % (x, y - 9, _c(i)))
            parts.append('<text class="lb" x="%d" y="%d">%s</text>' % (x + 14, y, escape(name)))
            x += 14 + 7 * len(name) + 18
    parts.append(body)
    parts.append("</svg>")
    return "\n".join(parts)


def line_chart(series, title="", subtitle="", x_label="", y_label="", x_fmt=fmt_value, y_fmt=fmt_value,
               step=False, bands=None, markers=None, hline=None, w=760, h=380, y_zero=False):
    """series: [{'name', 'points': [(x, y), ...]}]; bands: [{'name','lo':[(x,y)],'hi':[(x,y)]}] drawn in the
    colour of the series with the same index; markers: [(x, label)] vertical guides; hline: (y, label)."""
    series = [s for s in series if s.get("points")]
    pts = [p for s in series for p in s["points"] if p[1] is not None and math.isfinite(p[1]) and math.isfinite(p[0])]
    for b in bands or []:
        pts += [p for p in b["lo"] + b["hi"] if p[1] is not None and math.isfinite(p[1])]
    if not pts:
        return _frame(w, h, title, subtitle, '<text class="lb" x="16" y="80">No data to plot.</text>')
    legend = [s["name"] for s in series] if len(series) >= 2 else None
    top = 72 if legend else (56 if subtitle else 44)
    # direct end labels only when every name fits; otherwise the legend carries identity
    end_labels = bool(legend) and len(series) <= 4 and all(len(s["name"]) <= 16 for s in series)
    left, right, bottom = 64, 110 if end_labels else 28, 44
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    if hline:
        y0, y1 = min(y0, hline[0]), max(y1, hline[0])
    if y_zero:
        y0 = min(0.0, y0)
    yt = nice_ticks(y0, y1)
    y0, y1 = min(yt[0], y0), max(yt[-1], y1)
    if x1 <= x0:
        x1 = x0 + 1.0
    xt = nice_ticks(x0, x1, 6)
    pw, ph = w - left - right, h - top - bottom

    def X(v):
        return left + (v - x0) / (x1 - x0) * pw

    def Y(v):
        return top + ph - (v - y0) / (y1 - y0) * ph

    o = []
    for t in yt:
        if y0 <= t <= y1:
            o.append('<line class="g" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (left, left + pw, Y(t), Y(t)))
            o.append('<text class="ax" x="%d" y="%.1f" text-anchor="end">%s</text>' % (left - 8, Y(t) + 3.5, escape(y_fmt(t))))
    for t in xt:
        if x0 <= t <= x1:
            o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (X(t), top + ph + 16, escape(x_fmt(t))))
    o.append('<line class="b" x1="%d" x2="%d" y1="%d" y2="%d"/>' % (left, left + pw, top + ph, top + ph))
    if x_label:
        o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (left + pw / 2, h - 8, escape(x_label)))
    if y_label and not legend:
        o.append('<text class="ax" x="%d" y="%d">%s</text>' % (left - 48, top - 10, escape(y_label)))
    for mx, label in markers or []:
        if x0 <= mx <= x1:
            o.append('<line class="b" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (X(mx), X(mx), top, top + ph))
            o.append('<text class="ax" x="%.1f" y="%d" transform="rotate(90 %.1f %d)">%s</text>' % (X(mx) + 4, top + 4, X(mx) + 4, top + 4, escape(label)))
    if hline:
        o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--muted)" stroke-width="1"/>' % (left, left + pw, Y(hline[0]), Y(hline[0])))
        o.append('<text class="ax" x="%d" y="%.1f" text-anchor="end">%s</text>' % (left + pw, Y(hline[0]) - 4, escape(hline[1])))
    for i, b in enumerate(bands or []):
        lo = [p for p in b["lo"] if p[1] is not None and math.isfinite(p[1])]
        hi = [p for p in b["hi"] if p[1] is not None and math.isfinite(p[1])]
        if lo and hi:
            d = "M" + " L".join("%.1f,%.1f" % (X(x), Y(y)) for x, y in hi) + " L" + " L".join("%.1f,%.1f" % (X(x), Y(y)) for x, y in reversed(lo)) + " Z"
            o.append('<path d="%s" fill="%s" opacity="0.16"><title>%s</title></path>' % (d, _c(i), escape(b.get("name", "range"))))
    ends = []
    for i, s in enumerate(series):
        p = [q for q in s["points"] if q[1] is not None and math.isfinite(q[1]) and math.isfinite(q[0])]
        if not p:
            continue
        if step:
            d = "M%.1f,%.1f" % (X(p[0][0]), Y(p[0][1]))
            for (xa, ya), (xb, yb) in zip(p, p[1:]):
                d += " H%.1f V%.1f" % (X(xb), Y(yb))
        else:
            d = "M" + " L".join("%.1f,%.1f" % (X(x), Y(y)) for x, y in p)
        o.append('<path d="%s" fill="none" stroke="%s" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><title>%s</title></path>'
                 % (d, _c(i), escape(s["name"])))
        if len(p) <= 40 and not step:
            for x, y in p:
                o.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s" stroke="var(--surface)" stroke-width="2"><title>%s: %s at %s</title></circle>'
                         % (X(x), Y(y), _c(i), escape(s["name"]), escape(y_fmt(y)), escape(x_fmt(x))))
        else:
            x, y = p[-1]
            o.append('<circle cx="%.1f" cy="%.1f" r="4" fill="%s" stroke="var(--surface)" stroke-width="2"><title>%s: %s at %s</title></circle>'
                     % (X(x), Y(y), _c(i), escape(s["name"]), escape(y_fmt(y)), escape(x_fmt(x))))
        ends.append((Y(p[-1][1]), s["name"], p[-1][1]))
    if end_labels:
        ends.sort()
        last = -100.0
        for yy, name, val in ends:
            yy = max(yy, last + 12)
            last = yy
            o.append('<text class="lb" x="%d" y="%.1f">%s</text>' % (left + pw + 8, yy + 3.5, escape(name)))
    elif len(series) == 1 and ends:
        o.append('<text class="v" x="%d" y="%.1f" text-anchor="end">%s</text>' % (left + pw - 8, max(top + 10, ends[0][0] - 8), escape(y_fmt(ends[0][2]))))
    return _frame(w, h, title, subtitle, "\n".join(o), legend)


def bar_chart(categories, series, title="", subtitle="", value_fmt=fmt_value, stacked=False, w=760, colors=None, x_label=""):
    """Horizontal bars. series: [{'name','values':[...]}] aligned with categories. `colors` may give one status
    colour per category for a single series (used for severity/score bars, always with the value label)."""
    n, k = len(categories), len(series)
    if n == 0 or k == 0:
        return _frame(w, 120, title, subtitle, '<text class="lb" x="16" y="80">No data to plot.</text>')
    legend = [s["name"] for s in series] if k >= 2 else None
    top = 72 if legend else (56 if subtitle else 44)
    label_w = min(260, 24 + 6.4 * max(len(str(c)) for c in categories))
    left, right = label_w, 78
    bar_h = 16 if (stacked or k == 1) else max(8, min(14, 40 // k))
    group_h = (bar_h if (stacked or k == 1) else bar_h * k + 2 * (k - 1)) + 12
    h = top + n * group_h + 34
    pw = w - left - right
    if stacked:
        mx = max(sum(max(0.0, s["values"][i] or 0.0) for s in series) for i in range(n))
        mn = 0.0
    else:
        vals = [v for s in series for v in s["values"] if v is not None and math.isfinite(v)]
        mx, mn = max(vals + [0.0]), min(vals + [0.0])
    ticks = nice_ticks(mn, mx if mx > mn else mn + 1.0, 4)
    lo, hi = min(ticks[0], mn), max(ticks[-1], mx)

    def X(v):
        return left + (v - lo) / (hi - lo) * pw

    o = []
    for t in ticks:
        o.append('<line class="g" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (X(t), X(t), top, top + n * group_h))
        o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (X(t), top + n * group_h + 14, escape(value_fmt(t))))
    if x_label:
        o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (left + pw / 2, h - 6, escape(x_label)))
    for i, cat in enumerate(categories):
        gy = top + i * group_h + 6
        o.append('<text class="lb" x="%.1f" y="%.1f" text-anchor="end">%s</text>' % (left - 10, gy + (group_h - 12) / 2 + 3.5, escape(str(cat)[:40])))
        if stacked:
            acc = 0.0
            for j, s in enumerate(series):
                v = max(0.0, s["values"][i] or 0.0)
                if v <= 0:
                    continue
                xa, xb = X(acc), X(acc + v)
                o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%d" rx="2" fill="%s"><title>%s - %s: %s</title></rect>'
                         % (xa + 1, gy, max(0.5, xb - xa - 2), bar_h, _c(j), escape(str(cat)), escape(s["name"]), escape(value_fmt(v))))
                acc += v
            o.append('<text class="v" x="%.1f" y="%.1f">%s</text>' % (X(acc) + 6, gy + bar_h - 4, escape(value_fmt(acc))))
        else:
            for j, s in enumerate(series):
                v = s["values"][i]
                y = gy + j * (bar_h + 2)
                if v is None or not math.isfinite(v):
                    o.append('<text class="ax" x="%.1f" y="%.1f">n/a</text>' % (X(0) + 6, y + bar_h - 3))
                    continue
                xa, xb = sorted((X(0.0), X(v)))
                fill = colors[i] if (colors and k == 1) else _c(j)
                o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%d" rx="3" fill="%s"><title>%s%s: %s</title></rect>'
                         % (xa, y, max(1.0, xb - xa), bar_h, fill, escape(str(cat)), "" if k == 1 else " - " + escape(s["name"]), escape(value_fmt(v))))
                o.append('<text class="v" x="%.1f" y="%.1f"%s>%s</text>'
                         % ((xb + 6) if v >= 0 else (xa - 6), y + bar_h - (4 if bar_h >= 14 else 1), "" if v >= 0 else ' text-anchor="end"', escape(value_fmt(v))))
    o.append('<line class="b" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (X(0.0), X(0.0), top, top + n * group_h))
    return _frame(w, h, title, subtitle, "\n".join(o), legend)


def range_chart(rows, title="", subtitle="", value_fmt=fmt_value, x_label="", w=760, log=False):
    """Percentile ranges. rows: [{'label','p10','p25','p50','p75','p90', 'note'?}] or grouped rows with
    'series': [{'name', p10..p90}] (max 4 groups per row)."""
    rows = [r for r in rows if r]
    grouped = any("series" in r for r in rows)
    names = []
    if grouped:
        for r in rows:
            for s in r["series"]:
                if s["name"] not in names:
                    names.append(s["name"])
    vals = []
    for r in rows:
        for s in (r["series"] if grouped else [r]):
            vals += [s.get(k) for k in ("p10", "p25", "p50", "p75", "p90") if s.get(k) is not None]
    vals = [v for v in vals if math.isfinite(v) and (v > 0 or not log)]
    if not vals:
        return _frame(w, 120, title, subtitle, '<text class="lb" x="16" y="80">No data to plot.</text>')
    legend = names if len(names) >= 2 else None
    top = 72 if legend else (56 if subtitle else 44)
    left, right = min(260, 24 + 6.4 * max(len(str(r["label"])) for r in rows)), 84
    k = max(1, len(names)) if grouped else 1
    row_h = 14 * k + 12
    h = top + len(rows) * row_h + 34
    pw = w - left - right
    tr = (lambda v: math.log10(v)) if log else (lambda v: v)
    lo, hi = tr(min(vals)), tr(max(vals))
    ticks = nice_ticks(lo, hi, 5) if not log else list(range(int(math.floor(lo)), int(math.ceil(hi)) + 1))
    lo, hi = min(ticks[0], lo), max(ticks[-1], hi)
    if hi <= lo:
        hi = lo + 1

    def X(v):
        return left + (tr(v) - lo) / (hi - lo) * pw

    o = []
    for t in ticks:
        x = left + (t - lo) / (hi - lo) * pw
        o.append('<line class="g" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (x, x, top, top + len(rows) * row_h))
        o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (x, top + len(rows) * row_h + 14, escape(value_fmt(10 ** t if log else t))))
    if x_label:
        o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (left + pw / 2, h - 6, escape(x_label)))
    for i, r in enumerate(rows):
        gy = top + i * row_h + 6
        o.append('<text class="lb" x="%.1f" y="%.1f" text-anchor="end">%s</text>' % (left - 10, gy + (row_h - 12) / 2 + 3.5, escape(str(r["label"])[:40])))
        for s in (r["series"] if grouped else [r]):
            j = names.index(s["name"]) if grouped else 0
            y = gy + j * 14 + 5
            if s.get("p50") is None or (log and s["p50"] <= 0):
                o.append('<text class="ax" x="%.1f" y="%.1f">%s</text>' % (left + 6, y + 3.5, escape(s.get("note", "not reached"))))
                continue
            tip = "%s%s: median %s (p10 %s, p90 %s)" % (r["label"], " - " + s["name"] if grouped else "", value_fmt(s["p50"]), value_fmt(s.get("p10")), value_fmt(s.get("p90")))
            if s.get("p10") is not None and s.get("p90") is not None and (not log or s["p10"] > 0):
                o.append('<line x1="%.1f" x2="%.1f" y1="%.1f" y2="%.1f" stroke="%s" stroke-width="2" opacity="0.45" stroke-linecap="round"/>' % (X(s["p10"]), X(s["p90"]), y, y, _c(j)))
            if s.get("p25") is not None and s.get("p75") is not None and (not log or s["p25"] > 0):
                o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="8" rx="4" fill="%s" opacity="0.7"/>' % (X(s["p25"]), y - 4, max(1.0, X(s["p75"]) - X(s["p25"])), _c(j)))
            o.append('<circle cx="%.1f" cy="%.1f" r="4.5" fill="%s" stroke="var(--surface)" stroke-width="2"><title>%s</title></circle>' % (X(s["p50"]), y, _c(j), escape(tip)))
            end = s.get("p90") if (s.get("p90") is not None and (not log or s["p90"] > 0)) else s["p50"]
            extra = " (%s)" % s["note"] if s.get("note") else ""
            o.append('<text class="v" x="%.1f" y="%.1f">%s%s</text>' % (X(end) + 8, y + 3.5, escape(value_fmt(s["p50"])), escape(extra)))
    return _frame(w, h, title, subtitle or "Dot = median, thick bar = 25th-75th percentile, thin line = 10th-90th", "\n".join(o), legend)


def tornado(rows, base, title="", subtitle="", value_fmt=fmt_value, w=760):
    """rows: [{'label','low','high'}] outcome at the low/high input; base: outcome at the base input."""
    rows = rows[:12]
    if not rows:
        return _frame(w, 120, title, subtitle, '<text class="lb" x="16" y="80">No data to plot.</text>')
    legend = ["Input lower", "Input higher"]
    top, left, right = 72, min(260, 24 + 6.4 * max(len(r["label"]) for r in rows)), 84
    row_h = 28
    h = top + len(rows) * row_h + 34
    pw = w - left - right
    vals = [base] + [r["low"] for r in rows] + [r["high"] for r in rows]
    ticks = nice_ticks(min(vals), max(vals), 5)
    lo, hi = min(ticks[0], min(vals)), max(ticks[-1], max(vals))

    def X(v):
        return left + (v - lo) / (hi - lo) * pw

    o = []
    for t in ticks:
        o.append('<line class="g" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (X(t), X(t), top, top + len(rows) * row_h))
        o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (X(t), top + len(rows) * row_h + 14, escape(value_fmt(t))))
    for i, r in enumerate(rows):
        y = top + i * row_h + 6
        o.append('<text class="lb" x="%.1f" y="%.1f" text-anchor="end">%s</text>' % (left - 10, y + 11.5, escape(r["label"])))
        for j, key in enumerate(("low", "high")):
            xa, xb = sorted((X(base), X(r[key])))
            o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="16" rx="3" fill="%s"><title>%s %s: %s</title></rect>'
                     % (xa + (1 if r[key] >= base else 0), y, max(1.0, xb - xa - 1), _c(j), escape(r["label"]), key, escape(value_fmt(r[key]))))
        far = max(r["low"], r["high"])
        o.append('<text class="v" x="%.1f" y="%.1f">%s</text>' % (X(far) + 6, y + 12, escape(value_fmt(far))))
    o.append('<line class="b" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (X(base), X(base), top - 4, top + len(rows) * row_h))
    o.append('<text class="ax" x="%.1f" y="%d" text-anchor="middle">base %s</text>' % (X(base), top - 8, escape(value_fmt(base))))
    return _frame(w, h, title, subtitle, "\n".join(o), legend)
