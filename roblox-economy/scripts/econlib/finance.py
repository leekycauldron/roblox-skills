"""Revenue, profitability and advertising unit economics.

Money moves through three distinct stages and the code never mixes them:
  gross Robux   - what players spend
  earned Robux  - gross x creator share (x realised regional price factor), plus
                  Creator Rewards and other payouts that arrive already earned
  cash          - earned Robux x DevEx rate, in USD, then converted for reporting
Every figure is a scenario built from the inputs, never a prediction.
"""
from __future__ import annotations

import math

from . import rates as R
from .findings import finding
from .stats import fit_power_retention

DAYS_PER_MONTH = 30.4375
COST_KEYS = ("ad_spend_per_day", "development_per_month", "contractors_per_month", "infrastructure_per_month", "other_per_month")
SENS_PARAMS = ("dau", "payer_conversion_daily", "arppu_robux_daily", "arpdau_robux", "devex_usd_per_robux", "creator_share",
               "regional_price_factor", "creator_rewards_robux_per_day", "ad_spend_per_day", "development_per_month",
               "contractors_per_month", "infrastructure_per_month", "other_per_month")


class InputError(ValueError):
    pass


def derive_dau(s):
    if s.get("dau") is not None:
        return float(s["dau"]), "given"
    if s.get("ccu") is not None:
        mins = float(s.get("avg_session_minutes", 0)) * float(s.get("sessions_per_dau", 1.0))
        if mins <= 0:
            raise InputError("ccu needs avg_session_minutes (and optionally sessions_per_dau) to derive DAU")
        return float(s["ccu"]) * 1440.0 / mins, "derived from CCU: ccu x 1440 / (avg_session_minutes x sessions_per_dau)"
    raise InputError("scenario needs 'dau' or 'ccu'")


def dau_to_ccu(dau, s):
    mins = float(s.get("avg_session_minutes", 0) or 0) * float(s.get("sessions_per_dau", 1.0) or 1.0)
    return dau * mins / 1440.0 if mins > 0 else None


def _sales_basis(s):
    """Return (gross_per_dau or None, earned_direct_per_day or None, description)."""
    given = [k for k in ("arpdau_robux", "gross_robux_per_day", "earned_robux_per_day") if s.get(k) is not None]
    has_conv = s.get("payer_conversion_daily") is not None or s.get("arppu_robux_daily") is not None
    if len(given) + (1 if has_conv else 0) > 1:
        raise InputError("give exactly one revenue basis (payer_conversion_daily + arppu_robux_daily, arpdau_robux, "
                         "gross_robux_per_day or earned_robux_per_day); got several, which would double count")
    if has_conv:
        if s.get("payer_conversion_daily") is None or s.get("arppu_robux_daily") is None:
            raise InputError("payer_conversion_daily and arppu_robux_daily must be given together")
        return float(s["payer_conversion_daily"]) * float(s["arppu_robux_daily"]), None, "payer conversion x ARPPU (gross Robux)"
    if s.get("arpdau_robux") is not None:
        return float(s["arpdau_robux"]), None, "ARPDAU (gross Robux)"
    if s.get("gross_robux_per_day") is not None:
        return ("total", float(s["gross_robux_per_day"])), None, "gross Robux per day"
    if s.get("earned_robux_per_day") is not None:
        return None, float(s["earned_robux_per_day"]), "earned Robux per day (creator share already applied by Roblox)"
    raise InputError("scenario has no revenue basis")


