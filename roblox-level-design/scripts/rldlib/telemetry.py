"""Playtest telemetry: loading, heatmaps, summaries, avoided-area explanation, synthetic bots.

Event line (JSONL or {"events": [...]}):
  {"t": seconds, "type": "pos|death|kill|damage|spawn|objective|ability|checkpoint|fall|lap|collision",
   "p": [x, y, z], "id": "<hashed session id>", "team": "...", "arch": "...", "data": {...}}
No usernames or user ids are expected or needed; ids are opaque per-session hashes.
"""
import json
import math
import random

from .findings import finding, cluster_points, centroid
from .model import travel_speed
from .nav import route, INF

PII_KEYS = ("userid", "user_id", "username", "displayname", "name", "ip", "email")


def load_events(path):
    """Returns (events, meta, warnings)."""
    events, meta, warnings = [], {}, []
    with open(path, "r", encoding="utf-8") as f:
        text = f.read().strip()
    if not text:
        return [], {}, ["file is empty"]
    docs = []
    if text[0] == "[":
        docs = [{"events": json.loads(text)}]
    elif text[0] == "{" and "\n{" not in text:
        docs = [json.loads(text)]
    else:
        bad = 0
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            docs.append(d if "events" in d else {"events": [d]})
        if bad:
            warnings.append("%d unparseable line(s) skipped" % bad)
    pii = set()
    for d in docs:
        meta.update(d.get("meta", {}))
        for e in d.get("events", []):
            if not isinstance(e, dict) or "type" not in e:
                continue
            for k in list(e.keys()) + list((e.get("data") or {}).keys()):
                if k.lower() in PII_KEYS:
                    pii.add(k)
            p = e.get("p")
            if p is not None and (not isinstance(p, (list, tuple)) or len(p) != 3):
                continue
            events.append({"t": float(e.get("t", 0.0)), "type": e["type"], "p": [float(v) for v in p] if p else None,
                           "id": str(e.get("id", "?")), "team": e.get("team"), "arch": e.get("arch"), "data": e.get("data") or {}})
    if pii:
        warnings.append("events contain personal-looking fields %s: strip them at the recorder; they are ignored here" % sorted(pii))
    events.sort(key=lambda e: e["t"])
    return events, meta, warnings


def grid(events, types, cell=4.0, weight=None):
    """Counts per XZ cell. Returns {(ix, iz): value} and a list of (x, z, v) for plotting."""
    g = {}
    for e in events:
        if e["type"] not in types or e["p"] is None:
            continue
        k = (int(math.floor(e["p"][0] / cell)), int(math.floor(e["p"][2] / cell)))
        g[k] = g.get(k, 0.0) + (weight(e) if weight else 1.0)
    pts = [((k[0] + 0.5) * cell, (k[1] + 0.5) * cell, v) for k, v in g.items()]
    return g, pts


def dwell(events, radius=6.0, min_seconds=8.0):
    """Stationary stretches per player (camping / AFK / stuck). Returns [{p, seconds, id, arch}]."""
    by = {}
    for e in events:
        if e["type"] == "pos" and e["p"]:
            by.setdefault(e["id"], []).append(e)
    out = []
    for pid, evs in by.items():
        anchor, start, last = None, 0.0, 0.0
        for e in evs:
            if anchor is None or math.dist(e["p"], anchor) > radius or e["t"] - last > 5.0:
                if anchor is not None and last - start >= min_seconds:
                    out.append({"p": anchor, "seconds": round(last - start, 1), "id": pid, "arch": evs[0].get("arch")})
                anchor, start = e["p"], e["t"]
            last = e["t"]
        if anchor is not None and last - start >= min_seconds:
            out.append({"p": anchor, "seconds": round(last - start, 1), "id": pid, "arch": evs[0].get("arch")})
    return out


