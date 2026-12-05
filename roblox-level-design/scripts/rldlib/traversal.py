"""Travel times between key locations for every archetype, alternative routes, fairness."""
import math

from .findings import finding
from .model import travel_speed
from .nav import time_field, route, ability_shortcut, AirNav, INF, KIND_NAMES, WALK


def key_groups(layout, nav):
    """Group markers into sources/targets. Returns (key_cells, sources, targets)."""
    key_cells = {}
    for m in layout.markers:
        if m.get("kind") in ("spawn", "objective", "pickup", "checkpoint", "landmark", "shop", "teleporter", "poi"):
            key_cells[m["id"]] = nav.nearest(m["pos"])
    sources = {}
    for m in layout.spawns():
        team = m.get("team")
        g = "spawn:%s" % team if team not in (None, "") else "spawn:%s" % m["id"]
        sources.setdefault(g, []).append(m)
    if len(sources) > 6:  # free-for-all with many individual spawns: treat as one pool
        sources = {"spawn:any": layout.spawns()}
    targets = {}
    for m in layout.markers:
        if m.get("kind") in ("objective", "pickup", "shop", "poi") or (m.get("kind") == "checkpoint" and m.get("key")):
            targets["%s:%s" % (m["kind"], m["id"])] = m
    return key_cells, sources, targets


def _band(nav, path, rings=2, keep_ends=0.2):
    if len(path) < 8:
        return set()
    a, b = int(len(path) * keep_ends), int(len(path) * (1 - keep_ends))
    blocked = set(path[a:b])
    frontier = list(blocked)
    for _ in range(rings):
        nxt = []
        for i in frontier:
            for (j, k, h, dy) in nav.adj[i]:
                if k == WALK and j not in blocked:
                    blocked.add(j)
                    nxt.append(j)
        frontier = nxt
    return blocked


def _arrive(field, near, v):
    """Arrival time at a marker: best nearby cell plus the straight residual to the marker itself."""
    return min([field[c] + d / v for (c, d) in near] or [INF])


def _path_len(nav, path):
    return sum(math.sqrt((nav.X[a] - nav.X[b]) ** 2 + (nav.Y[a] - nav.Y[b]) ** 2 + (nav.Z[a] - nav.Z[b]) ** 2)
               for a, b in zip(path, path[1:]))


