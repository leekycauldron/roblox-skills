"""Layout / spatial-model and game-profile loading.

One JSON format (schemas/layout.schema.json) is used for: planned layouts, greybox
build input, geometry exported from Studio, and test fixtures.
"""
import json
import math
import os

from .geometry import Element, Scene

GRAVITY = 196.2

ARCH_DEFAULT = {
    "name": "default",
    "height": 5.0,          # collision height, studs (assumed; measure the real rig)
    "radius": 1.0,          # half body width used for standing clearance
    "eye_height": 4.5,      # camera/eye above feet
    "chest_height": 2.5,
    "walk_speed": 16.0,     # Humanoid.WalkSpeed default (Creator Hub)
    "sprint_speed": None,
    "jump_height": 6.37,    # effective default: JumpPower 50 with UseJumpPower true (50^2 / (2 * 196.2)); 7.2 if JumpHeight drives the jump
    "max_slope": 89.0,
    "step_height": 2.0,     # auto step-up, ASSUMED - not published by Roblox
    "max_safe_drop": None,
    "can_fly": False,
    "fly_speed": None,
    "dash": None,           # {"distance": 20, "cooldown": 4, "time": 0.2}
    "teleport": None,       # {"range": 40, "cooldown": 8, "time": 0.3, "requires_los": true}
    "grapple": None,        # {"range": 60, "cooldown": 6, "speed": 80}
    "weapon": None,         # {"effective_range": 80, "max_range": 300, "kind": "ranged"|"melee"}
    "vehicle": None,
}

PROFILE_DEFAULT = {
    "name": "unnamed",
    "genre": "generic",
    "audience": None,
    "devices": ["phone", "tablet", "desktop", "console"],
    "players": {"max": 12, "typical": 8},
    "modes": [{"name": "default", "teams": 0}],
    "match_seconds": None,
    "camera": {"perspective": "third", "fov": 70.0},
    "world": {"gravity": GRAVITY},
    "combat": {"ttk_seconds": None, "short_range": 30.0, "mid_range": 80.0, "long_range": 160.0, "max_sightline": 250.0},
    "respawn": {"protection_seconds": 3.0, "mode": "team"},
    "archetypes": [dict(ARCH_DEFAULT)],
}


class ProfileError(ValueError):
    pass


def _unwrap(node, path, prov):
    """Values may be written as {"value": v, "source": "measured|user|assumed", "evidence": "..."}."""
    if isinstance(node, dict):
        if "value" in node and ("source" in node or "evidence" in node) and len(node) <= 3:
            prov[path] = {"source": node.get("source", "user"), "evidence": node.get("evidence")}
            return node["value"]
        return {k: _unwrap(v, (path + "." + k) if path else k, prov) for k, v in node.items()}
    if isinstance(node, list):
        return [_unwrap(v, "%s[%d]" % (path, i), prov) for i, v in enumerate(node)]
    return node


def load_profile(src=None):
    """Returns a normalised profile dict. `src` is a path, a dict or None (Roblox defaults)."""
    raw = {}
    if isinstance(src, str):
        if not os.path.exists(src):
            raise ProfileError("profile not found: %s" % src)
        with open(src, "r", encoding="utf-8") as f:
            try:
                raw = json.load(f)
            except json.JSONDecodeError as e:
                raise ProfileError("profile is not valid JSON: %s" % e)
    elif isinstance(src, dict):
        raw = src
    prov = {}
    raw = _unwrap(raw, "", prov)
    if not isinstance(raw, dict):
        raise ProfileError("profile must be a JSON object")
    p = json.loads(json.dumps(PROFILE_DEFAULT))
    for k, v in raw.items():
        if isinstance(v, dict) and isinstance(p.get(k), dict):
            p[k].update(v)
        else:
            p[k] = v
    archs = []
    for i, a in enumerate(raw.get("archetypes") or [{}]):
        if not isinstance(a, dict):
            raise ProfileError("archetypes[%d] must be an object" % i)
        m = dict(ARCH_DEFAULT)
        m.update(a)
        for key in ("height", "radius", "walk_speed", "jump_height", "eye_height"):
            v = m[key]
            if not isinstance(v, (int, float)) or v < 0 or (key != "jump_height" and v == 0):
                raise ProfileError("archetypes[%d].%s must be a positive number, got %r" % (i, key, v))
        for key in a:
            if a[key] is not None and ("archetypes[%d].%s" % (i, key)) not in prov:
                prov["archetypes[%d].%s" % (i, key)] = {"source": "user", "evidence": None}
        for key in ARCH_DEFAULT:
            if key not in a and m[key] is not None and key != "name":
                prov.setdefault("archetypes[%d].%s" % (i, key), {"source": "assumed", "evidence": "Roblox default / skill default"})
        archs.append(m)
    p["archetypes"] = archs
    g = p["world"].get("gravity", GRAVITY)
    if not isinstance(g, (int, float)) or g <= 0:
        raise ProfileError("world.gravity must be positive")
    p["provenance"] = prov
    return p


