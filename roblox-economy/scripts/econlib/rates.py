"""Platform rates (creator share, DevEx, FX). Never hardcoded in analysis code:
always read from templates/platform_rates.json or a user-supplied copy."""
from __future__ import annotations

import datetime as _dt

from .profile import load_template, read_json


def load_rates(path=None):
    r = read_json(path) if path else load_template("platform_rates.json")
    r["_warnings"] = rate_warnings(r)
    return r


def rate_warnings(r, today=None):
    out = []
    today = today or _dt.date.today()
    try:
        as_of = _dt.date.fromisoformat(r.get("as_of", ""))
        age = (today - as_of).days
        if age > int(r.get("max_age_days", 90)):
            out.append("Platform rates are %d days old (as of %s). Re-verify the creator share and DevEx rate before relying on money figures."
                       % (age, r.get("as_of")))
    except ValueError:
        out.append("Platform rates file has no valid 'as_of' date; treat money figures as unverified.")
    return out


def creator_share(r):
    return float(r["creator_share"]["value"])


def devex_rate(r, tier=None):
    d = r["devex_usd_per_robux"]
    tier = tier or d.get("default", "standard")
    if tier not in d or not isinstance(d[tier], (int, float)):
        raise ValueError("unknown DevEx tier %r" % tier)
    return float(d[tier])


def fx(r, currency):
    rates = r.get("fx", {}).get("rates", {})
    if currency not in rates:
        raise ValueError("no exchange rate for %s in the rates file (have: %s)" % (currency, ", ".join(sorted(rates))))
    return float(rates[currency])


def robux_to_usd(r, gross_robux, tier=None, already_earned=False):
    """Gross player spend -> earned Robux -> USD via DevEx. Set already_earned
    when the input is Earned Robux, so the marketplace fee is not applied twice."""
    earned = gross_robux if already_earned else gross_robux * creator_share(r)
    return earned * devex_rate(r, tier)
