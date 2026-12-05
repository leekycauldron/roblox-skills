"""Statistics helpers. Standard library only, so results are reproducible anywhere.

Conventions: group 1 = control, group 2 = treatment. Tests are two-sided.
Functions return None (never 0) when a quantity cannot be computed.
"""
from __future__ import annotations

import math
import random
from statistics import NormalDist

_N = NormalDist()


# ---------- distributions ----------

def z_for(conf: float = 0.95) -> float:
    return _N.inv_cdf(1 - (1 - conf) / 2)


def norm_p_two_sided(z: float) -> float:
    return 2 * (1 - _N.cdf(abs(z)))


def _betacf(a: float, b: float, x: float) -> float:
    tiny, qab, qap, qam = 1e-300, a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    ln = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    front = math.exp(ln)
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1 - front * _betacf(b, a, 1 - x) / b


def t_sf_two_sided(t: float, df: float) -> float:
    """Two-sided p-value of Student's t."""
    if df <= 0:
        return float("nan")
    return betainc(df / 2, 0.5, df / (df + t * t))


def t_ppf(conf: float, df: float) -> float:
    """Critical |t| for a two-sided interval at the given confidence."""
    lo, hi = 0.0, 1000.0
    alpha = 1 - conf
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_sf_two_sided(mid, df) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def gammainc_lower(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x)."""
    if x <= 0:
        return 0.0
    if x < a + 1:
        term = total = 1 / a
        n = a
        for _ in range(1000):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > tiny else tiny)
        c = b + an / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-14:
            break
    return 1 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_sf(x: float, df: int) -> float:
    return 1 - gammainc_lower(df / 2, x / 2)


# ---------- proportions ----------

def wilson_ci(k: float, n: float, conf: float = 0.95):
    """Wilson score interval for a proportion. Returns (None, None) when n == 0."""
    if not n or n <= 0:
        return (None, None)
    z = z_for(conf)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def two_proportion_test(k1: float, n1: float, k2: float, n2: float, conf: float = 0.95) -> dict:
    """Pooled two-proportion z-test plus unpooled CI on the absolute difference."""
    if n1 <= 0 or n2 <= 0:
        return {"p1": None, "p2": None, "diff": None, "p_value": None, "note": "empty group"}
    p1, p2 = k1 / n1, k2 / n2
    diff = p2 - p1
    pooled = (k1 + k2) / (n1 + n2)
    se_pool = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = diff / se_pool if se_pool > 0 else 0.0
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    zc = z_for(conf)
    out = {
        "p1": p1, "p2": p2, "n1": n1, "n2": n2, "diff": diff,
        "diff_ci": (diff - zc * se, diff + zc * se),
        "z": z, "p_value": norm_p_two_sided(z) if se_pool > 0 else 1.0,
        "relative_lift": (diff / p1) if p1 > 0 else None, "relative_lift_ci": None,
        "conf": conf,
    }
    if k1 > 0 and k2 > 0:
        se_log = math.sqrt((1 - p1) / k1 + (1 - p2) / k2)
        lr = math.log(p2 / p1)
        out["relative_lift_ci"] = (math.exp(lr - zc * se_log) - 1, math.exp(lr + zc * se_log) - 1)
    return out


def srm_test(counts: list[float], expected_ratios: list[float]) -> dict:
    """Sample-ratio-mismatch chi-square test. p < 0.001 means assignment is broken."""
    total = sum(counts)
    rsum = sum(expected_ratios)
    if total <= 0 or rsum <= 0 or len(counts) < 2:
        return {"chi2": None, "p_value": None, "mismatch": False}
    chi2 = sum((c - total * r / rsum) ** 2 / (total * r / rsum) for c, r in zip(counts, expected_ratios))
    p = chi2_sf(chi2, len(counts) - 1)
    return {"chi2": chi2, "p_value": p, "mismatch": p < 0.001}


# ---------- means ----------

def mean_sd(values: list[float]):
    n = len(values)
    if n == 0:
        return (None, None)
    m = sum(values) / n
    if n < 2:
        return (m, None)
    return (m, math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1)))


def welch_test(m1, s1, n1, m2, s2, n2, conf: float = 0.95) -> dict:
    if n1 < 2 or n2 < 2 or s1 is None or s2 is None:
        return {"diff": None, "p_value": None, "note": "need >= 2 observations per group"}
    v1, v2 = s1 * s1 / n1, s2 * s2 / n2
    se = math.sqrt(v1 + v2)
    diff = m2 - m1
    if se == 0:
        return {"m1": m1, "m2": m2, "diff": diff, "diff_ci": (diff, diff), "p_value": 1.0 if diff == 0 else 0.0,
                "relative_lift": (diff / m1) if m1 else None, "conf": conf}
    t = diff / se
    df = (v1 + v2) ** 2 / (v1 * v1 / (n1 - 1) + v2 * v2 / (n2 - 1))
    tc = t_ppf(conf, df)
    return {"m1": m1, "m2": m2, "n1": n1, "n2": n2, "diff": diff, "diff_ci": (diff - tc * se, diff + tc * se),
            "t": t, "df": df, "p_value": t_sf_two_sided(t, df),
            "relative_lift": (diff / m1) if m1 else None, "conf": conf}


def bootstrap_mean_diff_ci(a: list[float], b: list[float], conf: float = 0.95, n_boot: int = 2000, seed: int = 7):
    """Percentile bootstrap CI for mean(b) - mean(a). Use for heavy-tailed revenue per user."""
    if not a or not b:
        return (None, None)
    rng = random.Random(seed)
    na, nb = len(a), len(b)
    diffs = []
    for _ in range(n_boot):
        sa = sum(a[rng.randrange(na)] for _ in range(na)) / na
        sb = sum(b[rng.randrange(nb)] for _ in range(nb)) / nb
        diffs.append(sb - sa)
    diffs.sort()
    lo = diffs[int((1 - conf) / 2 * n_boot)]
    hi = diffs[min(n_boot - 1, int((1 + conf) / 2 * n_boot))]
    return (lo, hi)


# ---------- sample size ----------

def sample_size_proportions(p_base: float, mde_rel: float, alpha: float = 0.05, power: float = 0.8,
                            comparisons: int = 1) -> int:
    """Users per arm to detect a relative change of mde_rel in a base rate (two-sided).

    comparisons > 1 applies a Bonferroni correction (e.g. several treatments vs one control).
    """
    if not (0 < p_base < 1):
        raise ValueError("p_base must be strictly between 0 and 1")
    p2 = p_base * (1 + mde_rel)
    if not (0 < p2 < 1) or mde_rel == 0:
        raise ValueError("mde_rel produces an impossible treatment rate")
    za = _N.inv_cdf(1 - alpha / comparisons / 2)
    zb = _N.inv_cdf(power)
    pbar = (p_base + p2) / 2
    num = (za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p_base * (1 - p_base) + p2 * (1 - p2))) ** 2
    return math.ceil(num / (p2 - p_base) ** 2)


def sample_size_means(sd: float, mde_abs: float, alpha: float = 0.05, power: float = 0.8, comparisons: int = 1) -> int:
    if sd <= 0 or mde_abs == 0:
        raise ValueError("sd must be > 0 and mde_abs non-zero")
    za = _N.inv_cdf(1 - alpha / comparisons / 2)
    zb = _N.inv_cdf(power)
    return math.ceil(2 * (za + zb) ** 2 * sd * sd / (mde_abs * mde_abs))


def mde_for_sample(p_base: float, n_per_arm: int, alpha: float = 0.05, power: float = 0.8) -> float | None:
    """Smallest relative lift detectable with n_per_arm users (bisection on sample_size_proportions)."""
    lo, hi = 1e-4, (1 - p_base) / p_base - 1e-6
    if hi <= lo:
        return None
    try:
        if sample_size_proportions(p_base, hi, alpha, power) > n_per_arm:
            return None
    except ValueError:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if sample_size_proportions(p_base, mid, alpha, power) > n_per_arm:
            lo = mid
        else:
            hi = mid
    return hi


# ---------- multiple comparisons ----------

def holm(p_values: list[float | None]) -> list[float | None]:
    """Holm-Bonferroni adjusted p-values (None entries pass through)."""
    idx = [i for i, p in enumerate(p_values) if p is not None]
    order = sorted(idx, key=lambda i: p_values[i])
    m = len(order)
    out: list[float | None] = [None] * len(p_values)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[i]))
        out[i] = running
    return out


# ---------- robust / descriptive ----------

def percentile(values: list[float], q: float):
    if not values:
        return None
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def median(values: list[float]):
    return percentile(values, 0.5)


def mad(values: list[float]):
    m = median(values)
    if m is None:
        return None
    return median([abs(v - m) for v in values])


def gini(values: list[float]):
    """Gini coefficient of non-negative values (0 = equal, 1 = one holder has everything)."""
    vals = sorted(v for v in values if v >= 0)
    n, total = len(vals), sum(vals)
    if n == 0 or total == 0:
        return None
    cum = sum((i + 1) * v for i, v in enumerate(vals))
    return (2 * cum) / (n * total) - (n + 1) / n


def hhi(values: list[float]):
    """Herfindahl-Hirschman index of shares (1/n = even split, 1 = single source)."""
    total = sum(values)
    if total <= 0:
        return None
    return sum((v / total) ** 2 for v in values)


def linear_slope(ys: list[float]):
    """OLS slope of ys against 0..n-1."""
    n = len(ys)
    if n < 2:
        return None
    mx, my = (n - 1) / 2, sum(ys) / n
    den = sum((i - mx) ** 2 for i in range(n))
    return sum((i - mx) * (y - my) for i, y in enumerate(ys)) / den


def fit_power_retention(points: dict[int, float]):
    """Fit r(n) = a * n^-b to observed {day: retention}. Needs >= 2 positive points.

    Returns (a, b) or None. This is an extrapolation device: always report it as an estimate.
    """
    pts = [(math.log(n), math.log(r)) for n, r in points.items() if n >= 1 and r and r > 0]
    if len(pts) < 2:
        return None
    mx = sum(x for x, _ in pts) / len(pts)
    my = sum(y for _, y in pts) / len(pts)
    den = sum((x - mx) ** 2 for x, _ in pts)
    if den == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in pts) / den
    return (math.exp(my - slope * mx), -slope)