def evaluate(s, costs, rates, currency="USD", devex_tier=None, overrides=None):
    """One day of the scenario, with monthly and annual roll-ups."""
    s = dict(s)
    costs = dict(costs or {})
    costs.update(s.get("costs", {}) or {})
    ov = overrides or {}
    for k, v in ov.items():
        if k in COST_KEYS:
            costs[k] = v
        elif k not in ("devex_usd_per_robux", "creator_share"):
            s[k] = v
    share = ov.get("creator_share", R.creator_share(rates))
    dx = ov.get("devex_usd_per_robux", R.devex_rate(rates, devex_tier or s.get("devex_tier")))
    fxr = R.fx(rates, currency)
    cost_fx = R.fx(rates, costs.get("currency", "USD"))
    dau, dau_how = derive_dau(s)
    gross_basis, earned_direct, basis = _sales_basis(s)
    rpf = float(s.get("regional_price_factor", 1.0))
    if earned_direct is not None:
        gross_day, sales_earned = None, earned_direct
    else:
        gross_day = gross_basis[1] if isinstance(gross_basis, tuple) else gross_basis * dau
        sales_earned = gross_day * share * rpf
    rewards = float(s.get("creator_rewards_robux_per_day", 0.0) or 0.0)
    other = float(s.get("other_earned_robux_per_day", 0.0) or 0.0)
    earned = sales_earned + rewards + other
    cash_usd = earned * dx

    def c(key):
        return float(costs.get(key, 0.0) or 0.0) / cost_fx  # -> USD

    ads = c("ad_spend_per_day")
    infra = c("infrastructure_per_month") / DAYS_PER_MONTH
    dev = c("development_per_month") / DAYS_PER_MONTH
    contractors = c("contractors_per_month") / DAYS_PER_MONTH
    other_c = c("other_per_month") / DAYS_PER_MONTH
    rs_cash = sum(float(x.get("percent", 0)) for x in costs.get("revenue_share", []) or [] if x.get("basis", "devex_cash") == "devex_cash")
    rs_profit = sum(float(x.get("percent", 0)) for x in costs.get("revenue_share", []) or [] if x.get("basis") == "operating_profit")
    rev_share = cash_usd * rs_cash
    gross_profit = cash_usd - rev_share - infra
    op_before = gross_profit - ads - dev - contractors - other_c
    profit_share = max(0.0, op_before) * rs_profit
    op = op_before - profit_share
    fixed = ads + infra + dev + contractors + other_c
    per_dau_cash = cash_usd / dau if dau > 0 else 0.0
    contrib = per_dau_cash * (1 - rs_cash)

    def conv(v):
        return v * fxr

    day = {
        "dau": dau, "ccu": dau_to_ccu(dau, s) if s.get("ccu") is None else float(s["ccu"]),
        "gross_robux": gross_day, "earned_robux_sales": sales_earned, "earned_robux_creator_rewards": rewards,
        "earned_robux_other": other, "earned_robux": earned,
        "devex_cash": conv(cash_usd), "revenue_share_paid": conv(rev_share + profit_share), "infrastructure": conv(infra),
        "gross_profit": conv(gross_profit), "ad_spend": conv(ads), "development": conv(dev), "contractors": conv(contractors),
        "other_costs": conv(other_c), "operating_profit": conv(op),
    }
    money = ("devex_cash", "revenue_share_paid", "infrastructure", "gross_profit", "ad_spend", "development", "contractors",
             "other_costs", "operating_profit")
    robux = ("gross_robux", "earned_robux_sales", "earned_robux_creator_rewards", "earned_robux_other", "earned_robux")
    month = {k: (day[k] * DAYS_PER_MONTH if day[k] is not None else None) for k in money + robux}
    year = {k: (day[k] * 365.0 if day[k] is not None else None) for k in money + robux}
    be = {}
    be["dau"] = (fixed / contrib) if contrib > 0 else None
    be["ccu"] = dau_to_ccu(be["dau"], s) if be["dau"] is not None else None
    if s.get("payer_conversion_daily") is not None and dau > 0:
        per_conv = dau * float(s["arppu_robux_daily"]) * share * rpf * dx * (1 - rs_cash)
        non_sales = (rewards + other) * dx * (1 - rs_cash)
        be["payer_conversion_daily"] = max(0.0, (fixed - non_sales) / per_conv) if per_conv > 0 else None
    be["ad_spend_per_day"] = conv(max(0.0, op_before + ads)) if rs_profit == 0 else conv(max(0.0, op / (1 - rs_profit) + ads if rs_profit < 1 else 0.0))
    return {
        "basis": basis, "dau_source": dau_how, "currency": currency,
        "creator_share": share, "devex_usd_per_robux": dx, "fx_per_usd": fxr, "regional_price_factor": rpf,
        "arpdau_gross_robux": (gross_day / dau) if (gross_day is not None and dau > 0) else None,
        "cash_per_dau_per_day": conv(per_dau_cash),
        "daily": day, "monthly": month, "annual": year, "break_even": be,
        "fixed_costs_per_day": conv(fixed),
    }


