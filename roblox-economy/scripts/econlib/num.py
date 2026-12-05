"""Number handling.

Two modes:
  float   - fast, good up to ~1e300.
  decimal - decimal.Decimal with 30 significant digits and an effectively
            unbounded exponent, for incremental games that go past 1e308.

Every currency quantity in the engine is created through N() so the two modes
never mix. Times (minutes) stay plain floats.
"""
from __future__ import annotations

import math
from decimal import Decimal, getcontext, MAX_EMAX, MIN_EMIN, ROUND_FLOOR, ROUND_CEILING, ROUND_HALF_EVEN

_MODE = "float"

_SUFFIXES = [
    (1e33, "Dc"), (1e30, "No"), (1e27, "Oc"), (1e24, "Sp"), (1e21, "Sx"),
    (1e18, "Qi"), (1e15, "Qa"), (1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K"),
]
_SUFFIX_PARSE = {s.lower(): Decimal(repr(v)) for v, s in _SUFFIXES}


def set_mode(mode: str) -> None:
    global _MODE
    if mode not in ("float", "decimal"):
        raise ValueError("number mode must be 'float' or 'decimal', got %r" % (mode,))
    _MODE = mode
    if mode == "decimal":
        ctx = getcontext()
        ctx.prec = 30
        ctx.Emax = MAX_EMAX
        ctx.Emin = MIN_EMIN


def mode() -> str:
    return _MODE


def parse(x) -> Decimal:
    """Parse a profile value (number, '1e400', '2.5M') to an exact Decimal."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, bool):
        raise ValueError("expected a number, got a boolean")
    if isinstance(x, int):
        return Decimal(x)
    if isinstance(x, float):
        if math.isinf(x):
            return Decimal("Infinity") if x > 0 else Decimal("-Infinity")
        return Decimal(repr(x))
    if isinstance(x, str):
        s = x.strip().replace(",", "").replace("_", "")
        low = s.lower()
        if low in ("inf", "infinity", "+inf", "math.huge"):
            return Decimal("Infinity")
        for suf in sorted(_SUFFIX_PARSE, key=len, reverse=True):
            if low.endswith(suf) and len(low) > len(suf):
                head = low[: -len(suf)]
                try:
                    return Decimal(head) * _SUFFIX_PARSE[suf]
                except Exception:
                    break
        try:
            return Decimal(s)
        except Exception:
            raise ValueError("cannot parse number %r" % (x,))
    raise ValueError("cannot parse number %r" % (x,))


def _dec_to_float(d: Decimal) -> float:
    try:
        return float(d)
    except OverflowError:
        return math.inf if d > 0 else -math.inf


def N(x):
    """Convert to the active numeric type."""
    if _MODE == "float":
        if isinstance(x, float):
            return x
        if isinstance(x, int) and not isinstance(x, bool):
            try:
                return float(x)
            except OverflowError:
                return math.inf
        return _dec_to_float(parse(x))
    if isinstance(x, Decimal):
        return x
    return parse(x)


def to_float(x) -> float:
    if isinstance(x, Decimal):
        return _dec_to_float(x)
    return float(x)


def is_finite(x) -> bool:
    if isinstance(x, Decimal):
        return x.is_finite()
    return math.isfinite(x)


def power(base, exp):
    """base ** exp in the active mode; float overflow becomes inf."""
    if _MODE == "float":
        try:
            return float(base) ** float(exp)
        except OverflowError:
            return math.inf
        except ZeroDivisionError:
            return math.inf
    b, e = N(base), N(exp)
    if b == 0:
        return N(1) if e == 0 else N(0)
    return b ** e


def log10(x) -> float:
    """log10 as a float in either mode; non-positive values give -inf."""
    if x is None or x <= 0:
        return -math.inf
    if isinstance(x, Decimal):
        if not x.is_finite():
            return math.inf
        return float(x.log10())
    if math.isinf(x):
        return math.inf
    return math.log10(x)


def ln(x):
    if x <= 0:
        raise ValueError("log of non-positive value")
    if isinstance(x, Decimal):
        return x.ln()
    return math.log(x)


def exp(x):
    if isinstance(x, Decimal):
        return x.exp()
    try:
        return math.exp(x)
    except OverflowError:
        return math.inf


def floor(x):
    if isinstance(x, Decimal):
        return x.to_integral_value(rounding=ROUND_FLOOR)
    return float(math.floor(x)) if math.isfinite(x) else x


def ceil(x):
    if isinstance(x, Decimal):
        return x.to_integral_value(rounding=ROUND_CEILING)
    return float(math.ceil(x)) if math.isfinite(x) else x


def rnd(x):
    if isinstance(x, Decimal):
        return x.to_integral_value(rounding=ROUND_HALF_EVEN)
    return float(round(x)) if math.isfinite(x) else x


def out(x):
    """JSON-safe representation. Floats when representable, else a sci string."""
    if x is None:
        return None
    if isinstance(x, Decimal):
        if not x.is_finite():
            return "inf" if x > 0 else "-inf"
        if x == 0:
            return 0.0
        if abs(x) < Decimal("1e300") and abs(x) > Decimal("1e-300"):
            return float(x)
        return "{:.6e}".format(x)
    if isinstance(x, float):
        if math.isinf(x):
            return "inf" if x > 0 else "-inf"
        if math.isnan(x):
            return None
        return x
    return x


def fmt(x, digits: int = 3) -> str:
    """Short human-readable number: 1,234 / 12.3K / 4.56M / 1.23e45."""
    if x is None:
        return "n/a"
    if isinstance(x, str):
        try:
            x = parse(x)
        except ValueError:
            return x
    if isinstance(x, (int,)) and not isinstance(x, bool):
        x = float(x) if abs(x) < 10 ** 300 else Decimal(x)
    if not is_finite(x):
        return "inf" if x > 0 else "-inf"
    neg = x < 0
    ax = -x if neg else x
    sign = "-" if neg else ""
    if ax == 0:
        return "0"
    lg = log10(ax)
    if lg >= 36 or lg < -4:
        if isinstance(ax, Decimal):
            return sign + "{:.{d}e}".format(ax, d=max(0, digits - 1)).replace("e+", "e")
        return sign + "{:.{d}e}".format(ax, d=max(0, digits - 1)).replace("e+", "e")
    f = to_float(ax)
    for v, s in _SUFFIXES:
        if f >= v:
            return sign + "{:.{d}g}".format(f / v, d=digits) + s
    if f >= 100:
        return sign + "{:,.0f}".format(f)
    return sign + "{:.{d}g}".format(f, d=digits)


def fmt_minutes(m) -> str:
    """Minutes as a compact duration: 45s, 12.5m, 3.2h, 4.1d."""
    if m is None:
        return "n/a"
    if isinstance(m, str):
        return m
    if not math.isfinite(m):
        return "never"
    if m < 1:
        return "%ds" % round(m * 60)
    if m < 90:
        return "%.1fm" % m
    if m < 48 * 60:
        return "%.1fh" % (m / 60.0)
    return "%.1fd" % (m / 1440.0)
