"""Update impact analysis: compare a current economy with a proposed one using the
same simulated players and seeds, for new players and for existing (veteran) ones."""
from __future__ import annotations

import json
import math

from . import num
from .findings import finding
from .flows import analyze_flows, DAY_ORDER
from .monetize import all_products, pricing_analysis
from .progression import analyze_progression
from .profile import targets_for
from .runner import simulate_population
from . import rates as R

SECTIONS = ("currencies", "sources", "sinks", "upgrades", "unlocks", "prestige", "events", "conversions")


def _index(profile, catalog=None):
    out = {}
    for sec in SECTIONS:
        for x in profile.get(sec, []):
            if "id" in x:
                out[(sec, x["id"])] = x
    col = profile.get("collectibles") or {}
    for x in col.get("items", []):
        out[("collectibles.items", x["id"])] = x
    for x in col.get("gachas", []):
        out[("collectibles.gachas", x["id"])] = x
    for x in all_products(profile, catalog):
        out[("products", x["id"])] = x
    for sec in ("offline", "levels", "multiplier_rules", "trading"):
        if profile.get(sec) is not None:
            out[(sec, sec)] = profile[sec]
    out[("collectibles.duplicates", "duplicates")] = col.get("duplicates") or {}
    out[("collectibles.inventory", "inventory")] = col.get("inventory") or {}
    return out


def diff_profiles(a, b, cat_a=None, cat_b=None):
    ia, ib = _index(a, cat_a), _index(b, cat_b)
    added = [{"section": k[0], "id": k[1]} for k in ib if k not in ia]
    removed = [{"section": k[0], "id": k[1]} for k in ia if k not in ib]
    changed = []
    for k in ia:
        if k in ib and json.dumps(ia[k], sort_keys=True) != json.dumps(ib[k], sort_keys=True):
            fields = {}
            for f in sorted(set(ia[k]) | set(ib[k])):
                if ia[k].get(f) != ib[k].get(f):
                    fields[f] = {"before": ia[k].get(f), "after": ib[k].get(f)}
            changed.append({"section": k[0], "id": k[1], "fields": fields})
    return {"added": added, "removed": removed, "changed": changed}


def _cmp_milestones(ga, gb, keys=("unlock:", "prestige:", "all_main_unlocks", "first_purchase", "collection_complete", "level:")):
    rows = []
    ma, mb = ga.get("milestones", {}), gb.get("milestones", {})
    for k in sorted(set(ma) | set(mb)):
        if not any(k.startswith(p) for p in keys):
            continue
        a, b = ma.get(k), mb.get(k)
        ta = a["play_minutes"]["p50"] if a else None
        tb = b["play_minutes"]["p50"] if b else None
        rows.append({"milestone": k, "before_p50": ta, "after_p50": tb,
                     "before_reached": a["reached_share"] if a else 0.0, "after_reached": b["reached_share"] if b else 0.0,
                     "ratio": (tb / ta) if (ta and tb) else None})
    rows.sort(key=lambda r: (r["before_p50"] is None, r["before_p50"] or r["after_p50"] or 0))
    return rows


def _last_label(g):
    labels = [l for l in DAY_ORDER if l in g.get("checkpoints", {})]
    return labels[-1] if labels else None


def _ratio(a, b):
    try:
        la, lb = num.log10(num.N(a)), num.log10(num.N(b))
    except Exception:
        return None
    if not (math.isfinite(la) and math.isfinite(lb)):
        return None
    d = lb - la
    return 10 ** d if abs(d) < 300 else math.inf


