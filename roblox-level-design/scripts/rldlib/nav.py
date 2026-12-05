"""Ray-sampled navigation grid with multi-floor support and per-archetype travel times.

A column (ix, iz) can hold several cells (one per standable surface), so stacked
floors never merge. Edges carry a kind and the geometry needed to decide, per
archetype, whether that archetype can take them and how long it takes.

Provenance of everything computed here: "analytical estimate" (kinematic model on
sampled geometry). It is not a simulation of the Humanoid controller.
"""
import heapq
import math

from .model import GRAVITY, travel_speed, jump_v0

WALK, JUMP, DROP, GAP, LINK = 0, 1, 2, 3, 4
KIND_NAMES = {WALK: "walk", JUMP: "jump", DROP: "drop", GAP: "gap", LINK: "link"}
DIRS8 = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
INF = float("inf")


def agent_envelope(profile):
    """The most permissive capabilities across archetypes (the graph is built once for all)."""
    archs = profile["archetypes"]
    g = profile["world"]["gravity"]
    reach = 0.0
    for a in archs:
        t = 2.0 * jump_v0(a, g) / g
        reach = max(reach, travel_speed(a) * t, (a.get("dash") or {}).get("distance", 0.0))
    return {
        "height": min(a["height"] for a in archs),
        "radius": min(a["radius"] for a in archs),
        "max_slope": max(a["max_slope"] for a in archs),
        "step_height": max(a["step_height"] for a in archs),
        "jump_height": max(a["jump_height"] for a in archs),
        "max_gap": reach,
        "gravity": g,
    }


class Nav:
    def __init__(self, scene, cell):
        self.scene = scene
        self.cell = cell
        self.X, self.Y, self.Z = [], [], []
        self.IX, self.IZ, self.NY, self.EL, self.LV = [], [], [], [], []
        self.index = {}
        self.adj = []
        self.radj = []
        self.levels = []
        self.origin = (0.0, 0.0)
        self.stats = {}

    def __len__(self):
        return len(self.X)

    def pos(self, i, up=0.0):
        return (self.X[i], self.Y[i] + up, self.Z[i])

    def nearest(self, p, max_cells=4):
        """Cell under / closest to a world point (markers usually float a little above the floor)."""
        c = self.cell
        ix = int(round((p[0] - self.origin[0]) / c))
        iz = int(round((p[2] - self.origin[1]) / c))
        best, bd = None, INF
        for r in range(0, max_cells + 1):
            for dx in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    if max(abs(dx), abs(dz)) != r:
                        continue
                    for i in self.index.get((ix + dx, iz + dz), ()):
                        dy = p[1] - self.Y[i]
                        pen = abs(dy) if dy >= -1.5 else abs(dy) * 4.0 + 6.0  # prefer the floor beneath the point
                        d = math.hypot(self.X[i] - p[0], self.Z[i] - p[2]) + pen
                        if d < bd:
                            best, bd = i, d
            if best is not None and r >= 1:
                break
        return best

    def near_cells(self, p, r=None):
        """Cells on the same floor within r studs of a point: [(cell, horizontal distance)]."""
        c0 = self.nearest(p)
        if c0 is None:
            return []
        r = r or self.cell * 1.5
        k = int(r / self.cell) + 1
        ix = int(round((p[0] - self.origin[0]) / self.cell))
        iz = int(round((p[2] - self.origin[1]) / self.cell))
        out = []
        for dx in range(-k, k + 1):
            for dz in range(-k, k + 1):
                for i in self.index.get((ix + dx, iz + dz), ()):
                    d = math.hypot(self.X[i] - p[0], self.Z[i] - p[2])
                    if d <= r and abs(self.Y[i] - self.Y[c0]) <= 1.0:
                        out.append((i, d))
        return out or [(c0, 0.0)]

    def samples(self, stride=1, max_n=None, allowed=None):
        idx = [i for i in range(len(self.X)) if self.IX[i] % stride == 0 and self.IZ[i] % stride == 0
               and (allowed is None or allowed[i])]
        if max_n and len(idx) > max_n:
            step = len(idx) / float(max_n)
            idx = [idx[int(k * step)] for k in range(max_n)]
        return idx


