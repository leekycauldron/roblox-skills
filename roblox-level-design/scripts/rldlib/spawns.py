"""Spawn safety: visibility into spawns, enemy arrival, exits, clustering, dynamic-spawn simulation."""
import math
import random

from .findings import finding
from .model import travel_speed
from .nav import time_field, INF, WALK


def analyse(nav, layout, profile, arch, vis_samples, key_cells, exposure, opts=None):
    opts = opts or {}
    sc = nav.scene
    g = profile["world"]["gravity"]
    c = profile["combat"]
    eye, chest = arch["eye_height"], arch.get("chest_height", 2.5)
    rng_long = float(opts.get("threat_range") or c["max_sightline"])
    prot = float(profile["respawn"].get("protection_seconds") or 0.0)
    camp_s = float(opts.get("camp_seconds", 6.0))
    exit_d = float(opts.get("exit_distance", 24.0))
    spawns = layout.spawns()
    teams = layout.teams()
    team_mode = len(teams) >= 2
    v = travel_speed(arch)
    X, Y, Z = nav.X, nav.Y, nav.Z
    findings, per = [], []
    enemy_field = {}
    if team_mode:
        for t in teams:
            cells = [key_cells[m["id"]] for m in spawns if str(m.get("team")) != t and m.get("team") not in (None, "") and key_cells.get(m["id"]) is not None]
            enemy_field[t] = time_field(nav, arch, cells, g=g) if cells else None
    vis_by_spawn = {}
    for m in spawns:
        cs = key_cells.get(m["id"])
        rec = {"id": m["id"], "team": m.get("team"), "pos": m["pos"], "cell": cs}
        if cs is None:
            findings.append(finding("spawn_off_nav", "critical", m["pos"], "Spawn '%s' is not on walkable ground" % m["id"], {},
                                    "Move it onto a standable surface with %.0f studs of headroom." % arch["height"], method="nav-estimate"))
            per.append(rec)
            continue
        sp = nav.pos(cs)
        s_chest = (sp[0], sp[1] + chest, sp[2])
        seen_from = []
        for j in vis_samples:
            d = math.sqrt((X[j] - sp[0]) ** 2 + (Y[j] - sp[1]) ** 2 + (Z[j] - sp[2]) ** 2)
            if d > rng_long or d < 1.0:
                continue
            if sc.segment_clear((X[j], Y[j] + eye, Z[j]), s_chest, "sight"):
                seen_from.append((j, d))
        vis_by_spawn[m["id"]] = seen_from
        own = time_field(nav, arch, [cs], g=g, limit=exit_d / v + 4.0)
        ef = enemy_field.get(str(m.get("team"))) if team_mode else None
        # threats: positions with a line onto the spawn that the enemy can stand on
        threats = [(j, d) for (j, d) in seen_from if (ef is None or ef[j] < INF) and own[j] > 1.5]
        elevated = [(j, d) for (j, d) in threats if Y[j] >= sp[1] + 6.0]
        t_los = min([ef[j] for (j, d) in threats], default=INF) if ef else None
        t_reach = ef[cs] if ef else None
        # exits: clusters of the travel-distance frontier
        ring = [i for i in range(len(nav)) if exit_d <= own[i] * v < exit_d + nav.cell * 1.6]
        exits = _cluster_adjacent(nav, ring)
        # exposure along the first seconds out of spawn
        near = [i for i in vis_samples if own[i] <= prot + 2.0]
        exp_exit = sum(exposure.get(i, 0.0) for i in near) / len(near) if near else None
        rec.update({
            "visible_from_cells": len(threats),
            "visible_from_share": round(len(threats) / float(len(vis_samples) or 1), 3),
            "farthest_threat": round(max([d for (_, d) in threats], default=0.0), 1),
            "elevated_overlooks": len(elevated),
            "enemy_time_to_line_of_sight": None if t_los in (None, INF) else round(t_los, 2),
            "enemy_time_to_spawn": None if t_reach in (None, INF) else round(t_reach, 2),
            "exits": sum(e[3] for e in exits),
            "exit_path_exposure": None if exp_exit is None else round(exp_exit, 3),
        })
        # spawn-to-spawn direct line
        direct = []
        for o in spawns:
            if o is m or (team_mode and str(o.get("team")) == str(m.get("team"))):
                continue
            co = key_cells.get(o["id"])
            if co is None:
                continue
            d = math.sqrt(sum((nav.pos(co)[k] - sp[k]) ** 2 for k in range(3)))
            if d <= rng_long and sc.segment_clear(nav.pos(co, eye), s_chest, "sight"):
                direct.append({"spawn": o["id"], "distance": round(d, 1)})
        rec["direct_line_to_enemy_spawns"] = direct
        same = [o for o in spawns if o is not m and (not team_mode or str(o.get("team")) == str(m.get("team")))]
        rec["nearest_friendly_spawn"] = round(min([math.dist(o["pos"], m["pos"]) for o in same], default=0.0), 1) if same else None
        per.append(rec)
        # ---- findings -------------------------------------------------------------------
        if direct and team_mode:
            findings.append(finding(
                "spawn_sees_spawn", "critical", sp, "Spawn '%s' has a direct line to enemy spawn '%s' (%.0f studs)" % (m["id"], direct[0]["spawn"], direct[0]["distance"]),
                {"lines": direct}, "Put a full-height wall or offset the spawns so neither can be shot on arrival.", confidence="high"))
        share = rec["visible_from_share"]
        los_fast = t_los is not None and t_los != INF and t_los <= max(camp_s, prot + 2.0)
        # free-for-all: any single spawn may be watched; the picker's choice is judged by the simulation below
        flag = (share >= 0.12 or los_fast or elevated) if team_mode else share >= 0.30
        if threats and flag:
            worst = max(threats, key=lambda jd: (Y[jd[0]] - sp[1]) * 2.0 + jd[1] * 0.05 - (ef[jd[0]] if ef else 0) * 0.5)
            sev = "critical" if (share >= 0.25 or (los_fast and share >= 0.08)) else "major" if (share >= 0.12 or los_fast) else "minor"
            if not team_mode:
                sev = "major"
            why = []
            if share >= 0.12:
                why.append("visible from %.0f%% of sampled positions" % (share * 100))
            if los_fast:
                why.append("an enemy can have a line on it %.1f s after spawning" % t_los)
            if elevated:
                why.append("%d elevated overlook position(s)" % len(elevated))
            findings.append(finding(
                "exposed_spawn", sev, sp, "Spawn '%s' is exposed: %s" % (m["id"], "; ".join(why)),
                {"visible_from_share": share, "threat_positions": len(threats), "elevated_overlooks": len(elevated),
                 "enemy_time_to_line_of_sight": rec["enemy_time_to_line_of_sight"], "enemy_time_to_spawn": rec["enemy_time_to_spawn"],
                 "worst_threat_position": [round(q, 1) for q in nav.pos(worst[0])], "worst_threat_distance": round(worst[1], 1),
                 "protection_seconds": prot},
                "Block the line from %s with a wall or angled exit, add a second covered exit, or move the spawn deeper behind cover."
                % [round(q, 1) for q in nav.pos(worst[0])],
                false_positive="Spawn protection, one-way spawn doors or spawn-room shields not present in the geometry."))
        n_exits = sum(e[3] for e in exits)
        if n_exits <= 1 and len(spawns) > 1 and len(nav) * nav.cell ** 2 > 4 * exit_d * exit_d:
            findings.append(finding(
                "spawn_single_exit", "major" if team_mode else "minor", sp,
                "Spawn '%s' has %d exit direction(s) within %.0f studs" % (m["id"], n_exits, exit_d),
                {"exits": n_exits, "exit_centroids": [[round(q, 1) for q in e[:3]] for e in exits]},
                "Provide two exits facing different lanes (one invites camping; three leaves little cover).", method="nav-estimate",
                false_positive="Single-exit spawn rooms are fine when the exit is covered and enemies cannot reach it quickly."))
        if team_mode and t_reach not in (None, INF) and t_reach < camp_s:
            findings.append(finding(
                "spawn_rush", "major", sp, "Enemies reach spawn '%s' %.1f s after spawning" % (m["id"], t_reach),
                {"enemy_time_to_spawn": round(t_reach, 2), "threshold": camp_s},
                "Lengthen the enemy route or move the spawn back.", method="nav-estimate"))
    # ---- clustering -----------------------------------------------------------------------------
    pts = [m for m in spawns if key_cells.get(m["id"]) is not None]
    need = profile["players"]["max"]
    cap = {}
    for m in spawns:
        cap[str(m.get("team"))] = cap.get(str(m.get("team")), 0) + 1
    if spawns and len(spawns) < need and not team_mode:
        findings.append(finding(
            "spawn_count", "minor", spawns[0]["pos"], "%d spawn points for up to %d players" % (len(spawns), need),
            {"spawns": len(spawns), "max_players": need},
            "Free-for-all maps want roughly 2-3x as many spawn points as players so the picker has safe choices.", method="heuristic"))
    if not team_mode and len(pts) >= 3:
        nn = [min(math.dist(a["pos"], b["pos"]) for b in pts if b is not a) for a in pts]
        tight = [a for a, d in zip(pts, nn) if d < 16.0]
        if len(tight) >= max(2, len(pts) // 3):
            findings.append(finding(
                "spawn_clustering", "minor", tight[0]["pos"], "%d of %d spawns sit within 16 studs of another" % (len(tight), len(pts)),
                {"nearest_neighbour_min": round(min(nn), 1), "nearest_neighbour_median": round(sorted(nn)[len(nn) // 2], 1)},
                "Spread spawns so a dynamic picker has spatially distinct options.", method="heuristic"))
    # ---- dynamic / FFA simulation --------------------------------------------------------------
    sim = None
    if spawns and (not team_mode or profile["respawn"].get("mode") == "dynamic"):
        sim = simulate_dynamic(nav, profile, per, vis_by_spawn, vis_samples, opts)
        if sim["p_any_safe"] < 0.9:
            worst = min(sim["per_spawn"], key=lambda r: r["p_safe"])
            pos = [p for p in per if p["id"] == worst["id"]][0]["pos"]
            findings.append(finding(
                "dynamic_spawn_unsafe", "major" if sim["p_any_safe"] < 0.7 else "minor", pos,
                "With %d enemies placed at random, no safe spawn exists in %.0f%% of %d trials"
                % (sim["enemies"], (1 - sim["p_any_safe"]) * 100, sim["trials"]),
                {k: sim[k] for k in ("p_any_safe", "mean_safe_spawns", "enemies", "trials", "seed", "min_distance")},
                "Add spawns in visually isolated pockets; the least safe is '%s' (safe in %.0f%% of trials)." % (worst["id"], worst["p_safe"] * 100),
                method="heuristic", confidence="low",
                false_positive="Enemies are placed uniformly at random; real distributions cluster around objectives. Re-run with telemetry weights."))
    safe = [p for p in per if p.get("cell") is not None]
    metrics = {
        "spawn.count": len(spawns),
        "spawn.exposed": sum(1 for f in findings if f["type"] == "exposed_spawn"),
        "spawn.critical": sum(1 for f in findings if f["type"] in ("exposed_spawn", "spawn_sees_spawn") and f["severity"] == "critical"),
        "spawn.visible_share_max": max([p.get("visible_from_share", 0.0) for p in safe], default=None),
        "spawn.visible_share_mean": round(sum(p.get("visible_from_share", 0.0) for p in safe) / len(safe), 3) if safe else None,
        "spawn.enemy_los_seconds_min": min([p["enemy_time_to_line_of_sight"] for p in safe if p.get("enemy_time_to_line_of_sight") is not None], default=None),
        "spawn.enemy_reach_seconds_min": min([p["enemy_time_to_spawn"] for p in safe if p.get("enemy_time_to_spawn") is not None], default=None),
        "spawn.exits_min": min([p.get("exits", 0) for p in safe], default=None),
        "spawn.p_any_safe": sim["p_any_safe"] if sim else None,
    }
    return {"spawns": per, "simulation": sim, "metrics": metrics, "findings": findings, "vis_by_spawn": vis_by_spawn}


def _cluster_adjacent(nav, idx):
    s = set(idx)
    seen, out = set(), []
    for a in idx:
        if a in seen:
            continue
        grp = [a]
        seen.add(a)
        for x in grp:
            for dx in (-2, -1, 0, 1, 2):
                for dz in (-2, -1, 0, 1, 2):
                    for b in nav.index.get((nav.IX[x] + dx, nav.IZ[x] + dz), ()):
                        if b in s and b not in seen and abs(nav.Y[b] - nav.Y[x]) < 6.0:
                            seen.add(b)
                            grp.append(b)
        n = float(len(grp))
        # a wide open frontier counts as several exits (one per ~30 studs of arc)
        out.append((sum(nav.X[i] for i in grp) / n, sum(nav.Y[i] for i in grp) / n, sum(nav.Z[i] for i in grp) / n,
                    1 + int(len(grp) * nav.cell / 30.0)))
    return out


def simulate_dynamic(nav, profile, per, vis_by_spawn, vis_samples, opts):
    """Monte-Carlo over random enemy placements. A spawn is safe when no enemy sees it within range
    and none stands inside the minimum distance."""
    seed = int(opts.get("seed", 1337))
    trials = int(opts.get("trials", 300))
    enemies = int(opts.get("enemies") or max(1, profile["players"]["typical"] - 1))
    min_d = float(opts.get("min_spawn_distance", 30.0))
    weights = opts.get("weights")
    rng = random.Random(seed)
    usable = [p for p in per if p.get("cell") is not None]
    vis = {p["id"]: {j for (j, d) in vis_by_spawn.get(p["id"], [])} for p in usable}
    close = {}
    for p in usable:
        sp = nav.pos(p["cell"])
        close[p["id"]] = {j for j in vis_samples if (nav.X[j] - sp[0]) ** 2 + (nav.Y[j] - sp[1]) ** 2 + (nav.Z[j] - sp[2]) ** 2 < min_d * min_d}
    safe_count = {p["id"]: 0 for p in usable}
    any_safe = 0
    total_safe = 0
    w = [weights.get(j, 0.0) + 1e-6 for j in vis_samples] if isinstance(weights, dict) else None
    for _ in range(trials):
        placed = set(rng.choices(vis_samples, weights=w, k=enemies)) if vis_samples else set()
        n_safe = 0
        for p in usable:
            if not (placed & vis[p["id"]]) and not (placed & close[p["id"]]):
                safe_count[p["id"]] += 1
                n_safe += 1
        total_safe += n_safe
        if n_safe:
            any_safe += 1
    return {
        "trials": trials, "enemies": enemies, "seed": seed, "min_distance": min_d,
        "p_any_safe": round(any_safe / float(trials), 3), "mean_safe_spawns": round(total_safe / float(trials), 2),
        "per_spawn": [{"id": p["id"], "p_safe": round(safe_count[p["id"]] / float(trials), 3)} for p in usable],
        "placement": "telemetry-weighted" if w else "uniform over walkable samples",
    }
