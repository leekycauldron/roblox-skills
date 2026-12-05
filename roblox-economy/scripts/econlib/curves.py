"""Progression curves.

A curve maps a level index n (0-based: the cost of buying level n+1, or the
total effect at level n) to a value. Supported specs:

  5                                              constant
  {"type":"constant","value":5}
  {"type":"linear","base":a,"step":b}            a + b*n
  {"type":"exponential","base":a,"growth":g}     a * g^n
  {"type":"polynomial","base":a,"coef":c,"power":p}   a + c*n^p
  {"type":"logarithmic","base":a,"coef":c}       a + c*ln(1+n)
  {"type":"table","values":[...],"extrapolate":"last|growth|linear"}
  {"type":"piecewise","segments":[{"from":0,"curve":{...},"relative":false},...]}
  {"type":"expr","expr":"100 * 1.15^n + 5*n"}    Luau-style formula in n

Optional modifiers on any object spec, applied in this order:
  "multiplier": k
  "soft_cap": {"at": X, "exponent": e}   above X: X * (v/X)^e
  "min": v, "max": v                     hard floor / hard cap
  "round": "floor" | "ceil" | "round"
"""
from __future__ import annotations

import ast
import math

from . import num
from .num import N

CURVE_TYPES = ("constant", "linear", "exponential", "polynomial", "logarithmic", "table", "piecewise", "expr")


class CurveError(ValueError):
    pass


def _fn_log(x, base=None):
    v = num.ln(N(x))
    if base is None:
        return v
    return v / num.ln(N(base))


def _fn_log10(x):
    return N(num.log10(N(x)))


def _fn_min(*a):
    return min(N(v) for v in a)


def _fn_max(*a):
    return max(N(v) for v in a)


_FUNCS = {
    "min": _fn_min, "max": _fn_max,
    "floor": lambda x: num.floor(N(x)), "ceil": lambda x: num.ceil(N(x)), "round": lambda x: num.rnd(N(x)),
    "sqrt": lambda x: num.power(x, 0.5), "abs": lambda x: abs(N(x)),
    "pow": lambda a, b: num.power(a, b), "exp": lambda x: num.exp(N(x)),
    "log": _fn_log, "ln": lambda x: num.ln(N(x)), "log10": _fn_log10,
    "clamp": lambda x, lo, hi: max(N(lo), min(N(hi), N(x))),
}
_NAMES = ("n", "level", "lvl", "x", "huge", "pi")


class _Expr:
    """Restricted arithmetic expression in n. No attribute access beyond math.*,
    no subscripts, no names outside the whitelist."""

    def __init__(self, text: str):
        if not isinstance(text, str) or not text.strip():
            raise CurveError("expr curve needs a non-empty 'expr' string")
        self.text = text
        src = text.replace("^", "**").replace("math.", "")
        try:
            self.tree = ast.parse(src, mode="eval").body
        except SyntaxError as e:
            raise CurveError("cannot parse expr %r: %s" % (text, e))
        self._check(self.tree)

    def _check(self, node):
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.FloorDiv)):
                raise CurveError("operator not allowed in expr %r" % self.text)
            self._check(node.left)
            self._check(node.right)
        elif isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, (ast.USub, ast.UAdd)):
                raise CurveError("operator not allowed in expr %r" % self.text)
            self._check(node.operand)
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise CurveError("only numeric constants allowed in expr %r" % self.text)
        elif isinstance(node, ast.Name):
            if node.id not in _NAMES:
                raise CurveError("unknown name %r in expr %r (allowed: n, level, pi, huge)" % (node.id, self.text))
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCS or node.keywords:
                raise CurveError("function not allowed in expr %r" % self.text)
            for a in node.args:
                self._check(a)
        else:
            raise CurveError("unsupported syntax in expr %r" % self.text)

    def eval(self, n):
        return self._ev(self.tree, N(n))

    def _ev(self, node, n):
        if isinstance(node, ast.Constant):
            return N(node.value)
        if isinstance(node, ast.Name):
            if node.id == "huge":
                return N(math.inf)
            if node.id == "pi":
                return N(math.pi)
            return n
        if isinstance(node, ast.UnaryOp):
            v = self._ev(node.operand, n)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.BinOp):
            a, b = self._ev(node.left, n), self._ev(node.right, n)
            op = node.op
            if isinstance(op, ast.Add):
                return a + b
            if isinstance(op, ast.Sub):
                return a - b
            if isinstance(op, ast.Mult):
                return a * b
            if isinstance(op, ast.Div):
                return a / b
            if isinstance(op, ast.Pow):
                return num.power(a, b)
            if isinstance(op, ast.Mod):
                return a % b
            return num.floor(a / b)
        fn = _FUNCS[node.func.id]
        return N(fn(*[self._ev(a, n) for a in node.args]))


