"""Collectible / rarity analysis: odds validity, acquisition time, duplicates,
completion time, dominance and paid-random-item compliance flags."""
from __future__ import annotations

import math
import random

from . import num, stats
from .findings import finding
from .profile import targets_for


def expected_completion(probs, steps=6000):
    """E[rolls to collect every item] for independent rolls with probabilities
    `probs` (sum <= 1), via  E = integral_0^inf (1 - prod(1 - exp(-p_i t))) dt.
    Exact for the Poissonised process, which matches the discrete one to within
    a fraction of a roll."""
    ps = [p for p in probs if p > 0]
    if not ps or len(ps) < len(probs):
        return math.inf
    pmin = min(ps)
    upper = (math.log(len(ps)) + 40.0) / pmin
    # integrate on a geometric grid so both fast and slow items are resolved
    t_prev, total = 0.0, 0.0
    f_prev = 1.0
    lo = 1e-3 / max(ps)
    ratio = (upper / lo) ** (1.0 / steps)
    t = lo
    for _ in range(steps + 1):
        prod = 1.0
        for p in ps:
            prod *= -math.expm1(-p * t)
        f = 1.0 - prod
        total += 0.5 * (f + f_prev) * (t - t_prev)
        t_prev, f_prev = t, f
        t *= ratio
    return total


def sample_completion(probs, rng, trials=2000):
    """Sampled rolls-to-complete using max of exponentials (Poissonisation)."""
    out = []
    for _ in range(trials):
        m = 0.0
        for p in probs:
            v = -math.log(1.0 - rng.random()) / p
            if v > m:
                m = v
        out.append(m)
    return out


def simulate_completion_with_pity(pool, ranks, pity_threshold, pity_rank, rng, trials=300, cap=500000):
    ids = [i for i, _ in pool]
    ps = [p for _, p in pool]
    cum = []
    acc = 0.0
    for p in ps:
        acc += p
        cum.append(acc)
    hi = [(i, p) for (i, p) in pool if ranks[i] >= pity_rank]
    hi_tot = sum(p for _, p in hi) or 1.0
    res = []
    for _ in range(trials):
        have, n, since = set(), 0, 0
        while len(have) < len(ids) and n < cap:
            n += 1
            if since + 1 >= pity_threshold and hi:
                x, a, pick = rng.random() * hi_tot, 0.0, hi[-1][0]
                for i, p in hi:
                    a += p
                    if x < a:
                        pick = i
                        break
            else:
                x = rng.random() * acc
                pick = ids[-1]
                for k, c in enumerate(cum):
                    if x < c:
                        pick = ids[k]
                        break
            since = 0 if ranks[pick] >= pity_rank else since + 1
            have.add(pick)
        res.append(float(n))
    return res


