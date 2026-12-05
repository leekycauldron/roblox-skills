"""Pricing analysis, monetization assessment and competitive-fairness checks."""
from __future__ import annotations

import math
import random

from . import num, stats
from .curves import Curve
from .engine import Economy, PlayerSim, REFERENCE_ARCHETYPE, reference_run
from .findings import finding
from .profile import detect_number_mode, targets_for
from . import rates as R

COMPETITIVE_GENRES = ("competitive", "shooter")
POLICY_RANDOM = "https://create.roblox.com/docs/production/monetization/paid-random-items"


def all_products(profile, catalog):
    return list((profile or {}).get("products", [])) + list((catalog or {}).get("products", []))


def _ploc(p):
    return p.get("source_ref") or "catalog:products.%s" % p.get("id")


def _effect_value(e):
    try:
        return num.to_float(Curve(e["value"]).at(1))
    except Exception:
        return None


def _tier(price, T):
    if price is None:
        return "unpriced"
    if price <= T["entry_price_max_robux"]:
        return "entry"
    if price >= T["premium_price_min_robux"]:
        return "premium"
    return "mid"


def pricing_analysis(profile, catalog, rates=None, targets=None):
    rates = rates or R.load_rates()
    T = targets_for(profile, targets) if profile else targets or {}
    prods = all_products(profile, catalog)
    F = []
    share, dx = R.creator_share(rates), R.devex_rate(rates)
    floor = 1.0 - float(rates.get("regional_pricing", {}).get("max_discount", 0.0))
    rows, by_id = [], {p["id"]: p for p in prods}
    src = (catalog or {}).get("price_source")
    if src == "ui_only":
        F.append(finding("PRICE_UNVERIFIED", "Medium", "maintenance_requirements", "Catalog prices were read from the UI only",
                         "A displayed price is not the price the server charges. Confirm each against the server configuration or MarketplaceService:GetProductInfoAsync before acting on this analysis.",
                         confidence="high"))
    if src == "competitor_listing":
        F.append(finding("COMPETITOR_LISTING_ONLY", "Low", "monetization_value", "Prices are public competitor listings",
                         "A listed price shows what a competitor asks, not what sells. Nothing here is evidence of sales volume or revenue.",
                         confidence="high"))
    for p in prods:
        price = p.get("price_robux")
        row = {"id": p["id"], "name": p.get("name", p["id"]), "type": p.get("type"), "category": p.get("category"),
               "price_robux": price, "tier": _tier(price, T), "repeatable": bool(p.get("repeatable")),
               "earned_robux_per_sale": price * share if price is not None else None,
               "usd_per_sale": price * share * dx if price is not None else None,
               "usd_per_sale_at_regional_floor": (price * floor * share * dx) if (price is not None and p.get("regional_pricing", p.get("type") == "gamepass")) else None}
        rows.append(row)
        loc = _ploc(p)
        if price is None and p.get("price_usd_monthly") is None:
            F.append(finding("PRODUCT_UNPRICED", "Low", "maintenance_requirements", "%s has no price in the catalog" % p["id"],
                             "Value and revenue per sale cannot be assessed.", location=loc))
        ref = p.get("reference_price_robux")
        if ref and price is not None and ref > price and p.get("was_ever_sold_at_reference") is False:
            F.append(finding("DECEPTIVE_DISCOUNT", "High", "monetization_value",
                             "%s shows a %s Robux 'was' price it was never sold at" % (p["id"], num.fmt(ref)),
                             "A crossed-out price that was never charged is a fabricated discount (%.0f%% off). Roblox prohibits misleading content used to drive monetization, and the audience includes children."
                             % (100 * (1 - price / ref)), location=loc,
                             source="https://about.roblox.com/community-standards",
                             recommendation="Remove the reference price or use a real, previously charged price."))
        lt = p.get("limited_time")
        if lt and lt.get("genuine") is False:
            F.append(finding("FAKE_SCARCITY", "High", "monetization_value", "%s uses a timer or stock limit that is not real" % p["id"],
                             "%s Pressure built on a false deadline is misleading, and especially so for younger players." % (lt.get("description") or "The offer is presented as limited but is always available."),
                             location=loc, recommendation="Make the limit genuine or remove the countdown."))
        pr = p.get("prompts_per_session")
        if pr is not None and pr > T.get("prompts_per_session_max", 1):
            F.append(finding("PURCHASE_INTERRUPTIONS", "Medium", "monetization_value",
                             "%s is prompted %.1f times per session" % (p["id"], pr),
                             "Unsolicited purchase prompts interrupt play. Target is at most %s per session, triggered by player intent." % T.get("prompts_per_session_max", 1),
                             location=loc))
        if p.get("type") == "subscription":
            usd = p.get("price_usd_monthly")
            tiers = rates.get("subscriptions", {}).get("local_currency_usd_tiers", [])
            if usd is not None and tiers and usd not in tiers:
                F.append(finding("SUBSCRIPTION_PRICE_TIER", "Low", "maintenance_requirements",
                                 "%s is priced at $%.2f, which is not a listed subscription tier" % (p["id"], usd),
                                 "Local-currency subscriptions use fixed tiers (%s as of %s). Re-check the current tiers."
                                 % (", ".join("$%.2f" % t for t in tiers), rates.get("as_of")), location=loc,
                                 source=rates.get("subscriptions", {}).get("source")))
        if p.get("type") == "developer_product" and p.get("regional_pricing") is False and price and price >= 100:
            F.append(finding("REGIONAL_PRICING_OFF", "Low", "monetization_value", "%s does not use regional pricing" % p["id"],
                             "Regional pricing is opt-in for developer products. Without it the price is the same in every market, which prices out lower-income regions.",
                             location=loc, source=rates.get("regional_pricing", {}).get("source"), status="potential"))

    priced = [r for r in rows if r["price_robux"] is not None]
    tiers = {t: [r["id"] for r in priced if r["tier"] == t] for t in ("entry", "mid", "premium")}
    if priced:
        if not tiers["entry"]:
            cheapest = min(priced, key=lambda r: r["price_robux"])
            F.append(finding("NO_ENTRY_PRICE", "Medium", "monetization_value",
                             "No product at or under %d Robux (cheapest: %s at %s)" % (T["entry_price_max_robux"], cheapest["id"], num.fmt(cheapest["price_robux"])),
                             "A first purchase is the hardest one. Without a low-commitment option, players with small Robux balances have nothing to buy.",
                             recommendation="Add a clearly valuable product in the entry tier (a small permanent perk or starter bundle)."))
        if not any(r["repeatable"] for r in priced) and not any(r["type"] == "subscription" for r in rows):
            F.append(finding("NO_REPEAT_PURCHASE", "Medium", "monetization_value", "Nothing can be bought more than once",
                             "Every product is a one-time purchase, so revenue per payer is capped at the catalog total (%s Robux)."
                             % num.fmt(sum(r["price_robux"] for r in priced)),
                             recommendation="Consider a fairly priced repeatable (cosmetic rotation, consumable convenience, subscription) that does not gate progression."))
        if not tiers["premium"] and len(priced) >= 4:
            F.append(finding("NO_PREMIUM_TIER", "Low", "monetization_value", "No premium-tier product",
                             "Nothing at or above %d Robux for players who want to spend more." % T["premium_price_min_robux"]))

    # currency packs: value must not fall as packs get bigger
    packs = {}
    for p in prods:
        if p.get("price_robux") and p.get("grants") and p.get("category") == "currency_pack":
            for g in p["grants"]:
                if "amount" in g:
                    amt = num.to_float(num.parse(g["amount"])) if not isinstance(g["amount"], dict) else None
                    if amt:
                        packs.setdefault((g["currency"], "amount"), []).append((p["price_robux"], amt, p["id"]))
                elif "minutes_of_income" in g:
                    packs.setdefault((g["currency"], "minutes"), []).append((p["price_robux"], float(g["minutes_of_income"]), p["id"]))
    pack_rows = []
    for (cur, unit), lst in packs.items():
        lst.sort()
        base = lst[0][1] / lst[0][0]
        prev = None
        for price, amt, pid in lst:
            per = amt / price
            pack_rows.append({"product": pid, "currency": cur, "unit": unit, "price_robux": price, "amount": amt,
                              "per_robux": per, "bonus_vs_smallest": per / base - 1.0})
            if prev is not None and per < prev[0] * 0.999:
                F.append(finding("PACK_VALUE_INVERTED", "Medium", "monetization_value",
                                 "%s gives less %s per Robux than the smaller %s" % (pid, cur, prev[1]),
                                 "%.4g per Robux versus %.4g. Buying the bigger pack is a worse deal, which punishes the players who spend most."
                                 % (per, prev[0]), evidence={"per_robux": per, "smaller_per_robux": prev[0]}, location="catalog:products.%s" % pid))
            prev = (per, pid) if prev is None or per >= prev[0] else prev

    # bundles
    bundle_rows = []
    for p in prods:
        parts = [by_id[b] for b in p.get("bundle_of", []) or [] if b in by_id]
        if not parts or p.get("price_robux") is None:
            continue
        total = sum(x.get("price_robux") or 0 for x in parts)
        disc = 1.0 - p["price_robux"] / total if total else None
        bundle_rows.append({"bundle": p["id"], "price_robux": p["price_robux"], "parts_total": total, "discount": disc})
        if total and p["price_robux"] >= total:
            F.append(finding("BUNDLE_NO_SAVING", "High", "monetization_value",
                             "%s costs %s Robux but its parts cost %s" % (p["id"], num.fmt(p["price_robux"]), num.fmt(total)),
                             "A bundle that saves nothing is misleading when presented as a deal.", location=_ploc(p)))
        elif disc is not None and disc > 0.75:
            F.append(finding("BUNDLE_CANNIBALIZES", "Low", "monetization_value",
                             "%s is %.0f%% cheaper than its parts" % (p["id"], 100 * disc),
                             "Nobody will buy the parts separately; check that is intended.", location=_ploc(p)))

    # overlap and stacking
    stacks, groups = {}, {}
    for p in prods:
        for e in p.get("effects", []) or []:
            v = _effect_value(e)
            if e.get("stat") in ("income_mult", "power_mult", "luck_mult") and v:
                key = (e["stat"], e.get("target", "*"))
                stacks.setdefault(key, []).append((p["id"], v, e.get("group")))
    stack_rows = []
    for (stat, target), lst in stacks.items():
        total, grp = 1.0, {}
        for pid, v, g in lst:
            if g:
                grp[g] = grp.get(g, 0.0) + (v - 1.0)
            else:
                total *= v
        for g in grp.values():
            total *= 1.0 + g
        stack_rows.append({"stat": stat, "target": target, "products": [x[0] for x in lst], "combined_multiplier": total})
        if len(lst) >= 2 and stat == "income_mult" and total > T.get("paid_speedup_max", 4.0):
            F.append(finding("PAID_MULTIPLIER_STACKING", "High" if total > 3 * T["paid_speedup_max"] else "Medium", "monetization_value",
                             "Paid %s multipliers stack to %.1fx" % (target, total),
                             "%s together multiply %s income %.1fx. Free progression has to be tuned for either the payer or the non-payer; a gap this wide makes one of them miserable."
                             % (", ".join(x[0] for x in lst), target, total), evidence={"products": [x[0] for x in lst], "combined": total},
                             recommendation="Put paid multipliers in one additive group or cap the combined paid multiplier."))
    sig = {}
    for p in prods:
        if p.get("repeatable") or not p.get("effects") or p.get("price_robux") is None:
            continue
        key = str(sorted((e.get("stat"), e.get("target", "*"), str(e.get("value")), e.get("group")) for e in p["effects"]))
        key += str(sorted(p.get("unlocks", []) or []))
        sig.setdefault(key, []).append(p)
    for lst in sig.values():
        if len(lst) >= 2:
            lst.sort(key=lambda p: p["price_robux"])
            if lst[-1]["price_robux"] > lst[0]["price_robux"]:
                F.append(finding("PRODUCT_CANNIBALIZED", "Medium", "monetization_value",
                                 "%s and %s give the same benefit at different prices" % (lst[0]["id"], lst[-1]["id"]),
                                 "%s Robux versus %s Robux for identical effects. The dearer one will not sell, or buyers of it were overcharged."
                                 % (num.fmt(lst[0]["price_robux"]), num.fmt(lst[-1]["price_robux"])), location=_ploc(lst[-1])))
    mults = []
    for p in prods:
        if p.get("price_robux") and not p.get("duration_minutes"):
            for e in p.get("effects", []) or []:
                v = _effect_value(e)
                if e.get("stat") == "income_mult" and v and v > 1:
                    mults.append((p["price_robux"] / math.log2(v), p["id"]))
    if len(mults) >= 2:
        lo, hi = min(mults), max(mults)
        if hi[0] / lo[0] > 3.0:
            F.append(finding("PRICE_INCONSISTENT", "Low", "monetization_value",
                             "Price per doubling of income ranges %.0f-%.0f Robux" % (lo[0], hi[0]),
                             "%s is %.1fx more expensive per unit of benefit than %s." % (hi[1], hi[0] / lo[0], lo[1]),
                             evidence={"cheapest": lo[1], "dearest": hi[1]}))
    return {"schema_version": "1.0", "kind": "pricing", "rates_as_of": rates.get("as_of"), "rate_warnings": rates.get("_warnings", []),
            "creator_share": share, "devex_usd_per_robux": dx, "price_source": src,
            "products": rows, "tiers": tiers, "currency_packs": pack_rows, "bundles": bundle_rows, "stacking": stack_rows,
            "note": "USD per sale = default price x creator share x DevEx rate. Regional pricing, refunds and holds lower the realised figure.",
            "findings": F}


