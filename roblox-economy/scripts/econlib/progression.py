"""Deterministic progression analysis on a reference player.

The reference player has efficiency 1.0, plays one continuous session and always
takes the best-payback purchase. That isolates the economy's own pacing from
player behaviour; player_simulator.py adds the behavioural spread on top.
"""
from __future__ import annotations

import math

from . import num, stats
from .curves import classify_growth
from .engine import Economy, reference_run
from .findings import finding
from .profile import detect_number_mode, targets_for

PHASES = ((0, 15, "0-15 min"), (15, 60, "15-60 min"), (60, 240, "1-4 h"), (240, 960, "4-16 h"), (960, math.inf, "16 h+"))


def _fm(m):
    return num.fmt_minutes(m)


def _downsample(points, limit=600):
    if len(points) <= limit:
        return points
    step = len(points) / float(limit)
    out = [points[int(i * step)] for i in range(limit)]
    if out[-1] is not points[-1]:
        out.append(points[-1])
    return out


def curve_report(eco, max_levels=30):
    rows = []
    for it in eco.items.values():
        if it.kind not in ("upgrade", "prestige") or it.cost is None:
            continue
        n = min(it.max_level or max_levels, max_levels)
        if n < 2:
            continue
        costs = [it.cost.at(i) for i in range(n)]
        label, detail = classify_growth(costs) if n >= 4 else ("short", {})
        row = {"id": it.id, "kind": it.kind, "currency": it.currency, "cost_curve": it.cost.describe(),
               "cost_shape": label, "cost_first": num.out(costs[0]), "cost_last_sampled": num.out(costs[-1]),
               "levels_sampled": n, "max_level": it.max_level,
               "total_cost_sampled": num.out(it.cost.total(0, n))}
        if "ratio" in detail:
            row["cost_growth_per_level"] = detail["ratio"]
        effs = []
        for e in it.effects:
            vals = [e.curve.at(i) for i in range(1, n + 1)]
            lab, det = classify_growth(vals) if n >= 4 else ("short", {})
            effs.append({"stat": e.stat, "target": e.target, "curve": e.curve.describe(), "shape": lab,
                         "at_1": num.out(vals[0]), "at_last_sampled": num.out(vals[-1]),
                         "growth_per_level": det.get("ratio")})
        row["effects"] = effs
        rows.append(row)
    return rows


def _complementarity(eco):
    out = []
    ups = [it for it in eco.items.values() if it.kind == "upgrade"]
    for i, a in enumerate(ups):
        for b in ups[i + 1:]:
            shared = [s.id for s in a.affects if s in b.affects]
            if not shared:
                continue
            ea = [e for e in a.effects if e.stat in ("income_mult", "income_add")]
            eb = [e for e in b.effects if e.stat in ("income_mult", "income_add")]
            if not ea or not eb:
                continue
            same_group = any(x.stat == "income_mult" and y.stat == "income_mult" and x.group and x.group == y.group
                             for x in ea for y in eb)
            both_add = all(x.stat == "income_add" for x in ea) and all(y.stat == "income_add" for y in eb)
            rel = "additive (diminishing together)" if (same_group or both_add) else "complementary (multiply each other)"
            out.append({"a": a.id, "b": b.id, "sources": shared, "relationship": rel})
    return out


