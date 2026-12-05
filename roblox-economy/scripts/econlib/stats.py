"""Small statistics helpers (standard library only)."""
from __future__ import annotations

import math

from . import num

PCTS = (10, 25, 50, 75, 90)


def percentile(sorted_vals, p):
    """Linear-interpolated percentile of an already sorted list of floats."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return sorted_vals[0]
    k = (n - 1) * p / 100.0
    lo = int(math.floor(k))
    hi = min(lo + 1, n - 1)
    a, b = sorted_vals[lo], sorted_vals[hi]
    if a == b or not (math.isfinite(a) and math.isfinite(b)):
        return a if k - lo < 0.5 else b
    return a + (b - a) * (k - lo)


def nearest_rank(sorted_vals, p):
    """Nearest-rank percentile: returns an actual element, so it is exact for
    Decimal values of any magnitude."""
    n = len(sorted_vals)
    if n == 0:
        return None
    k = max(1, int(math.ceil(p / 100.0 * n)))
    return sorted_vals[k - 1]


def summarize(values, total=None):
    """Distribution summary for float metrics (times, counts).
    `total` is the population size when some members never produced a value."""
    vals = sorted(v for v in values if v is not None and math.isfinite(v))
    n = len(vals)
    out = {"n": n}
    if total is not None:
        out["reached_share"] = (n / total) if total else 0.0
    if n == 0:
        for p in PCTS:
            out["p%d" % p] = None
        out["mean"] = None
        return out
    for p in PCTS:
        out["p%d" % p] = percentile(vals, p)
    out["mean"] = sum(vals) / n
    out["min"] = vals[0]
    out["max"] = vals[-1]
    return out


def summarize_big(values):
    """Distribution summary for currency-like quantities (float or Decimal)."""
    vals = sorted(v for v in values if v is not None)
    n = len(vals)
    out = {"n": n}
    if n == 0:
        for p in PCTS:
            out["p%d" % p] = None
        out["mean"] = None
        return out
    for p in PCTS:
        out["p%d" % p] = num.out(nearest_rank(vals, p))
    s = vals[0] * 0
    for v in vals:
        s += v
    out["mean"] = num.out(s / len(vals))
    return out


def gini(values):
    """Gini coefficient of non-negative values (0 = equal, 1 = one holder)."""
    vals = sorted(v for v in values if v is not None)
    n = len(vals)
    if n == 0:
        return None
    total = vals[0] * 0
    weighted = vals[0] * 0
    for i, v in enumerate(vals, 1):
        total += v
        weighted += v * i
    if total <= 0:
        return 0.0
    return num.to_float((2 * weighted) / (n * total)) - (n + 1) / n


def top_share(values, fraction=0.1):
    """Share of the total held by the top `fraction` of holders."""
    vals = sorted((v for v in values if v is not None), reverse=True)
    if not vals:
        return None
    k = max(1, int(round(len(vals) * fraction)))
    total = vals[0] * 0
    for v in vals:
        total += v
    if total <= 0:
        return 0.0
    top = vals[0] * 0
    for v in vals[:k]:
        top += v
    return num.to_float(top / total)


def median(values):
    vals = sorted(values)
    return percentile(vals, 50) if vals else None


def fit_power_retention(points):
    """Fit r(d) = a * d^(-b) through (day, retention) points with day >= 1 by
    least squares in log-log space. Returns (a, b)."""
    pts = [(d, r) for d, r in points if d >= 1 and r > 0]
    if not pts:
        raise ValueError("need at least one retention point with day >= 1 and retention > 0")
    if len(pts) == 1:
        d, r = pts[0]
        b = 0.5
        return r * (d ** b), b
    xs = [math.log(d) for d, _ in pts]
    ys = [math.log(r) for _, r in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return math.exp(my), 0.0
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = math.exp(my - slope * mx)
    return a, -slope