def _run_with_products(eco, minutes, product_ids):
    arch = dict(REFERENCE_ARCHETYPE)
    arch["spending"] = {"assumption": "analysis: product owned from minute 0",
                        "rules": [{"product": pid, "at_minute": 0} for pid in product_ids]}
    sim = PlayerSim(eco, arch, random.Random(0), continuous_minutes=minutes, record=True, spending=True)
    return sim.run(), sim


def _rate_at(timeline, t):
    last = None
    for p in timeline:
        if p["t"] > t:
            break
        last = p
    return last


def monetization_analysis(profile, catalog, targets=None, minutes=600.0, rates=None, progression=None, mode=None):
    rates = rates or R.load_rates()
    T = targets_for(profile, targets)
    prods = all_products(profile, catalog)
    genre = profile["meta"].get("genre", "other")
    competitive = genre in COMPETITIVE_GENRES
    F = []
    out = {"schema_version": "1.0", "kind": "monetization", "genre": genre, "products": [], "findings": F,
           "reference_player": "efficiency 1.0, continuous play, payback-optimal", "horizon_minutes": minutes}
    if not prods:
        out["note"] = "No products in the profile or catalog."
        return out
    mode = mode or detect_number_mode(profile)
    num.set_mode(mode)
    eco = Economy(profile, catalog, use_events=False)
    base, base_sim = reference_run(eco, minutes=minutes)
    bm = base["milestones"]
    primary = eco.primary
    share, dx = R.creator_share(rates), R.devex_rate(rates)
    unlock_specs = {u["id"]: u for u in profile.get("unlocks", [])}
    cliffs = [f for f in (progression or {}).get("findings", []) if f["code"] in ("PROGRESSION_CLIFF", "EXCESSIVE_WAIT")]

    for p in prods:
        pid, loc = p["id"], _ploc(p)
        price = p.get("price_robux")
        row = {
            "id": pid, "name": p.get("name", pid), "type": p.get("type"), "category": p.get("category"),
            "description": p.get("description"), "target_segment": p.get("target_segment"),
            "price_robux": price, "purchase_frequency": p.get("purchase_frequency") or ("repeatable" if p.get("repeatable") else "once"),
            "gameplay_benefit": _benefit_text(p), "competitive_impact": p.get("competitive_impact"),
            "implementation_complexity": p.get("implementation_complexity"),
            "earned_robux_per_sale": price * share if price is not None else None,
            "usd_per_sale": price * share * dx if price is not None else None,
            "free_alternative": None, "progression_impact": None, "compliance": [],
        }
        missing = [k for k in ("description", "target_segment", "competitive_impact") if not p.get(k)]
        if missing:
            row["undocumented"] = missing
        has_effects = bool(p.get("effects")) or bool(p.get("unlocks")) or bool(p.get("bundle_of"))
        # ---- progression impact
        if has_effects and not p.get("repeatable"):
            res, sim = _run_with_products(eco, minutes, [pid])
            common = [k for k in bm if k in res["milestones"] and (k.startswith("unlock:") or k == "all_main_unlocks")
                      and bm[k][0] > 1.0 and k not in ["unlock:" + u for u in p.get("unlocks", []) or []]]
            speed = None
            if common:
                k = max(common, key=lambda k: bm[k][0])
                if res["milestones"][k][0] > 0:
                    speed = bm[k][0] / res["milestones"][k][0]
                    row["progression_impact"] = {"milestone": k, "free_minutes": bm[k][0], "paid_minutes": res["milestones"][k][0], "speedup": speed}
            lg = num.log10(sim.st.rate[primary]) - num.log10(base_sim.st.rate[primary])
            if math.isfinite(lg):
                row["income_ratio_at_horizon"] = 10 ** lg
            pw_b, pw_p = base_sim.power_index(), sim.power_index()
            if eco.has_power and pw_b > 0:
                row["power_ratio_at_horizon"] = pw_p / pw_b
            limit = T["paid_speedup_max"]
            if speed is not None and speed > limit:
                F.append(finding("PAY_TO_PROGRESS_STRONG", "High" if speed > 2 * limit else "Medium", "monetization_value",
                                 "%s makes progression %.1fx faster" % (pid, speed),
                                 "%s is reached in %s with it and %s without. Above about %.0fx, free players are effectively playing a different, slower game."
                                 % (row["progression_impact"]["milestone"], num.fmt_minutes(row["progression_impact"]["paid_minutes"]),
                                    num.fmt_minutes(row["progression_impact"]["free_minutes"]), limit),
                                 evidence=row["progression_impact"], location=loc, status="hypothetical",
                                 recommendation="Reduce the multiplier, or make the free pace good on its own and sell convenience/cosmetics instead."))
        # ---- currency packs in time terms
        pack = []
        for g in p.get("grants", []) or []:
            if "amount" in g and not isinstance(g["amount"], dict):
                amt = num.N(g["amount"])
                for t in (15.0, 60.0, 240.0, minutes):
                    if t > minutes:
                        continue
                    pt = _rate_at(base["timeline"], t)
                    if pt is None or g["currency"] != primary:
                        continue
                    rate = num.N(pt["rate"]) if pt["rate"] is not None else None
                    if rate and rate > 0:
                        pack.append({"at_minute": t, "currency": g["currency"], "minutes_of_income": num.to_float(amt / rate)})
            elif "minutes_of_income" in g:
                pack.append({"at_minute": None, "currency": g["currency"], "minutes_of_income": float(g["minutes_of_income"])})
        if pack:
            row["pack_value"] = pack
            fixed = [x for x in pack if x["at_minute"] is not None]
            if len(fixed) >= 2:
                early, late = fixed[0], fixed[-1]
                if late["minutes_of_income"] < T["pack_min_minutes_of_income"] and early["minutes_of_income"] > late["minutes_of_income"] * 5:
                    F.append(finding("PACK_VALUE_DECAYS", "Medium", "monetization_value",
                                     "%s is worth %s of play at minute %d but only %s by minute %d"
                                     % (pid, num.fmt_minutes(early["minutes_of_income"]), early["at_minute"], num.fmt_minutes(late["minutes_of_income"]), late["at_minute"]),
                                     "A fixed currency amount loses value as income grows, so the same price buys less and less for the players most likely to pay.",
                                     evidence={"values": fixed, "price_robux": price}, location=loc, status="hypothetical",
                                     recommendation="Scale packs with progress (grant N minutes of the player's current income) or sell tiered packs unlocked by stage."))
                if early["minutes_of_income"] > T["pack_max_hours_of_income"] * 60:
                    F.append(finding("PACK_SKIPS_PROGRESSION", "Medium", "monetization_value",
                                     "%s is worth %s of early play" % (pid, num.fmt_minutes(early["minutes_of_income"])),
                                     "Bought early, it skips more than %.0f hours of progression." % T["pack_max_hours_of_income"],
                                     evidence={"values": fixed}, location=loc, status="hypothetical"))
        # ---- free alternative
        fa = p.get("free_alternative") or {}
        targets_u = list(p.get("unlocks", []) or []) + ([fa["unlock"]] if fa.get("unlock") else [])
        alt = []
        for u in targets_u:
            spec = unlock_specs.get(u, {})
            t = bm.get("unlock:" + u, bm.get("upgrade:" + u, (None,)))[0]
            estimated = False
            if t is None and spec.get("optional") and spec.get("cost") is not None and spec.get("currency") in base_sim.st.rate:
                # optional items are bought on whim in the simulation; estimate the free route as time to earn the price
                r_c = base_sim.st.rate[spec["currency"]]
                if r_c > 0:
                    t = num.to_float(num.N(spec["cost"]) / r_c)
                    estimated = True
            if t is None and spec.get("cost") is not None and spec.get("currency") in base_sim.st.rate and not spec.get("paid_only"):
                # not reached in the horizon: project from the end-of-horizon balance and income
                r_c = base_sim.st.net[spec["currency"]]
                need = num.N(spec["cost"]) - base_sim.st.bal[spec["currency"]]
                if r_c > 0:
                    t = minutes + max(0.0, num.to_float(need / r_c))
                    estimated = True
            alt.append({"unlock": u, "free_minutes": t, "paid_only": bool(spec.get("paid_only")),
                        "competitive_power": spec.get("competitive_power"), "estimated": estimated})
            if spec.get("paid_only"):
                continue
            if t is None:
                F.append(finding("FREE_PATH_NOT_REACHED", "Medium", "monetization_value",
                                 "%s is not earned by free play within %s" % (u, num.fmt_minutes(minutes)),
                                 "%s sells it for %s Robux; the free route exists on paper but the reference player does not get there in the horizon."
                                 % (pid, num.fmt(price)), location=loc, status="hypothetical"))
            elif t > T["free_unlock_max_hours"] * 60:
                F.append(finding("FREE_PATH_TOO_LONG", "Medium", "monetization_value",
                                 "%s takes %s to earn free; %s sells it for %s Robux" % (u, num.fmt_minutes(t), pid, num.fmt(price)),
                                 "Target is at most %.0f hours for content that is also sold." % T["free_unlock_max_hours"],
                                 evidence={"free_minutes": t}, location=loc, status="hypothetical"))
        if fa.get("est_minutes") is not None and not alt:
            alt.append({"description": fa.get("description"), "free_minutes": fa["est_minutes"], "source": "stated in catalog"})
        row["free_alternative"] = alt or (fa.get("description") and [{"description": fa["description"]}]) or None

        # ---- competitive impact
        impact = p.get("competitive_impact")
        power_fx = [e for e in p.get("effects", []) or [] if e.get("stat") in ("power_add", "power_mult")]
        if impact == "direct" or power_fx:
            F.append(finding("PAY_TO_WIN_DIRECT", "Critical" if competitive else "High", "competitive_fairness",
                             "%s sells direct combat power" % pid,
                             "%s. In a skill-based game a paid stat advantage decides fights before they start; in other genres it matters wherever players compete (PvP zones, leaderboards)."
                             % (_benefit_text(p) or "Marked competitive_impact = direct"),
                             location=loc, recommendation="Sell cosmetics or sidegrades with equal power, or make the same power earnable in a short, stated time."))
        elif impact == "indirect":
            F.append(finding("PAY_TO_WIN_INDIRECT", "High" if competitive else "Low", "competitive_fairness",
                             "%s gives an indirect competitive advantage" % pid,
                             "Faster unlocks, extra loadouts or information advantages change match outcomes over time even without a stat boost.",
                             location=loc, status="potential"))
        for a in alt:
            if a.get("paid_only") and (a.get("competitive_power") or 0) > 0:
                free_best = max([u.get("competitive_power", 0) or 0 for u in profile.get("unlocks", []) if not u.get("paid_only")] or [0])
                if a["competitive_power"] > free_best:
                    F.append(finding("PAID_EXCLUSIVE_STRONGEST", "Critical" if competitive else "High", "competitive_fairness",
                                     "%s is paid-only and stronger than anything free" % a["unlock"],
                                     "Competitive power %s versus a best free option of %s. Free players cannot access the strongest option at any amount of play."
                                     % (a["competitive_power"], free_best), location=loc,
                                     recommendation="Add a free route to it or bring its power level in line with free options."))
                elif competitive:
                    F.append(finding("PAID_ONLY_GAMEPLAY", "Medium", "competitive_fairness",
                                     "%s is a paid-only gameplay option" % a["unlock"],
                                     "It is not stronger than free options on paper, but paid-only characters or weapons still create counterpick advantages.",
                                     location=loc, status="potential"))
        # ---- compliance
        if (p.get("random_item") or p.get("category") == "random_item") and not p.get("gacha"):
            row["compliance"].append("paid random item: odds disclosure and regional gating required")
            if not p.get("odds_disclosed"):
                F.append(finding("PAID_RANDOM_ODDS_UNDISCLOSED", "Critical", "monetization_value",
                                 "%s is a paid random item without disclosed odds" % pid,
                                 "Roblox requires numerical odds for every outcome to be shown before purchase. Re-check the current policy text.",
                                 location=loc, source=POLICY_RANDOM))
        if p.get("type") == "developer_product":
            row["compliance"].append("grant only inside ProcessReceipt, idempotent on PurchaseId")
        if p.get("type") == "gamepass":
            row["compliance"].append("check ownership on the server; regional pricing is on by default, do not hardcode the price in UI")
        if p.get("type") == "subscription":
            row["compliance"].append("check GetUserSubscriptionStatusAsync on the server; benefits end when the subscription lapses")
        out["products"].append(row)

    # ---- roster paywall (competitive)
    roster = [u for u in profile.get("unlocks", []) if u.get("kind") in ("character", "weapon") and not u.get("optional")]
    named = {a for p in prods for a in (p.get("unlocks") or [])}
    free_best = max([u.get("competitive_power", 0) or 0 for u in profile.get("unlocks", []) if not u.get("paid_only")] or [0])
    for u in profile.get("unlocks", []):
        if u.get("paid_only") and u["id"] not in named and (u.get("competitive_power") or 0) > free_best:
            F.append(finding("PAID_EXCLUSIVE_STRONGEST", "Critical" if competitive else "High", "competitive_fairness",
                             "%s is paid-only and stronger than anything free" % u["id"],
                             "Competitive power %s versus a best free option of %s. No catalog product names it, so check how it is sold."
                             % (u["competitive_power"], free_best), location=u.get("source_ref") or "profile:unlocks.%s" % u["id"]))
    if roster:
        paid = [u["id"] for u in roster if u.get("paid_only")]
        times = {u["id"]: bm.get("unlock:" + u["id"], (None,))[0] for u in roster if not u.get("paid_only")}
        reached = [t for t in times.values() if t is not None]
        out["roster"] = {"total": len(roster), "paid_only": paid, "free_unlock_minutes": times,
                         "free_reached_in_horizon": len(reached),
                         "hours_to_full_free_roster": (max(reached) / 60.0) if reached and len(reached) == len(times) else None}
        if competitive and len(paid) / len(roster) > 0.3:
            F.append(finding("ROSTER_PAYWALL", "High", "competitive_fairness",
                             "%d of %d gameplay options are paid-only" % (len(paid), len(roster)),
                             "Free players choose from %d options while payers choose from %d, which hands payers counterpick coverage."
                             % (len(roster) - len(paid), len(roster)), evidence={"paid_only": paid}))
        free_n = len(roster) - len(paid)
        if competitive and free_n and len(reached) < min(3, free_n):
            F.append(finding("FREE_ROSTER_TOO_SLOW", "Medium", "competitive_fairness",
                             "Only %d free gameplay options are reached in %s" % (len(reached), num.fmt_minutes(minutes)),
                             "New free players need a few viable choices early to compete on skill.", status="hypothetical"))
    # ---- monetised friction
    skip_products = [p["id"] for p in prods if p.get("category") in ("currency_pack", "boost", "multiplier") and p.get("price_robux")]
    if cliffs and skip_products:
        worst = max(cliffs, key=lambda f: f["evidence"].get("wait_minutes", 0))
        F.append(finding("MONETIZED_FRICTION", "Medium", "monetization_value",
                         "A %s free-progression wait sits next to products that skip it" % num.fmt_minutes(worst["evidence"].get("wait_minutes")),
                         "The cliff at %s of play (%s) is where %s become attractive. If the wait exists to sell the skip, that is deliberately frustrating free progression; fix the cliff first and let the products stand on their own value."
                         % (num.fmt_minutes(worst["evidence"].get("start_minute")), worst["evidence"].get("next"), ", ".join(skip_products[:4])),
                         evidence={"cliff": worst["evidence"], "products": skip_products}, status="potential", confidence="low"))
    out["rates_as_of"] = rates.get("as_of")
    out["rate_warnings"] = rates.get("_warnings", [])
    out["limitations"] = ["Matchmaking fairness cannot be evaluated from an economy profile.",
                          "Progression impact uses the reference player; real payers differ in skill and playtime.",
                          "Revenue per sale ignores regional pricing, refunds and escrow holds."]
    return out