def summary(events, meta=None):
    n = {}
    for e in events:
        n[e["type"]] = n.get(e["type"], 0) + 1
    players = {e["id"] for e in events}
    dur = (events[-1]["t"] - events[0]["t"]) if events else 0.0
    arch = {}
    for e in events:
        a = e.get("arch") or "unknown"
        r = arch.setdefault(a, {"kills": 0, "deaths": 0, "players": set(), "ability": 0})
        r["players"].add(e["id"])
        if e["type"] == "kill":
            r["kills"] += 1
        elif e["type"] == "death":
            r["deaths"] += 1
        elif e["type"] == "ability":
            r["ability"] += 1
    arch_rows = [{"archetype": a, "players": len(r["players"]), "kills": r["kills"], "deaths": r["deaths"],
                  "kd": round(r["kills"] / float(r["deaths"]), 2) if r["deaths"] else None, "ability_uses": r["ability"]}
                 for a, r in sorted(arch.items())]
    cps = {}
    for e in events:
        if e["type"] in ("checkpoint", "fall"):
            cid = str(e["data"].get("checkpoint", e["data"].get("index", "?")))
            r = cps.setdefault(cid, {"pass": 0, "fail": 0, "falls": 0})
            if e["type"] == "fall":
                r["falls"] += 1
            elif e["data"].get("result") == "fail":
                r["fail"] += 1
            else:
                r["pass"] += 1
    cp_rows = [{"checkpoint": c, **r, "fail_rate": round((r["fail"] + r["falls"]) / float(max(1, r["pass"] + r["fail"] + r["falls"])), 2)}
               for c, r in sorted(cps.items(), key=lambda kv: (len(kv[0]), kv[0]))]
    laps = sorted(float(e["data"]["seconds"]) for e in events if e["type"] == "lap" and "seconds" in e["data"])
    lap_stats = None
    if laps:
        lap_stats = {"count": len(laps), "best": laps[0], "median": laps[len(laps) // 2], "p90": laps[min(len(laps) - 1, int(len(laps) * 0.9))]}
    obj = {}
    for e in events:
        if e["type"] == "objective":
            k = str(e["data"].get("objective", "?"))
            obj[k] = obj.get(k, 0) + 1
    spawn_deaths = _deaths_after_spawn(events)
    caveats = []
    if len(players) < 8:
        caveats.append("only %d player session(s): patterns are anecdotal, look for large effects only" % len(players))
    if dur < 300:
        caveats.append("only %.0f s of play recorded" % dur)
    return {"schema": "rld.telemetry.summary/1", "events": len(events), "by_type": n, "players": len(players), "duration_seconds": round(dur, 1),
            "archetypes": arch_rows, "checkpoints": cp_rows, "laps": lap_stats, "objectives": obj,
            "deaths_within_5s_of_spawn": spawn_deaths, "caveats": caveats, "meta": meta or {},
            "method": "telemetry (empirical, from the recorded sessions only)"}


def _deaths_after_spawn(events, window=5.0):
    last = {}
    quick, total = 0, 0
    for e in events:
        if e["type"] == "spawn":
            last[e["id"]] = e["t"]
        elif e["type"] == "death":
            total += 1
            if e["id"] in last and e["t"] - last[e["id"]] <= window:
                quick += 1
    return {"count": quick, "share": round(quick / float(total), 3) if total else None, "window_seconds": window}


def explain(events, analysis, min_area=100.0):
    """Why are parts of the map avoided? Joins traffic with the geometric analysis. Returns areas + reasons."""
    cells = analysis["cells"]["all"]
    size = analysis["cells"]["size"]
    n = len(cells["x"])
    G = size * 2.0
    pos = [e for e in events if e["type"] == "pos" and e["p"]]
    warnings = []
    if len(pos) < 300:
        warnings.append("only %d position samples: 'avoided' may just mean 'not sampled yet'" % len(pos))
    traffic = {}
    for e in pos:
        k = (int(math.floor(e["p"][0] / G)), int(math.floor(e["p"][2] / G)), int(round(e["p"][1] / 8.0)))
        traffic[k] = traffic.get(k, 0) + 1
    deaths = [e["p"] for e in events if e["type"] == "death" and e["p"]]

    def t_of(i):
        kx, kz, ky = int(math.floor(cells["x"][i] / G)), int(math.floor(cells["z"][i] / G)), int(round((cells["y"][i] + 2.5) / 8.0))
        tot = 0
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    tot += traffic.get((kx + dx, kz + dz, ky + dy), 0)
        return tot

    playable = cells.get("playable") or [1] * n
    tr = [t_of(i) if playable[i] else -1 for i in range(n)]
    used = [i for i in range(n) if tr[i] > 0]
    unused = [i for i in range(n) if tr[i] == 0]
    if not used:
        return {"schema": "rld.telemetry.explain/1", "areas": [], "warnings": warnings + ["no position samples fall on the analysed map: wrong map or coordinate offset?"],
                "used_share": 0.0}
    st = cells.get("spawn_time") or [None] * n

    def med(vals):
        vals = sorted(v for v in vals if v is not None)
        return vals[len(vals) // 2] if vals else None

    def p75(vals):
        vals = sorted(v for v in vals if v is not None)
        return vals[int(len(vals) * 0.75)] if vals else None

    ref = {"spawn_time_med": med(st[i] for i in used), "spawn_time_p75": p75(st[i] for i in used),
           "cover_p75": p75(cells["cover_distance"][i] for i in used), "width_med": med(cells["width"][i] for i in used)}
    vis_idx = analysis["cells"].get("vis_index", [])
    exposure = dict(zip(vis_idx, analysis["cells"].get("vis", {}).get("exposure", [])))
    exp_p75 = p75(exposure.get(i) for i in used) if exposure else None
    dead_ends = [f for f in analysis.get("findings", []) if f["type"] in ("dead_end", "chokepoint", "exposed_crossing", "long_sightline", "inaccessible_region", "player_trap")]
    death_rate_map = len(deaths) / float(max(1, len(pos)))
    areas = []
    P = lambda i: (cells["x"][i], cells["y"][i], cells["z"][i])
    for grp in cluster_points(unused, P, size * 1.6):
        area = len(grp) * size * size
        if area < min_area:
            continue
        ctr = centroid([P(i) for i in grp])
        reasons = []
        s_mean = _mean(st[i] for i in grp)
        if s_mean is not None and ref["spawn_time_p75"] is not None and s_mean > ref["spawn_time_p75"] * 1.15:
            reasons.append({"reason": "far_from_spawn", "text": "%.1f s from the nearest spawn; used areas have a median of %.1f s" % (s_mean, ref["spawn_time_med"]),
                            "evidence": {"mean_seconds": round(s_mean, 1), "used_median": ref["spawn_time_med"]},
                            "fix": "Add a spawn, shortcut or fast-travel link, or move an objective/reward here."})
        off = sum(1 for i in grp if cells["route_usage"][i] == 0) / float(len(grp))
        if off > 0.95:
            reasons.append({"reason": "off_every_route", "text": "no shortest route between spawns and objectives passes through it",
                            "evidence": {"off_route_share": round(off, 2)}, "fix": "Give players a reason to come: objective, pickup, power position, or make it the fastest flank."})
        near = [f for f in dead_ends if f["pos"] and math.dist(f["pos"], ctr) < max(24.0, math.sqrt(area))]
        for f in near[:3]:
            reasons.append({"reason": f["type"], "text": "audit finding %s nearby: %s" % (f.get("id", ""), f["title"]), "evidence": f["evidence"],
                            "fix": f["recommendation"]})
        ex = _mean(exposure.get(i) for i in grp)
        if ex is not None and exp_p75 is not None and ex > exp_p75 * 1.2:
            reasons.append({"reason": "over_exposed", "text": "visible from %.0f%% of the map on average (used areas p75: %.0f%%)" % (ex * 100, exp_p75 * 100),
                            "evidence": {"exposure": round(ex, 3)}, "fix": "Add cover or break the long lines into it."})
        cv = _mean(cells["cover_distance"][i] for i in grp)
        if cv is not None and ref["cover_p75"] is not None and cv > max(16.0, ref["cover_p75"] * 1.5):
            reasons.append({"reason": "no_cover", "text": "%.0f studs to the nearest cover on average" % cv, "evidence": {"cover_distance": round(cv, 1)},
                            "fix": "Add cover at the edges and one piece mid-way."})
        dn = sum(1 for d in deaths if math.dist(d, ctr) < max(20.0, math.sqrt(area) * 0.8))
        tn = sum(tr[i] for i in used if math.dist(P(i), ctr) < max(20.0, math.sqrt(area) * 0.8) + 12.0)
        if dn >= 3 and tn and dn / float(tn) > 3.0 * death_rate_map:
            reasons.append({"reason": "deadly_approach", "text": "%d deaths at its edge: %.1fx the map-wide death rate per visit" % (dn, (dn / float(tn)) / max(death_rate_map, 1e-9)),
                            "evidence": {"deaths": dn}, "fix": "Find who is killing from where (kill events) and add counterplay on that line."})
        if not reasons:
            reasons.append({"reason": "no_geometric_cause", "text": "geometry looks comparable to used areas",
                            "evidence": {}, "fix": "Likely perceptual or motivational: unclear entrance, no visible reward, weak landmark. Watch a session and check the wayfinding checklist."})
        areas.append({"centroid": [round(v, 1) for v in ctr], "area": round(area, 1), "cells": len(grp), "reasons": reasons})
    areas.sort(key=lambda a: -a["area"])
    return {"schema": "rld.telemetry.explain/1", "areas": areas[:12], "warnings": warnings,
            "used_share": round(len(used) / float(len(used) + len(unused)), 3),
            "reference": ref, "position_samples": len(pos),
            "method": "telemetry joined with geometric analysis; correlation, not proof of cause"}


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def telemetry_findings(events, summ):
    out = []
    sd = summ["deaths_within_5s_of_spawn"]
    if sd["share"] is not None and sd["count"] >= 5 and sd["share"] > 0.15:
        out.append(finding("telemetry_spawn_deaths", "major", None, "%.0f%% of deaths happen within %.0f s of spawning" % (sd["share"] * 100, sd["window_seconds"]),
                           sd, "Cross-check with the spawn exposure audit and the death heatmap around spawns.", method="telemetry"))
    for r in summ["checkpoints"]:
        tot = r["pass"] + r["fail"] + r["falls"]
        if tot >= 10 and r["fail_rate"] > 0.5:
            out.append(finding("telemetry_checkpoint_wall", "major", None, "Checkpoint %s: %.0f%% of attempts fail (%d attempts)" % (r["checkpoint"], r["fail_rate"] * 100, tot),
                               r, "Inspect the jumps before it: compare with the obby envelope report.", method="telemetry"))
    kds = [r for r in summ["archetypes"] if r["kd"] is not None and r["deaths"] >= 10 and r["archetype"] != "unknown"]
    if len(kds) >= 2:
        hi, lo = max(kds, key=lambda r: r["kd"]), min(kds, key=lambda r: r["kd"])
        if lo["kd"] > 0 and hi["kd"] / lo["kd"] > 2.0:
            out.append(finding("telemetry_archetype_gap", "minor", None, "K/D spread %.1fx between '%s' (%.2f) and '%s' (%.2f)" % (hi["kd"] / lo["kd"], hi["archetype"], hi["kd"], lo["archetype"], lo["kd"]),
                               {"high": hi, "low": lo}, "Split heatmaps by archetype; check the map's range mix and mobility shortcuts before touching character balance.",
                               method="telemetry", false_positive="Skill and pick-rate differences; small samples."))
    return out


# ---------------------------------------------------------------------------------------------
# synthetic bots (pipeline testing and offline what-if only)
# ---------------------------------------------------------------------------------------------
def simulate(nav, layout, profile, bots=8, seconds=240.0, seed=1, dt=0.5, wander=0.2):
    """Route-following bots with line-of-sight eliminations. NOT a model of human choice or skill."""
    rng = random.Random(seed)
    archs = profile["archetypes"]
    spawns = [m for m in layout.spawns() if nav.nearest(m["pos"]) is not None]
    if not spawns:
        raise ValueError("simulate needs at least one spawn marker on walkable ground")
    teams = layout.teams()
    goals = [nav.nearest(m["pos"]) for m in layout.markers if m.get("kind") in ("objective", "pickup", "poi", "shop", "checkpoint")]
    goals = [g for g in goals if g is not None] + [nav.nearest(m["pos"]) for m in spawns]
    rng_range = profile["combat"]["mid_range"]
    ev = []
    B = []
    for b in range(bots):
        team = teams[b % len(teams)] if len(teams) >= 2 else None
        B.append({"id": "bot%02d" % b, "team": team, "arch": archs[b % len(archs)], "path": [], "k": 0, "cell": None, "frac": 0.0})

    def respawn(b, t):
        opts = [m for m in spawns if b["team"] is None or str(m.get("team")) == b["team"]] or spawns
        m = rng.choice(opts)
        b["cell"] = nav.nearest(m["pos"])
        b["path"], b["k"] = [], 0
        ev.append({"t": round(t, 2), "type": "spawn", "p": [round(v, 1) for v in nav.pos(b["cell"])], "id": b["id"], "team": b["team"], "arch": b["arch"]["name"]})

    for b in B:
        respawn(b, 0.0)
    t = 0.0
    while t < seconds:
        for b in B:
            if b["k"] >= len(b["path"]) - 1:
                tgt = rng.randrange(len(nav)) if rng.random() < wander else rng.choice(goals)
                tt, path, _ = route(nav, b["arch"], b["cell"], tgt, g=profile["world"]["gravity"])
                b["path"], b["k"], b["frac"] = (path if tt < INF and len(path) > 1 else [b["cell"]]), 0, 0.0
            budget = travel_speed(b["arch"]) * dt
            while budget > 0 and b["k"] < len(b["path"]) - 1:
                a, c = b["path"][b["k"]], b["path"][b["k"] + 1]
                d = math.dist(nav.pos(a), nav.pos(c)) or 0.01
                if budget >= d:
                    budget -= d
                    b["k"] += 1
                    b["cell"] = c
                else:
                    budget = 0
            ev.append({"t": round(t, 2), "type": "pos", "p": [round(v, 1) for v in nav.pos(b["cell"])], "id": b["id"], "team": b["team"], "arch": b["arch"]["name"]})
        if int(t / dt) % 2 == 0:
            for i, a in enumerate(B):
                for c in B[i + 1:]:
                    if a["team"] is not None and a["team"] == c["team"]:
                        continue
                    pa, pc = nav.pos(a["cell"], a["arch"]["eye_height"]), nav.pos(c["cell"], 2.5)
                    if math.dist(pa, pc) <= rng_range and nav.scene.segment_clear(pa, pc, "sight") and rng.random() < 0.25:
                        win, lose = (a, c) if rng.random() < 0.5 else (c, a)
                        ev.append({"t": round(t, 2), "type": "kill", "p": [round(v, 1) for v in nav.pos(win["cell"])], "id": win["id"], "team": win["team"], "arch": win["arch"]["name"]})
                        ev.append({"t": round(t, 2), "type": "death", "p": [round(v, 1) for v in nav.pos(lose["cell"])], "id": lose["id"], "team": lose["team"], "arch": lose["arch"]["name"]})
                        respawn(lose, t + dt)
        t += dt
    return ev