class Curve:
    __slots__ = ("spec", "kind", "_cache", "_p", "_sub", "_expr")

    def __init__(self, spec):
        if isinstance(spec, Curve):
            spec = spec.spec
        if isinstance(spec, (int, float, str)) and not isinstance(spec, bool):
            spec = {"type": "constant", "value": spec}
        if not isinstance(spec, dict):
            raise CurveError("curve must be a number or an object, got %r" % (spec,))
        kind = spec.get("type")
        if kind not in CURVE_TYPES:
            raise CurveError("unknown curve type %r (expected one of %s)" % (kind, ", ".join(CURVE_TYPES)))
        self.spec = spec
        self.kind = kind
        self._cache = {}
        self._p = {}
        self._sub = None
        self._expr = None
        g = spec.get
        try:
            if kind == "constant":
                self._p["value"] = N(spec["value"])
            elif kind == "linear":
                self._p["base"] = N(spec["base"])
                self._p["step"] = N(g("step", 0))
            elif kind == "exponential":
                self._p["base"] = N(spec["base"])
                self._p["growth"] = N(spec["growth"])
                if self._p["growth"] <= 0:
                    raise CurveError("exponential growth must be > 0")
            elif kind == "polynomial":
                self._p["base"] = N(g("base", 0))
                self._p["coef"] = N(g("coef", 1))
                self._p["power"] = N(spec["power"])
            elif kind == "logarithmic":
                self._p["base"] = N(g("base", 0))
                self._p["coef"] = N(g("coef", 1))
            elif kind == "table":
                vals = spec["values"]
                if not isinstance(vals, list) or not vals:
                    raise CurveError("table curve needs a non-empty 'values' list")
                self._p["values"] = [N(v) for v in vals]
                if g("extrapolate", "last") not in ("last", "growth", "linear"):
                    raise CurveError("table extrapolate must be last, growth or linear")
            elif kind == "piecewise":
                segs = spec["segments"]
                if not isinstance(segs, list) or not segs:
                    raise CurveError("piecewise curve needs a non-empty 'segments' list")
                self._sub = sorted(
                    [(float(s.get("from", 0)), Curve(s["curve"]), bool(s.get("relative", False))) for s in segs],
                    key=lambda t: t[0],
                )
            elif kind == "expr":
                self._expr = _Expr(spec.get("expr"))
        except KeyError as e:
            raise CurveError("%s curve is missing %s" % (kind, e))
        for k in ("multiplier", "min", "max"):
            if g(k) is not None:
                self._p["_" + k] = N(g(k))
        sc = g("soft_cap")
        if sc is not None:
            if not isinstance(sc, dict) or "at" not in sc:
                raise CurveError("soft_cap needs {'at': X, 'exponent': e}")
            self._p["_sc_at"] = N(sc["at"])
            self._p["_sc_exp"] = N(sc.get("exponent", 0.5))
        if g("round") not in (None, "floor", "ceil", "round"):
            raise CurveError("round must be floor, ceil or round")

    # ------------------------------------------------------------------
    def at(self, n):
        try:
            return self._cache[n]
        except KeyError:
            pass
        v = self._modifiers(self._raw(n))
        if len(self._cache) < 100000:
            self._cache[n] = v
        return v

    def _raw(self, n):
        p, kind = self._p, self.kind
        if kind == "constant":
            return p["value"]
        if kind == "linear":
            return p["base"] + p["step"] * N(n)
        if kind == "exponential":
            return p["base"] * num.power(p["growth"], n)
        if kind == "polynomial":
            return p["base"] + p["coef"] * num.power(n, p["power"])
        if kind == "logarithmic":
            return p["base"] + p["coef"] * num.ln(N(1 + n))
        if kind == "table":
            vals = p["values"]
            i = int(n)
            if i < 0:
                i = 0
            if i < len(vals):
                return vals[i]
            mode = self.spec.get("extrapolate", "last")
            over = i - (len(vals) - 1)
            if mode == "last" or len(vals) < 2:
                return vals[-1]
            if mode == "linear":
                return vals[-1] + (vals[-1] - vals[-2]) * N(over)
            if vals[-2] == 0:
                return vals[-1]
            return vals[-1] * num.power(vals[-1] / vals[-2], over)
        if kind == "piecewise":
            chosen = self._sub[0]
            for seg in self._sub:
                if n >= seg[0]:
                    chosen = seg
                else:
                    break
            start, sub, rel = chosen
            return sub.at(n - start if rel else n)
        return self._expr.eval(n)

    def _modifiers(self, v):
        p = self._p
        if "_multiplier" in p:
            v = v * p["_multiplier"]
        if "_sc_at" in p and v > p["_sc_at"] and p["_sc_at"] > 0:
            v = p["_sc_at"] * num.power(v / p["_sc_at"], p["_sc_exp"])
        if "_min" in p and v < p["_min"]:
            v = p["_min"]
        if "_max" in p and v > p["_max"]:
            v = p["_max"]
        r = self.spec.get("round")
        if r == "floor":
            v = num.floor(v)
        elif r == "ceil":
            v = num.ceil(v)
        elif r == "round":
            v = num.rnd(v)
        return v

    def total(self, start: int, end: int):
        """Sum of at(n) for n in [start, end)."""
        s = N(0)
        for n in range(start, end):
            s += self.at(n)
        return s

    def describe(self) -> str:
        s, k = self.spec, self.kind
        if k == "constant":
            d = "constant %s" % num.fmt(self._p["value"])
        elif k == "linear":
            d = "linear %s + %s*n" % (num.fmt(self._p["base"]), num.fmt(self._p["step"]))
        elif k == "exponential":
            d = "exponential %s * %s^n" % (num.fmt(self._p["base"]), num.fmt(self._p["growth"], 4))
        elif k == "polynomial":
            d = "polynomial %s + %s*n^%s" % (num.fmt(self._p["base"]), num.fmt(self._p["coef"]), num.fmt(self._p["power"]))
        elif k == "logarithmic":
            d = "logarithmic %s + %s*ln(1+n)" % (num.fmt(self._p["base"]), num.fmt(self._p["coef"]))
        elif k == "table":
            d = "table of %d values" % len(self._p["values"])
        elif k == "piecewise":
            d = "piecewise (%d segments)" % len(self._sub)
        else:
            d = "expr %s" % s.get("expr")
        mods = []
        if "soft_cap" in s:
            mods.append("soft cap at %s" % num.fmt(self._p["_sc_at"]))
        if "max" in s:
            mods.append("hard cap %s" % num.fmt(self._p["_max"]))
        if "min" in s:
            mods.append("floor %s" % num.fmt(self._p["_min"]))
        return d + (" [" + ", ".join(mods) + "]" if mods else "")


