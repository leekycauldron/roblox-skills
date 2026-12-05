"""Sources, sinks and inflation analysis on population simulation results.

Inflation is judged on purchasing power, not on balance size. In a fixed-price
single-player economy a growing balance is harmless while the time-price of the
next purchase stays stable; it matters when balances pile up with nothing to buy
(saturation) or, in a player-driven trading economy, when a tradable currency or
item is created faster than it is destroyed.
"""
from __future__ import annotations

import math

from . import num
from .findings import finding
from .profile import targets_for

DAY_ORDER = ("first_session", "day_1", "day_7", "day_14", "day_30", "day_60", "day_90", "end")


def _static_maps(profile):
    cur_ids = [c["id"] for c in profile["currencies"]]
    sinks = {c: [] for c in cur_ids}
    sources = {c: [] for c in cur_ids}
    for s in profile.get("sources", []):
        sources[s["currency"]].append(s["id"])
    for sec in ("upgrades", "unlocks", "prestige", "sinks"):
        for x in profile.get(sec, []):
            if x.get("currency") in sinks and (x.get("cost") is not None or x.get("cost_per_minute") is not None):
                sinks[x["currency"]].append(x["id"])
    col = profile.get("collectibles") or {}
    for g in col.get("gachas", []):
        if g.get("currency") in sinks:
            sinks[g["currency"]].append(g["id"])
    dup = col.get("duplicates") or {}
    if dup.get("mode") == "convert" and dup.get("convert_currency") in sources:
        sources[dup["convert_currency"]].append("duplicate_convert")
    for p in profile.get("prestige", []):
        for g in p.get("grants", []):
            sources[g["currency"]].append(p["id"])
    lv = profile.get("levels") or {}
    for g in lv.get("rewards", []):
        sources[g["currency"]].append("level_reward")
    for ev in profile.get("events", []):
        for g in ev.get("grants", []):
            sources[g["currency"]].append(ev["id"])
    for cv in profile.get("conversions", []):
        sinks[cv["from"]].append("convert_to_" + cv["to"])
        sources[cv["to"]].append("convert_from_" + cv["from"])
    return sources, sinks