def build_nav(scene, profile, cell=2.0, bounds=None, markers=None):
    env = agent_envelope(profile)
    H, r = env["height"], env["radius"]
    cos_max = math.cos(math.radians(min(env["max_slope"], 89.0)))
    nav = Nav(scene, cell)
    if not scene.elements:
        return nav
    x0, z0, x1, z1 = scene.min[0], scene.min[2], scene.max[0], scene.max[2]
    if bounds:
        x0, z0, x1, z1 = max(x0, bounds[0]), max(z0, bounds[1]), min(x1, bounds[2]), min(z1, bounds[3])
    # The tiny offset keeps sample columns off part faces that sit exactly on the stud grid
    # (a ray running along a face is numerically ambiguous).
    ox = math.floor(x0 / cell) * cell + cell / 2.0 + 0.003
    oz = math.floor(z0 / cell) * cell + cell / 2.0 + 0.003
    nav.origin = (ox, oz)
    nx = int((x1 - ox) / cell) + 1
    nz = int((z1 - oz) / cell) + 1
    mid = min(H * 0.5, 2.5)
    rr = r * 0.9
    rejected_head = rejected_side = 0
    for ix in range(nx):
        x = ox + ix * cell
        for iz in range(nz):
            z = oz + iz * cell
            surf = scene.column_surfaces(x, z)
            if not surf:
                continue
            col = []
            last_y = None
            for (y, n, e) in surf:
                if n[1] < cos_max - 1e-6:
                    continue
                if last_y is not None and abs(last_y - y) < 0.05:
                    continue
                p = (x, y + 0.05, z)
                if scene.inside_any(p, "move", skip=e):
                    continue
                if scene.raycast(p, (0.0, 1.0, 0.0), H, "move"):
                    rejected_head += 1
                    continue
                pm = (x, y + mid, z)
                if (scene.raycast(pm, (1.0, 0.0, 0.0), rr, "move") or scene.raycast(pm, (-1.0, 0.0, 0.0), rr, "move")
                        or scene.raycast(pm, (0.0, 0.0, 1.0), rr, "move") or scene.raycast(pm, (0.0, 0.0, -1.0), rr, "move")):
                    rejected_side += 1
                    continue
                last_y = y
                i = len(nav.X)
                nav.X.append(x); nav.Y.append(y); nav.Z.append(z)
                nav.IX.append(ix); nav.IZ.append(iz); nav.NY.append(n[1]); nav.EL.append(e.id); nav.LV.append(0)
                col.append(i)
            if col:
                nav.index[(ix, iz)] = col
    n = len(nav.X)
    nav.adj = [[] for _ in range(n)]
    _build_edges(nav, env)
    _add_links(nav, markers or [])
    nav.radj = [[] for _ in range(n)]
    for i in range(n):
        for (j, k, h, dy) in nav.adj[i]:
            nav.radj[j].append((i, k, h, dy))
    assign_levels(nav, H)
    nav.stats = {"cells": n, "cell_size": cell, "columns": nx * nz, "rejected_headroom": rejected_head,
                 "rejected_side_clearance": rejected_side, "levels": nav.levels,
                 "walkable_area": n * cell * cell}
    return nav


def _slope_tan(ny):
    ny = max(min(ny, 1.0), 1e-3)
    return math.sqrt(max(0.0, 1.0 - ny * ny)) / ny