def required_dau_for_ad_spend(s, costs, rates, ad_spend_per_day, currency="USD", cover="ads_only", devex_tier=None):
    """DAU (and CCU) needed so the game pays for `ad_spend_per_day` (in `currency`).
    cover='ads_only': DevEx cash after revenue share covers the ad spend.
    cover='all_costs': operating profit is >= 0 with that ad spend."""
    base = evaluate(s, costs, rates, currency, devex_tier, overrides={"ad_spend_per_day": 0.0})
    costs2 = dict(costs or {})
    costs2.update(s.get("costs", {}) or {})
    rs_cash = sum(float(x.get("percent", 0)) for x in costs2.get("revenue_share", []) or [] if x.get("basis", "devex_cash") == "devex_cash")
    contrib = base["cash_per_dau_per_day"] * (1 - rs_cash)
    if contrib <= 0:
        return {"dau": None, "ccu": None, "note": "No revenue per DAU in this scenario."}
    other_fixed = base["fixed_costs_per_day"] if cover == "all_costs" else 0.0
    dau = (ad_spend_per_day + other_fixed) / contrib
    return {"ad_spend_per_day": ad_spend_per_day, "currency": currency, "cover": cover, "dau": dau,
            "ccu": dau_to_ccu(dau, s), "cash_per_dau_per_day": base["cash_per_dau_per_day"],
            "contribution_per_dau_per_day": contrib,
            "note": "Assumes revenue per DAU stays constant as the audience grows and that ad-acquired players monetise like current ones; "
                    "this is break-even on cash, not proof the ads cause the DAU."}


def sensitivity(s, costs, rates, currency="USD", swing=0.2, devex_tier=None):
    base = evaluate(s, costs, rates, currency, devex_tier)
    b = base["monthly"]["operating_profit"]
    merged = dict(costs or {})
    merged.update(s.get("costs", {}) or {})
    rows = []
    for p in SENS_PARAMS:
        if p == "devex_usd_per_robux":
            cur = base["devex_usd_per_robux"]
        elif p == "creator_share":
            cur = base["creator_share"]
        elif p in COST_KEYS:
            cur = merged.get(p)
        elif p == "dau":
            cur = base["daily"]["dau"]
        elif p == "regional_price_factor":
            cur = s.get(p, 1.0) if base["daily"]["gross_robux"] is not None else None
        else:
            cur = s.get(p)
        if cur in (None, 0, 0.0):
            continue
        lo_v, hi_v = cur * (1 - swing), cur * (1 + swing)
        if p in ("creator_share", "regional_price_factor"):
            hi_v = min(hi_v, 1.0)
        ov_lo, ov_hi = {p: lo_v}, {p: hi_v}
        if p == "dau" and s.get("ccu") is not None:
            ov_lo, ov_hi = {"dau": lo_v, "ccu": None}, {"dau": hi_v, "ccu": None}
        lo = evaluate(s, costs, rates, currency, devex_tier, ov_lo)["monthly"]["operating_profit"]
        hi = evaluate(s, costs, rates, currency, devex_tier, ov_hi)["monthly"]["operating_profit"]
        rows.append({"parameter": p, "base_value": cur, "low_value": lo_v, "high_value": hi_v,
                     "profit_low": lo, "profit_high": hi, "span": abs(hi - lo)})
    rows.sort(key=lambda r: r["span"], reverse=True)
    return {"swing": swing, "base_monthly_operating_profit": b, "rows": rows, "currency": currency}


