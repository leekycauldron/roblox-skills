"""Population simulation: many seeded players, optional multiprocessing, aggregation.

Reproducibility: player i always uses random.Random(seed * 1_000_003 + i) and a
deterministic archetype assignment, so results do not depend on worker count.
"""
from __future__ import annotations

import math
import os
import random

from . import num, stats
from .engine import Economy, PlayerSim, migrate_state
from .profile import detect_number_mode, profile_hash

_W = {}


def allocate(archetypes, n):
    """Deterministic proportional allocation of n players to archetypes."""
    ws = [max(0.0, float(a.get("weight", 1.0))) for a in archetypes]
    tot = sum(ws) or 1.0
    raw = [w / tot * n for w in ws]
    counts = [int(math.floor(r)) for r in raw]
    rest = n - sum(counts)
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - counts[i], -i), reverse=True)
    for i in order[:rest]:
        counts[i] += 1
    out = []
    for i, c in enumerate(counts):
        out.extend([i] * c)
    return out


def _init(profile, catalog, archetypes, cfg, mode, profile_b=None):
    num.set_mode(mode)
    _W["eco"] = Economy(profile, catalog)
    _W["eco_b"] = Economy(profile_b, catalog) if profile_b is not None else None
    _W["arch"] = archetypes
    _W["cfg"] = cfg


def _one(job):
    idx, arch_i = job
    cfg = _W["cfg"]
    arch = _W["arch"][arch_i]
    rng = random.Random(cfg["seed"] * 1000003 + idx)
    sim = PlayerSim(_W["eco"], arch, rng, days=cfg["days"], max_play_minutes=cfg.get("max_play_minutes"),
                    spending=cfg.get("spending", True), max_steps=cfg.get("max_steps", 200000))
    res = sim.run()
    if cfg.get("continue_days"):
        # update-impact mode: carry the same veteran into economy B (or keep A)
        target = _W["eco_b"] if _W["eco_b"] is not None else _W["eco"]
        state, losses = migrate_state(sim.st, target)
        rng2 = random.Random(cfg["seed"] * 1000003 + idx + 500000007)
        sim2 = PlayerSim(target, arch, rng2, days=cfg["continue_days"], state=state, start_day=cfg["days"],
                         spending=cfg.get("spending", True), max_steps=cfg.get("max_steps", 200000),
                         event_day_offset=cfg["days"])
        sim2.milestones = dict(sim.milestones)
        sim2.snaps = {"at_update": sim.snaps.get("end")}
        res2 = sim2.run()
        res2["losses"] = losses
        res2["pre_update"] = {"bal": res["bal"], "play_minutes": res["play_minutes"]}
        res = res2
    res["idx"] = idx
    return res


def _chunk(jobs):
    return [_one(j) for j in jobs]


