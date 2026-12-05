"""Cover, corridor width, chokepoints, dead ends, regions, accessibility, collision hygiene."""
import math
from collections import deque

from .findings import finding, cluster_points, centroid
from .nav import WALK, DROP, DIRS8, time_field, route, INF

DEFAULTS = {
    "choke_width": 8.0,        # studs; below this a passage is a chokepoint (Roblox curriculum: >= 10 for two players)
    "corridor_width": 14.0,    # studs; at or below this a space is a corridor, above it a room / open space
    "dead_end_depth": 20.0,    # studs of travel into a single-entrance space before it is reported
    "open_crossing": 24.0,     # studs to nearest cover that counts as an exposed crossing
    "cover_radius": 8.0,
    "min_region_cells": 6,
}


def clearance_and_thickness(nav):
    """Chebyshev distance to the nearest walk-boundary, and local passage thickness (cells)."""
    n = len(nav)
    walk_nb = [set() for _ in range(n)]
    for i in range(n):
        for (j, k, h, dy) in nav.adj[i]:
            if k == WALK:
                walk_nb[i].add(j)
                walk_nb[j].add(i)
    clr = [0] * n
    dq = deque()
    for i in range(n):
        if len(walk_nb[i]) < 8:
            clr[i] = 1
            dq.append(i)
    while dq:
        i = dq.popleft()
        for j in walk_nb[i]:
            if clr[j] == 0:
                clr[j] = clr[i] + 1
                dq.append(j)
    # local thickness: every cell takes the largest inscribed square that covers it
    thick = [0] * n
    order = sorted(range(n), key=lambda i: -clr[i])
    ridge = [i for i in order if all(clr[j] <= clr[i] for j in walk_nb[i])]
    for i in ridge:
        r = clr[i]
        seen = {i}
        frontier = [i]
        for _ in range(r - 1):
            nxt = []
            for a in frontier:
                for b in walk_nb[a]:
                    if b not in seen:
                        seen.add(b)
                        nxt.append(b)
            frontier = nxt
        for a in seen:
            if thick[a] < r:
                thick[a] = r
    for i in range(n):
        if thick[i] == 0:
            thick[i] = clr[i]
    return clr, thick, walk_nb


def width_studs(nav, t, radius):
    """Estimated free width of a passage whose local thickness is t cells (+/- one cell)."""
    return (2 * t - 1) * nav.cell + 2.0 * radius * 0.9


def cover_distance(nav, walk_nb, arch):
    """Studs (along walkable cells) from each cell to the nearest sight-blocking cover."""
    sc = nav.scene
    chest = arch.get("chest_height", 2.5)
    n = len(nav)
    dist = [INF] * n
    dq = deque()
    reach = nav.cell * 1.6
    for i in range(n):
        if len(walk_nb[i]) == 8:
            continue
        p = nav.pos(i, chest)
        for (dx, dz) in DIRS8[:4]:
            if sc.raycast(p, (float(dx), 0.0, float(dz)), reach, "sight"):
                dist[i] = 0.0
                dq.append(i)
                break
    while dq:
        i = dq.popleft()
        for j in walk_nb[i]:
            nd = dist[i] + math.hypot(nav.X[i] - nav.X[j], nav.Z[i] - nav.Z[j])
            if nd < dist[j] - 1e-6:
                dist[j] = nd
                dq.append(j)
    return dist