def _paired(raw_a, raw_b, primary, archetype=None):
    """Median over players of (income after / income before) for the SAME simulated player in both
    versions. Pairing removes most of the noise from where each player sits in a prestige cycle."""
    by = {r["idx"]: r for r in raw_a}
    ratios = []
    for rb in raw_b:
        ra = by.get(rb["idx"])
        if ra is None or (archetype and rb["archetype"] != archetype):
            continue
        a = (ra["snaps"].get("end") or {}).get("recent_rate", {}).get(primary)
        b = (rb["snaps"].get("end") or {}).get("recent_rate", {}).get(primary)
        if a is None or b is None or a <= 0 or b <= 0:
            continue
        d = num.log10(b) - num.log10(a)
        if math.isfinite(d):
            ratios.append(d)
    if not ratios:
        return None, 0, 0.0
    # players the change never touched (for example, not online during an event) are identical twins
    # with ratio exactly 1; report the effect on the players it did touch, and how many that is
    touched = sorted(d for d in ratios if abs(d) > 1e-9)
    share = len(touched) / len(ratios)
    use = touched if share >= 0.1 else sorted(ratios)
    mid = use[len(use) // 2] if len(use) % 2 else 0.5 * (use[len(use) // 2 - 1] + use[len(use) // 2])
    return (10 ** mid if abs(mid) < 300 else math.inf), len(ratios), share


def _cmp_end(ga, gb, primary):
    la, lb = _last_label(ga), _last_label(gb)
    if not la or not lb:
        return {}
    ca, cb = ga["checkpoints"][la], gb["checkpoints"][lb]
    return {
        "checkpoint": lb,
        "income_p50_before": ca["recent_rate"][primary]["p50"], "income_p50_after": cb["recent_rate"][primary]["p50"],
        "income_ratio": _ratio(ca["recent_rate"][primary]["p50"], cb["recent_rate"][primary]["p50"]),
        "income_basis": "median player's average income over the last 3 simulated days (smooths prestige resets)",
        "players": cb.get("n"),
        "balance_ratio": _ratio(ca["bal"][primary]["p50"], cb["bal"][primary]["p50"]),
        "next_wait_before": ca["next_wait"]["p50"], "next_wait_after": cb["next_wait"]["p50"],
        "idle_minutes_before": ca["idle_minutes"]["p50"], "idle_minutes_after": cb["idle_minutes"]["p50"],
        "sink_source_before": ca["sink_source_ratio"][primary], "sink_source_after": cb["sink_source_ratio"][primary],
        "nothing_to_buy_before": ca["nothing_to_buy_share"], "nothing_to_buy_after": cb["nothing_to_buy_share"],
        "power_ratio": (cb["power"]["p50"] / ca["power"]["p50"]) if (ca["power"]["p50"] and cb["power"]["p50"]) else None,
    }


def analyze_update(before, after, cat_before=None, cat_after=None, players=None, n_players=300, days=14,
                   veteran_days=14, seed=1, workers=1, minutes=480.0, targets=None, rates=None):
    T = targets_for(after, targets)
    F = []
    diff = diff_profiles(before, after, cat_before, cat_after)
    primary = next((c["id"] for c in after["currencies"] if c.get("kind", "soft") == "soft"), after["currencies"][0]["id"])
    out = {"schema_version": "1.0", "kind": "update_impact", "diff": diff, "findings": F,
           "config": {"players": n_players, "new_player_days": days, "veteran_days_before_update": veteran_days,
                      "veteran_days_after_update": days, "seed": seed, "reference_minutes": minutes},
           "method": "Both versions are simulated with identical archetypes and random seeds. Veterans play the current version first, then the same players continue on either version."}

    # ---- reference progression
    pa = analyze_progression(before, cat_before, minutes=minutes, targets=targets, check_paths=False)
    pb = analyze_progression(after, cat_after, minutes=minutes, targets=targets, check_paths=False)
    ma = {m["key"]: m["play_minutes"] for m in pa["milestones"]}
    mb = {m["key"]: m["play_minutes"] for m in pb["milestones"]}
    ref_rows = []
    for k in sorted(set(ma) | set(mb), key=lambda k: ma.get(k, mb.get(k, 0))):
        if k.startswith(("unlock:", "prestige:", "all_main", "first_")):
            ref_rows.append({"milestone": k, "before": ma.get(k), "after": mb.get(k),
                             "ratio": (mb[k] / ma[k]) if (k in ma and k in mb and ma[k] > 0) else None})
    out["reference"] = {"milestones": ref_rows,
                        "final_income_ratio": _ratio(pa["measurements"]["final_income_per_minute"], pb["measurements"]["final_income_per_minute"]),
                        "before": pa["measurements"], "after": pb["measurements"]}
    codes_a = {(f["code"], f.get("location")) for f in pa["findings"]}
    introduced = [f for f in pb["findings"] if (f["code"], f.get("location")) not in codes_a]
    resolved = [f for f in pa["findings"] if (f["code"], f.get("location")) not in {(g["code"], g.get("location")) for g in pb["findings"]}]

    # ---- populations
    new_a = simulate_population(before, cat_before, players, n_players, days, seed, workers, keep_raw=True)
    new_b = simulate_population(after, cat_after, players, n_players, days, seed, workers, keep_raw=True)
    vet_a = simulate_population(before, cat_before, players, n_players, veteran_days, seed, workers, continue_days=days, keep_raw=True)
    vet_b = simulate_population(before, cat_before, players, n_players, veteran_days, seed, workers, continue_days=days,
                                profile_b=after, keep_raw=True)
    raws = {"new": (new_a.pop("_raw"), new_b.pop("_raw")), "vet": (vet_a.pop("_raw"), vet_b.pop("_raw"))}
    out["new_players"] = {"milestones": _cmp_milestones(new_a["overall"], new_b["overall"]),
                          "end": _cmp_end(new_a["overall"], new_b["overall"], primary), "by_archetype": {}}
    out["veterans"] = {"end": _cmp_end(vet_a["overall"], vet_b["overall"], primary), "by_archetype": {},
                       "migration_losses": vet_b["overall"].get("migration_losses", {})}
    for aid in new_a["archetypes"]:
        out["new_players"]["by_archetype"][aid] = _cmp_end(new_a["archetypes"][aid], new_b["archetypes"][aid], primary)
        out["veterans"]["by_archetype"][aid] = _cmp_end(vet_a["archetypes"][aid], vet_b["archetypes"][aid], primary)
    basis = ("median, over the players whose outcome changed, of the same simulated player's income after / before "
             "(average over the last 3 simulated days); affected_share says how many players that is")
    for key, grp in (("new", out["new_players"]), ("vet", out["veterans"])):
        ra, rb = raws[key]
        r_all, n_all, share_all = _paired(ra, rb, primary)
        if grp["end"]:
            grp["end"].update({"income_ratio": r_all, "paired_players": n_all, "affected_share": share_all, "income_basis": basis})
        for aid, v in grp["by_archetype"].items():
            if v:
                r_a, n_a, sh_a = _paired(ra, rb, primary, aid)
                v.update({"income_ratio": r_a, "paired_players": n_a, "players": n_a, "affected_share": sh_a})

    fa = analyze_flows(before, new_a, cat_before, targets)
    fb = analyze_flows(after, new_b, cat_after, targets)
    fva = analyze_flows(before, vet_a, cat_before, targets)
    fvb = analyze_flows(after, vet_b, cat_after, targets)
    seen_a = {(f["code"], f.get("location")) for f in fa["findings"] + fva["findings"]}
    for f in fb["findings"] + fvb["findings"]:
        if (f["code"], f.get("location")) not in seen_a and (f["code"], f.get("location")) not in {(x["code"], x.get("location")) for x in introduced}:
            introduced.append(f)
    try:
        pra = pricing_analysis(before, cat_before, rates, targets)
        prb = pricing_analysis(after, cat_after, rates, targets)
        pcodes = {(f["code"], f.get("location"), f["title"]) for f in pra["findings"]}
        introduced += [f for f in prb["findings"] if (f["code"], f.get("location"), f["title"]) not in pcodes]
    except Exception:
        pass
    out["introduced_findings"] = introduced
    out["resolved_findings"] = [{"code": f["code"], "title": f["title"], "severity": f["severity"]} for f in resolved]
    for f in introduced:
        g = dict(f)
        g["title"] = "Introduced by the update: " + g["title"]
        g["category"] = "update_sustainability" if g["category"] in ("economic_stability", "long_term_progression", "progression_clarity") else g["category"]
        F.append(g)

    # ---- destructive changes
    losses = out["veterans"]["migration_losses"]
    removed_ids = {r["id"]: r["section"] for r in diff["removed"]}
    for key, v in losses.items():
        kind, iid = key.split(":", 1)
        F.append(finding("DESTRUCTIVE_MIGRATION", "Critical", "update_sustainability",
                         "%.0f%% of existing players lose something: %s (%s)" % (100 * v["share"], iid, kind.replace("_", " ")),
                         "The update removes or reduces something simulated veterans already own. This needs a migration plan (conversion, refund or grandfathering) and explicit approval before it ships.",
                         evidence={"players_share": v["share"], "kind": kind}, location="profile:%s.%s" % (removed_ids.get(iid, "?"), iid),
                         status="hypothetical", recommendation="Do not ship without sign-off. Convert the removed value to something of equal worth."))
    for r in diff["removed"]:
        if not any(k.endswith(":" + r["id"]) for k in losses) and r["section"] in ("currencies", "upgrades", "unlocks", "collectibles.items", "products", "prestige"):
            sev = "Critical" if r["section"] == "products" else "High"
            F.append(finding("CONTENT_REMOVED", sev, "update_sustainability", "%s '%s' is removed" % (r["section"], r["id"]),
                             "Simulated veterans did not own it, but real players may. %s" % (
                                 "Removing a purchased product takes away something players paid Robux for." if r["section"] == "products"
                                 else "Check live data for owners before removing."),
                             location="profile:%s.%s" % (r["section"], r["id"])))
    for c in diff["changed"]:
        loc = "profile:%s.%s" % (c["section"], c["id"])
        fl = c["fields"]
        if c["section"] == "products":
            if "effects" in fl or "grants" in fl or "unlocks" in fl:
                F.append(finding("PURCHASED_BENEFIT_CHANGED", "Critical", "update_sustainability",
                                 "The benefit of paid product '%s' changes" % c["id"],
                                 "Players who already bought it get a different benefit than the one they paid for. If it is weaker, that is a nerf to a purchase and needs explicit approval and a make-good.",
                                 evidence={"fields": fl}, location=loc))
            if "price_robux" in fl:
                F.append(finding("LIVE_PRICE_CHANGE", "Medium", "update_sustainability",
                                 "Price of '%s' changes from %s to %s Robux" % (c["id"], fl["price_robux"]["before"], fl["price_robux"]["after"]),
                                 "Live price changes are outward-facing and need authorization. Recent buyers at the old price may feel cheated by a cut.",
                                 evidence=fl["price_robux"], location=loc))
        if c["section"] in ("upgrades", "prestige") and ("max_level" in fl or "max_count" in fl):
            f = fl.get("max_level") or fl.get("max_count")
            if f["before"] is None or (f["after"] is not None and f["after"] < f["before"]):
                F.append(finding("LEVEL_CAP_LOWERED", "High", "update_sustainability",
                                 "Cap of '%s' is lowered (%s -> %s)" % (c["id"], f["before"], f["after"]),
                                 "Players above the new cap lose levels they paid for.", location=loc))
        if c["section"] == "currencies" and "cap" in fl and fl["cap"]["after"] is not None and (
                fl["cap"]["before"] is None or float(fl["cap"]["after"]) < float(fl["cap"]["before"])):
            F.append(finding("CURRENCY_CAP_CHANGED", "High", "update_sustainability",
                             "Cap on %s changes (%s -> %s)" % (c["id"], fl["cap"]["before"], fl["cap"]["after"]),
                             "Balances above a new cap are destroyed unless grandfathered.", location=loc))

    # ---- pacing changes for new players
    skips = [r for r in out["new_players"]["milestones"] if r["ratio"] is not None and r["ratio"] < 0.5 and (r["before_p50"] or 0) > 5]
    slows = [r for r in out["new_players"]["milestones"] if r["ratio"] is not None and r["ratio"] > 1.5 and (r["before_p50"] or 0) > 5]
    if skips:
        worst = min(skips, key=lambda r: r["ratio"])
        F.append(finding("UPDATE_PROGRESSION_SKIP", "High" if worst["ratio"] < 0.2 else "Medium", "update_sustainability",
                         "%d milestones arrive at least twice as fast (worst: %s, %s -> %s)"
                         % (len(skips), worst["milestone"], num.fmt_minutes(worst["before_p50"]), num.fmt_minutes(worst["after_p50"])),
                         "Existing content is consumed in a fraction of the time, which shortens the game for new players and makes veterans' time investment look wasted.",
                         evidence={"milestones": skips[:10]}, status="hypothetical"))
    if slows:
        worst = max(slows, key=lambda r: r["ratio"])
        F.append(finding("UPDATE_SLOWS_PROGRESSION", "Medium", "update_sustainability",
                         "%d milestones take at least 50%% longer (worst: %s, %s -> %s)"
                         % (len(slows), worst["milestone"], num.fmt_minutes(worst["before_p50"]), num.fmt_minutes(worst["after_p50"])),
                         "Players compare notes; slower progression after an update reads as a nerf.",
                         evidence={"milestones": slows[:10]}, status="hypothetical"))
    lost = [r for r in out["new_players"]["milestones"] if r["before_reached"] > 0.2 and r["after_reached"] < 0.5 * r["before_reached"]]
    if lost:
        F.append(finding("UPDATE_BLOCKS_CONTENT", "High", "update_sustainability",
                         "%d milestones are reached by far fewer players (e.g. %s: %.0f%% -> %.0f%%)"
                         % (len(lost), lost[0]["milestone"], 100 * lost[0]["before_reached"], 100 * lost[0]["after_reached"]),
                         "Content that most simulated players reached before the update is now out of reach in the same time.",
                         evidence={"milestones": lost[:10]}, status="hypothetical"))

    # ---- income and investment for veterans
    ve = out["veterans"]["end"]
    r = ve.get("income_ratio")
    if r is not None and r >= 3.0 and not skips:
        # existing content keeps its pacing, so this is new content stacked on top (normal for a new tier)
        F.append(finding("UPDATE_INCOME_STEP", "Low", "update_sustainability",
                         "Existing players' income is %.1fx higher %d days after the update" % (r, days),
                         "Existing milestones keep their pacing, so the increase comes from new content at the end of progression. Check that fixed-size currency packs and event rewards are resized for the new income level.",
                         evidence=ve, status="hypothetical"))
    elif r is not None and r >= 3.0:
        F.append(finding("UPDATE_INVALIDATES_INVESTMENT", "High" if r >= 10 else "Medium", "update_sustainability",
                         "Existing players' income is %.1fx higher %d days after the update" % (r, days),
                         "Compared with the same players continuing on the current version, and existing milestones are also reached far sooner. Everything they bought before now contributes about %.0f%% of their income; earlier upgrades, collectibles and purchases are devalued."
                         % (100.0 / r), evidence=ve, status="hypothetical",
                         recommendation="Scale new content off existing progress (multiply, do not replace) or lower the new reward rates."))
    elif r is not None and r <= 0.67:
        F.append(finding("UPDATE_NERFS_VETERANS", "High", "update_sustainability",
                         "Existing players earn %.0f%% less after the update" % (100 * (1 - r)),
                         "Compared with the same players continuing on the current version.", evidence=ve, status="hypothetical"))
    ib, ia = ve.get("idle_minutes_before"), ve.get("idle_minutes_after")
    sb, sa = ve.get("sink_source_before"), ve.get("sink_source_after")
    if ib and ia and ia > 2 * ib and ia > T["idle_balance_saturation_minutes"] and sa is not None and sb is not None and sa < sb:
        F.append(finding("UPDATE_INFLATION_RISK", "Medium", "update_sustainability",
                         "Veterans hold %s of income unspent after the update (was %s)" % (num.fmt_minutes(ia), num.fmt_minutes(ib)),
                         "New income outpaces new sinks: the share of earnings spent falls from %.0f%% to %.0f%%." % (100 * sb, 100 * sa),
                         evidence=ve, status="hypothetical"))
    ratios = {a: v.get("income_ratio") for a, v in out["veterans"]["by_archetype"].items()
              if v.get("income_ratio") and (v.get("players") or 0) >= 25}
    if ratios:
        hi, lo = max(ratios, key=ratios.get), min(ratios, key=ratios.get)
        out["winners_losers"] = {"veterans_income_ratio_by_archetype": ratios, "biggest_winner": hi, "biggest_loser": lo}
        # only a finding when someone is actually worse off while others gain; late-game content
        # naturally helps the players who reach it more than those who do not
        if ratios[lo] < 0.8 and ratios[hi] > 1.25:
            F.append(finding("UPDATE_UNEVEN_IMPACT", "Medium", "update_sustainability",
                             "The update helps '%s' %.1fx more than '%s'" % (hi, ratios[hi] / ratios[lo], lo),
                             "Income change after the update: %s %.2fx, %s %.2fx." % (hi, ratios[hi], lo, ratios[lo]),
                             evidence=ratios, status="hypothetical"))

    # ---- existing purchases
    try:
        rates = rates or R.load_rates()
        inc_a, inc_b = ve.get("income_p50_before"), ve.get("income_p50_after")
        for p in all_products(after, cat_after):
            for g in p.get("grants", []) or []:
                if "amount" in g and not isinstance(g["amount"], dict) and g["currency"] == primary and inc_a and inc_b:
                    va = num.to_float(num.N(g["amount"]) / num.N(inc_a))
                    vb = num.to_float(num.N(g["amount"]) / num.N(inc_b))
                    if va > 0 and vb / va < 0.5:
                        F.append(finding("UPDATE_DEVALUES_PRODUCT", "Medium", "update_sustainability",
                                         "%s is worth %s of veteran income after the update (was %s)" % (p["id"], num.fmt_minutes(vb), num.fmt_minutes(va)),
                                         "The fixed currency amount buys less than half of what it did; the product needs repricing or resizing with the update.",
                                         evidence={"minutes_before": va, "minutes_after": vb}, location="catalog:products.%s" % p["id"], status="hypothetical"))
    except Exception:
        pass

    # ---- events
    events = after.get("events", [])
    if events:
        ev_rows = []
        for ev in events:
            end_day = ev["start_day"] + ev["duration_days"]
            ev_rows.append({"id": ev["id"], "start_day": ev["start_day"], "end_day": end_day, "ended_within_horizon": end_day <= days})
        ne = out["new_players"]["end"]
        out["events"] = {"events": ev_rows, "post_event_income_ratio_new_players": ne.get("income_ratio"),
                         "post_event_income_ratio_veterans": ve.get("income_ratio"),
                         "extra_currency_per_player": {
                             "new_players": num.out(num.N(new_b["overall"]["flows"][primary]["per_player_in"]) - num.N(new_a["overall"]["flows"][primary]["per_player_in"]))
                             if primary in new_a["overall"]["flows"] else None,
                             "veterans": num.out(num.N(vet_b["overall"]["flows"][primary]["per_player_in"]) - num.N(vet_a["overall"]["flows"][primary]["per_player_in"]))
                             if primary in vet_a["overall"]["flows"] else None}}
        if all(e["ended_within_horizon"] for e in ev_rows):
            for who, rr in (("new players", ne.get("income_ratio")), ("veterans", ve.get("income_ratio"))):
                if rr is not None and rr >= 2.0:
                    F.append(finding("EVENT_PERMANENT_BOOST", "High" if rr >= 4 else "Medium", "update_sustainability",
                                     "%s who took part still earn %.1fx more after the event has ended" % (who.capitalize(), rr),
                                     "A limited-time event left a permanent income advantage. Players who missed it are permanently behind, and the baseline for all later content has shifted.",
                                     evidence={"income_ratio_after_event": rr}, status="hypothetical",
                                     recommendation="Make event rewards cosmetic, time-limited, or small relative to normal progression; avoid permanent multipliers."))
        else:
            out["events"]["note"] = "Simulation horizon ends before every event does; extend --days to see post-event effects."
    out["flows"] = {"new_before": fa["purchasing_power"], "new_after": fb["purchasing_power"],
                    "veteran_before": fva["purchasing_power"], "veteran_after": fvb["purchasing_power"]}
    out["requires_approval"] = sorted({f["title"] for f in F if f["code"] in (
        "DESTRUCTIVE_MIGRATION", "CONTENT_REMOVED", "PURCHASED_BENEFIT_CHANGED", "LIVE_PRICE_CHANGE", "LEVEL_CAP_LOWERED", "CURRENCY_CAP_CHANGED")})
    return out