def _build_edges(nav, env):
    sc, c = nav.scene, nav.cell
    H, step, jmax = env["height"], env["step_height"], env["jump_height"]
    hip = min(2.0, H * 0.4)
    X, Y, Z, NY = nav.X, nav.Y, nav.Z, nav.NY
    index = nav.index
    for i in range(len(X)):
        xi, yi, zi = X[i], Y[i], Z[i]
        ix, iz = nav.IX[i], nav.IZ[i]
        open_dirs = []
        for (dx, dz) in DIRS8:
            h = c * (1.41421356 if dx and dz else 1.0)
            linked = False
            for j in index.get((ix + dx, iz + dz), ()):
                xj, yj, zj = X[j], Y[j], Z[j]
                dy = yj - yi
                flat = NY[i] > 0.985 and NY[j] > 0.985
                tol = step if flat else h * max(_slope_tan(NY[i]), _slope_tan(NY[j])) + 0.3
                walk = abs(dy) <= tol
                if not walk and flat and abs(dy) <= 2.0 * step:
                    # stair check: an intermediate tread between the two samples
                    for (ym, nm, em) in sc.column_surfaces((xi + xj) / 2.0, (zi + zj) / 2.0):
                        if abs(ym - yi) <= step and abs(yj - ym) <= step and min(yi, yj) - 0.01 <= ym <= max(yi, yj) + 0.01:
                            walk = True
                            break
                if walk:
                    if sc.segment_clear((xi, yi + hip, zi), (xj, yj + hip, zj)):
                        nav.adj[i].append((j, WALK, h, dy))
                        linked = True
                elif dy > 0:
                    if dy <= jmax and sc.segment_clear((xi, yi + 0.1, zi), (xi, yi + dy + H, zi)) \
                            and sc.segment_clear((xi, yi + dy + hip, zi), (xj, yj + hip, zj)):
                        nav.adj[i].append((j, JUMP, h, dy))
                        linked = True
                else:
                    if sc.segment_clear((xi, yi + hip, zi), (xj, yi + hip, zj)) \
                            and sc.segment_clear((xj, yi + hip, zj), (xj, yj + 0.1, zj)):
                        nav.adj[i].append((j, DROP, h, dy))
            if not linked:
                open_dirs.append((dx, dz))
        # gap jumps / dashes across missing floor
        if env["max_gap"] > c:
            for (dx, dz) in open_dirs:
                unit_h = c * (1.41421356 if dx and dz else 1.0)
                kmax = int((env["max_gap"] + c) / unit_h) + 1
                for k in range(2, kmax + 1):
                    cands = [j for j in index.get((ix + dx * k, iz + dz * k), ())
                             if Y[j] - yi <= jmax and Y[j] >= yi - 8.0]
                    if not cands:
                        continue
                    j = max(cands, key=lambda q: Y[q])
                    top = max(yi, Y[j]) + hip
                    if sc.segment_clear((xi, top, zi), (X[j], top, Z[j])) and sc.segment_clear((xi, yi + 0.1, zi), (xi, top, zi)):
                        nav.adj[i].append((j, GAP, unit_h * k, Y[j] - yi))
                    break


def _add_links(nav, markers):
    by_id = {m.get("id"): m for m in markers}
    for m in markers:
        if m.get("kind") not in ("teleporter", "launchpad", "ladder", "zipline"):
            continue
        tgt = m.get("target") or by_id.get(m.get("link"), {}).get("pos")
        if not tgt:
            continue
        a, b = nav.nearest(m["pos"]), nav.nearest(tgt)
        if a is None or b is None or a == b:
            continue
        t = float(m.get("time", 0.5))
        nav.adj[a].append((b, LINK, t, 0.0))
        if m.get("bidirectional"):
            nav.adj[b].append((a, LINK, t, 0.0))


def assign_levels(nav, H, allowed=None):
    """Floor levels = peaks of the height histogram of flat cells (optionally only playable cells)."""
    n = len(nav.Y)
    if not n:
        return
    hist = {}
    for i in range(n):
        if nav.NY[i] > 0.985 and (allowed is None or allowed[i]):
            k = round(nav.Y[i] * 2.0) / 2.0
            hist[k] = hist.get(k, 0) + 1
    if not hist:
        hist = {round(sum(nav.Y) / n, 1): n}
    need = max(4, int(0.02 * sum(hist.values())))
    peaks = sorted([y for y, c in hist.items() if c >= need]) or [max(hist, key=hist.get)]
    merged = []
    for y in peaks:
        if merged and y - merged[-1][0] < max(3.0, H * 0.8):
            if hist[y] > merged[-1][1]:
                merged[-1] = (y, hist[y])
        else:
            merged.append((y, hist[y]))
    nav.levels = [m[0] for m in merged]
    for i in range(n):
        y = nav.Y[i]
        nav.LV[i] = min(range(len(nav.levels)), key=lambda k: abs(nav.levels[k] - y))