def _benefit_text(p):
    bits = []
    for e in p.get("effects", []) or []:
        v = _effect_value(e)
        if v is None:
            continue
        stat = e.get("stat", "")
        tgt = e.get("target", "*")
        bits.append(("x%.3g %s" if stat.endswith("_mult") else "+%.3g %s") % (v, stat.replace("_mult", "").replace("_add", ""))
                    + ("" if tgt == "*" else " (%s)" % tgt))
    for g in p.get("grants", []) or []:
        if "minutes_of_income" in g:
            bits.append("%s minutes of %s income" % (num.fmt(g["minutes_of_income"]), g["currency"]))
        elif "amount" in g and not isinstance(g["amount"], dict):
            bits.append("%s %s" % (num.fmt(g["amount"]), g["currency"]))
    if p.get("unlocks"):
        bits.append("unlocks " + ", ".join(p["unlocks"]))
    if p.get("duration_minutes"):
        bits.append("for %s" % num.fmt_minutes(p["duration_minutes"]))
    if p.get("bundle_of"):
        bits.append("bundle of " + ", ".join(p["bundle_of"]))
    return "; ".join(bits)


def compare_spending(profile, catalog, players, n_players=400, days=30, seed=1, workers=1, archetype_ids=None):
    """Run every spending archetype twice with identical seeds, spending on and off."""
    from .runner import simulate_population
    payers = [a for a in players["archetypes"] if (a.get("spending") or {}).get("rules")
              and (not archetype_ids or a["id"] in archetype_ids)]
    if not payers:
        return {"kind": "spending_comparison", "archetypes": {}, "note": "No archetype has spending rules."}
    sub = {"schema_version": "1.0", "archetypes": payers}
    on = simulate_population(profile, catalog, sub, n_players, days, seed, workers, spending=True)
    off = simulate_population(profile, catalog, sub, n_players, days, seed, workers, spending=False)
    out = {"kind": "spending_comparison", "config": on["config"], "archetypes": {},
           "note": "Same players, same seeds; only the configured Robux purchases differ. Spending rules are assumptions."}
    for a in payers:
        ga, gb = on["archetypes"][a["id"]], off["archetypes"][a["id"]]
        rows = []
        for k, m in gb.get("milestones", {}).items():
            if not (k.startswith("unlock:") or k.startswith("prestige:") or k in ("all_main_unlocks", "collection_complete")):
                continue
            mp = ga.get("milestones", {}).get(k)
            fm, pm = m["play_minutes"]["p50"], mp["play_minutes"]["p50"] if mp else None
            rows.append({"milestone": k, "free_p50_minutes": fm, "paid_p50_minutes": pm,
                         "free_reached": m["reached_share"], "paid_reached": mp["reached_share"] if mp else 0.0,
                         "speedup": (fm / pm) if (fm and pm) else None})
        rows.sort(key=lambda r: r["free_p50_minutes"] or 0)
        speedups = [r["speedup"] for r in rows if r["speedup"]]
        out["archetypes"][a["id"]] = {
            "assumption": a["spending"].get("assumption"), "n": ga["n"],
            "robux_spent_p50": ga["robux"]["p50"], "robux_spent_mean": ga["robux"]["mean"],
            "milestones": rows, "median_speedup": stats.median(speedups) if speedups else None,
            "max_speedup": max(speedups) if speedups else None,
        }
    return out