def cashflow(s, costs, rates, currency="USD", months=12, dau_growth_per_month=0.0, devex_lag_months=1,
             starting_cash=0.0, one_time_cost=0.0, devex_tier=None):
    minimum = float(rates["devex_usd_per_robux"].get("minimum_earned_robux", 0))
    base = evaluate(s, costs, rates, currency, devex_tier)
    dx_cur = base["devex_usd_per_robux"] * base["fx_per_usd"]
    rows, cash, pending, queue = [], starting_cash - one_time_cost, 0.0, []
    low, payback = cash, None
    dau0 = base["daily"]["dau"]
    for m in range(months):
        dau = dau0 * ((1 + dau_growth_per_month) ** m)
        ov = {"dau": dau}
        if s.get("ccu") is not None:
            ov["ccu"] = None
        if s.get("gross_robux_per_day") is not None:
            ov["gross_robux_per_day"] = s["gross_robux_per_day"] * dau / dau0
        if s.get("earned_robux_per_day") is not None:
            ov["earned_robux_per_day"] = s["earned_robux_per_day"] * dau / dau0
        e = evaluate(s, costs, rates, currency, devex_tier, ov)
        earned = e["monthly"]["earned_robux"]
        queue.append(earned)
        received = 0.0
        if len(queue) > devex_lag_months:
            pending += queue.pop(0)
            if pending >= minimum:
                received, pending = pending * dx_cur, 0.0
        mo = e["monthly"]
        costs_out = (mo["ad_spend"] + mo["development"] + mo["contractors"] + mo["other_costs"] + mo["infrastructure"])
        share_out = mo["revenue_share_paid"] * (received / mo["devex_cash"]) if mo["devex_cash"] else 0.0
        cash += received - costs_out - share_out
        low = min(low, cash)
        if payback is None and cash >= starting_cash and m > 0:
            payback = m + 1
        rows.append({"month": m + 1, "dau": dau, "earned_robux": earned, "cash_received": received, "costs_paid": costs_out,
                     "revenue_share_paid": share_out, "net": received - costs_out - share_out, "cumulative_cash": cash,
                     "robux_awaiting_devex": pending + sum(queue)})
    return {"currency": currency, "months": months, "dau_growth_per_month": dau_growth_per_month,
            "devex_lag_months": devex_lag_months, "devex_minimum_robux": minimum, "starting_cash": starting_cash,
            "one_time_cost": one_time_cost, "rows": rows, "lowest_cash": low, "months_to_recover_starting_cash": payback,
            "note": "DevEx is requested monthly and paid in arrears; cash received lags earned Robux by the configured months."}


def forecast(inputs, rates=None):
    rates = rates or R.load_rates()
    currency = inputs.get("currency", "USD")
    tier = inputs.get("devex_tier")
    costs = inputs.get("costs", {})
    scenarios = inputs.get("scenarios") or {}
    if not scenarios:
        raise InputError("forecast inputs need a 'scenarios' object (conservative / base / optimistic)")
    out = {"schema_version": "1.0", "kind": "forecast", "currency": currency, "rates_as_of": rates.get("as_of"),
           "rate_warnings": rates.get("_warnings", []), "scenarios": {}, "findings": [],
           "disclaimer": "Hypothetical scenarios computed from the stated inputs. They are not predictions or guarantees of revenue.",
           "assumptions": list(inputs.get("assumptions", [])) + [
               "Creator share %.0f%% and DevEx $%s per earned Robux as of %s." % (100 * R.creator_share(rates), R.devex_rate(rates, tier), rates.get("as_of")),
               "Exchange rate USD->%s %.4f from the rates file." % (currency, R.fx(rates, currency)),
               "Revenue per DAU is held constant within a scenario.",
           ]}
    for name, s in scenarios.items():
        out["scenarios"][name] = evaluate(s, costs, rates, currency, tier)
    base_name = "base" if "base" in scenarios else list(scenarios)[0]
    base_s = scenarios[base_name]
    out["sensitivity"] = sensitivity(base_s, costs, rates, currency, float(inputs.get("sensitivity_swing", 0.2)), tier)
    cf = inputs.get("cashflow") or {}
    out["cashflow"] = {n: cashflow(s, costs, rates, currency, int(cf.get("months", 12)), float(cf.get("dau_growth_per_month", 0.0)),
                                   int(cf.get("devex_lag_months", 1)), float(cf.get("starting_cash", 0.0)),
                                   float(cf.get("one_time_cost", 0.0)), tier) for n, s in scenarios.items()}
    target = inputs.get("ad_spend_question")
    if target:
        out["ad_spend_question"] = {
            n: {"ads_only": required_dau_for_ad_spend(s, costs, rates, float(target), currency, "ads_only", tier),
                "all_costs": required_dau_for_ad_spend(s, costs, rates, float(target), currency, "all_costs", tier)}
            for n, s in scenarios.items()}
    b = out["scenarios"][base_name]
    if b["monthly"]["operating_profit"] < 0:
        out["findings"].append(finding(
            "FORECAST_UNPROFITABLE", "High", "advertising_viability", "Base scenario loses %s %s per month" % ("{:,.0f}".format(-b["monthly"]["operating_profit"]), currency),
            "Break-even needs about %s DAU at the current revenue per DAU (the scenario has %s)."
            % ("{:,.0f}".format(b["break_even"]["dau"]) if b["break_even"]["dau"] else "n/a", "{:,.0f}".format(b["daily"]["dau"])),
            evidence={"monthly_operating_profit": b["monthly"]["operating_profit"], "break_even_dau": b["break_even"]["dau"]},
            status="hypothetical"))
    return out