def analyse(nav, layout, profile, vis_samples, opts=None):
    opts = opts or {}
    g = profile["world"]["gravity"]
    archs = profile["archetypes"]
    base = archs[0]
    key_cells, sources, targets = key_groups(layout, nav)
    rows, routes, findings = [], [], []
    fields = {}
    air = None
    src_names = sorted(sources)
    # targets also include the other spawn groups (team maps)
    pair_targets = dict(targets)
    for s in src_names:
        pair_targets[s] = None
    for a in archs:
        for s in src_names:
            cells = [key_cells[m["id"]] for m in sources[s] if key_cells.get(m["id"]) is not None]
            v = travel_speed(a)
            seeds = [(c, d / v) for m in sources[s] if key_cells.get(m["id"]) is not None for (c, d) in nav.near_cells(m["pos"])]
            fields[(a["name"], s)] = (time_field(nav, a, seeds, g=g) if cells else None, cells)
    for s in src_names:
        f0, cells0 = fields[(base["name"], s)]
        if not cells0:
            continue
        for tname in sorted(pair_targets):
            if tname == s:
                continue
            if tname.startswith("spawn:"):
                tcells = [key_cells[m["id"]] for m in sources[tname] if key_cells.get(m["id"]) is not None]
                tpos = [m["pos"] for m in sources[tname]]
            else:
                tcells = [key_cells.get(targets[tname]["id"])]
                tpos = [targets[tname]["pos"]]
            tcells = [c for c in tcells if c is not None]
            if not tcells:
                continue
            tc = min(tcells, key=lambda c: f0[c])
            tnear = [cd for p in tpos for cd in nav.near_cells(p)]
            # representative source spawn for route drawing
            sc_best, best_t, best_path, best_k = None, INF, [], []
            for c in cells0:
                t, p, k = route(nav, base, c, tc, g=g)
                if t < best_t:
                    sc_best, best_t, best_path, best_k = c, t, p, k
            alts = []
            if best_path:
                routes.append(best_path)
                blocked = _band(nav, best_path)
                prev_paths = [best_path]
                for _ in range(2):
                    if not blocked:
                        break
                    t2, p2, k2 = route(nav, base, sc_best, tc, g=g, blocked=blocked)
                    if t2 == INF or t2 > 2.5 * best_t:
                        break
                    alts.append(round(t2, 2))
                    routes.append(p2)
                    prev_paths.append(p2)
                    blocked = blocked | _band(nav, p2)
            base_t = _arrive(f0, tnear, travel_speed(base))
            for a in archs:
                fa, ca = fields[(a["name"], s)]
                if fa is None:
                    continue
                t = _arrive(fa, tnear, travel_speed(a))
                via = "ground"
                method = "nav-estimate"
                detail = {}
                if a.get("can_fly"):
                    if air is None:
                        air = AirNav(nav.scene, cell=max(4.0, nav.cell * 2), ceiling=opts.get("fly_ceiling"))
                    src_c = sc_best if sc_best is not None else ca[0]
                    ft, fpath = air.fly_time(nav.pos(src_c, a["eye_height"]), nav.pos(tc, a["eye_height"]),
                                             float(a.get("fly_speed") or travel_speed(a)))
                    if ft < t:
                        t, via = ft, "fly"
                        detail["fly_path"] = [[round(v, 1) for v in p] for p in fpath[::max(1, len(fpath) // 12)]]
                for ab in ("teleport", "grapple"):
                    if a.get(ab):
                        dT = time_field(nav, a, [tc], reverse=True, g=g)
                        hop = ability_shortcut(nav, a, fa, dT, vis_samples, ab, g=g)
                        if hop and hop["time"] < t:
                            t, via = hop["time"], ab
                            detail["hop"] = {"from": [round(v, 1) for v in nav.pos(hop["from"])], "to": [round(v, 1) for v in nav.pos(hop["to"])]}
                if via == "ground" and a is not base and t < INF and t < base_t * 0.98:
                    tt, pp, kk = route(nav, a, min(ca, key=lambda c: 0 if c == sc_best else 1), tc, g=g)
                    used = sorted({KIND_NAMES[k] for k in kk if k != WALK})
                    via = "+".join(used) if used else "speed"
                    special = [(pp[q], pp[q + 1]) for q in range(len(kk)) if KIND_NAMES[kk[q]] == "gap"]
                    if special:
                        detail["gap_at"] = [round(v, 1) for v in nav.pos(special[0][0])]
                row = {"from": s, "to": tname, "archetype": a["name"], "seconds": None if t == INF else round(t, 2),
                       "via": via, "method": method, "base_seconds": None if base_t == INF else round(base_t, 2)}
                if a is base:
                    row["distance"] = round(_path_len(nav, best_path), 1) if best_path else None
                    row["alt_route_seconds"] = alts
                    row["route_kinds"] = sorted({KIND_NAMES[k] for k in best_k})
                row.update(detail)
                rows.append(row)
                if a is not base and t < INF and base_t < INF and base_t - t >= 3.0 and t <= 0.6 * base_t:
                    # compensate for plain speed difference: only geometry-driven advantages are findings
                    speed_ratio = travel_speed(base) / travel_speed(a)
                    if t <= 0.75 * base_t * speed_ratio or via in ("fly", "teleport", "grapple"):
                        pos = detail.get("gap_at") or (detail.get("hop") or {}).get("from") or nav.pos(tc)
                        findings.append(finding(
                            "mobility_shortcut", "major" if tname.startswith(("spawn:", "objective:")) else "minor", pos,
                            "'%s' reaches %s from %s in %.1f s vs %.1f s on foot (%.0f%% faster, via %s)"
                            % (a["name"], tname, s, t, base_t, (1 - t / base_t) * 100, via),
                            {"archetype": a["name"], "seconds": round(t, 2), "base_seconds": round(base_t, 2), "via": via,
                             "from": s, "to": tname, **detail},
                            "Lengthen or cap the shortcut (wider gap, ceiling, blocker), give the base route a comparable option, or make the shortcut exposed/risky.",
                            method="nav-estimate",
                            false_positive="Mobility heroes should be faster; it is a defect when the saving is large enough to arrive before defenders can react."))
                if t == INF and base_t < INF:
                    findings.append(finding(
                        "archetype_blocked", "major", nav.pos(tc), "'%s' cannot reach %s from %s at all" % (a["name"], tname, s),
                        {"archetype": a["name"], "jump_height": a["jump_height"]},
                        "Add a route within this archetype's jump height / abilities.", method="nav-estimate"))
            if base_t == INF and not tname.startswith("spawn:"):
                m = targets[tname]
                findings.append(finding(
                    "unreachable_marker", "critical", m["pos"],
                    "%s cannot be reached from %s by the '%s' archetype" % (tname, s, base["name"]),
                    {"from": s, "to": tname, "archetype": base["name"]},
                    "Open or add a route from this spawn group; check for props or walls sealing a doorway.",
                    method="nav-estimate", confidence="high",
                    false_positive="A scripted door or teleporter that is not in the layout markers."))
    # ---- team fairness -----------------------------------------------------------------------
    teams = [s for s in src_names if not s.endswith(":any")]
    asym_max = 0.0
    if len(teams) >= 2:
        for tname in sorted(targets):
            ts = {}
            for r in rows:
                if r["to"] == tname and r["archetype"] == base["name"] and r["seconds"] is not None and r["from"] in teams:
                    ts[r["from"]] = r["seconds"]
            m = targets[tname]
            owner = m.get("team")
            if len(ts) < 2 or owner not in (None, "", "neutral"):
                continue
            lo, hi = min(ts.values()), max(ts.values())
            asym = (hi - lo) / max(lo, 0.1)
            asym_max = max(asym_max, asym)
            if asym > 0.10 and hi - lo > 1.0:
                findings.append(finding(
                    "unequal_traversal", "major" if asym > 0.2 else "minor", m["pos"],
                    "Teams reach %s %.1f s apart (%s)" % (tname, hi - lo, ", ".join("%s %.1f s" % (k.split(":")[1], v) for k, v in sorted(ts.items()))),
                    {"times": ts, "asymmetry": round(asym, 3), "difference_seconds": round(hi - lo, 2)},
                    "Move the objective or a spawn, or change one team's route length by ~%.0f studs." % ((hi - lo) * travel_speed(base)),
                    method="nav-estimate",
                    false_positive="Attack/defend modes want defenders to arrive first; mark the objective with its owning team."))
    # ---- first contact --------------------------------------------------------------------------
    contact = None
    if len(teams) >= 2:
        fa, _ = fields[(base["name"], teams[0])]
        fb, _ = fields[(base["name"], teams[1])]
        if fa and fb:
            best, bi = INF, None
            for i in range(len(nav)):
                m = max(fa[i], fb[i])
                if m < best:
                    best, bi = m, i
            if bi is not None and best < INF:
                contact = {"seconds": round(best, 2), "pos": [round(v, 1) for v in nav.pos(bi)],
                           "team_a": round(fa[bi], 2), "team_b": round(fb[bi], 2)}
                prot = profile["respawn"].get("protection_seconds") or 0.0
                if best < prot + 1.5:
                    findings.append(finding(
                        "instant_contact", "major", nav.pos(bi), "Teams can meet %.1f s after spawning" % best, contact,
                        "Increase spawn separation or add geometry between spawns.", method="nav-estimate"))
    base_rows = [r for r in rows if r["archetype"] == base["name"] and r["seconds"] is not None]
    obj_rows = [r for r in base_rows if not r["to"].startswith("spawn:")]
    alt_ratios = [min(r["alt_route_seconds"]) / r["seconds"] for r in base_rows if r.get("alt_route_seconds") and r["seconds"]]
    ratios = [r["seconds"] / r["base_seconds"] for r in rows if r["archetype"] != base["name"] and r["seconds"] and r["base_seconds"]]
    metrics = {
        "trav.contact_seconds": contact["seconds"] if contact else None,
        "trav.spawn_to_objective_mean": round(sum(r["seconds"] for r in obj_rows) / len(obj_rows), 2) if obj_rows else None,
        "trav.spawn_to_objective_max": max([r["seconds"] for r in obj_rows], default=None),
        "trav.asymmetry_max": round(asym_max, 3) if len(teams) >= 2 and targets else None,
        "trav.routes_min": min([1 + len(r.get("alt_route_seconds", [])) for r in base_rows], default=None),
        "trav.flank_ratio_mean": round(sum(alt_ratios) / len(alt_ratios), 2) if alt_ratios else None,
        "trav.mobility_best_ratio": round(min(ratios), 2) if ratios else None,
        "trav.mobility_shortcuts": sum(1 for f in findings if f["type"] == "mobility_shortcut"),
        "trav.unequal": sum(1 for f in findings if f["type"] == "unequal_traversal"),
    }
    return {"rows": rows, "routes": routes, "key_cells": key_cells, "sources": {k: [m["id"] for m in v] for k, v in sources.items()},
            "contact": contact, "fields": fields, "metrics": metrics, "findings": findings,
            "air_rays": air.rays if air else 0}
