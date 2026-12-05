"""Geometry kernel: oriented boxes / wedges, ray casts, spatial hash.

Pure standard library. Units are Roblox studs, Y is up.
This is the OFFLINE approximation of Roblox collision geometry. It models
Block and Wedge parts exactly; cylinders, balls, meshes and unions are
approximated by their oriented bounding box (see Element.approx).
Engine-truth raycasts are produced by the Luau tools in Studio.
"""
import math

INF = float("inf")


def rot_from_orientation(rx, ry, rz):
    """Roblox Orientation (degrees) -> 3x3 rotation, rows. R = Ry * Rx * Rz."""
    x, y, z = math.radians(rx), math.radians(ry), math.radians(rz)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return (
        (cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx),
        (cx * sz, cx * cz, -sx),
        (-sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx),
    )


IDENT = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))

NON_BLOCKING_KINDS = {"trigger", "killzone", "checkpoint_gate", "zone", "water"}


class Element:
    """One piece of level geometry (a Roblox BasePart or a planned one)."""

    __slots__ = (
        "id", "kind", "shape", "pos", "size", "R", "half", "tags", "attrs", "layer",
        "collide", "query", "transparency", "material", "color", "group", "aabb",
        "blocks_move", "blocks_sight", "approx", "stamp", "orientation", "team",
    )

    def __init__(self, d, index=0):
        self.id = str(d.get("id") or "e%d" % index)
        self.kind = d.get("kind", "wall")
        self.shape = d.get("shape", "box")
        self.pos = tuple(float(v) for v in d["pos"])
        self.size = tuple(float(v) for v in d["size"])
        if d.get("cf"):  # 9 numbers, row-major rotation (as exported from CFrame:GetComponents)
            c = d["cf"]
            self.R = ((c[0], c[1], c[2]), (c[3], c[4], c[5]), (c[6], c[7], c[8]))
            self.orientation = None
        else:
            rot = d.get("rot") or (0.0, float(d.get("yaw", 0.0)), 0.0)
            self.orientation = tuple(float(v) for v in rot)
            self.R = rot_from_orientation(*self.orientation) if any(self.orientation) else IDENT
        self.half = (self.size[0] / 2.0, self.size[1] / 2.0, self.size[2] / 2.0)
        self.tags = list(d.get("tags", []))
        self.attrs = dict(d.get("attrs", {}))
        self.layer = d.get("layer", "gameplay")
        self.collide = bool(d.get("collide", self.kind not in NON_BLOCKING_KINDS and self.layer != "debug"))
        self.query = bool(d.get("query", True))
        self.transparency = float(d.get("transparency", 0.0))
        self.material = d.get("material")
        self.color = d.get("color")
        self.group = d.get("group")
        self.team = d.get("team")
        self.approx = self.shape not in ("box", "wedge")
        self.blocks_move = self.collide
        see_through = self.transparency >= 0.5 or self.attrs.get("SeeThrough") or self.kind == "boundary"
        self.blocks_sight = (self.collide or bool(self.attrs.get("BlocksSight"))) and not see_through and self.query
        self.stamp = -1
        R, h = self.R, self.half
        ex = abs(R[0][0]) * h[0] + abs(R[0][1]) * h[1] + abs(R[0][2]) * h[2]
        ey = abs(R[1][0]) * h[0] + abs(R[1][1]) * h[1] + abs(R[1][2]) * h[2]
        ez = abs(R[2][0]) * h[0] + abs(R[2][1]) * h[1] + abs(R[2][2]) * h[2]
        p = self.pos
        self.aabb = (p[0] - ex, p[1] - ey, p[2] - ez, p[0] + ex, p[1] + ey, p[2] + ez)

    # -- local space helpers -------------------------------------------------
    def to_local(self, v, is_point=True):
        R = self.R
        if is_point:
            v = (v[0] - self.pos[0], v[1] - self.pos[1], v[2] - self.pos[2])
        return (
            R[0][0] * v[0] + R[1][0] * v[1] + R[2][0] * v[2],
            R[0][1] * v[0] + R[1][1] * v[1] + R[2][1] * v[2],
            R[0][2] * v[0] + R[1][2] * v[1] + R[2][2] * v[2],
        )

    def to_world_dir(self, v):
        R = self.R
        return (
            R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2],
            R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2],
            R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2],
        )

    def contains(self, p, margin=0.0):
        l = self.to_local(p)
        h = self.half
        if abs(l[0]) > h[0] + margin or abs(l[1]) > h[1] + margin or abs(l[2]) > h[2] + margin:
            return False
        if self.shape == "wedge":
            # solid is below the slope that rises from the front-bottom (-Z) edge to the back-top (+Z) edge
            n = math.hypot(h[2], h[1]) or 1.0
            if (h[2] * l[1] - h[1] * l[2]) / n > margin:
                return False
        return True

    def ray(self, o, d):
        """Entering intersection. Returns (t, world_normal) or None. d must be unit length."""
        lo = self.to_local(o)
        ld = self.to_local(d, False)
        h = self.half
        t0, t1 = -INF, INF
        nrm = None
        for a in (0, 1, 2):
            da, oa, ha = ld[a], lo[a], h[a]
            if abs(da) < 1e-12:
                if abs(oa) > ha:
                    return None
                continue
            inv = 1.0 / da
            ta, tb = (-ha - oa) * inv, (ha - oa) * inv
            sign = -1.0
            if ta > tb:
                ta, tb = tb, ta
                sign = 1.0
            if ta > t0:
                t0 = ta
                nrm = (a, sign)
            if tb < t1:
                t1 = tb
            if t0 > t1:
                return None
        ln = None
        if self.shape == "wedge":
            ny, nz = h[2], -h[1]
            m = math.hypot(ny, nz) or 1.0
            ny, nz = ny / m, nz / m
            denom = ny * ld[1] + nz * ld[2]
            num = -(ny * lo[1] + nz * lo[2])
            if abs(denom) < 1e-12:
                if num < 0:
                    return None
            else:
                tt = num / denom
                if denom < 0:
                    if tt > t0:
                        t0 = tt
                        ln = (0.0, ny, nz)
                elif tt < t1:
                    t1 = tt
            if t0 > t1:
                return None
        if t0 < 0 or t0 == -INF:
            return None  # origin inside or behind
        if ln is None:
            a, s = nrm
            ln = (s if a == 0 else 0.0, s if a == 1 else 0.0, s if a == 2 else 0.0)
        return t0, self.to_world_dir(ln)

    def footprint(self):
        """Top-down outline (list of (x, z)) of the oriented box."""
        h = self.half
        pts = []
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            w = self.to_world_dir((sx * h[0], 0.0, sz * h[2]))
            pts.append((self.pos[0] + w[0], self.pos[2] + w[2]))
        if abs(self.R[1][1]) < 0.7:  # tipped over: fall back to the AABB
            a = self.aabb
            pts = [(a[0], a[2]), (a[3], a[2]), (a[3], a[5]), (a[0], a[5])]
        return pts

    @property
    def top(self):
        return self.aabb[4]

    @property
    def bottom(self):
        return self.aabb[1]