# --------------------------------------------------------------------- ads
def _retention_fn(ret):
    """Return r(day) with r(0)=1 from a dict like {'d1':0.12,'d7':0.03,'d30':0.008}."""
    pts = sorted((int(k[1:]), float(v)) for k, v in ret.items() if k.lower().startswith("d") and k[1:].isdigit())
    if not pts:
        raise InputError("retention needs points such as d1, d7, d30")
    a, b = fit_power_retention(pts)
    last = pts[-1][0]

    def r(d):
        if d <= 0:
            return 1.0
        return max(0.0, min(1.0, a * d ** (-b)))
    return r, {"a": a, "b": b, "last_measured_day": last, "points": pts}


def _segment_ltv(seg, horizon, share, dx):
    r, fit = _retention_fn(seg["retention"])
    arp = float(seg.get("arpdau_robux_gross", 0.0))
    cum, total, days = [], 0.0, 0.0
    for d in range(horizon + 1):
        total += r(d) * arp * share * dx
        days += r(d)
        cum.append(total)
    return {"cumulative_usd": cum, "ltv_usd": total, "active_days": days, "fit": fit, "arpdau_robux_gross": arp}


def ad_unit_economics(inputs, rates=None, targets=None):
    rates = rates or R.load_rates()
    T = {"ltv_cac_min": 1.0, "ltv_cac_healthy": 1.5, "ad_payback_max_days": 60}
    T.update(targets or {})
    currency = inputs.get("currency", "USD")
    fxr = R.fx(rates, currency)
    share, dx = R.creator_share(rates), R.devex_rate(rates, inputs.get("devex_tier"))
    camp = inputs.get("campaign") or {}
    spend = float(camp.get("spend", 0.0)) / fxr  # USD
    if camp.get("plays") is not None:
        plays = float(camp["plays"])
    elif camp.get("cpp") is not None:
        plays = spend / (float(camp["cpp"]) / fxr) if camp["cpp"] else 0.0
    elif camp.get("impressions") is not None:
        plays = float(camp["impressions"]) * float(camp.get("ctr", 0)) * float(camp.get("click_to_play", 1.0))
    else:
        raise InputError("campaign needs plays, cpp, or impressions + ctr")
    if plays <= 0 or spend <= 0:
        raise InputError("campaign needs positive spend and plays")
    qrate = camp.get("qualified_play_rate")
    horizon = int(inputs.get("horizon_days", 180))
    segs = inputs.get("segments") or [{"name": "all acquired players", "share": 1.0, "retention": inputs.get("retention") or {},
                                       "arpdau_robux_gross": inputs.get("arpdau_robux_gross", 0.0)}]
    tot_share = sum(float(s.get("share", 0)) for s in segs) or 1.0
    seg_rows, cum = [], [0.0] * (horizon + 1)
    for s in segs:
        w = float(s.get("share", 0)) / tot_share
        e = _segment_ltv(s, horizon, share, dx)
        seg_rows.append({"name": s.get("name"), "share": w, "ltv": e["ltv_usd"] * fxr, "active_days": e["active_days"],
                         "retention_fit": e["fit"], "arpdau_robux_gross": e["arpdau_robux_gross"]})
        for d in range(horizon + 1):
            cum[d] += w * e["cumulative_usd"][d]
    organic = float(inputs.get("organic_multiplier", 0.0))
    cum = [c * (1 + organic) for c in cum]
    ltv = cum[-1]
    cac = spend / plays
    cpq = spend / (plays * float(qrate)) if qrate else None
    payback = next((d for d, c in enumerate(cum) if c >= cac), None)
    roas = {("d%d" % d): (cum[min(d, horizon)] / cac) for d in (1, 7, 30, 90, 180, 365) if d <= horizon}
    roas["horizon"] = ltv / cac
    lag = int(inputs.get("devex_lag_days", 30))
    # running cash position per 1 unit of daily spend, revenue received `lag` days after it is earned
    pos, worst, worst_day = 0.0, 0.0, 0
    daily_rev = [cum[0]] + [cum[d] - cum[d - 1] for d in range(1, horizon + 1)]
    run = horizon + lag
    for t in range(run):
        pos -= 1.0 if t < horizon else 0.0
        inc = 0.0
        for age in range(0, min(t - lag, horizon) + 1):
            if t - lag - age < horizon:
                inc += daily_rev[age] / cac
        pos += inc
        if pos < worst:
            worst, worst_day = pos, t
    cash = inputs.get("cash") or {}
    max_dd = cash.get("max_drawdown")
    sustainable = (float(max_dd) / -worst) if (max_dd and worst < 0) else None
    el = float((inputs.get("spend_curve") or {}).get("elasticity", 0.0))
    marginal = {"elasticity": el, "marginal_roas_at_current_spend": (ltv * (1 - el)) / cac}
    if el > 0:
        s_star = spend * ((ltv * (1 - el)) / cac) ** (1.0 / el)
        marginal["profit_maximising_spend"] = s_star * fxr
        marginal["note"] = "CPP assumed to rise with spend^%.2f. Beyond the profit-maximising spend each extra %s returns less than it costs." % (el, currency)
    else:
        marginal["note"] = "No diminishing returns were assumed (elasticity 0), so marginal ROAS equals average ROAS. Real campaigns saturate; measure it with stepped budgets."
    F = []
    ratio = ltv / cac
    last_meas = max(r["retention_fit"]["last_measured_day"] for r in seg_rows)
    if ratio < T["ltv_cac_min"]:
        F.append(finding("AD_UNPROFITABLE", "High", "advertising_viability",
                         "Campaign returns %.2f per 1.00 spent over %d days" % (ratio, horizon),
                         "Each acquired player costs %.4f %s and returns %.4f %s. The campaign loses %s %s under these inputs."
                         % (cac * fxr, currency, ltv * fxr, currency, "{:,.0f}".format((spend - plays * ltv) * fxr), currency),
                         evidence={"ltv": ltv * fxr, "cac": cac * fxr, "ltv_cac": ratio}, status="hypothetical",
                         recommendation="Pause or shrink the campaign; improve retention or monetisation first, or test cheaper targeting. Break-even CPP is %.4f %s." % (ltv * fxr, currency)))
    elif ratio < T["ltv_cac_healthy"]:
        F.append(finding("AD_MARGINAL", "Medium", "advertising_viability", "Campaign barely pays back (LTV:CAC %.2f)" % ratio,
                         "Above break-even but inside the uncertainty of the retention extrapolation.", evidence={"ltv_cac": ratio}, status="hypothetical"))
    if payback is None or payback > T["ad_payback_max_days"]:
        F.append(finding("AD_PAYBACK_LONG", "Medium", "advertising_viability",
                         "Ad spend is %s" % ("not recovered within %d days" % horizon if payback is None else "recovered after %d days" % payback),
                         "Target payback is %d days. Cash is tied up for the payback period plus the DevEx delay." % T["ad_payback_max_days"],
                         evidence={"payback_day": payback}, status="hypothetical"))
    if horizon > 2 * last_meas:
        F.append(finding("AD_RETENTION_EXTRAPOLATED", "Low", "advertising_viability",
                         "%.0f%% of LTV comes from days beyond the last measured retention point (D%d)" % (100 * (1 - cum[min(last_meas, horizon)] / ltv) if ltv else 0, last_meas),
                         "Retention after D%d is a fitted power curve, not data." % last_meas, status="hypothetical", confidence="low"))
    if len(segs) == 1:
        F.append(finding("AD_SINGLE_SEGMENT", "Low", "advertising_viability", "All acquired players are assumed to have the same value",
                         "Ad-acquired players usually retain and pay differently from organic ones, and differently by audience and device. Supply per-source numbers from the Creator Hub Acquisition dashboard as segments.",
                         status="hypothetical", confidence="high"))
    return {
        "schema_version": "1.0", "kind": "ads", "currency": currency, "rates_as_of": rates.get("as_of"),
        "rate_warnings": rates.get("_warnings", []),
        "spend": spend * fxr, "plays": plays, "cost_per_play": cac * fxr, "cost_per_qualified_player": cpq * fxr if cpq else None,
        "qualified_play_rate": qrate, "ltv_per_acquired_player": ltv * fxr, "ltv_cac": ratio, "roas": roas,
        "payback_day": payback, "break_even_cost_per_play": ltv * fxr, "cohort_profit": (plays * ltv - spend) * fxr,
        "horizon_days": horizon, "organic_multiplier": organic, "segments": seg_rows,
        "cumulative_revenue_per_player": [c * fxr for c in cum], "marginal": marginal,
        "budget": {"devex_lag_days": lag, "worst_cash_position_per_unit_daily_spend": worst, "worst_day": worst_day,
                   "max_drawdown": max_dd, "sustainable_daily_spend": sustainable,
                   "note": "Running a constant daily budget ties up about %.0f days of spend before returns catch up." % -worst},
        "cohorts": cohort_table(inputs, rates) if inputs.get("cohorts") else None,
        "disclaimer": "Unit economics from stated inputs. Correlation between ad spend and revenue is not proof the ads caused it: confirm with a holdout (pause ads for a period or region and compare).",
        "findings": F,
    }