def regions(nav, thick, walk_nb, radius, opts):
    """Segment walkable space into rooms and corridors; build the connectivity graph."""
    n = len(nav)
    cw = opts["corridor_width"]
    is_corr = [width_studs(nav, thick[i], radius) <= cw for i in range(n)]
    lab = [-1] * n
    comps = []
    for s in range(n):
        if lab[s] != -1:
            continue
        cid = len(comps)
        lab[s] = cid
        q = [s]
        for a in q:
            for b in walk_nb[a]:
                if lab[b] == -1 and is_corr[b] == is_corr[s]:
                    lab[b] = cid
                    q.append(b)
        comps.append(q)
    # merge slivers into their best neighbour
    minc = opts["min_region_cells"]
    order = sorted(range(len(comps)), key=lambda c: len(comps[c]))
    alive = [True] * len(comps)
    for cid in order:
        if len(comps[cid]) >= minc:
            continue
        votes = {}
        for a in comps[cid]:
            for b in walk_nb[a]:
                if lab[b] != cid:
                    votes[lab[b]] = votes.get(lab[b], 0) + 1
        if not votes:
            continue
        tgt = max(votes, key=votes.get)
        for a in comps[cid]:
            lab[a] = tgt
        comps[tgt].extend(comps[cid])
        comps[cid] = []
        alive[cid] = False
    remap = {}
    nodes = []
    for cid, cells in enumerate(comps):
        if not cells:
            continue
        remap[cid] = len(nodes)
        ts = [thick[i] for i in cells]
        corr = sum(1 for i in cells if is_corr[i]) > len(cells) / 2.0
        nodes.append({
            "id": len(nodes), "type": "corridor" if corr else "room", "cells": len(cells),
            "area": round(len(cells) * nav.cell * nav.cell, 1),
            "centroid": [round(v, 1) for v in centroid([nav.pos(i) for i in cells])],
            "min_width": round(width_studs(nav, min(ts), radius), 1),
            "mean_width": round(width_studs(nav, sum(ts) / float(len(ts)), radius), 1),
            "level": max(set(nav.LV[i] for i in cells), key=[nav.LV[i] for i in cells].count),
            "markers": [],
        })
    lab = [remap[l] for l in lab]
    edges = {}
    for i in range(n):
        for (j, k, h, dy) in nav.adj[i]:
            a, b = lab[i], lab[j]
            if a == b:
                continue
            key = (min(a, b), max(a, b))
            e = edges.setdefault(key, {"a": key[0], "b": key[1], "links": 0, "kinds": set(), "fwd": False, "rev": False})
            e["links"] += 1
            e["kinds"].add(k)
            if a < b:
                e["fwd"] = True
            else:
                e["rev"] = True
    elist = []
    for e in edges.values():
        e["one_way"] = not (e["fwd"] and e["rev"])
        e["kinds"] = sorted(e["kinds"])
        elist.append(e)
    return lab, nodes, elist


def _graph_adj(nodes, edges):
    adj = {nd["id"]: set() for nd in nodes}
    for e in edges:
        adj[e["a"]].add(e["b"])
        adj[e["b"]].add(e["a"])
    return adj


def disjoint_paths(adj, s, t):
    """Edge-disjoint path count between two region nodes (unit-capacity max flow)."""
    if s == t:
        return 0
    cap = {}
    for a, nb in adj.items():
        for b in nb:
            cap[(a, b)] = 1
    flow = 0
    while flow < 16:
        prev = {s: None}
        q = deque([s])
        while q and t not in prev:
            a = q.popleft()
            for b in adj[a]:
                if b not in prev and cap.get((a, b), 0) > 0:
                    prev[b] = a
                    q.append(b)
        if t not in prev:
            break
        b = t
        while prev[b] is not None:
            a = prev[b]
            cap[(a, b)] -= 1
            cap[(b, a)] = cap.get((b, a), 0) + 1
            b = a
        flow += 1
    return flow


SURFACE_KINDS = ("floor", "platform", "road", "ramp", "stairs", "terrain", "bridge")