def analyze_flows(profile, sim, catalog=None, targets=None):
    T = targets_for(profile, targets)
    F = []
    overall = sim["overall"]
    flows = overall.get("flows", {})
    cps = overall.get("checkpoints", {})
    labels = [l for l in DAY_ORDER if l in cps]
    last = labels[-1] if labels else None
    trading = profile.get("trading") or {}
    player_driven = bool(trading.get("enabled"))
    src_static, sink_static = _static_maps(profile)
    product_grants = set()
    for p in list(profile.get("products", [])) + list((catalog or {}).get("products", [])):
        for g in p.get("grants", []) or []:
            product_grants.add(g.get("currency"))
    kinds = {c["id"]: c.get("kind", "soft") for c in profile["currencies"]}
    primary = next((c["id"] for c in profile["currencies"] if c.get("kind", "soft") == "soft"), profile["currencies"][0]["id"])

    out_cur = {}
    for c in kinds:
        f = flows.get(c, {})
        ratio = f.get("sink_source_ratio")
        row = {
            "kind": kinds[c], "total_in": f.get("total_in"), "total_out": f.get("total_out"), "net": f.get("net"),
            "per_player_in": f.get("per_player_in"), "per_player_out": f.get("per_player_out"),
            "sink_source_ratio": ratio, "sources": f.get("sources", {}), "sinks": f.get("sinks", {}),
            "offline_share": f.get("offline_share", 0.0), "wasted_at_cap": f.get("wasted_at_cap"),
            "final_balance": f.get("final_balance"), "final_gini": f.get("final_gini"),
            "static_sources": src_static[c], "static_sinks": sink_static[c],
            "by_checkpoint": [],
        }
        for l in labels:
            cp = cps[l]
            row["by_checkpoint"].append({
                "checkpoint": l, "balance_p50": cp["bal"][c]["p50"], "balance_p90": cp["bal"][c]["p90"],
                "income_p50": cp["rate"][c]["p50"], "sink_source_ratio": cp["sink_source_ratio"][c],
                "gini": cp["gini"][c], "top10_share": cp["top10_share"][c],
            })
        out_cur[c] = row
        if kinds[c] == "xp":
            continue
        tin = num.N(f.get("total_in") or 0)
        wl = "profile:currencies.%s" % c
        if not src_static[c] and not sink_static[c] and c not in product_grants:
            F.append(finding("CURRENCY_UNUSED", "Low", "currency_usefulness", "%s is defined but nothing earns or spends it" % c,
                             "No source, sink or product in the profile touches it. Either the profile is incomplete or the currency is dead weight in saved data.",
                             location=wl))
        if not src_static[c] and c not in product_grants and sink_static[c]:
            F.append(finding("CURRENCY_NO_SOURCE", "High", "currency_usefulness", "%s has prices but no source" % c,
                             "%d things are priced in %s (%s) but nothing in the profile grants it." % (len(sink_static[c]), c, ", ".join(sink_static[c][:5])),
                             location=wl, recommendation="Add the missing source to the profile or confirm it in code; if it really has none, those prices are unreachable."))
        if tin > 0 and not sink_static[c]:
            F.append(finding("DEAD_CURRENCY", "High", "currency_usefulness", "%s is earned but has nothing to spend it on" % c,
                             "Players earned %s %s in the simulation and the profile contains no sink for it." % (num.fmt(tin), c),
                             evidence={"total_in": f.get("total_in")}, location=wl,
                             recommendation="Give it a purpose (a shop, an upgrade track) or remove it and pay the reward in an existing currency."))
        elif tin > 0 and ratio is not None and ratio < T["dead_currency_spend_ratio"]:
            F.append(finding("CURRENCY_BARELY_USED", "Medium", "currency_usefulness", "Only %.1f%% of earned %s is ever spent" % (100 * ratio, c),
                             "Sinks exist (%s) but simulated players spend almost none of what they earn." % ", ".join(sink_static[c][:5]),
                             evidence={"sink_source_ratio": ratio}, location=wl, status="hypothetical"))
        if (kinds[c] not in ("premium",) and len(src_static[c]) <= 1 and len(sink_static[c]) == 1 and len(kinds) > 1):
            F.append(finding("CURRENCY_REDUNDANT", "Low", "currency_usefulness", "%s has a single source and a single sink" % c,
                             "One source (%s) and one sink (%s). It may be simpler as a direct reward or folded into another currency."
                             % (", ".join(src_static[c]) or "none", sink_static[c][0]), location=wl))
        wasted = num.N(f.get("wasted_at_cap") or 0)
        if tin > 0 and num.to_float(wasted / tin) > 0.2:
            F.append(finding("CAP_WASTE", "Medium", "economic_stability", "%.0f%% of earned %s is lost to the currency cap" % (100 * num.to_float(wasted / tin), c),
                             "Players sit at the cap; income past it is discarded.", evidence={"wasted": num.out(wasted)}, location=wl))
        if player_driven and (trading.get("currencies_tradable") or next((x for x in profile["currencies"] if x["id"] == c), {}).get("tradable")):
            if ratio is not None and ratio < T["sink_source_ratio_max"] - 0.2:
                F.append(finding("TRADABLE_CURRENCY_INFLATION", "High", "economic_stability",
                                 "Tradable currency %s is created %.1fx faster than it is removed" % (c, 1.0 / ratio if ratio > 0 else math.inf),
                                 "In a player-driven market the surplus accumulates and raises the prices players charge each other.",
                                 evidence={"sink_source_ratio": ratio}, location=wl,
                                 recommendation="Add sinks that scale with wealth (trade tax, crafting fees, consumables) until removals are within 10-20% of creation."))
            g = f.get("final_gini")
            if g is not None and g > 0.8:
                F.append(finding("WEALTH_CONCENTRATION", "Medium", "economic_stability", "%s wealth is highly concentrated (Gini %.2f)" % (c, g),
                                 "Relevant because the currency is tradable: a few simulated players hold most of it.",
                                 evidence={"gini": g}, location=wl, status="hypothetical"))

    # ---- purchasing power of the primary currency over time
    power_rows = []
    for l in labels:
        cp = cps[l]
        power_rows.append({"checkpoint": l, "play_minutes_p50": cp["play_minutes"]["p50"],
                           "balance_in_minutes_of_income_p50": cp["idle_minutes"]["p50"],
                           "balance_in_minutes_of_income_p90": cp["idle_minutes"]["p90"],
                           "next_purchase_wait_p50": cp["next_wait"]["p50"], "next_purchase_wait_p90": cp["next_wait"]["p90"],
                           "nothing_to_buy_share": cp["nothing_to_buy_share"],
                           "sink_source_ratio": cp["sink_source_ratio"][primary]})
    if last:
        cp = cps[last]
        ratio = cp["sink_source_ratio"][primary]
        idle = cp["idle_minutes"]["p50"]
        ntb = cp["nothing_to_buy_share"]
        if ntb >= 0.25:
            F.append(finding("LATE_GAME_SATURATION", "High" if ntb >= 0.6 else "Medium", "long_term_progression",
                             "%.0f%% of simulated players have nothing left to buy by %s" % (100 * ntb, last),
                             "Income continues but every purchase is exhausted, so %s only accumulates." % primary,
                             evidence={"share": ntb, "checkpoint": last}, status="hypothetical",
                             recommendation="Add an open-ended sink (prestige, uncapped upgrade, rotating shop) or more content tiers."))
        if (ratio is not None and ratio < T["sink_source_ratio_min"] and idle is not None
                and idle > T["idle_balance_saturation_minutes"] and not player_driven):
            F.append(finding("INSUFFICIENT_SINKS", "High" if ratio < 0.2 else "Medium", "economic_stability",
                             "Only %.0f%% of earned %s is spent; players sit on %s of income" % (100 * ratio, primary, num.fmt_minutes(idle)),
                             "Balances grow faster than there are things to spend them on, so purchasing power keeps rising and prices stop mattering. "
                             "This is not flagged from balance size alone: the median player holds %s of income unspent." % num.fmt_minutes(idle),
                             evidence={"sink_source_ratio": ratio, "idle_minutes_p50": idle, "checkpoint": last}, status="hypothetical",
                             location="profile:currencies.%s" % primary,
                             recommendation="Add sinks sized against late-game income, or slow late income growth."))
        wait = cp["next_wait"]["p50"]
        play = cp["play_minutes"]["p50"] or 0.0
        allowed = max(T["max_wait_base_minutes"], T["max_wait_fraction_of_playtime"] * play)
        if wait is not None and math.isfinite(wait) and wait > 3 * allowed and ratio is not None and ratio > T["sink_source_ratio_max"] - 0.05:
            F.append(finding("CURRENCY_SHORTAGE", "Medium", "economic_stability",
                             "Players are %s away from their next purchase at %s" % (num.fmt_minutes(wait), last),
                             "Nearly everything earned is already spent (%.0f%%) and the next purchase still needs %s of income; the allowed wait at that point is %s."
                             % (100 * ratio, num.fmt_minutes(wait), num.fmt_minutes(allowed)),
                             evidence={"next_wait_p50": wait, "allowed": allowed, "sink_source_ratio": ratio}, status="hypothetical"))
        blocked = cp["next_wait"].get("blocked_share", 0.0)
        if blocked >= 0.25:
            F.append(finding("POPULATION_STALLED", "High", "long_term_progression",
                             "%.0f%% of simulated players cannot afford anything further at %s" % (100 * blocked, last),
                             "Their remaining purchases need a currency they have no income in.",
                             evidence={"share": blocked}, status="hypothetical"))

    # ---- offline income
    off = profile.get("offline") or {}
    offline = {"enabled": bool(off.get("enabled"))}
    if off.get("enabled"):
        share = flows.get(primary, {}).get("offline_share", 0.0)
        ratio_oa = share / (1 - share) if share < 1 else math.inf
        offline.update({"efficiency": off.get("efficiency", 1.0), "cap_minutes": off.get("cap_minutes"),
                        "share_of_income": share, "offline_to_online_ratio": ratio_oa,
                        "by_archetype": {a: g.get("flows", {}).get(primary, {}).get("offline_share") for a, g in sim["archetypes"].items()}})
        loc = off.get("source_ref") or "profile:offline"
        if off.get("cap_minutes") is None:
            F.append(finding("OFFLINE_UNCAPPED", "High", "economic_stability", "Offline income has no time cap",
                             "A player who leaves for a week returns with a week of income. Uncapped offline time is also the standard target for clock manipulation.",
                             location=loc, recommendation="Cap offline accrual (2-12 hours is common) and compute elapsed time on the server."))
        elif off["cap_minutes"] > T["offline_cap_max_hours"] * 60:
            F.append(finding("OFFLINE_CAP_HIGH", "Medium", "economic_stability", "Offline cap is %s" % num.fmt_minutes(off["cap_minutes"]),
                             "Above the %s target; long caps reward not playing." % num.fmt_minutes(T["offline_cap_max_hours"] * 60), location=loc))
        if ratio_oa > T["offline_to_active_ratio_max"]:
            sev = "High" if ratio_oa > 3 * T["offline_to_active_ratio_max"] else "Medium"
            F.append(finding("OFFLINE_EXCESSIVE", sev, "economic_stability",
                             "%.0f%% of all %s comes from being offline" % (100 * share, primary),
                             "Simulated players earn %.1fx as much while away as while playing (efficiency %.0f%%, cap %s). Playing is the less efficient way to progress."
                             % (ratio_oa, 100 * float(off.get("efficiency", 1.0)), num.fmt_minutes(off.get("cap_minutes")) if off.get("cap_minutes") is not None else "none"),
                             evidence={"offline_share": share, "offline_to_online_ratio": ratio_oa, "by_archetype": offline["by_archetype"]},
                             location=loc, status="hypothetical",
                             recommendation="Lower offline efficiency or the cap until offline income is at most about equal to online income for a typical player."))
        if off.get("time_source") == "client":
            F.append(finding("OFFLINE_CLIENT_TIME", "High", "exploit_resistance", "Offline income uses a client-supplied time",
                             "Elapsed time must come from the server (os.time() against a saved timestamp); a client value can be forged for unlimited income.",
                             location=loc))

    # ---- unbounded compounding (static)
    for u in profile.get("upgrades", []):
        if u.get("max_level") is not None:
            continue
        cost = u.get("cost")
        if not (isinstance(cost, dict) and cost.get("type") == "exponential"):
            continue
        for e in u.get("effects", []):
            v = e.get("value")
            if (e.get("stat") == "income_mult" and isinstance(v, dict) and v.get("type") == "exponential"
                    and float(v.get("growth", 1)) >= float(cost.get("growth", 1)) and "max" not in v and "soft_cap" not in v):
                F.append(finding("UNBOUNDED_COMPOUNDING", "High", "economic_stability",
                                 "%s compounds faster than its price (x%s income vs x%s cost per level, no cap)" % (u["id"], v.get("growth"), cost.get("growth")),
                                 "Each level is cheaper relative to income than the one before, so purchases accelerate without limit.",
                                 evidence={"effect_growth": v.get("growth"), "cost_growth": cost.get("growth")},
                                 location=u.get("source_ref") or "profile:upgrades.%s" % u["id"],
                                 recommendation="Make cost growth exceed effect growth, add a max_level, or soft-cap the multiplier."))

    # ---- item supply in trading economies
    col = profile.get("collectibles") or {}
    if player_driven and col.get("items"):
        dup = (col.get("duplicates") or {}).get("mode", "keep")
        cap = (col.get("inventory") or {}).get("capacity")
        tradable = [i["id"] for i in col["items"] if i.get("tradable", True)]
        if tradable and dup == "keep":
            F.append(finding("ITEM_SUPPLY_UNBOUNDED", "Medium", "economic_stability", "Tradable items have no removal mechanic",
                             "Duplicates are kept and nothing consumes items%s, so supply only grows and trade values fall over time."
                             % ("" if cap is None else " (inventory capacity %d slows but does not remove supply)" % cap),
                             evidence={"tradable_items": len(tradable)}, location="profile:collectibles.duplicates",
                             recommendation="Add an item sink: merging/fusing, crafting inputs, or trade-up recipes."))
        if not trading.get("tax_rate"):
            F.append(finding("TRADING_NO_FRICTION", "Low", "economic_stability", "Trades have no tax or fee",
                             "A small fee is the simplest currency sink that scales with trade volume.", location="profile:trading"))

    return {
        "schema_version": "1.0", "kind": "inflation",
        "economy_type": "player-driven (trading enabled)" if player_driven else "fixed-price (no player trading)",
        "primary_currency": primary, "currencies": out_cur, "purchasing_power": power_rows, "offline": offline,
        "interpretation": ("Balances are compared with income (minutes of income held) and with the wait for the next purchase. "
                           "A larger balance alone is not treated as inflation."),
        "findings": F,
    }