def analyze_progression(profile, catalog=None, minutes=600.0, targets=None, mode=None, check_paths=True):
    T = targets_for(profile, targets)
    mode = mode or detect_number_mode(profile)
    num.set_mode(mode)
    eco = Economy(profile, catalog, use_events=False)
    res, sim = reference_run(eco, minutes=minutes, max_steps=25000)
    F = []
    ms = res["milestones"]
    decisions = res["decisions"]
    buys = [d for d in decisions if d["kind"] != "sink"]
    horizon = minutes

    def mt(key):
        return ms[key][0] if key in ms else None

    # ---------------------------------------------------------- onboarding
    fr, fp = mt("first_reward"), mt("first_purchase")
    if fr is None:
        F.append(finding("ONBOARD_NO_REWARD", "Critical", "onboarding_reward_speed", "No income at the start of the game",
                         "A new player has no currency source available, so nothing can ever be earned.",
                         recommendation="Give at least one source no requirements."))
    elif fr > T["first_reward_max_minutes"]:
        F.append(finding("ONBOARD_SLOW_FIRST_REWARD", "Medium", "onboarding_reward_speed", "First reward arrives late",
                         "The first unit of currency takes %s; target is under %s." % (_fm(fr), _fm(T["first_reward_max_minutes"])),
                         evidence={"minutes": fr, "target": T["first_reward_max_minutes"]}))
    if fp is None and eco.buyables:
        F.append(finding("ONBOARD_NO_PURCHASE", "Critical", "onboarding_reward_speed",
                         "Nothing is purchased within the %s horizon" % _fm(horizon),
                         "The reference player never affords a single upgrade or unlock.",
                         evidence={"horizon_minutes": horizon}))
    elif fp is not None and fp > T["first_purchase_max_minutes"]:
        ratio = fp / max(T["first_purchase_max_minutes"], 1e-9)
        first = buys[0] if buys else {}
        F.append(finding("ONBOARD_SLOW_FIRST_PURCHASE", "High" if ratio >= 3 else "Medium", "onboarding_reward_speed",
                         "First purchase takes %s" % _fm(fp),
                         "The first purchase (%s, %s %s) lands at %s of play; target is %s. New players judge a game in the first minutes."
                         % (first.get("id"), num.fmt(first.get("cost")), first.get("currency"), _fm(fp), _fm(T["first_purchase_max_minutes"])),
                         evidence={"minutes": fp, "target": T["first_purchase_max_minutes"], "item": first.get("id")},
                         location=_loc(eco, first.get("id")),
                         recommendation="Lower the first price or raise the starting income so the first purchase lands inside the target."))
    early = sum(1 for d in buys if d["t"] <= 15.0)
    if buys and horizon >= 15 and early < T["purchases_first_15_min"]:
        F.append(finding("ONBOARD_FEW_EARLY_PURCHASES", "Medium", "reward_satisfaction",
                         "Only %d purchases in the first 15 minutes" % early,
                         "Target is at least %d. Early sessions need a fast cadence of visible rewards." % T["purchases_first_15_min"],
                         evidence={"purchases": early, "target": T["purchases_first_15_min"]}))
    main = sorted(eco.main_unlocks, key=lambda it: (it.order if it.order is not None else 1e9, num.log10(it.cost.at(0))))
    if main:
        t0 = min([mt("unlock:" + it.id) for it in main if mt("unlock:" + it.id) is not None] or [None], key=lambda v: v if v is not None else math.inf)
        if t0 is not None and t0 > T["first_unlock_max_minutes"]:
            F.append(finding("ONBOARD_SLOW_FIRST_UNLOCK", "Medium", "onboarding_reward_speed",
                             "First area/stage unlock takes %s" % _fm(t0),
                             "Target is %s." % _fm(T["first_unlock_max_minutes"]),
                             evidence={"minutes": t0, "target": T["first_unlock_max_minutes"]}))

    # --------------------------------------------------------------- cliffs
    gaps = []
    prev_t = 0.0
    for d in buys:
        # forced wait = how long until *anything* was affordable; the optimiser may choose to save longer
        chosen = d["t"] - prev_t
        forced = min(chosen, d.get("min_wait", chosen))
        # a forced wait is attributed to the main-currency purchase the player was saving for
        nxt_id = d.get("blocked_on", d["id"]) if forced > 0 else d["id"]
        gaps.append({"start": prev_t, "gap": forced, "chosen_wait": chosen, "next": nxt_id,
                     "kind": eco.items[nxt_id].kind if nxt_id in eco.items else d["kind"],
                     "level": sim.st.lv.get(nxt_id, d["level"]) if nxt_id != d["id"] else d["level"]})
        prev_t = d["t"]
    pending = None
    if not res["truncated"]:
        nxt, wait, cost = sim.choose()
        if nxt is not None and math.isfinite(wait):
            forced = min(wait, sim._last[3]) if sim._forced_open else 0.0
            pending = {"start": prev_t, "gap": sim._forced_acc + forced, "chosen_wait": (horizon - prev_t) + wait,
                       "next": sim._last[4] or nxt.id, "kind": nxt.kind,
                       "level": sim.st.lv.get(nxt.id, 0) + 1, "pending": True}
            gaps.append(pending)
    cliffs = []
    for i, g in enumerate(gaps):
        allowed = max(T["max_wait_base_minutes"], T["max_wait_fraction_of_playtime"] * g["start"])
        prior = [x["gap"] for x in gaps[max(0, i - 8):i]]
        med = stats.median(prior) if prior else 0.0
        g["allowed"] = allowed
        if g["gap"] > allowed and g["gap"] >= T["cliff_min_minutes"]:
            is_cliff = g["gap"] >= T["cliff_ratio"] * max(med, 0.25)
            cliffs.append((g, is_cliff, med))
    cliffs.sort(key=lambda c: c[0]["gap"] / c[0]["allowed"], reverse=True)
    for g, is_cliff, med in cliffs[:6]:
        over = g["gap"] / g["allowed"]
        code = "PROGRESSION_CLIFF" if is_cliff else "EXCESSIVE_WAIT"
        sev = "High" if (over >= 3 and is_cliff) else "Medium" if (is_cliff or over >= 3) else "Low"
        F.append(finding(code, sev, "progression_clarity" if is_cliff else "reward_satisfaction",
                         "%s wait before %s at %s of play" % (_fm(g["gap"]), g["next"], _fm(g["start"])),
                         "After %s of play nothing at all is affordable for %s (the next purchase is %s level %d)%s; the allowed wait at that point is %s and the previous purchases were %s apart."
                         % (_fm(g["start"]), _fm(g["gap"]), g["next"], g["level"],
                            " (still waiting when the horizon ended)" if g.get("pending") else "", _fm(g["allowed"]), _fm(med)),
                         evidence={"start_minute": g["start"], "wait_minutes": g["gap"], "allowed_minutes": g["allowed"],
                                   "previous_median_gap": med, "next": g["next"],
                                   "main_unlocks_not_yet_reached": [it.id for it in eco.main_unlocks
                                                                    if ("unlock:" + it.id) not in ms or ms["unlock:" + it.id][0] > g["start"]][:6]},
                         location=_loc(eco, g["next"]),
                         recommendation="Lower the price of %s, add an intermediate purchase before it, or raise income in the preceding stage." % g["next"]))

    # ---------------------------------------------- dead ends / unreachable
    end_rate = sim.st.net
    if res["stalled"]:
        blocked = []
        for it in eco.buyables:
            if it.optional or it.kind in ("sink", "gacha"):
                continue
            if it.max_level is not None and sim.st.lv.get(it.id, 0) >= it.max_level:
                continue
            if it.max_level is None and it.kind != "unlock":
                continue
            blocked.append(it.id)
        F.append(finding("DEAD_END", "Critical", "long_term_progression", "Progression dead-ends at %s" % _fm(prev_t),
                         "Content remains (%s) but nothing is reachable: the requirements are unmet or the needed currency has no income." % ", ".join(blocked[:8]),
                         evidence={"last_purchase_minute": prev_t, "blocked": blocked}))
    for it in eco.buyables:
        if it.optional or it.kind == "sink":
            continue
        l = sim.st.lv.get(it.id, 0)
        if it.kind in ("unlock", "prestige") and l >= 1:
            continue
        if it.kind == "upgrade" and l >= 1:
            continue
        if it.kind == "gacha":
            continue
        cost = it.cost.at(l)
        cap = eco.cur[it.currency]["cap"]
        if cap is not None and cost > cap:
            F.append(finding("UNREACHABLE_ABOVE_CAP", "Critical", "long_term_progression",
                             "%s costs more than the %s cap" % (it.id, it.currency),
                             "Price %s exceeds the currency cap %s, so it can never be bought." % (num.fmt(cost), num.fmt(cap)),
                             evidence={"cost": num.out(cost), "cap": num.out(cap)}, location=_loc(eco, it.id)))
            continue
        if not sim.available(it):
            continue
        need = cost - sim.st.bal[it.currency]
        r = end_rate[it.currency]
        if need > 0 and r <= 0:
            F.append(finding("UNREACHABLE_NO_INCOME", "Critical" if it.goal else "High", "long_term_progression",
                             "%s cannot be afforded: no %s income" % (it.id, it.currency),
                             "It costs %s %s but the reference player earns none after %s." % (num.fmt(cost), it.currency, _fm(horizon)),
                             evidence={"cost": num.out(cost)}, location=_loc(eco, it.id)))
        elif need > 0:
            eta = horizon + num.to_float(need / r)
            limit = T["endgame_max_hours"] * 60.0
            if eta > max(limit, T["unreachable_horizon_multiple"] * horizon):
                F.append(finding("UNREACHABLE_IN_PRACTICE", "High" if it.goal else "Medium", "long_term_progression",
                                 "%s is effectively unreachable (about %s at the current income)" % (it.id, _fm(eta)),
                                 "Price %s %s against %s/min income after %s of play. The target for reaching the end of content is %s."
                                 % (num.fmt(cost), it.currency, num.fmt(r), _fm(horizon), _fm(limit)),
                                 evidence={"cost": num.out(cost), "eta_minutes": eta, "income_per_minute": num.out(r)},
                                 location=_loc(eco, it.id),
                                 recommendation="Lower the price by roughly %sx or add income sources between the previous stage and this one."
                                 % num.fmt(eta / max(limit, 1.0))))

    # --------------------------------------------------- skips and endgame
    reached = [(it, mt("unlock:" + it.id)) for it in main]
    seq = [(it, t) for it, t in reached if t is not None]
    for (a, ta), (b, tb) in zip(seq, seq[1:]):
        if tb < ta - 1e-9:
            F.append(finding("PROGRESSION_OUT_OF_ORDER", "Medium", "progression_clarity",
                             "%s is reached before %s" % (b.id, a.id),
                             "Intended order puts %s first, but the optimal route buys %s at %s and %s at %s." % (a.id, b.id, _fm(tb), a.id, _fm(ta)),
                             evidence={a.id: ta, b.id: tb}, location=_loc(eco, b.id)))
        elif tb - ta < T["stage_min_minutes"]:
            F.append(finding("PROGRESSION_SKIP", "Medium", "progression_clarity",
                             "%s is unlocked %s after %s" % (b.id, _fm(tb - ta), a.id),
                             "Two consecutive stages unlock almost together, so the earlier stage's content is skipped.",
                             evidence={a.id: ta, b.id: tb}, location=_loc(eco, b.id),
                             recommendation="Raise the price of %s or check the multiplier that makes it affordable so early." % b.id))
    done = mt("all_main_unlocks")
    if main and done is not None and done < T["endgame_min_hours"] * 60.0:
        open_ended = any(it.kind == "prestige" or (it.kind in ("sink", "upgrade") and it.max_level is None) for it in eco.buyables)
        F.append(finding("CONTENT_EXHAUSTED_FAST", "Low" if open_ended else "Medium", "long_term_progression",
                         "All main unlocks are reached in %s" % _fm(done),
                         "The target minimum is %s of play.%s" % (_fm(T["endgame_min_hours"] * 60.0),
                                                                  " A prestige loop, uncapped upgrade or repeatable sink extends play beyond this." if open_ended else " There is no prestige loop, uncapped upgrade or repeatable sink to extend it."),
                         evidence={"minutes": done, "target_min_hours": T["endgame_min_hours"]}))

    # ------------------------------------------------------- upgrade table
    by = {}
    for d in buys:
        by.setdefault(d["id"], []).append(d)
    # paybacks are only comparable inside one currency; the yardstick is the primary currency
    paybacks_all = [d["payback_minutes"] for d in buys if d["payback_minutes"] is not None and d["kind"] == "upgrade"
                    and d["currency"] == eco.primary]
    global_med = stats.median(paybacks_all) if paybacks_all else None
    spend = {}
    for d in buys:
        if d["currency"] == eco.primary:
            spend[d["id"]] = spend.get(d["id"], 0) + num.N(d["cost"])
    total_spend = sum(spend.values()) if spend else 0
    end_pb = {}
    for it in eco.buyables:
        if it.kind != "upgrade" or not sim.available(it):
            continue
        g = sim.gain(it, cache=False)
        R = sim.st.net[it.currency]
        c = sim.cost(it)
        if g > 0 and R > 0:
            end_pb[it.id] = num.to_float(c / R) / g
    primary_pb = [v for k, v in end_pb.items() if eco.items[k].currency == eco.primary]
    best_end = min(primary_pb) if primary_pb else None
    table = []
    upgrade_decisions = [d for d in buys if d["kind"] == "upgrade" and d["alternatives"] >= 2]
    all_upgrade_buys = [d for d in buys if d["kind"] == "upgrade"]
    for it in eco.items.values():
        if it.kind != "upgrade":
            continue
        ds = by.get(it.id, [])
        pbs = [d["payback_minutes"] for d in ds if d["payback_minutes"] is not None]
        row = {
            "id": it.id, "name": it.name, "currency": it.currency, "max_level": it.max_level,
            "levels_bought": len(ds), "first_bought_minute": ds[0]["t"] if ds else None,
            "first_cost": num.out(it.cost.at(0)),
            "gain_at_first": ds[0]["gain"] if ds else None,
            "payback_first": ds[0]["payback_minutes"] if ds else None,
            "payback_median": stats.median(pbs) if pbs else None,
            "payback_min": min(pbs) if pbs else None, "payback_max": max(pbs) if pbs else None,
            "spend_share": (num.to_float(spend[it.id] / total_spend) if it.id in spend and total_spend else 0.0),
            "choice_share": (sum(1 for d in upgrade_decisions if d["id"] == it.id) / len(upgrade_decisions)) if upgrade_decisions else 0.0,
            "purchase_share": (len(ds) / len(all_upgrade_buys)) if all_upgrade_buys else 0.0,
            "next_payback": end_pb.get(it.id),
            "opportunity_cost_minutes": (end_pb[it.id] - best_end) if (it.id in end_pb and best_end is not None
                                                                         and it.currency == eco.primary) else None,
            "roi_per_hour_at_first": (60.0 / ds[0]["payback_minutes"]) if ds and ds[0]["payback_minutes"] else None,
            "verdict": "ok",
        }
        table.append(row)
        loc = _loc(eco, it.id)
        comparable = it.currency == eco.primary
        if not it.effects:
            row["verdict"] = "no effect"
            F.append(finding("UPGRADE_NO_EFFECT", "Medium", "upgrade_meaningfulness", "%s has no modelled effect" % it.id,
                             "The profile lists no effects for this upgrade. Either the discovery missed its benefit or the upgrade does nothing.",
                             location=loc, confidence="low"))
            continue
        if not ds:
            if not it.has_income:
                row["verdict"] = "non-income"
                continue
            available = sim.available(it)
            pb = end_pb.get(it.id)
            if available and comparable and global_med and pb is not None and pb > T["pointless_payback_ratio"] * global_med:
                row["verdict"] = "never optimal (overpriced)"
                F.append(finding("UPGRADE_NEVER_OPTIMAL", "Medium", "upgrade_meaningfulness",
                                 "%s is never worth buying" % it.id,
                                 "The payback-optimal player never bought it in %s. Its payback is %s against a typical %s for other upgrades (%.0fx worse)."
                                 % (_fm(horizon), _fm(pb), _fm(global_med), pb / global_med),
                                 evidence={"payback_minutes": pb, "typical_payback_minutes": global_med,
                                           "cost": num.out(sim.cost(it))}, location=loc,
                                 recommendation="Cut the price by about %.0fx or raise the benefit to bring payback near %s." % (pb / global_med, _fm(global_med))))
            elif available and pb is None and sim.gain(it, cache=False) <= 0:
                row["verdict"] = "no measurable benefit"
                F.append(finding("UPGRADE_POINTLESS", "Medium", "upgrade_meaningfulness",
                                 "%s gives no measurable benefit" % it.id,
                                 "It is available but buying it does not raise income for the reference player.",
                                 location=loc))
            else:
                row["verdict"] = "not reached"
            continue
        if ds[0]["gain"] >= 3.0 and (ds[0]["cost_minutes"] or 0) <= 5.0:
            row["verdict"] = "overpowered"
            F.append(finding("UPGRADE_OVERPOWERED", "High", "economic_stability",
                             "%s multiplies income %.1fx for %s of income" % (it.id, 1 + ds[0]["gain"], _fm(ds[0]["cost_minutes"])),
                             "At %s the first level raises total income by %.0f%% and pays for itself in %s. Every later price in the economy is trivialised."
                             % (_fm(ds[0]["t"]), 100 * ds[0]["gain"], _fm(ds[0]["payback_minutes"])),
                             evidence={"gain": ds[0]["gain"], "cost_minutes": ds[0]["cost_minutes"], "payback_minutes": ds[0]["payback_minutes"]},
                             location=loc,
                             recommendation="Reduce the per-level effect or raise the cost so the payback is in line with other upgrades (%s)." % _fm(global_med)))
        elif comparable and global_med and row["payback_median"] is not None:
            if row["payback_median"] > T["pointless_payback_ratio"] * global_med:
                row["verdict"] = "overpriced"
                F.append(finding("UPGRADE_OVERPRICED", "Medium", "upgrade_meaningfulness", "%s is overpriced" % it.id,
                                 "Median payback %s versus %s for the economy as a whole." % (_fm(row["payback_median"]), _fm(global_med)),
                                 evidence={"payback_minutes": row["payback_median"], "typical": global_med}, location=loc))
            elif row["payback_median"] < global_med / T["pointless_payback_ratio"]:
                row["verdict"] = "underpriced"
                F.append(finding("UPGRADE_UNDERPRICED", "Low", "upgrade_meaningfulness", "%s is underpriced" % it.id,
                                 "Median payback %s versus %s for the economy as a whole; it is an automatic purchase." % (_fm(row["payback_median"]), _fm(global_med)),
                                 evidence={"payback_minutes": row["payback_median"], "typical": global_med}, location=loc))
        contested = len(upgrade_decisions) >= T["dominant_min_decisions"] and row["choice_share"] >= T["dominant_choice_share"]
        bulk = (len(all_upgrade_buys) >= T["dominant_min_decisions"] and row["purchase_share"] >= T["dominant_choice_share"]
                and len([x for x in eco.items.values() if x.kind == "upgrade"]) >= 2)
        if contested or bulk:
            row["verdict"] = "dominant"
            share = row["choice_share"] if contested else row["purchase_share"]
            F.append(finding("DOMINANT_STRATEGY", "Medium", "upgrade_meaningfulness",
                             "%s is %.0f%% of all optimal purchases" % (it.id, 100 * share),
                             "%d of %d upgrade purchases by the payback-optimal player were %s (%.0f%% of the decisions where another upgrade was available). The other upgrades are decoration."
                             % (len(ds), len(all_upgrade_buys), it.id, 100 * row["choice_share"]),
                             evidence={"choice_share": row["choice_share"], "purchase_share": row["purchase_share"],
                                       "decisions": len(upgrade_decisions), "purchases": len(all_upgrade_buys)}, location=loc,
                             recommendation="Steepen its cost growth or flatten its effect growth so alternatives overtake it periodically."))
    for i, a in enumerate(table):
        for b in table[i + 1:]:
            ia, ib = eco.items[a["id"]], eco.items[b["id"]]
            if (ia.currency == ib.currency and ia.cost.spec == ib.cost.spec and ia.effects and
                    [(e.stat, e.target, e.curve.spec) for e in ia.effects] == [(e.stat, e.target, e.curve.spec) for e in ib.effects]):
                F.append(finding("UPGRADE_REDUNDANT", "Low", "upgrade_meaningfulness", "%s and %s are identical" % (a["id"], b["id"]),
                                 "Same cost curve and same effect.", location=_loc(eco, b["id"])))

    # ------------------------------------------------------------- runaway
    if res["truncated"]:
        F.append(finding("SIMULATION_TRUNCATED", "High", "economic_stability", "Simulation hit the step limit at %s" % _fm(sim.st.t_play),
                         "More than %d purchases happened before the horizon. Purchases are arriving faster and faster (runaway growth) or something is free." % sim.max_steps,
                         evidence={"minute": sim.st.t_play, "purchases": res["n_purchases"]}))
    tl = res["timeline"]
    doubling = []
    if len(tl) > 3:
        base = None
        next_lvl = None
        peak = -math.inf
        for p in tl:
            lg = p["rate_log10"]
            if lg < peak:
                continue
            peak = lg
            if not math.isfinite(lg):
                if lg == math.inf:
                    F.append(finding("INCOME_OVERFLOW", "Critical", "economic_stability", "Income overflows at %s" % _fm(p["t"]),
                                     "Income exceeded the float range. Re-run with meta.number_mode = 'decimal'; in-game this is where IntValue/NumberValue storage breaks.",
                                     evidence={"minute": p["t"]}))
                    break
                continue
            l2 = lg / math.log10(2)
            if base is None:
                base, next_lvl = l2, l2 + 1
                continue
            while l2 >= next_lvl:
                doubling.append(p["t"])
                next_lvl += 1
        ivs = [b - a for a, b in zip([0.0] + doubling, doubling)]
        if len(ivs) >= 12:
            third = max(4, len(ivs) // 3)  # thirds, so one burst of purchases is not read as a trend
            d_early, d_late = stats.median(ivs[:third]), stats.median(ivs[-third:])
            if d_early > 0 and d_late < T["runaway_doubling_shrink"] * d_early and d_late < 1.0:
                F.append(finding("RUNAWAY_PROGRESSION", "High", "economic_stability",
                                 "Income doubling accelerates from %s to %s" % (_fm(d_early), _fm(d_late)),
                                 "Income doubled %d times in %s and each doubling comes faster than the last. Prices cannot keep up, so content is consumed at an accelerating rate."
                                 % (len(ivs), _fm(horizon)),
                                 evidence={"doublings": len(ivs), "early_doubling_minutes": d_early, "late_doubling_minutes": d_late},
                                 recommendation="Find the upgrade whose effect grows faster than its cost (see the upgrade table) and cap or steepen it."))

    # -------------------------------------------------------- viable paths
    paths = []
    if check_paths:
        groups = {}
        for it in eco.buyables:
            if it.excl:
                groups.setdefault(it.excl, []).append(it)
        for gname, members in groups.items():
            if len(members) < 2:
                continue
            rows = []
            for m in members:
                banned = [x.id for x in members if x is not m]
                r2, s2 = reference_run(eco, minutes=minutes, banned=banned)
                rows.append({"option": m.id, "final_rate_log10": num.log10(s2.st.rate[eco.primary]),
                             "all_main_unlocks": r2["milestones"].get("all_main_unlocks", (None,))[0],
                             "power": s2.power_index(), "purchases": r2["n_purchases"]})
            rows.sort(key=lambda r: r["final_rate_log10"], reverse=True)
            paths.append({"group": gname, "options": rows})
            if len(rows) >= 2 and math.isfinite(rows[0]["final_rate_log10"]) and math.isfinite(rows[1]["final_rate_log10"]):
                ratio = 10 ** (rows[0]["final_rate_log10"] - rows[1]["final_rate_log10"])
                if ratio >= T["path_dominance_ratio"]:
                    F.append(finding("PATH_DOMINANT", "Medium", "upgrade_meaningfulness",
                                     "'%s' dominates the '%s' choice" % (rows[0]["option"], gname),
                                     "After %s the %s path earns %.1fx the income of the next best option (%s). The choice is a trap rather than a decision."
                                     % (_fm(horizon), rows[0]["option"], ratio, rows[1]["option"]),
                                     evidence={"ratio": ratio, "options": rows}, location=_loc(eco, rows[0]["option"])))

    phase_rows = []
    real_gaps = [g for g in gaps if not g.get("pending")]
    for lo, hi, label in PHASES:
        gs = [g["gap"] for g in real_gaps if lo <= g["start"] < hi]
        cs = [g.get("chosen_wait", g["gap"]) for g in real_gaps if lo <= g["start"] < hi]
        if gs:
            phase_rows.append({"phase": label, "purchases": len(gs), "median_gap": stats.median(cs), "max_gap": max(gs),
                               "p90_gap": stats.percentile(sorted(cs), 90),
                               "max_forced_wait": max(gs), "max_chosen_wait": max(cs)})
    milestones = [{"key": k, "play_minutes": v[0]} for k, v in sorted(ms.items(), key=lambda kv: kv[1][0])]
    p = eco.primary
    return {
        "schema_version": "1.0", "kind": "progression", "horizon_minutes": horizon, "number_mode": mode,
        "reference_player": "efficiency 1.0, continuous play, payback-optimal purchases, no Robux spending",
        "primary_currency": p,
        "measurements": {
            "time_to_first_reward": fr, "time_to_first_purchase": fp, "purchases_first_15_min": early,
            "first_purchase_from_income_alone": _from_income(eco, buys),
            "time_to_all_main_unlocks": done, "purchases": res["n_purchases"],
            "median_gap": res["median_gap"],
            "max_gap": max([g["gap"] for g in gaps] or [0.0]) if gaps else None,
            "max_gap_at": max(gaps, key=lambda g: g["gap"])["start"] if gaps else None,
            "max_chosen_wait": res["max_gap"],
            "pending_wait": pending["gap"] if pending else None,
            "typical_upgrade_payback": global_med,
            "final_income_per_minute": num.out(sim.st.rate[p]), "final_balance": num.out(sim.st.bal[p]),
            "final_income_by_currency": {c: num.out(v) for c, v in sim.st.rate.items()},
            "final_purchasing_power_minutes": (num.to_float(sim.st.bal[p] / sim.st.rate[p]) if sim.st.rate[p] > 0 else None),
            "income_doublings": len(doubling), "stalled": res["stalled"], "truncated": res["truncated"],
        },
        "milestones": milestones,
        "stages": [{"id": it.id, "order": it.order, "cost": num.out(it.cost.at(0)), "reached_minute": t} for it, t in reached],
        "phase_gaps": phase_rows,
        "gaps": [{"start": g["start"], "gap": g["gap"], "chosen_wait": g.get("chosen_wait"), "next": g["next"]} for g in _downsample(gaps, 1500)],
        "upgrades": table,
        "curves": curve_report(eco),
        "relationships": _complementarity(eco),
        "paths": paths,
        "timeline": _downsample(tl, 800),
        "decisions": decisions[:3000],
        "targets": T,
        "findings": F,
    }


def _from_income(eco, buys):
    """Minutes to afford the first purchase from starting income only, ignoring one-off and daily grants
    that land at t=0 (those make the measured first purchase look instant)."""
    if not buys:
        return None
    first = buys[0]
    cur = first["currency"]
    rate = eco.ZERO
    for s in eco.flow_sources:
        if s.currency == cur and not s.requires:
            rate = rate + s.rate.at(0)
    if rate <= 0:
        return None
    return num.to_float(num.N(first["cost"]) / rate)


def _loc(eco, item_id):
    it = eco.items.get(item_id) if item_id else None
    if it is None:
        return None
    ref = it.raw.get("source_ref")
    section = {"upgrade": "upgrades", "unlock": "unlocks", "prestige": "prestige", "gacha": "collectibles.gachas",
               "sink": "sinks", "product": "products", "event": "events"}.get(it.kind, it.kind)
    return ref or "profile:%s.%s" % (section, it.id)