def cohort_table(inputs, rates):
    """Age-aligned cohort ROAS. Only days that have fully matured (allowing for the
    analytics reporting delay) are used; younger cohorts are marked incomplete."""
    import datetime as dt
    share, dx = R.creator_share(rates), R.devex_rate(rates, inputs.get("devex_tier"))
    fxr = R.fx(rates, inputs.get("currency", "USD"))
    delay = int(inputs.get("reporting_delay_days", 2))
    as_of = dt.date.fromisoformat(inputs["as_of"]) if inputs.get("as_of") else None
    rows, ages = [], []
    for c in inputs["cohorts"]:
        daily = [float(x) for x in c.get("revenue_robux_by_day", [])]
        if as_of and c.get("date"):
            mature = max(0, (as_of - dt.date.fromisoformat(c["date"])).days - delay)
        else:
            mature = len(daily)
        usable = daily[:min(len(daily), mature)]
        ages.append(len(usable))
        rows.append({"date": c.get("date"), "source": c.get("source"), "users": c.get("users"), "spend": c.get("spend"),
                     "mature_days": len(usable), "dropped_immature_days": len(daily) - len(usable), "_d": usable})
    common = min(ages) if ages else 0
    for r in rows:
        d = r.pop("_d")
        cash = sum(d) * share * dx * fxr
        cash_common = sum(d[:common]) * share * dx * fxr
        spend = float(r["spend"] or 0)
        r["revenue_to_date"] = cash
        r["roas_to_date"] = cash / spend if spend else None
        r["roas_at_common_age"] = cash_common / spend if spend else None
        r["revenue_per_user_at_common_age"] = cash_common / r["users"] if r.get("users") else None
        r["incomplete"] = r["mature_days"] < max(ages) if ages else False
    return {"common_age_days": common, "reporting_delay_days": delay, "rows": rows,
            "note": "Compare cohorts only at the common age. Recent cohorts look worse simply because they are younger."}
