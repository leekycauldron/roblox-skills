"""Chart helpers. matplotlib is optional: without it, scripts still produce JSON and Markdown.

Every chart carries a footer with reporting period, data source and sample size, and bar/area
charts start at zero so differences are not exaggerated.
"""
from __future__ import annotations

from pathlib import Path

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAVE_MPL = True
except Exception:  # pragma: no cover - exercised only when matplotlib is absent
    HAVE_MPL = False

PALETTE = ["#3B6FB6", "#D9822B", "#4C9F70", "#B5485D", "#7A5CA8", "#5F6B7A", "#C2A83E", "#2A9D9D"]


def available() -> bool:
    return HAVE_MPL


def _finish(fig, ax, title: str, footer: str, path: str | Path) -> str:
    ax.set_title(title, fontsize=12, loc="left", fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    fig.text(0.01, 0.01, footer, fontsize=7.5, color="#555555", ha="left", va="bottom", wrap=True)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=130)
    plt.close(fig)
    return str(p)


def footer(period: str = "", source: str = "", n: str = "", note: str = "") -> str:
    parts = [f"Period: {period}" if period else "", f"Source: {source}" if source else "",
             f"Sample: {n}" if n else "", note]
    return "  |  ".join(p for p in parts if p)


def line_chart(path, title, x, series: dict[str, list], ylabel, foot, zero_based=True, pct_axis=False,
               bands: dict[str, tuple[list, list]] | None = None, markers: dict | None = None):
    if not HAVE_MPL:
        return None
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for i, (name, ys) in enumerate(series.items()):
        c = PALETTE[i % len(PALETTE)]
        ax.plot(x, ys, label=name, color=c, linewidth=1.8, marker="o" if len(x) <= 40 else None, markersize=3)
        if bands and name in bands:
            lo, hi = bands[name]
            ax.fill_between(x, lo, hi, color=c, alpha=0.15, linewidth=0)
    if markers:
        for mx, label in markers.items():
            ax.axvline(mx, color="#888888", linestyle="--", linewidth=1)
            ax.annotate(label, (mx, ax.get_ylim()[1]), fontsize=7, rotation=90, va="top", ha="right", color="#555")
    if zero_based:
        ax.set_ylim(bottom=0)
    if pct_axis:
        from matplotlib.ticker import PercentFormatter
        ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_ylabel(ylabel)
    if len(series) > 1:
        ax.legend(fontsize=8, frameon=False)
    if x and hasattr(x[0], "isoformat"):
        fig.autofmt_xdate()
    return _finish(fig, ax, title, foot, path)


def bar_chart(path, title, labels, values, ylabel, foot, errors=None, pct_axis=False, horizontal=False,
              annotations: list[str] | None = None):
    if not HAVE_MPL:
        return None
    fig, ax = plt.subplots(figsize=(9, max(4.2, 0.42 * len(labels) + 1.6) if horizontal else 4.6))
    pos = list(range(len(labels)))
    if horizontal:
        ax.barh(pos, values, color=PALETTE[0], xerr=errors, ecolor="#444", capsize=3)
        ax.set_yticks(pos, labels, fontsize=8)
        ax.invert_yaxis()
        ax.set_xlabel(ylabel)
        ax.set_xlim(left=min(0, min(values, default=0)))
        ax.grid(axis="x", alpha=0.25)
        if annotations:
            for p, v, a in zip(pos, values, annotations):
                ax.annotate(a, (v, p), xytext=(4, 0), textcoords="offset points", fontsize=7.5, va="center")
    else:
        ax.bar(pos, values, color=PALETTE[0], yerr=errors, ecolor="#444", capsize=3)
        ax.set_xticks(pos, labels, fontsize=8, rotation=20 if len(labels) > 5 else 0, ha="right" if len(labels) > 5 else "center")
        ax.set_ylabel(ylabel)
        ax.set_ylim(bottom=min(0, min(values, default=0)))
        if annotations:
            for p, v, a in zip(pos, values, annotations):
                ax.annotate(a, (p, v), xytext=(0, 3), textcoords="offset points", fontsize=7.5, ha="center")
    if pct_axis:
        from matplotlib.ticker import PercentFormatter
        (ax.xaxis if horizontal else ax.yaxis).set_major_formatter(PercentFormatter(1.0))
    return _finish(fig, ax, title, foot, path)


def heatmap(path, title, row_labels, col_labels, matrix, foot, fmt="{:.0%}"):
    """matrix cells may be None (immature / not observed): drawn blank, never as zero."""
    if not HAVE_MPL:
        return None
    import numpy as np
    data = np.array([[np.nan if v is None else v for v in row] for row in matrix], dtype=float)
    fig, ax = plt.subplots(figsize=(max(7, 0.55 * len(col_labels) + 3), max(3.5, 0.3 * len(row_labels) + 1.8)))
    cmap = plt.get_cmap("Blues").copy()
    cmap.set_bad("#EEEEEE")
    im = ax.imshow(np.ma.masked_invalid(data), aspect="auto", cmap=cmap, vmin=0)
    ax.set_xticks(range(len(col_labels)), col_labels, fontsize=8)
    ax.set_yticks(range(len(row_labels)), row_labels, fontsize=7)
    if len(row_labels) <= 40 and len(col_labels) <= 16:
        vmax = np.nanmax(data) if np.isfinite(data).any() else 1
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                if np.isfinite(data[i, j]):
                    ax.text(j, i, fmt.format(data[i, j]), ha="center", va="center", fontsize=6.5,
                            color="white" if data[i, j] > 0.6 * vmax else "#222")
    fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    ax.grid(False)
    out = _finish(fig, ax, title, foot + "  |  Grey = cohort not yet mature for that day", path)
    return out


def funnel_chart(path, title, step_names, users, foot):
    if not HAVE_MPL:
        return None
    top = users[0] or 1
    ann = [f"{u:,.0f} ({u / top:.0%} of start" + (f", {u / users[i - 1]:.0%} of previous)" if i and users[i - 1] else ")")
           for i, u in enumerate(users)]
    return bar_chart(path, title, step_names, users, "Users reaching step", foot, horizontal=True, annotations=ann)


def tornado_chart(path, title, labels, lows, highs, base, xlabel, foot):
    if not HAVE_MPL:
        return None
    fig, ax = plt.subplots(figsize=(9, max(3.8, 0.45 * len(labels) + 1.6)))
    pos = list(range(len(labels)))
    ax.barh(pos, [l - base for l in lows], left=base, color=PALETTE[3], label="driver −")
    ax.barh(pos, [h - base for h in highs], left=base, color=PALETTE[2], label="driver +")
    ax.axvline(base, color="#333", linewidth=1)
    ax.set_yticks(pos, labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    ax.legend(fontsize=8, frameon=False)
    ax.grid(axis="x", alpha=0.25)
    return _finish(fig, ax, title, foot, path)