def simulate_population(profile, catalog, players, n_players=1000, days=30, seed=1, workers=1,
                        archetype_ids=None, max_play_minutes=None, spending=True, profile_b=None,
                        continue_days=None, mode=None, keep_raw=False):
    archetypes = players["archetypes"]
    if archetype_ids:
        archetypes = [a for a in archetypes if a["id"] in archetype_ids]
        missing = set(archetype_ids) - {a["id"] for a in archetypes}
        if missing:
            raise ValueError("unknown archetype id(s): %s" % ", ".join(sorted(missing)))
    if not archetypes:
        raise ValueError("no archetypes to simulate")
    if mode is None:
        mode = detect_number_mode(profile)
        if profile_b is not None and detect_number_mode(profile_b) == "decimal":
            mode = "decimal"
    cfg = {"seed": int(seed), "days": int(days), "max_play_minutes": max_play_minutes, "spending": spending,
           "continue_days": continue_days}
    alloc = allocate(archetypes, n_players)
    jobs = list(enumerate(alloc))
    workers = max(1, int(workers or 1))
    if workers > 1 and len(jobs) >= 200:
        import multiprocessing as mp
        size = max(25, len(jobs) // (workers * 8))
        chunks = [jobs[i:i + size] for i in range(0, len(jobs), size)]
        with mp.Pool(workers, initializer=_init, initargs=(profile, catalog, archetypes, cfg, mode, profile_b)) as pool:
            parts = pool.map(_chunk, chunks)
        results = [r for part in parts for r in part]
        num.set_mode(mode)
    else:
        _init(profile, catalog, archetypes, cfg, mode, profile_b)
        results = [_one(j) for j in jobs]
    results.sort(key=lambda r: r["idx"])
    eco = Economy(profile_b if (profile_b is not None and continue_days) else profile, catalog)
    out = aggregate(eco, results, archetypes)
    out["config"] = {"seed": int(seed), "players": n_players, "days": int(days), "continue_days": continue_days,
                     "max_play_minutes": max_play_minutes, "spending_enabled": bool(spending),
                     "number_mode": mode, "workers": workers}
    out["profile"] = {"name": profile["meta"]["name"], "version": profile["meta"].get("profile_version"),
                      "hash": profile_hash(profile)}
    if keep_raw:
        out["_raw"] = results
    return out


def default_workers():
    return max(1, min(8, (os.cpu_count() or 2) - 1))


# ---------------------------------------------------------------- aggregation
def _agg_group(eco, rs):
    n = len(rs)
    g = {"n": n}
    if n == 0:
        return g
    keys = {}
    for r in rs:
        for k in r["milestones"]:
            keys[k] = True
    ms = {}
    for k in keys:
        plays = [r["milestones"][k][0] for r in rs if k in r["milestones"]]
        days = [r["milestones"][k][1] for r in rs if k in r["milestones"]]
        s = stats.summarize(plays, total=n)
        ms[k] = {"reached_share": s["reached_share"], "play_minutes": s, "real_days": stats.summarize(days)}
    g["milestones"] = ms

    labels = {}
    for r in rs:
        for k in r["snaps"]:
            if r["snaps"][k] is not None:
                labels[k] = True
    cps = {}
    for label in labels:
        sn = [r["snaps"][label] for r in rs if r["snaps"].get(label)]
        cp = {"n": len(sn)}
        for f in ("play_minutes", "real_days", "power", "unlocks", "upgrade_levels", "prestiges", "level",
                  "available", "affordable", "idle_minutes", "robux", "collected", "purchases"):
            cp[f] = stats.summarize([float(s[f]) if s[f] is not None else None for s in sn])
        waits = [s["next_wait"] for s in sn if s["next_wait"] is not None]
        cp["next_wait"] = stats.summarize(waits)
        cp["next_wait"]["blocked_share"] = (sum(1 for w in waits if not math.isfinite(w)) / len(sn)) if sn else 0.0
        cp["nothing_to_buy_share"] = sum(1 for s in sn if s["available"] == 0) / len(sn) if sn else 0.0
        for f in ("bal", "rate", "recent_rate", "earned", "spent", "offline_earned"):
            cp[f] = {c: stats.summarize_big([s[f][c] for s in sn]) for c in eco.cur_ids}
        cp["gini"] = {c: stats.gini([s["bal"][c] for s in sn]) for c in eco.cur_ids}
        cp["top10_share"] = {c: stats.top_share([s["bal"][c] for s in sn], 0.1) for c in eco.cur_ids}
        tot_e = {c: _sum([s["earned"][c] for s in sn]) for c in eco.cur_ids}
        tot_s = {c: _sum([s["spent"][c] for s in sn]) for c in eco.cur_ids}
        cp["sink_source_ratio"] = {c: (num.to_float(tot_s[c] / tot_e[c]) if tot_e[c] > 0 else None) for c in eco.cur_ids}
        cps[label] = cp
    g["checkpoints"] = cps

    g["purchases"] = stats.summarize([float(r["n_purchases"]) for r in rs])
    g["purchases_first_15"] = stats.summarize([float(r["purchases_first_15"]) for r in rs])
    g["max_gap"] = stats.summarize([r["max_gap"] for r in rs])
    g["max_gap_at"] = stats.summarize([r["max_gap_at"] for r in rs if r["max_gap"] is not None])
    g["median_gap"] = stats.summarize([r["median_gap"] for r in rs])
    g["play_minutes"] = stats.summarize([r["play_minutes"] for r in rs])
    g["sessions"] = stats.summarize([float(r["sessions"]) for r in rs])
    g["rolls"] = stats.summarize([float(r.get("rolls", 0)) for r in rs])
    g["stalled_share"] = sum(1 for r in rs if r["stalled"]) / n
    g["truncated_share"] = sum(1 for r in rs if r["truncated"]) / n
    g["robux"] = stats.summarize([r["robux"] for r in rs])
    g["payer_share"] = sum(1 for r in rs if r["robux"] > 0 or r.get("products_bought", 0) > 0) / n
    g["robux_total"] = sum(r["robux"] for r in rs)

    fin, fout = {}, {}
    for r in rs:
        for (k, c), v in r["flows_in"].items():
            fin.setdefault(c, {})
            fin[c][k] = fin[c].get(k, 0) + v
        for (k, c), v in r["flows_out"].items():
            fout.setdefault(c, {})
            fout[c][k] = fout[c].get(k, 0) + v
    flows = {}
    for c in eco.cur_ids:
        tin = _sum(list(fin.get(c, {}).values()))
        tout = _sum(list(fout.get(c, {}).values()))
        flows[c] = {
            "total_in": num.out(tin), "total_out": num.out(tout), "net": num.out(tin - tout),
            "per_player_in": num.out(tin / n), "per_player_out": num.out(tout / n),
            "sink_source_ratio": num.to_float(tout / tin) if tin > 0 else None,
            "sources": {k: {"total": num.out(v), "share": num.to_float(v / tin) if tin > 0 else 0.0}
                        for k, v in sorted(fin.get(c, {}).items(), key=lambda kv: kv[1], reverse=True)},
            "sinks": {k: {"total": num.out(v), "share": num.to_float(v / tout) if tout > 0 else 0.0}
                      for k, v in sorted(fout.get(c, {}).items(), key=lambda kv: kv[1], reverse=True)},
            "wasted_at_cap": num.out(_sum([r["wasted"][c] for r in rs])),
            "offline_share": (num.to_float(_sum([r["offline_earned"][c] for r in rs]) / tin) if tin > 0 else 0.0),
            "final_balance": stats.summarize_big([r["bal"][c] for r in rs]),
            "final_gini": stats.gini([r["bal"][c] for r in rs]),
        }
    g["flows"] = flows
    if any("losses" in r for r in rs):
        loss = {}
        for r in rs:
            for l in r.get("losses", []):
                key = "%s:%s" % (l["kind"], l["id"])
                loss[key] = loss.get(key, 0) + 1
        g["migration_losses"] = {k: {"players": v, "share": v / n} for k, v in sorted(loss.items())}
    return g


def _sum(vals):
    if not vals:
        return 0.0
    s = vals[0] * 0
    for v in vals:
        s += v
    return s


def aggregate(eco, results, archetypes):
    out = {"schema_version": "1.0", "kind": "simulation", "overall": _agg_group(eco, results), "archetypes": {}}
    for a in archetypes:
        rs = [r for r in results if r["archetype"] == a["id"]]
        g = _agg_group(eco, rs)
        g["name"] = a.get("name", a["id"])
        sp = a.get("spending") or {}
        if sp.get("rules"):
            g["spending_assumption"] = sp.get("assumption")
        out["archetypes"][a["id"]] = g
    out["assumptions"] = [
        "Player behaviour comes from configured archetypes, not from measured players.",
        "Purchase decisions follow simple heuristics (payback / cheapest / random); real players are noisier.",
        "Robux spending follows explicit rules in the archetype file and is an assumption, not a prediction.",
    ]
    return out
