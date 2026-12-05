"""Canonical metric and money formulas. See references/metric-definitions.md.

Money has four distinct stages; never mix them:
  gross_robux   - what players paid
  earned_robux  - what the creator receives after Roblox's platform fee (Dashboard "Revenue")
  usd_equiv     - earned_robux * DevEx rate (an accounting equivalent, not cash)
  cash          - USD actually paid out, after holds, minimums, eligibility and processing time

Rates and fees are never hardcoded here. They come from the game profile's `assumptions`
block, which records the value, its source and the date it was checked.
"""
from __future__ import annotations

from datetime import date

from .io import DataError
from .stats import fit_power_retention


def safe_div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


class Assumptions:
    """Typed access to profile['assumptions'] with explicit failures instead of silent defaults."""

    def __init__(self, raw: dict | None):
        self.raw = raw or {}

    def get(self, key: str, required: bool = True, default=None):
        v = self.raw.get(key, default)
        if isinstance(v, dict) and "value" in v:
            v = v["value"]
        if v is None and required:
            raise DataError(
                f"Missing assumption '{key}'. Add it to the game profile under assumptions "
                f"(with its source and as_of date). Current official values must be looked up, "
                f"not guessed: see references/financial-modeling.md.")
        return v

    def stale_warning(self, today: date | None = None, max_age_days: int = 90) -> str | None:
        as_of = self.raw.get("as_of")
        if not as_of:
            return "assumptions.as_of is not set: rates and fees are of unknown age; re-verify them."
        age = ((today or date.today()) - date.fromisoformat(as_of)).days
        if age > max_age_days:
            return (f"assumptions were last verified {age} days ago ({as_of}); re-check DevEx rate, "
                    f"platform fee and hold periods against official Roblox documentation.")
        return None


def earned_robux(amount, basis: str, creator_share=None):
    """Convert a Robux amount to earned Robux.

    basis='earned' -> unchanged (already net of the platform fee; do NOT deduct again).
    basis='gross'  -> multiplied by creator_share.
    """
    if amount is None:
        return None
    if basis == "earned":
        return amount
    if basis == "gross":
        if creator_share is None:
            raise DataError("revenue basis is 'gross' but assumptions.creator_share is missing")
        return amount * creator_share
    raise DataError(f"revenue basis must be 'gross' or 'earned', got '{basis}'")


def robux_to_usd(earned, usd_per_robux):
    if earned is None:
        return None
    return earned * usd_per_robux


def retention_fn(points: dict[int, float]):
    """Return (callable r(n), description). r(0) = 1. Uses a power-law fit through observed points.

    With fewer than two usable points no curve is returned: LTV must then be reported as unknown.
    """
    fit = fit_power_retention(points)
    if not fit:
        return (None, "insufficient retention points for a curve (need at least two of D1/D7/D30)")
    a, b = fit

    def r(n: int) -> float:
        if n <= 0:
            return 1.0
        return max(0.0, min(1.0, a * n ** (-b)))

    return (r, f"power-law fit r(n) = {a:.3f} * n^-{b:.3f} through {sorted(points)} (estimate)")


def ltv_curve(points: dict[int, float], value_per_active_day: float, horizon_days: int):
    """Cumulative value per new user by day 0..horizon (same currency as value_per_active_day).

    Model: value accrues value_per_active_day on every day the user is active. This assumes spend
    per active day does not depend on player age, which is rarely exactly true: label it estimated.
    """
    r, note = retention_fn(points)
    if r is None or value_per_active_day is None:
        return (None, note)
    cum, total = [], 0.0
    for n in range(horizon_days + 1):
        total += r(n) * value_per_active_day
        cum.append(total)
    return (cum, note)


def expected_active_days(points: dict[int, float], horizon_days: int):
    r, _ = retention_fn(points)
    if r is None:
        return None
    return sum(r(n) for n in range(horizon_days))


def payback_day(cum_value: list[float] | None, cost_per_user: float | None):
    """First day on which cumulative value per user covers acquisition cost; None if never in horizon."""
    if not cum_value or cost_per_user is None:
        return None
    for day, v in enumerate(cum_value):
        if v >= cost_per_user:
            return day
    return None