# ---------------------------------------------------------------------------------------------
# travel time
# ---------------------------------------------------------------------------------------------
def edge_cost(arch, kind, h, dy, g=GRAVITY, cell=2.0):
    """Seconds for this archetype to take the edge, or None if it cannot."""
    v = travel_speed(arch)
    if kind == WALK:
        return math.sqrt(h * h + dy * dy) / v
    if kind == JUMP:
        jh = arch["jump_height"]
        if dy > jh:
            return None
        v0 = math.sqrt(2.0 * g * jh)
        t_up = (v0 - math.sqrt(max(0.0, v0 * v0 - 2.0 * g * dy))) / g
        return max(h / v, t_up) + 0.05
    if kind == DROP:
        md = arch.get("max_safe_drop")
        if md is not None and -dy > md:
            return None
        return max(h / v, math.sqrt(2.0 * (-dy) / g))
    if kind == GAP:
        true_gap = max(0.0, h - cell)
        jh = arch["jump_height"]
        if dy <= jh:
            v0 = math.sqrt(2.0 * g * jh)
            t = (v0 + math.sqrt(max(0.0, v0 * v0 - 2.0 * g * dy))) / g
            if true_gap <= v * t * 0.9:
                return max(h / v, t if dy >= 0 else t)
        d = arch.get("dash")
        if d and true_gap <= d.get("distance", 0.0) and dy <= arch["step_height"]:
            return float(d.get("time", 0.25)) + max(0.0, h - d["distance"]) / v
        return None
    if kind == LINK:
        return h
    return None


def time_field(nav, arch, sources, reverse=False, g=GRAVITY, limit=INF):
    """Dijkstra. sources: iterable of cell indices (or (index, start_time)). Returns list of seconds."""
    n = len(nav)
    dist = [INF] * n
    pq = []
    for s in sources:
        if s is None:
            continue
        s, t0 = s if isinstance(s, tuple) else (s, 0.0)
        if t0 < dist[s]:
            dist[s] = t0
            pq.append((t0, s))
    heapq.heapify(pq)
    adj = nav.radj if reverse else nav.adj
    cell = nav.cell
    while pq:
        d, i = heapq.heappop(pq)
        if d > dist[i] or d > limit:
            continue
        for (j, k, h, dy) in adj[i]:
            c = edge_cost(arch, k, h, dy, g, cell)
            if c is None:
                continue
            nd = d + c
            if nd < dist[j]:
                dist[j] = nd
                heapq.heappush(pq, (nd, j))
    return dist


def route(nav, arch, a, b, g=GRAVITY, blocked=None):
    """Shortest path a -> b. Returns (seconds, [cell indices], [edge kinds]) or (inf, [], [])."""
    if a is None or b is None:
        return INF, [], []
    n = len(nav)
    dist = [INF] * n
    prev = [-1] * n
    pk = [0] * n
    dist[a] = 0.0
    pq = [(0.0, a)]
    cell = nav.cell
    while pq:
        d, i = heapq.heappop(pq)
        if i == b:
            break
        if d > dist[i]:
            continue
        for (j, k, h, dy) in nav.adj[i]:
            if blocked and j in blocked and j != b:
                continue
            c = edge_cost(arch, k, h, dy, g, cell)
            if c is None:
                continue
            nd = d + c
            if nd < dist[j]:
                dist[j] = nd
                prev[j] = i
                pk[j] = k
                heapq.heappush(pq, (nd, j))
    if dist[b] == INF:
        return INF, [], []
    path, kinds = [b], []
    while path[-1] != a:
        kinds.append(pk[path[-1]])
        path.append(prev[path[-1]])
    path.reverse()
    kinds.reverse()
    return dist[b], path, kinds


def ability_shortcut(nav, arch, dS, dT, samples, kind, g=GRAVITY):
    """Best single use of a teleport / grapple between a source field dS and a reverse target field dT.

    Returns dict(time, from, to, gain) or None. One use per route is modelled; chained uses are not.
    """
    ab = arch.get(kind)
    if not ab:
        return None
    R = float(ab.get("range", 0.0))
    cast = float(ab.get("time", 0.3))
    need_los = kind == "grapple" or ab.get("requires_los", True)
    eye = arch["eye_height"]
    X, Y, Z = nav.X, nav.Y, nav.Z
    src = [i for i in samples if dS[i] < INF]
    dst = [i for i in samples if dT[i] < INF]
    cands = []
    R2 = R * R
    for a in src:
        xa, ya, za, da = X[a], Y[a], Z[a], dS[a]
        for b in dst:
            dx, dy, dz = X[b] - xa, Y[b] - ya, Z[b] - za
            d2 = dx * dx + dy * dy + dz * dz
            if d2 > R2 or d2 < 16.0:
                continue
            hop = cast if kind == "teleport" else cast + math.sqrt(d2) / float(ab.get("speed", 80.0))
            cands.append((da + hop + dT[b], a, b))
    cands.sort()
    for (t, a, b) in cands[:4000]:
        if not need_los or nav.scene.segment_clear(nav.pos(a, eye), nav.pos(b, eye * 0.6), "move"):
            return {"time": t, "from": a, "to": b}
    return None