class Scene:
    """Elements + XZ spatial hash + ray queries."""

    def __init__(self, elements, bucket=None):
        self.elements = [e for e in elements]
        self._ray_id = 0
        if self.elements:
            self.min = tuple(min(e.aabb[i] for e in self.elements) for i in range(3))
            self.max = tuple(max(e.aabb[i + 3] for e in self.elements) for i in range(3))
        else:
            self.min, self.max = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        ext = max(self.max[0] - self.min[0], self.max[2] - self.min[2], 1.0)
        self.B = float(bucket or max(8.0, min(32.0, ext / 24.0)))
        self.nx = int((self.max[0] - self.min[0]) / self.B) + 1
        self.nz = int((self.max[2] - self.min[2]) / self.B) + 1
        self.buckets = {}
        for e in self.elements:
            a = e.aabb
            for bx in range(self._bx(a[0]), self._bx(a[3]) + 1):
                for bz in range(self._bz(a[2]), self._bz(a[5]) + 1):
                    self.buckets.setdefault((bx, bz), []).append(e)
        self.by_id = {e.id: e for e in self.elements}

    def _bx(self, x):
        return int(math.floor((x - self.min[0]) / self.B))

    def _bz(self, z):
        return int(math.floor((z - self.min[2]) / self.B))

    @staticmethod
    def _blocks(e, mask):
        if mask == "move":
            return e.blocks_move
        if mask == "sight":
            return e.blocks_sight
        return e.blocks_move or e.blocks_sight

    def raycast(self, o, d, maxd, mask="move"):
        """Nearest hit along unit direction d. Returns (t, element, normal) or None."""
        self._ray_id += 1
        rid = self._ray_id
        best_t, best = maxd, None
        B = self.B
        ox, oz, dx, dz = o[0] - self.min[0], o[2] - self.min[2], d[0], d[2]
        bx, bz = int(math.floor(ox / B)), int(math.floor(oz / B))
        buckets = self.buckets
        if abs(dx) < 1e-9 and abs(dz) < 1e-9:
            steps = (((bx, bz), 0.0),)
        else:
            steps = None
        t_cur = 0.0
        sx = 1 if dx > 0 else -1
        sz = 1 if dz > 0 else -1
        tdx = B / abs(dx) if abs(dx) > 1e-9 else INF
        tdz = B / abs(dz) if abs(dz) > 1e-9 else INF
        if abs(dx) > 1e-9:
            tmx = (((bx + (1 if dx > 0 else 0)) * B) - ox) / dx
        else:
            tmx = INF
        if abs(dz) > 1e-9:
            tmz = (((bz + (1 if dz > 0 else 0)) * B) - oz) / dz
        else:
            tmz = INF
        guard = 0
        while True:
            lst = buckets.get((bx, bz))
            if lst:
                for e in lst:
                    if e.stamp == rid:
                        continue
                    e.stamp = rid
                    if not self._blocks(e, mask):
                        continue
                    h = e.ray(o, d)
                    if h and h[0] < best_t:
                        best_t, best = h[0], (h[0], e, h[1])
            if steps is not None:
                break
            if tmx < tmz:
                t_cur = tmx
                tmx += tdx
                bx += sx
            else:
                t_cur = tmz
                tmz += tdz
                bz += sz
            if t_cur > best_t:
                break
            if (bx < -1 and sx < 0) or (bx > self.nx and sx > 0) or (bz < -1 and sz < 0) or (bz > self.nz and sz > 0):
                break
            guard += 1
            if guard > 4096:
                break
        return best

    def segment_clear(self, a, b, mask="move"):
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        L = math.sqrt(dx * dx + dy * dy + dz * dz)
        if L < 1e-6:
            return True
        return self.raycast(a, (dx / L, dy / L, dz / L), L - 1e-4, mask) is None

    def column(self, x, z):
        lst = self.buckets.get((self._bx(x), self._bz(z)))
        return lst or ()

    def column_surfaces(self, x, z, mask="move"):
        """All upward-facing entry surfaces under a vertical line, top first: [(y, normal, element)]."""
        out = []
        top = self.max[1] + 2.0
        o = (x, top, z)
        for e in self.column(x, z):
            if not self._blocks(e, mask):
                continue
            a = e.aabb
            if x < a[0] or x > a[3] or z < a[2] or z > a[5]:
                continue
            h = e.ray(o, (0.0, -1.0, 0.0))
            if h:
                out.append((top - h[0], h[1], e))
        out.sort(key=lambda r: -r[0])
        return out

    def inside_any(self, p, mask="move", margin=0.0, skip=None):
        for e in self.column(p[0], p[2]):
            if e is skip or not self._blocks(e, mask):
                continue
            a = e.aabb
            if p[1] < a[1] or p[1] > a[4]:
                continue
            if e.contains(p, margin):
                return e
        return None

    def elements_at(self, p, kinds=None):
        res = []
        for e in self.column(p[0], p[2]):
            if kinds and e.kind not in kinds:
                continue
            if e.contains(p):
                res.append(e)
        return res


def unit(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / L, v[1] / L, v[2] / L) if L > 1e-12 else (0.0, 0.0, 0.0)


def dist(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def dist_xz(a, b):
    return math.hypot(a[0] - b[0], a[2] - b[2])