def classify_growth(values):
    """Classify a positive series as linear / polynomial / exponential / super-exponential /
    flat / logarithmic from its differences and ratios. Returns (label, detail)."""
    vals = [num.to_float(v) if num.log10(v) < 300 else None for v in values]
    logs = [num.log10(v) for v in values]
    if len(values) < 4 or any(not math.isfinite(l) for l in logs):
        return "unknown", {}
    dl = [logs[i + 1] - logs[i] for i in range(len(logs) - 1)]
    mean_dl = sum(dl) / len(dl)
    if all(abs(d) < 1e-9 for d in dl):
        return "flat", {"ratio": 1.0}
    half = len(dl) // 2
    first, last = sum(dl[:half]) / max(1, half), sum(dl[half:]) / max(1, len(dl) - half)
    spread = max(dl) - min(dl)
    if mean_dl > 0 and spread < 0.05 * abs(mean_dl) + 1e-9:
        return "exponential", {"ratio": 10 ** mean_dl}
    if last > first * 1.15 and first > 0:
        return "super-exponential", {"early_ratio": 10 ** first, "late_ratio": 10 ** last}
    if None not in vals:
        d1 = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
        md = sum(d1) / len(d1)
        if md != 0 and (max(d1) - min(d1)) < 0.05 * abs(md) + 1e-9:
            return "linear", {"step": md}
        if all(d > 0 for d in d1) and d1[-1] < d1[0] * 0.5:
            return "logarithmic", {"early_step": d1[0], "late_step": d1[-1]}
    if last < first * 0.9:
        return "polynomial", {"early_ratio": 10 ** first, "late_ratio": 10 ** last}
    return "exponential", {"ratio": 10 ** mean_dl}