def analyze_collection(profile, catalog=None, targets=None, seed=1, trials=2000, income_per_minute=None):
    T = targets_for(profile, targets)
    col = profile.get("collectibles") or {}
    F = []
    items = {i["id"]: i for i in col.get("items", [])}
    rarities = col.get("rarities") or sorted({i["rarity"] for i in items.values()})
    rank = {r: k for k, r in enumerate(rarities)}
    inv = col.get("inventory") or {}
    dup = col.get("duplicates") or {"mode": "keep"}
    trading = (profile.get("trading") or {}).get("enabled", False)
    rng = random.Random(seed)
    income = {k: num.to_float(num.N(v)) for k, v in (income_per_minute or {}).items()}
    out = {"schema_version": "1.0", "kind": "collection", "rarities": rarities, "gachas": [], "findings": F,
           "inventory": inv, "duplicates": dup}
    if not col.get("gachas") and not items:
        out["note"] = "The profile has no collectibles."
        return out

    products = list(profile.get("products", [])) + list((catalog or {}).get("products", []))
    paid_by_product = {p.get("gacha") for p in products if p.get("gacha")}
    gachas = sorted(col.get("gachas", []), key=lambda g: num.to_float(num.parse(g.get("cost", 0) or 0)))
    best_prev = None
    for g in gachas:
        loc = g.get("source_ref") or "profile:collectibles.gachas.%s" % g["id"]
        uses_prob = any("probability" in e for e in g["pool"])
        raw = [(e["item"], float(e.get("probability", e.get("weight", 0)) or 0)) for e in g["pool"]]
        total = sum(w for _, w in raw)
        row = {"id": g["id"], "currency": g.get("currency"), "cost": g.get("cost"),
               "paid": bool(g.get("robux_priced") or g["id"] in paid_by_product), "declared_total": total,
               "uses_probabilities": uses_prob}
        bad = False
        if any(w < 0 for _, w in raw):
            bad = True
            F.append(finding("RARITY_NEGATIVE_WEIGHT", "Critical", "collection_depth", "%s has a negative drop weight" % g["id"],
                             "Negative weights make the roll table undefined.", location=loc))
        if total <= 0:
            bad = True
            F.append(finding("RARITY_EMPTY_POOL", "Critical", "collection_depth", "%s has no obtainable items" % g["id"],
                             "All weights are zero.", location=loc))
        if uses_prob and abs(total - 1.0) > 1e-6 and total > 0:
            F.append(finding("RARITY_ODDS_DO_NOT_SUM", "High", "collection_depth",
                             "%s odds total %.4g%%, not 100%%" % (g["id"], 100 * total),
                             "The listed probabilities do not sum to 1. Either the table is wrong or the real odds differ from the stated ones "
                             "(the engine normalises them, so each item is actually %.3gx its stated chance). Disclosed odds must total 100%%."
                             % (1.0 / total), evidence={"sum": total}, location=loc,
                             recommendation="Fix the table so stated and actual odds agree."))
        if not uses_prob and total > 0 and total != 100 and abs(total - 100) <= 15 and all(w >= 1 or w == 0 for _, w in raw):
            F.append(finding("RARITY_ODDS_DO_NOT_SUM", "Medium", "collection_depth",
                             "%s chances total %.4g, not 100" % (g["id"], total),
                             "The weights look like percentages but do not add up to 100. Rolls are normalised, so every real chance is %.3gx the configured number; any odds shown to players from this table would be wrong."
                             % (100.0 / total), evidence={"sum": total}, location=loc, confidence="medium",
                             recommendation="Make the table total 100, or display odds computed from the normalised weights."))
        seen = set()
        for iid, w in raw:
            if iid in seen:
                F.append(finding("RARITY_DUPLICATE_ENTRY", "Medium", "collection_depth", "%s lists %s more than once" % (g["id"], iid),
                                 "Duplicate pool entries make the effective odds differ from the listed ones.", location=loc))
            seen.add(iid)
            if w == 0:
                F.append(finding("RARITY_UNOBTAINABLE", "Medium", "collection_depth", "%s can never drop from %s" % (iid, g["id"]),
                                 "Its weight is zero, so a collection that includes it cannot be completed.", location=loc))
        if bad:
            out["gachas"].append(row)
            continue
        merged = {}
        for iid, w in raw:
            if w > 0:
                merged[iid] = merged.get(iid, 0.0) + w / total
        pool = sorted(merged.items(), key=lambda kv: kv[1], reverse=True)
        cost = num.to_float(num.parse(g["cost"])) if g.get("cost") is not None else None
        inc = income.get(g.get("currency")) if g.get("currency") else None
        rows = []
        by_r = {}
        for iid, p in pool:
            it = items.get(iid, {})
            r = it.get("rarity")
            by_r.setdefault(r, []).append(p)
            rows.append({
                "item": iid, "rarity": r, "value": it.get("value"), "probability": p,
                "expected_rolls": 1.0 / p,
                "rolls_for_50pct": math.log(0.5) / math.log1p(-p) if p < 1 else 1.0,
                "rolls_for_90pct": math.log(0.1) / math.log1p(-p) if p < 1 else 1.0,
                "expected_cost": (cost / p) if cost is not None else None,
                "expected_minutes": (cost / p / inc) if (cost is not None and inc) else None,
            })
        row["items"] = rows
        row["rarity_totals"] = {r: sum(v) for r, v in by_r.items()}
        ps = [p for _, p in pool]
        pity = g.get("pity")
        if pity:
            ranks = {iid: rank.get(items.get(iid, {}).get("rarity"), 0) for iid, _ in pool}
            samples = simulate_completion_with_pity(pool, ranks, pity["threshold"], rank.get(pity["rarity"], 0), rng,
                                                    trials=min(trials, 300))
            e_rolls = sum(samples) / len(samples)
            row["completion_method"] = "direct simulation with pity (%d trials)" % len(samples)
        else:
            e_rolls = expected_completion(ps)
            samples = sample_completion(ps, rng, trials)
            row["completion_method"] = "analytic expectation + %d sampled trials" % trials
        s = stats.summarize(samples)
        row["completion_rolls"] = {"expected": e_rolls, "p10": s["p10"], "p25": s["p25"], "p50": s["p50"], "p75": s["p75"], "p90": s["p90"]}
        row["duplicate_share_at_completion"] = 1.0 - len(ps) / e_rolls if e_rolls > 0 and math.isfinite(e_rolls) else None
        row["distinct_after"] = {str(n): sum(1 - (1 - p) ** n for p in ps) for n in (10, 50, 100, 500, 1000)}
        row["supply_per_1000_rolls"] = {r: 1000 * v for r, v in row["rarity_totals"].items()}
        if cost is not None:
            row["completion_cost"] = e_rolls * cost
            if inc:
                row["minutes_per_roll"] = cost / inc
                row["completion_hours_at_reference_income"] = e_rolls * cost / inc / 60.0
                if row["completion_hours_at_reference_income"] > T["collection_completion_max_hours"]:
                    F.append(finding("COLLECTION_TOO_LONG", "Medium", "collection_depth",
                                     "Completing %s takes about %.0f hours of income" % (g["id"], row["completion_hours_at_reference_income"]),
                                     "%.0f expected rolls at %s each, against a %.0f hour target. %.0f%% of those rolls are duplicates."
                                     % (e_rolls, num.fmt(cost), T["collection_completion_max_hours"], 100 * (row["duplicate_share_at_completion"] or 0)),
                                     evidence={"expected_rolls": e_rolls, "hours": row["completion_hours_at_reference_income"]},
                                     location=loc, status="hypothetical",
                                     recommendation="Add duplicate protection or a pity/deterministic path for the rarest items."))
        # ordering checks
        ordered = [r for r in rarities if r in by_r]
        means = [sum(by_r[r]) / len(by_r[r]) for r in ordered]
        for a in range(len(ordered) - 1):
            if means[a + 1] > means[a] * 1.0001:
                F.append(finding("RARITY_ORDER_INVERTED", "Medium", "collection_depth",
                                 "In %s a '%s' item is more likely than a '%s' item" % (g["id"], ordered[a + 1], ordered[a]),
                                 "Per-item chance %.4g%% for %s vs %.4g%% for %s. The rarity label no longer describes scarcity."
                                 % (100 * means[a + 1], ordered[a + 1], 100 * means[a], ordered[a]), location=loc))
        vals = {}
        for r_ in rows:
            if r_["value"] is not None:
                vals.setdefault(r_["rarity"], []).append(r_["value"])
        vr = [r for r in rarities if r in vals]
        for a in range(len(vr) - 1):
            if max(vals[vr[a + 1]]) < max(vals[vr[a]]):
                F.append(finding("RARITY_VALUE_INVERTED", "Medium", "collection_depth",
                                 "In %s the best '%s' item is weaker than the best '%s' item" % (g["id"], vr[a + 1], vr[a]),
                                 "Rarer should not mean worse: %s vs %s." % (max(vals[vr[a + 1]]), max(vals[vr[a]])), location=loc))
        allv = sorted({r_["value"] for r_ in rows if r_["value"]}, reverse=True)
        if len(allv) >= 2 and allv[1] > 0 and allv[0] / allv[1] >= T["item_dominance_ratio"]:
            F.append(finding("ITEM_DOMINATES", "Medium", "collection_depth",
                             "One item in %s is %.0fx stronger than the next best" % (g["id"], allv[0] / allv[1]),
                             "Every other item in the pool becomes irrelevant once it is owned.",
                             evidence={"best": allv[0], "second": allv[1]}, location=loc))
        if allv and best_prev is not None:
            commons = [r_["value"] for r_ in rows if r_["value"] is not None and r_["probability"] >= 0.2]
            if commons and min(commons) >= best_prev[1] and best_prev[1] > 0:
                F.append(finding("COLLECTION_INVALIDATED", "Medium", "collection_depth",
                                 "The most common %s item beats the best item from %s" % (g["id"], best_prev[0]),
                                 "Common drops (value %s) are at least as strong as the previous pool's rarest (%s), so the earlier collection loses all gameplay value on the first roll."
                                 % (min(commons), best_prev[1]), location=loc,
                                 recommendation="Overlap the value ranges so earlier rares stay useful for a while."))
        if allv:
            best_prev = (g["id"], allv[0]) if (best_prev is None or allv[0] > best_prev[1]) else best_prev
        pmin = min(ps)
        if pmin < T["gacha_min_probability_without_pity"] and not pity:
            F.append(finding("RARE_WITHOUT_PITY", "Medium" if row["paid"] else "Low", "collection_depth",
                             "%s has a %.4g%% item and no pity" % (g["id"], 100 * pmin),
                             "Expected %.0f rolls; one player in ten needs more than %.0f. There is no guaranteed path."
                             % (1 / pmin, math.log(0.1) / math.log1p(-pmin)), evidence={"probability": pmin}, location=loc,
                             recommendation="Add a pity counter, a duplicate-to-token exchange, or a direct purchase alternative."))
        # compliance
        if row["paid"]:
            if not g.get("odds_disclosed"):
                recorded = g.get("odds_disclosed") is False
                F.append(finding("PAID_RANDOM_ODDS_UNDISCLOSED", "Critical" if recorded else "High", "monetization_value",
                                 ("%s is a paid random item without disclosed odds" if recorded
                                  else "%s is a paid random item and the profile does not record that odds are disclosed") % g["id"],
                                 "Roblox policy requires the numerical odds of every outcome to be shown before purchase for random items bought with Robux, directly or through a paid currency or key. Re-check the current policy text before shipping.",
                                 location=loc, source="https://create.roblox.com/docs/production/monetization/paid-random-items",
                                 status="confirmed" if recorded else "potential",
                                 recommendation="Show a full odds table (totalling 100%) before the purchase prompt, then set odds_disclosed in the profile."))
            if not g.get("region_gated"):
                F.append(finding("PAID_RANDOM_NOT_REGION_GATED", "High", "monetization_value",
                                 "%s does not check paid-random-item restrictions" % g["id"],
                                 "Paid random items must be disabled or replaced for players where PolicyService:GetPolicyInfoForPlayerAsync reports ArePaidRandomItemsRestricted.",
                                 location=loc, confidence="medium", status="potential",
                                 source="https://create.roblox.com/docs/production/monetization/paid-random-items"))
            if trading and not (profile.get("trading") or {}).get("paid_item_trading_gated"):
                F.append(finding("PAID_ITEM_TRADING_NOT_GATED", "Medium", "monetization_value",
                                 "Paid random outcomes from %s can be traded without a policy check" % g["id"],
                                 "Check IsPaidItemTradingAllowed before letting a player trade paid items or their outcomes.",
                                 location=loc, status="potential",
                                 source="https://create.roblox.com/docs/production/monetization/paid-random-items"))
        if dup.get("mode") == "convert" and cost is not None and dup.get("convert_currency") == g.get("currency"):
            refund = sum(p * num.to_float(num.parse((dup.get("convert_amount") or {}).get(items.get(i, {}).get("rarity"), 0))) for i, p in pool)
            row["expected_refund_when_complete"] = refund
            if refund >= cost:
                F.append(finding("DUPLICATE_CONVERT_LOOP", "Critical", "exploit_resistance",
                                 "Rolling %s with a full collection returns more than it costs" % g["id"],
                                 "Expected duplicate refund %s per roll against a %s price: an unlimited currency generator." % (num.fmt(refund), num.fmt(cost)),
                                 evidence={"refund": refund, "cost": cost}, location="profile:collectibles.duplicates"))
        out["gachas"].append(row)

    cap = inv.get("capacity")
    if cap is not None and len(items) > cap:
        F.append(finding("INVENTORY_BELOW_COLLECTION", "Low", "collection_depth",
                         "Inventory holds %d but there are %d distinct items" % (cap, len(items)),
                         "A complete collection cannot be held at once.", location="profile:collectibles.inventory"))
    if dup.get("mode", "keep") == "keep" and not trading and out["gachas"]:
        shares = [g.get("duplicate_share_at_completion") for g in out["gachas"] if g.get("duplicate_share_at_completion")]
        if shares and max(shares) > 0.5:
            F.append(finding("DUPLICATES_USELESS", "Low", "collection_depth",
                             "Up to %.0f%% of rolls are duplicates with no use" % (100 * max(shares)),
                             "Duplicates are kept but cannot be traded, merged or converted; beyond filling equip slots they do nothing.", location="profile:collectibles.duplicates",
                             recommendation="Give duplicates a use (merge tiers, convert to a token) so late rolls still feel rewarding."))
    pooled = {e["item"] for g in col.get("gachas", []) for e in g["pool"]}
    orphans = [i for i in items if i not in pooled]
    if orphans:
        out["items_outside_pools"] = orphans
    return out