class AirNav:
    """Coarse 3D lattice for flying archetypes (18-connected, lazily ray-checked)."""

    def __init__(self, scene, cell=4.0, ceiling_margin=16.0, ceiling=None):
        self.scene, self.c = scene, cell
        self.min = (scene.min[0] - cell, scene.min[1], scene.min[2] - cell)
        top = ceiling if ceiling is not None else scene.max[1] + ceiling_margin
        self.n = (int((scene.max[0] - self.min[0]) / cell) + 3, max(2, int((top - self.min[1]) / cell) + 1),
                  int((scene.max[2] - self.min[2]) / cell) + 3)
        self._free = {}
        self._open = {}
        self.rays = 0

    def p(self, k):
        c = self.c
        return (self.min[0] + k[0] * c, self.min[1] + (k[1] + 0.5) * c, self.min[2] + k[2] * c)

    def free(self, k):
        f = self._free.get(k)
        if f is None:
            ok = 0 <= k[0] < self.n[0] and 0 <= k[1] < self.n[1] and 0 <= k[2] < self.n[2]
            f = ok and not self.scene.inside_any(self.p(k), "move", margin=0.5)
            self._free[k] = f
        return f

    def open(self, a, b):
        key = (a, b) if a < b else (b, a)
        o = self._open.get(key)
        if o is None:
            self.rays += 1
            o = self.free(a) and self.free(b) and self.scene.segment_clear(self.p(a), self.p(b), "move")
            self._open[key] = o
        return o

    def node_near(self, pos):
        c = self.c
        base = (int(round((pos[0] - self.min[0]) / c)), int((pos[1] - self.min[1]) / c), int(round((pos[2] - self.min[2]) / c)))
        best, bd = None, INF
        for dy in (0, 1, 2, 3):
            for dx in (0, 1, -1):
                for dz in (0, 1, -1):
                    k = (base[0] + dx, base[1] + dy, base[2] + dz)
                    if self.free(k):
                        q = self.p(k)
                        d = math.sqrt((q[0] - pos[0]) ** 2 + (q[1] - pos[1]) ** 2 + (q[2] - pos[2]) ** 2)
                        if d < bd and self.scene.segment_clear(pos, q, "move"):
                            best, bd = k, d
            if best:
                break
        return best, bd

    NB = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
          if (dx or dy or dz) and abs(dx) + abs(dy) + abs(dz) <= 2]

    def fly_time(self, a, b, speed):
        """Seconds to fly from world point a to world point b (A*). Returns (seconds, path points)."""
        sa, da = self.node_near(a)
        sb, db = self.node_near(b)
        if sa is None or sb is None:
            return INF, []
        c = self.c
        tb = self.p(sb)

        def hfun(k):
            q = self.p(k)
            return math.sqrt((q[0] - tb[0]) ** 2 + (q[1] - tb[1]) ** 2 + (q[2] - tb[2]) ** 2)

        dist = {sa: 0.0}
        prev = {}
        pq = [(hfun(sa), sa)]
        done = set()
        while pq:
            f, k = heapq.heappop(pq)
            if k in done:
                continue
            done.add(k)
            if k == sb:
                break
            dk = dist[k]
            for (dx, dy, dz) in self.NB:
                j = (k[0] + dx, k[1] + dy, k[2] + dz)
                if j in done or not self.free(j) or not self.open(k, j):
                    continue
                nd = dk + c * math.sqrt(dx * dx + dy * dy + dz * dz)
                if nd < dist.get(j, INF):
                    dist[j] = nd
                    prev[j] = k
                    heapq.heappush(pq, (nd + hfun(j), j))
        if sb not in dist:
            return INF, []
        path = [sb]
        while path[-1] != sa:
            path.append(prev[path[-1]])
        path.reverse()
        return (dist[sb] + da + db) / speed, [a] + [self.p(k) for k in path] + [b]