def travel_speed(a):
    return float(a.get("sprint_speed") or a["walk_speed"])


def jump_v0(a, g=GRAVITY):
    return math.sqrt(2.0 * g * max(a["jump_height"], 0.0))


def jump_airtime(a, dy=0.0, g=GRAVITY):
    """Time from take-off until the falling arc reaches height dy (dy <= apex)."""
    v0 = jump_v0(a, g)
    disc = v0 * v0 - 2.0 * g * dy
    if disc < 0:
        return None
    return (v0 + math.sqrt(disc)) / g


def jump_reach(a, dy=0.0, g=GRAVITY):
    """Horizontal distance covered by a running jump that lands dy above take-off."""
    t = jump_airtime(a, dy, g)
    return None if t is None else travel_speed(a) * t


class Layout:
    """Elements + markers (+ optional track / measured data)."""

    def __init__(self, data=None):
        data = data or {}
        self.data = data
        self.name = data.get("name", "layout")
        self.elements = [Element(d, i) for i, d in enumerate(data.get("elements", []))]
        self.markers = [dict(m) for m in data.get("markers", [])]
        for i, m in enumerate(self.markers):
            m.setdefault("id", "%s%d" % (m.get("kind", "m"), i))
            m["pos"] = [float(v) for v in m["pos"]]
        self.track = data.get("track")
        self.bounds = data.get("bounds")
        self.meta = data.get("meta", {})
        self._scene = None

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "elements" not in data and "markers" not in data and "track" not in data:
            raise ValueError("%s is not a layout / spatial model (no elements, markers or track)" % path)
        return cls(data)

    @property
    def scene(self):
        if self._scene is None:
            self._scene = Scene([e for e in self.elements if e.layer != "debug"])
        return self._scene

    def of_kind(self, *kinds):
        return [m for m in self.markers if m.get("kind") in kinds]

    def spawns(self):
        return self.of_kind("spawn")

    def objectives(self):
        return self.of_kind("objective")

    def teams(self):
        return sorted({str(m.get("team")) for m in self.spawns() if m.get("team") not in (None, "")})


class Builder:
    """Tiny helper to author layouts in code (generators, fixtures)."""

    def __init__(self, name="layout", meta=None):
        self.d = {"name": name, "units": "studs", "meta": meta or {}, "elements": [], "markers": []}
        self._n = 0

    def _id(self, kind):
        self._n += 1
        return "%s_%d" % (kind, self._n)

    def box(self, kind, pos, size, yaw=0.0, **kw):
        e = {"id": kw.pop("id", None) or self._id(kind), "kind": kind, "shape": kw.pop("shape", "box"),
             "pos": [round(float(v), 3) for v in pos], "size": [round(float(v), 3) for v in size]}
        if yaw:
            e["yaw"] = yaw
        e.update({k: v for k, v in kw.items() if v is not None})
        self.d["elements"].append(e)
        return e

    def floor(self, x0, z0, x1, z1, y=0.0, thick=1.0, **kw):
        return self.box(kw.pop("kind", "floor"), ((x0 + x1) / 2, y - thick / 2, (z0 + z1) / 2), (abs(x1 - x0), thick, abs(z1 - z0)), **kw)

    def wall(self, x0, z0, x1, z1, height=12.0, y=0.0, thick=1.0, **kw):
        """Wall along the segment (x0,z0)-(x1,z1)."""
        L = math.hypot(x1 - x0, z1 - z0)
        yaw = math.degrees(math.atan2(-(z1 - z0), x1 - x0))
        return self.box(kw.pop("kind", "wall"), ((x0 + x1) / 2, y + height / 2, (z0 + z1) / 2), (L, height, thick), yaw=yaw, **kw)

    def block(self, x, z, sx, sz, height, y=0.0, kind="cover", **kw):
        return self.box(kind, (x, y + height / 2, z), (sx, height, sz), **kw)

    def ramp(self, x, z, width, run, rise, yaw=0.0, y=0.0, **kw):
        """Wedge whose high edge points along local +Z (Roblox WedgePart convention)."""
        return self.box(kw.pop("kind", "ramp"), (x, y + rise / 2, z), (width, rise, run), yaw=yaw, shape="wedge", **kw)

    def marker(self, kind, pos, **kw):
        m = {"id": kw.pop("id", None) or self._id(kind), "kind": kind, "pos": [round(float(v), 3) for v in pos]}
        m.update({k: v for k, v in kw.items() if v is not None})
        self.d["markers"].append(m)
        return m

    def remove(self, pred):
        self.d["elements"] = [e for e in self.d["elements"] if not pred(e)]

    def layout(self):
        return Layout(json.loads(json.dumps(self.d)))

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.d, f, indent=1)
        return path


def save_json(obj, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)
    return path


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