def analyse(nav, layout, profile, arch, key_cells, routes, opts=None, playable=None):
    """key_cells: {marker_id: cell}. routes: list of cell-index paths between key locations.
    playable: per-cell bool (reachable from a spawn); metrics are computed over playable cells."""
    o = dict(DEFAULTS)
    o.update(opts or {})
    n = len(nav)
    if playable is None:
        playable = [True] * n
    kind_of = {e.id: e.kind for e in layout.elements}
    radius = arch["radius"]
    clr, thick, walk_nb = clearance_and_thickness(nav)
    cov = cover_distance(nav, walk_nb, arch)
    lab, nodes, edges = regions(nav, thick, walk_nb, radius, o)
    gadj = _graph_adj(nodes, edges)
    findings = []
    width = [width_studs(nav, t, radius) for t in thick]
    usage = [0] * n
    for r in routes:
        for i in r:
            usage[i] += 1
    marker_by_region = {}
    for mid, c in key_cells.items():
        if c is not None:
            nodes[lab[c]]["markers"].append(mid)
            marker_by_region[mid] = lab[c]
    kinds = {m["id"]: m.get("kind") for m in layout.markers}

    # ---- chokepoints ---------------------------------------------------------------------
    narrow = [i for i in range(n) if width[i] <= o["choke_width"] and playable[i]]
    seen = set()
    chokes = []
    nset = set(narrow)
    for s in narrow:
        if s in seen:
            continue
        grp = [s]
        seen.add(s)
        for a in grp:
            for b in walk_nb[a]:
                if b in nset and b not in seen:
                    seen.add(b)
                    grp.append(b)
        traffic = max(usage[i] for i in grp)
        if len(grp) < 2:
            continue
        chokes.append((grp, traffic))
    chokes.sort(key=lambda g: -g[1])
    key_list = [c for c in key_cells.values() if c is not None]
    n_routes = max(1, len(routes))
    for (grp, traffic) in chokes[:12]:
        if traffic == 0:
            continue
        blocked = set(grp)
        src = [c for c in key_list if c not in blocked][:1]
        cut = 0
        if src:
            base_reach = _bfs_reach(nav, src[0], ())
            tf = _bfs_reach(nav, src[0], blocked)
            cut = sum(1 for c in key_list if c not in blocked and c in base_reach and c not in tf)
        w = min(width[i] for i in grp)
        mid = min(grp, key=lambda i: width[i] * 1000 - usage[i])
        share = traffic / float(n_routes)
        detour = None
        if cut == 0:
            # not the only way through: it only matters if going around costs real time
            worst = 1.0
            through = [r for r in routes if blocked.intersection(r) and r[0] not in blocked and r[-1] not in blocked][:3]
            for r in through:
                t1, _, _ = route(nav, arch, r[0], r[-1], g=profile["world"]["gravity"])
                t2, _, _ = route(nav, arch, r[0], r[-1], g=profile["world"]["gravity"], blocked=blocked)
                worst = max(worst, (t2 / t1) if t1 > 0 and t2 < INF else 9.9)
            detour = round(worst, 2)
            if worst < 1.25:
                continue
        sev = "major" if cut > 0 and w <= o["choke_width"] * 0.75 else "minor"
        findings.append(finding(
            "chokepoint", sev, nav.pos(mid),
            "%.0f-stud passage carries %.0f%% of key routes%s" % (w, share * 100, " and is the only connection" if cut else ""),
            {"width_est": round(w, 1), "width_uncertainty": nav.cell, "route_share": round(share, 2),
             "key_locations_cut_off_if_blocked": cut, "detour_factor_if_blocked": detour, "cells": len(grp), "players_abreast": int(w // (2 * radius + 0.5))},
            "Widen to >= %.0f studs, or add a second route that arrives within a few seconds of this one." % max(10.0, 4 * (2 * radius)),
            method="nav-estimate", level=nav.LV[mid],
            false_positive="Doors are meant to be chokes. It is a defect when it is the ONLY way through or it funnels a whole team."))

    # ---- dead ends -------------------------------------------------------------------------
    for nd in nodes:
        deg = len(gadj[nd["id"]])
        if deg != 1 or nd["cells"] < o["min_region_cells"]:
            continue
        cells = [i for i in range(n) if lab[i] == nd["id"]]
        portal = [i for i in cells if any(lab[b] != nd["id"] for b in walk_nb[i])]
        if not portal:
            continue
        px, pz = nav.X[portal[0]], nav.Z[portal[0]]
        far = max(cells, key=lambda i: (nav.X[i] - px) ** 2 + (nav.Z[i] - pz) ** 2)
        depth = math.hypot(nav.X[far] - px, nav.Z[far] - pz)
        if depth < o["dead_end_depth"]:
            continue
        mk = [kinds.get(m) for m in nd["markers"]]
        if "spawn" in mk:
            continue
        has_purpose = any(k in ("objective", "pickup", "landmark", "shop", "checkpoint") for k in mk)
        findings.append(finding(
            "dead_end", "info" if has_purpose else "minor", nav.pos(far),
            "%.0f-stud deep single-entrance %s%s" % (depth, nd["type"], " (holds %s)" % ", ".join(k for k in mk if k) if has_purpose else " with nothing in it"),
            {"depth": round(depth, 1), "area": nd["area"], "min_width": nd["min_width"], "entrance": [round(px, 1), round(nav.Y[portal[0]], 1), round(pz, 1)],
             "markers": nd["markers"]},
            "Connect it into a loop, shorten it, or give it a reason to visit (pickup, vantage, secret) plus a second exit if it holds an objective.",
            method="nav-estimate", level=nd["level"],
            false_positive="Deliberate alcoves, shops and reward nooks are fine; combat maps should avoid traps without an escape."))

    # ---- exposed crossings -------------------------------------------------------------------
    pl = [i for i in range(n) if playable[i]]
    no_cover_at_all = all(cov[i] == INF for i in pl) if pl else False
    openc = [i for i in pl if cov[i] >= o["open_crossing"] and (cov[i] != INF or no_cover_at_all)]
    for grp in cluster_points(openc, lambda i: nav.pos(i), nav.cell * 3)[:6]:
        if len(grp) < 4:
            continue
        worst = max(grp, key=lambda i: cov[i])
        on_route = sum(1 for i in grp if usage[i] > 0)
        findings.append(finding(
            "exposed_crossing", "major" if on_route and cov[worst] >= 1.75 * o["open_crossing"] else "minor",
            centroid([nav.pos(i) for i in grp]) if cov[worst] == INF else nav.pos(worst),
            ("No cover within %.0f studs (%.1f s at walk speed)" % (cov[worst], cov[worst] / arch["walk_speed"]))
            if cov[worst] != INF else "No sight-blocking cover is reachable from here at all",
            {"cover_distance": None if cov[worst] == INF else round(cov[worst], 1), "cells": len(grp), "area": round(len(grp) * nav.cell ** 2, 1), "on_key_route": bool(on_route)},
            "Place cover so no crossing exceeds ~%.0f studs between pieces; vary heights so it does not become a new power position." % o["open_crossing"],
            method="offline-obb-raycast", level=nav.LV[worst],
            false_positive="Racing, social and obby spaces want openness; this check is for combat spaces."))

    # ---- accessibility ---------------------------------------------------------------------
    spawn_cells = [key_cells[m["id"]] for m in layout.spawns() if key_cells.get(m["id"]) is not None]
    access = {}
    if spawn_cells:
        fwd = time_field(nav, arch, spawn_cells, g=profile["world"]["gravity"])
        back = time_field(nav, arch, spawn_cells, reverse=True, g=profile["world"]["gravity"])
        unreach = [i for i in range(n) if fwd[i] == INF]
        traps = [i for i in range(n) if fwd[i] < INF and back[i] == INF]
        access = {"unreachable_cells": len(unreach), "trap_cells": len(traps),
                  "reachable_share": round(1.0 - len(unreach) / float(n), 3) if n else 0.0}
        for m in layout.markers:
            c = key_cells.get(m["id"])
            if m.get("kind") in ("objective", "pickup", "checkpoint", "shop", "poi") and (c is None or fwd[c] == INF):
                findings.append(finding(
                    "unreachable_marker", "critical", m["pos"],
                    "%s '%s' cannot be reached from any spawn by the '%s' archetype" % (m.get("kind"), m["id"], arch["name"]),
                    {"marker": m["id"], "archetype": arch["name"], "jump_height": arch["jump_height"],
                     "nearest_walkable": None if c is None else [round(v, 1) for v in nav.pos(c)]},
                    "Add a ramp, stairs, jump pad or lower the platform to within the jump height (%.1f studs)." % arch["jump_height"],
                    method="nav-estimate", confidence="high" if c is not None else "medium",
                    false_positive="Reachable through a scripted mechanic (teleporter, vehicle, ability)? Add it to the layout markers / profile."))
        for grp in _components(unreach, walk_nb)[:40]:
            # tops of walls, props and buildings are unreachable by design: only report real floors
            if len(grp) < 6 or sum(1 for i in grp if kind_of.get(nav.EL[i]) in SURFACE_KINDS) < len(grp) / 2.0:
                continue
            ctr = centroid([nav.pos(i) for i in grp])
            findings.append(finding(
                "inaccessible_region", "minor", ctr,
                "%.0f sq-stud walkable surface unreachable from spawns" % (len(grp) * nav.cell ** 2),
                {"area": round(len(grp) * nav.cell ** 2, 1), "cells": len(grp), "height": round(ctr[1], 1), "archetype": arch["name"]},
                "If it is meant to be playable, connect it. If not, mark it decor or block it so players do not try.",
                method="nav-estimate", level=nav.LV[grp[0]],
                false_positive="Rooftops and prop tops are normally unreachable on purpose."))
        for grp in _components(traps, walk_nb)[:6]:
            if len(grp) < 2:
                continue
            ctr = centroid([nav.pos(i) for i in grp])
            if nav.scene.elements_at((ctr[0], ctr[1] + 1.0, ctr[2]), kinds=("killzone",)):
                continue
            findings.append(finding(
                "player_trap", "major", ctr,
                "Players can drop in but cannot get out (%.0f sq studs)" % (len(grp) * nav.cell ** 2),
                {"area": round(len(grp) * nav.cell ** 2, 1), "depth_below_exit": None, "archetype": arch["name"]},
                "Add an exit (ramp / ladder / teleporter), a kill volume that respawns the player, or cover the hole.",
                method="nav-estimate", level=nav.LV[grp[0]],
                false_positive="A scripted exit or reset volume that is not in the exported geometry."))

    # ---- narrow floor gaps (seams) ---------------------------------------------------------
    gaps = _floor_gaps(nav, playable, kind_of)
    for g in gaps[:6]:
        findings.append(finding(
            "floor_gap", "minor", g["pos"], "Gap of about %.0f studs between floor pieces at the same height" % g["width"], g,
            "Close the seam or widen it into an obvious, deliberate gap.", method="offline-obb-raycast",
            false_positive="Intended trench or drain; sampling can also miss floor thinner than the cell size."))

    # ---- collision hygiene (from element properties) ------------------------------------------
    findings.extend(collision_findings(layout))

    # ---- metrics -----------------------------------------------------------------------------
    area = float(len(pl)) or 1.0
    near_cover = sum(1 for i in pl if cov[i] <= o["cover_radius"])
    loops = len(edges) - len(nodes) + _count_components(gadj)
    metrics = {
        "space.walkable_area": round(len(pl) * nav.cell ** 2, 1),
        "space.levels": len(nav.levels),
        "space.cover_density": round(near_cover / area, 3),
        "space.max_cover_distance": round(max([cov[i] for i in pl if cov[i] != INF] or [0.0]), 1) if not no_cover_at_all else None,
        "space.no_cover": no_cover_at_all,
        "space.corridor_share": round(sum(1 for i in pl if width[i] <= o["corridor_width"]) / area, 3),
        "space.open_share": round(sum(1 for i in pl if width[i] >= 40.0) / area, 3),
        "space.regions": len(nodes),
        "space.loops": loops,
        "space.dead_ends": sum(1 for f in findings if f["type"] == "dead_end" and f["severity"] != "info"),
        "space.chokepoints_major": sum(1 for f in findings if f["type"] == "chokepoint" and f["severity"] == "major"),
        "space.chokepoints": sum(1 for f in findings if f["type"] == "chokepoint"),
        "space.exposed_crossings": sum(1 for f in findings if f["type"] == "exposed_crossing"),
        "space.off_route_share": round(_off_route_share(nav, usage, walk_nb), 3) if routes else None,
        "access.reachable_share": access.get("reachable_share"),
        "access.unreachable_markers": sum(1 for f in findings if f["type"] == "unreachable_marker"),
        "access.traps": sum(1 for f in findings if f["type"] == "player_trap"),
        "collision.issues": sum(1 for f in findings if f["type"].startswith("collision_")),
    }
    return {"clearance": clr, "width": width, "cover_distance": cov, "region_of": lab, "usage": usage,
            "graph": {"nodes": nodes, "edges": edges}, "marker_region": marker_by_region, "gadj": gadj,
            "metrics": metrics, "findings": findings, "walk_nb": walk_nb, "options": o}


def _bfs_reach(nav, src, blocked):
    seen = {src}
    q = [src]
    for a in q:
        for (b, k, h, dy) in nav.adj[a]:
            if b not in seen and b not in blocked:
                seen.add(b)
                q.append(b)
    return seen


def _components(idx, walk_nb):
    s = set(idx)
    seen = set()
    out = []
    for a in idx:
        if a in seen:
            continue
        grp = [a]
        seen.add(a)
        for x in grp:
            for b in walk_nb[x]:
                if b in s and b not in seen:
                    seen.add(b)
                    grp.append(b)
        out.append(grp)
    out.sort(key=lambda g: -len(g))
    return out


def _count_components(gadj):
    seen = set()
    c = 0
    for a in gadj:
        if a in seen:
            continue
        c += 1
        q = [a]
        seen.add(a)
        for x in q:
            for b in gadj[x]:
                if b not in seen:
                    seen.add(b)
                    q.append(b)
    return c


def _off_route_share(nav, usage, walk_nb, radius_cells=6):
    n = len(nav)
    d = [-1] * n
    dq = deque(i for i in range(n) if usage[i] > 0)
    for i in dq:
        d[i] = 0
    while dq:
        a = dq.popleft()
        if d[a] >= radius_cells:
            continue
        for b in walk_nb[a]:
            if d[b] == -1:
                d[b] = d[a] + 1
                dq.append(b)
    return sum(1 for v in d if v == -1) / float(n or 1)


def _floor_gaps(nav, playable, kind_of):
    """Missing columns (1-2 cells) flanked on both sides by floor at the same height, with a real drop below."""
    out = []
    c = nav.cell
    seen = set()
    for (ix, iz), cells in nav.index.items():
        for i in cells:
            y = nav.Y[i]
            if not playable[i] or kind_of.get(nav.EL[i]) not in SURFACE_KINDS:
                continue
            for (dx, dz) in ((1, 0), (0, 1)):
                for gap in (1, 2):
                    far = [j for j in nav.index.get((ix + dx * (gap + 1), iz + dz * (gap + 1)), ())
                           if abs(nav.Y[j] - y) < 0.3 and kind_of.get(nav.EL[j]) in SURFACE_KINDS]
                    if not far:
                        continue
                    hole = True
                    for g in range(1, gap + 1):
                        if any(nav.Y[j] > y - 3.0 for j in nav.index.get((ix + dx * g, iz + dz * g), ())):
                            hole = False
                            break
                    if not hole:
                        continue
                    mx, mz = nav.X[i] + dx * c * (gap + 1) / 2.0, nav.Z[i] + dz * c * (gap + 1) / 2.0
                    # must be open air (not a wall standing on the floor)
                    if nav.scene.inside_any((mx, y + 1.0, mz), "move", margin=0.0) or nav.scene.raycast((mx, y + 2.0, mz), (0.0, -1.0, 0.0), 4.5, "move"):
                        continue
                    key = (round(mx / (4 * c)), round(mz / (4 * c)), round(y))
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append({"pos": [round(mx, 1), round(y, 1), round(mz, 1)], "width": gap * c, "axis": "x" if dx else "z"})
                    break
    return out


def collision_findings(layout):
    out = []
    for e in layout.elements:
        if e.layer == "debug" or e.attrs.get("RLD_Ignore"):
            continue
        big = e.size[1] >= 4.0 and max(e.size[0], e.size[2]) >= 4.0
        if e.kind in ("wall", "cover", "floor", "building", "platform") and not e.collide and e.transparency < 0.5 and big:
            out.append(finding(
                "collision_walkthrough", "major", e.pos, "Solid-looking %s '%s' has collision off" % (e.kind, e.id),
                {"element": e.id, "size": list(e.size), "CanCollide": False, "transparency": e.transparency},
                "Enable CanCollide, or make it visibly non-solid (hologram, foliage) and mark it decor.",
                method="static-census", confidence="high",
                false_positive="Deliberate secret passage or foliage."))
        if e.collide and e.transparency >= 0.95 and e.kind not in ("boundary", "floor", "trigger", "killzone") and not e.attrs.get("Boundary") and big:
            out.append(finding(
                "collision_invisible", "major", e.pos, "Invisible collider '%s' inside the play space" % e.id,
                {"element": e.id, "size": list(e.size), "transparency": e.transparency, "kind": e.kind},
                "Tag it as a boundary if it is one, give it a visible reason (railing, glass), or remove it.",
                method="static-census", confidence="high",
                false_positive="Simplified collision proxy for a mesh: tag it MapCollisionProxy / kind=boundary to silence."))
    return out
