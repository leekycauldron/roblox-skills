"""Design metrics derived from the game profile, and parametric candidate layout generators.

Generators produce GREYBOX candidates to be audited, compared and then edited by hand.
They never choose a topology for you: pick templates that fit the game, generate several,
measure them, and keep the strongest. Every size is derived from the profile.
"""
import math
import random

from .model import Builder, jump_reach, jump_airtime, travel_speed

# starting points, tagged [synthesis] in references/scoring-rubrics.md; tune by playtest
GENRE = {
    "competitive_shooter": {"contact_s": (6, 10), "area_per_player": 1500, "templates": ["lanes", "hub_spoke", "arena_ffa"]},
    "hero_shooter": {"contact_s": (8, 14), "area_per_player": 2200, "templates": ["hub_spoke", "lanes", "arena_ffa"]},
    "battlegrounds": {"contact_s": (3, 7), "area_per_player": 900, "templates": ["arena_ffa", "hub_spoke"]},
    "racing": {"contact_s": None, "area_per_player": None, "templates": ["circuit"]},
    "obby": {"contact_s": None, "area_per_player": None, "templates": ["obby_linear"]},
    "simulator": {"contact_s": None, "area_per_player": 2500, "templates": ["sim_hub"]},
    "open_world": {"contact_s": None, "area_per_player": 12000, "templates": ["open_world"]},
    "social": {"contact_s": None, "area_per_player": 1200, "templates": ["sim_hub", "hub_spoke"]},
    "minigame": {"contact_s": (3, 8), "area_per_player": 700, "templates": ["arena_ffa", "lanes", "obby_linear"]},
}


def snap(v, grid=1.0):
    return round(v / grid) * grid


def design_metrics(profile):
    """Dimensions derived from the measured character. Each entry: value, unit, basis."""
    a = profile["archetypes"][0]
    g = profile["world"]["gravity"]
    W, Hh, v = 2.0 * a["radius"], a["height"], travel_speed(a)
    jh = a["jump_height"]
    reach = jump_reach(a, 0.0, g)
    genre = GENRE.get(profile.get("genre"), GENRE["minigame"])
    players = profile["players"]["max"]
    out = {}

    def put(k, val, unit, basis):
        out[k] = {"value": round(val, 2) if isinstance(val, float) else val, "unit": unit, "basis": basis}

    put("player_width", W, "studs", "2 x archetype radius (measure the real rig)")
    put("player_height", Hh, "studs", "archetype height")
    put("travel_speed", v, "studs/s", "sprint speed if any, else walk speed")
    put("door_width_min", max(snap(5 * W), 2 * W + 2), "studs", "5 x player width: two players pass (Roblox greybox tutorial uses >= 10)")
    put("corridor_width_min", max(snap(5 * W), 2 * W + 2), "studs", "same as doors; below ~4 x width it reads as a chokepoint")
    put("lane_width", snap(max(12 * W, 3 * 5 * W)), "studs", "room for three door-widths: cover in the middle and a path either side")
    put("wall_height_unjumpable", math.ceil(max(jh * 1.25 + 1.0, Hh * 2.0)), "studs", "above jump apex with margin, and >= 2 x player height")
    put("half_cover_height", round(Hh * 0.6, 1), "studs", "hides the body, eyes clear it at eye height %.1f" % a["eye_height"])
    put("full_cover_height", math.ceil(a["eye_height"] + 1.5), "studs", "taller than the eye point")
    put("step_height_max", a["step_height"], "studs", "auto step-up (ASSUMED unless measured)")
    put("jump_apex", jh, "studs", "jump apex from the profile (default place: JumpPower 50 -> 6.37; JumpHeight 7.2 if that drives the jump)")
    put("jump_airtime", jump_airtime(a, 0.0, g), "s", "2 * sqrt(2 h / g)")
    put("jump_reach_flat", reach, "studs", "travel speed x airtime; kinematic, measure in Play mode")
    put("gap_comfortable", round(reach * 0.65, 1), "studs", "65% of reach: routine band")
    put("gap_skill_check", round(reach * 0.85, 1), "studs", "85% of reach: skill-check band")
    put("ledge_height_jumpable", round(jh * 0.85, 1), "studs", "85% of apex")
    c = profile["combat"]
    put("sightline_cap", c["max_sightline"], "studs", "profile.combat.max_sightline")
    put("cover_spacing", round(min(v * 1.5, c["short_range"]), 1), "studs", "about 1.5 s of exposed running between cover pieces")
    if genre["contact_s"]:
        lo, hi = genre["contact_s"]
        put("spawn_to_contact_target", "%d-%d" % (lo, hi), "s", "genre starting range [synthesis]")
        put("spawn_separation_path", round(2 * v * (lo + hi) / 2.0), "studs", "both teams run for the mid target time")
    if genre["area_per_player"]:
        put("playable_area_target", int(genre["area_per_player"] * players), "sq studs", "%d sq studs per player x %d players [synthesis]" % (genre["area_per_player"], players))
    teams = max([m.get("teams", 0) for m in profile.get("modes", [])] + [0])
    put("spawn_points", (players // max(teams, 1)) if teams >= 2 else players * 2,
        "per team" if teams >= 2 else "total", "one per teammate, or 2-3 x players for free-for-all [Burkart]")
    veh = a.get("vehicle")
    if veh:
        put("track_width", snap(veh["width"] * 5), "studs", "5 x vehicle width: three abreast with margin")
        put("corner_radius_at_half_speed", round((veh["top_speed"] * 0.5) ** 2 / veh["lateral_accel"], 1), "studs", "r = v^2 / a_lat")
        put("corner_radius_flat_out", round(veh["top_speed"] ** 2 / veh["lateral_accel"], 1), "studs", "r = v^2 / a_lat at top speed")
        put("braking_distance_full", round(veh["top_speed"] ** 2 / (2 * veh["brake"]), 1), "studs", "v^2 / (2 * brake)")
        put("sight_distance_needed", round(veh["top_speed"] * veh.get("reaction_seconds", 1.0), 1), "studs", "top speed x reaction time")
    out["_recommended_templates"] = genre["templates"]
    return out


def _m(profile):
    return {k: v["value"] for k, v in design_metrics(profile).items() if isinstance(v, dict)}


def _perimeter(b, x0, z0, x1, z1, h):
    for (ax, az, bx, bz) in ((x0, z0, x1, z0), (x0, z1, x1, z1), (x0, z0, x0, z1), (x1, z0, x1, z1)):
        b.wall(ax, az, bx, bz, h, kind="boundary_wall", group="Boundary")


# ---------------------------------------------------------------------------------------------
def lanes(profile, seed=1, lanes=3, vertical=True, **kw):
    """Mirrored team map with N lanes, cross connectors, covered spawn rooms."""
    m = _m(profile)
    rng = random.Random(seed)
    v = m["travel_speed"]
    door, lane_w, wall_h = m["door_width_min"], m["lane_width"], m["wall_height_unjumpable"] + 2
    sep = float(kw.get("length") or m.get("spawn_separation_path", 16 * v) / 1.25)
    L = snap(sep / 2.0 + 10, 2)            # half length, spawn room included
    Wd = snap(lanes * lane_w / 2.0, 2)     # half width
    b = Builder(kw.get("name") or "lanes_%d_s%d" % (lanes, seed), meta={"template": "lanes", "seed": seed, "lanes": lanes,
                "rationale": "Mirrored %d-lane layout; spawn separation %.0f studs of path for ~%s s to contact." % (lanes, sep, m.get("spawn_to_contact_target"))})
    b.floor(-L, -Wd, L, Wd)
    _perimeter(b, -L, -Wd, L, Wd, wall_h)
    room = snap(max(18.0, 1.2 * v), 2)
    xin = L - room
    sl = m["sightline_cap"]
    for s, team in ((-1, "A"), (1, "B")):
        ex = [(-Wd + lane_w * 0.5 - door / 2, -Wd + lane_w * 0.5 + door / 2), (Wd - lane_w * 0.5 - door / 2, Wd - lane_w * 0.5 + door / 2)]
        z = -Wd
        for (a0, a1) in ex:
            b.wall(s * xin, z, s * xin, a0, wall_h, group="Spawn%s" % team)
            z = a1
        b.wall(s * xin, z, s * xin, Wd, wall_h, group="Spawn%s" % team)
        pocket = min(Wd - lane_w * 0.5 - door, 16.0)
        b.wall(s * (L - door - 2), -pocket, s * xin, -pocket, wall_h, group="Spawn%s" % team)
        b.wall(s * (L - door - 2), pocket, s * xin, pocket, wall_h, group="Spawn%s" % team)
        n_sp = max(3, int(m["spawn_points"]) if isinstance(m["spawn_points"], int) else 4)
        for k in range(n_sp):
            zz = -pocket + 4 + k * ((2 * pocket - 8) / max(1, n_sp - 1))
            b.marker("spawn", (s * (L - 5 - (k % 2) * 4), 0.5, zz), team=team, yaw=90 * -s)
    # lane dividers with cross gaps
    inner = xin - lane_w * 0.6
    gaps = sorted({0.0, snap(inner * 0.5, 2), -snap(inner * 0.5, 2)})
    for k in range(1, lanes):
        z = -Wd + k * lane_w
        x = -inner
        for gx in gaps:
            b.wall(x, z, gx - door * 0.6, z, wall_h, group="Dividers")
            x = gx + door * 0.6
        b.wall(x, z, inner, z, wall_h, group="Dividers")
        # a screen wall one door-width in front of each connector turns it into an S-bend, which stops
        # diagonal lines running from one lane through the gap into the next
        for gi, gx in enumerate(gaps):
            side = 1 if (gi + k) % 2 else -1
            b.wall(gx - door * 0.9, z + side * door, gx + door * 0.9, z + side * door, wall_h, group="ConnectorScreens")
    # sight baffles: staggered full-height walls so no lane run exceeds the sightline cap
    # A mirrored map repeats the gap side either side of the centre, so a straight line can thread three
    # baffle spacings: space them at cap / 3.4.
    step = max(20.0, sl / 3.4)
    mezz = vertical and lanes >= 3
    mezz_clear = (min(lane_w * 0.3, 10) + 2 * snap(m["jump_apex"] + 3) + 4) if mezz else 0.0
    for k in range(lanes):
        z0 = -Wd + k * lane_w
        x, j = step * 0.5, 0
        while x < inner:
            side = (j + k) % 2
            if not (mezz and k == lanes // 2 and x < mezz_clear):
                for s in (-1, 1):
                    if side:
                        b.wall(s * x, z0, s * x, z0 + lane_w * 0.58, wall_h, group="Baffles")
                    else:
                        b.wall(s * x, z0 + lane_w * 0.42, s * x, z0 + lane_w, wall_h, group="Baffles")
            j += 1
            x += step
    # cover: mirrored, jittered, spaced by the cover rule
    cs = m["cover_spacing"]
    hc, fc = m["half_cover_height"], m["full_cover_height"]
    for k in range(lanes):
        zc = -Wd + (k + 0.5) * lane_w
        x = cs * 0.5
        while x < xin - 4:
            dz = rng.uniform(-lane_w * 0.3, lane_w * 0.3)
            tall = rng.random() < 0.35
            for s in (-1, 1):
                b.block(s * (x + rng.uniform(-2, 2) * 0), zc + dz, 4, snap(rng.choice((4, 6, 8))), fc if tall else hc, kind="cover", group="Cover")
            x += cs * rng.uniform(0.9, 1.3)
    if vertical and lanes >= 3:
        zc = -Wd + (lanes // 2 + 0.5) * lane_w
        ph = snap(m["jump_apex"] + 3)
        half = min(lane_w * 0.3, 10)
        b.box("platform", (0, ph - 0.5, zc), (2 * half, 1, 2 * half), group="Mezzanine", id="mezzanine")
        for s in (-1, 1):
            b.ramp(s * (half + ph), zc, door, 2 * ph, ph, yaw=-90 * s, group="Mezzanine")
        # The baffles nearest the mezzanine sit on the same side of the lane left and right of it (mirror
        # symmetry), so the other side would be one unbroken line: a solid core under the deck closes it and
        # leaves an under-deck passage on the baffle side.
        kmid = lanes // 2
        j_first = 0
        while step * (j_first + 0.5) < mezz_clear:
            j_first += 1
        baffle_low = (j_first + kmid) % 2 == 1          # nearest baffles cover the low-Z part of the lane
        z_lane0 = -Wd + kmid * lane_w
        core_z0, core_z1 = (z_lane0 + lane_w * 0.5, z_lane0 + lane_w) if baffle_low else (z_lane0, z_lane0 + lane_w * 0.5)
        b.box("building", (0, (ph - 1) / 2.0, (core_z0 + core_z1) / 2.0), (2 * half, ph - 1, core_z1 - core_z0), group="Mezzanine", id="mezzanine_core")
        for (px, pz) in ((-half + 1, -1), (half - 1, -1)):
            b.block(px, (core_z1 + 3) if not baffle_low else (core_z0 - 3), 2, 2, ph - 1, kind="prop", group="Mezzanine")
        b.marker("objective", (0, ph + 0.5, zc), id="obj_mid", team="neutral")
    else:
        b.marker("objective", (0, 0.5, -Wd + (lanes // 2 + 0.5) * lane_w + (door if lanes % 2 == 0 else 0)), id="obj_mid", team="neutral")
    b.marker("objective", (0, 0.5, -Wd + lane_w * 0.5), id="obj_north", team="neutral")
    b.marker("objective", (0, 0.5, Wd - lane_w * 0.5), id="obj_south", team="neutral")
    b.marker("landmark", (0, wall_h, 0), id="lm_centre", note="Centre landmark: tallest silhouette on the map")
    return b


def arena_ffa(profile, seed=1, **kw):
    """Free-for-all ring arena: contestable centre, two cover rings, perimeter spawn pockets."""
    m = _m(profile)
    rng = random.Random(seed)
    players = profile["players"]["max"]
    area = float(kw.get("area") or m.get("playable_area_target", 900 * players))
    R = snap(math.sqrt(area / math.pi), 2)
    wall_h = m["wall_height_unjumpable"] + 2
    b = Builder(kw.get("name") or "arena_ffa_s%d" % seed, meta={"template": "arena_ffa", "seed": seed,
                "rationale": "Ring arena of radius %.0f for %d players (~%.0f sq studs each)." % (R, players, area / players)})
    b.floor(-R - 4, -R - 4, R + 4, R + 4)
    n_wall = 24
    for k in range(n_wall):
        a0, a1 = 2 * math.pi * k / n_wall, 2 * math.pi * (k + 1) / n_wall
        b.wall(R * math.cos(a0), R * math.sin(a0), R * math.cos(a1), R * math.sin(a1), wall_h, kind="boundary_wall", group="Boundary")
    ph = snap(m["jump_apex"] + 2)
    cr = max(8.0, R * 0.14)
    b.box("platform", (0, ph - 0.5, 0), (2 * cr, 1, 2 * cr), id="centre_deck", group="Centre")
    b.block(0, 0, cr, cr, ph - 1, kind="building", group="Centre")
    for s, yaw in ((1, -90), (-1, 90)):
        b.ramp(s * (cr + ph), 0, m["door_width_min"], 2 * ph, ph, yaw=yaw, group="Centre")
    b.marker("objective", (0, ph + 0.5, 0), id="obj_centre")
    b.marker("landmark", (0, ph + 8, 0), id="lm_centre")
    fc, hc = m["full_cover_height"], m["half_cover_height"]
    for ring, frac, n in ((0, 0.42, 6), (1, 0.72, 10)):
        off = rng.uniform(0, math.pi)
        for k in range(n):
            a = off + 2 * math.pi * k / n
            x, z = R * frac * math.cos(a), R * frac * math.sin(a)
            if ring == 0:
                b.box("cover", (x, fc / 2, z), (snap(rng.choice((8, 10, 12))), fc, 2), yaw=math.degrees(-a) + 90, group="CoverInner")
            else:
                b.block(x, z, 4, 4, hc if k % 2 else fc, kind="cover", group="CoverOuter")
    n_sp = int(kw.get("spawns") or max(8, players * 2))
    for k in range(n_sp):
        a = 2 * math.pi * (k + 0.5) / n_sp
        x, z = (R - 6) * math.cos(a), (R - 6) * math.sin(a)
        b.marker("spawn", (x, 0.5, z), yaw=round(math.degrees(math.atan2(-x, -z)), 1))
        b.box("cover", ((R - 13) * math.cos(a), fc / 2, (R - 13) * math.sin(a)), (9, fc, 2), yaw=math.degrees(-a) + 90, group="SpawnScreens")
    return b


def hub_spoke(profile, seed=1, cols=5, rows=3, **kw):
    """Central objective hub ringed by connected rooms (a rooms grid): every room has 2-4 neighbours, so
    there is always a flank, and offset doorways keep any straight line inside about two rooms."""
    m = _m(profile)
    rng = random.Random(seed)
    v = m["travel_speed"]
    door, wall_h = snap(m["door_width_min"] * 1.2, 2), m["wall_height_unjumpable"] + 2
    sep = float(kw.get("length") or m.get("spawn_separation_path", 14 * v))
    cols = int(cols) | 1
    rows = int(rows) | 1
    R = snap(max(3 * door, sep / (cols - 1) / 1.25), 2)       # room size along X
    Rz = snap(max(3 * door, R * 0.75), 2)                      # room size along Z
    hx, hz = cols * R / 2.0, rows * Rz / 2.0
    b = Builder(kw.get("name") or "hub_spoke_%dx%d_s%d" % (cols, rows, seed), meta={"template": "hub_spoke", "seed": seed,
                "rationale": "%dx%d rooms of %.0f x %.0f studs around a central hub; offset doors give every room a flank and cap straight lines near two rooms (%.0f studs)."
                % (cols, rows, R, Rz, 2 * R)})
    b.floor(-hx, -hz, hx, hz)
    _perimeter(b, -hx, -hz, hx, hz, wall_h)
    fc, hc = m["full_cover_height"], m["half_cover_height"]

    def cx(i):
        return -hx + (i + 0.5) * R

    def cz(j):
        return -hz + (j + 0.5) * Rz

    # walls between columns (doors offset in Z, alternating; mirrored left/right)
    for i in range(cols - 1):
        x = -hx + (i + 1) * R
        mi = min(i, cols - 2 - i)
        for j in range(rows):
            off = Rz * 0.24 * (1 if (mi + j) % 2 else -1)
            z0, z1, zd = cz(j) - Rz / 2, cz(j) + Rz / 2, cz(j) + off
            b.wall(x, z0, x, zd - door / 2, wall_h, group="Walls")
            b.wall(x, zd + door / 2, x, z1, wall_h, group="Walls")
    # walls between rows (doors offset in X towards the map centre on alternating rooms; mirrored)
    for j in range(rows - 1):
        z = -hz + (j + 1) * Rz
        for i in range(cols):
            mi = min(i, cols - 1 - i)
            sgn = 0 if cx(i) == 0 else (1 if cx(i) > 0 else -1)
            off = sgn * R * 0.24 * (1 if (mi + j) % 2 else -1)
            x0, x1, xd = cx(i) - R / 2, cx(i) + R / 2, cx(i) + off
            b.wall(x0, z, xd - door / 2, z, wall_h, group="Walls")
            b.wall(xd + door / 2, z, x1, z, wall_h, group="Walls")
    # cover: generated for the left half and the centre column, mirrored
    for i in range(cols // 2 + 1):
        for j in range(rows):
            n = 2 if (i == cols // 2 and j == rows // 2) else rng.choice((2, 3, 3))
            for _ in range(n):
                dx, dz = rng.uniform(-R * 0.3, R * 0.3), rng.uniform(-Rz * 0.3, Rz * 0.3)
                tall = rng.random() < 0.4
                sz = (snap(rng.choice((6, 8, 10)), 2), 2) if tall else (4, 4)
                if rng.random() < 0.5:
                    sz = (sz[1], sz[0])
                if i == cols // 2:
                    dx = abs(dx) + 4
                for sgn in ((-1, 1) if (i < cols // 2 or dx) else (1,)):
                    x = (cx(i) + dx) if i < cols // 2 else dx
                    b.block(sgn * abs(x) if i == cols // 2 else (x if sgn < 0 else -x), cz(j) + dz, sz[0], sz[1], fc if tall else hc, kind="cover", group="Cover")
    # hub: objective in the open, four corner pillars as the landmark frame
    for sx in (-1, 1):
        for sz in (-1, 1):
            b.block(sx * R * 0.3, sz * Rz * 0.3, 3, 3, wall_h + 6, kind="building", group="Hub")
    b.marker("objective", (0, 0.5, 0), id="obj_hub", team="neutral")
    b.marker("landmark", (0, wall_h + 8, 0), id="lm_hub", note="tallest structure: four hub pillars")
    b.marker("objective", (0, 0.5, cz(0)), id="obj_north", team="neutral")
    b.marker("objective", (0, 0.5, cz(rows - 1)), id="obj_south", team="neutral")
    n_sp = max(3, profile["players"]["max"] // 2)
    for s, team in ((-1, "A"), (1, "B")):
        xs = s * (hx - 5)
        for k in range(n_sp):
            b.marker("spawn", (xs - s * (k % 2) * 4, 0.5, -((n_sp - 1) * 1.5) + 3 * k), team=team, yaw=90 * -s)
        # screen so the spawn pad is not visible through the spawn room's doors
        b.wall(s * (hx - 14), -(n_sp * 1.5 + 2), s * (hx - 14), n_sp * 1.5 + 2, wall_h, group="Spawn%s" % team)
    return b


def circuit(profile, seed=1, **kw):
    """Closed racing circuit from a jittered loop of control points, with barriers and checkpoints (no jump: add jump markers by hand)."""
    m = _m(profile)
    veh = profile["archetypes"][0].get("vehicle") or {"top_speed": 80.0, "lateral_accel": 60.0, "width": 6.0, "reaction_seconds": 1.0}
    rng = random.Random(seed)
    width = float(kw.get("width") or m.get("track_width", veh["width"] * 5))
    lap_s = float(kw.get("lap_seconds", 40.0))
    length = lap_s * veh["top_speed"] * 0.72
    n = int(kw.get("points", 11))
    rmean = length / (2 * math.pi) / 1.45
    rmin = max((veh["top_speed"] * 0.45) ** 2 / veh["lateral_accel"], width * 1.2)
    pts = []
    # alternate the radius in and out so the loop has real corners (hairpins, esses) instead of an oval;
    # an odd point count keeps it from becoming a regular star
    depth = float(kw.get("twistiness", 0.36))
    for k in range(n):
        a = 2 * math.pi * k / n + rng.uniform(-0.08, 0.08)
        r = rmean * (1.0 + depth * (1 if k % 2 else -1) * rng.uniform(0.45, 1.0))
        pts.append([r * 1.3 * math.cos(a), 0.0, r * math.sin(a)])
    # one long straight: flatten two neighbouring points onto a line
    i0 = max(range(n), key=lambda i: math.dist(pts[i], pts[(i + 1) % n]))
    b = Builder(kw.get("name") or "circuit_s%d" % seed, meta={"template": "circuit", "seed": seed,
                "rationale": "Loop of ~%.0f studs for a ~%.0f s lap; width %.0f (%.1f vehicle widths); tightest intended radius ~%.0f." % (length, lap_s, width, width / veh["width"], rmin)})
    b.d["track"] = {"centerline": [[round(c, 1) for c in p] for p in pts], "width": width, "closed": True, "walls": True}
    # geometry is built from the resampled centreline so analysis and build agree
    from .racing import resample
    P = resample(pts, True, ds=max(8.0, width * 0.4))
    xs, zs = [p[0] for p in P], [p[2] for p in P]
    pad = width * 2
    b.floor(min(xs) - pad, min(zs) - pad, max(xs) + pad, max(zs) + pad, y=-0.5, kind="terrain", id="infield", thick=1.0)
    for i, p in enumerate(P):
        q = P[(i + 1) % len(P)]
        L = math.hypot(q[0] - p[0], q[2] - p[2])
        yaw = math.degrees(math.atan2(-(q[2] - p[2]), q[0] - p[0]))
        mid = ((p[0] + q[0]) / 2.0, 0.0, (p[2] + q[2]) / 2.0)
        b.box("road", (mid[0], -0.25, mid[2]), (L + width * 0.35, 0.5, width), yaw=yaw, group="Road", tags=["Track"])
        nx, nz = -(q[2] - p[2]) / L, (q[0] - p[0]) / L
        for sgn in (-1, 1):
            b.box("wall", (mid[0] + nx * sgn * (width / 2 + 1), 2.0, mid[2] + nz * sgn * (width / 2 + 1)), (L + 2, 4, 2), yaw=yaw, group="Barriers")
    total = len(P)
    n_cp = max(6, int(lap_s / 5.0))
    for k in range(n_cp):
        i = int(k * total / n_cp)
        p, q = P[i], P[(i + 1) % total]
        b.marker("checkpoint", (p[0], 2.0, p[2]), id="cp%d" % k, index=k,
                 yaw=round(math.degrees(math.atan2(-(q[2] - p[2]), q[0] - p[0])), 1), width=width + 6)
    b.marker("spawn", (P[0][0], 0.5, P[0][2]), id="grid")
    b.marker("landmark", (0, 30, 0), id="lm_infield", note="Tall infield landmark for orientation")
    return b


def obby_linear(profile, seed=1, stages=4, jumps_per_stage=7, **kw):
    """Linear obstacle course whose gaps ramp from the intro band to the skill-check band."""
    a = profile["archetypes"][0]
    g = profile["world"]["gravity"]
    rng = random.Random(seed)
    b = Builder(kw.get("name") or "obby_s%d" % seed, meta={"template": "obby_linear", "seed": seed})
    x, y, z, heading = 0.0, 0.0, 0.0, 0.0
    plats = []
    b.box("platform", (0, -0.5, 0), (16, 1, 16), id="start", attrs={"order": 0, "checkpoint": True})
    plats.append({"id": "start", "pos": [0, -0.5, 0], "size": [16, 1, 16], "checkpoint": True})
    b.marker("spawn", (0, 0.5, 0), id="spawn_start")
    total = stages * jumps_per_stage
    order = 1
    prev_size = 16.0
    for s in range(stages):
        for j in range(jumps_per_stage):
            t = (order - 1) / float(max(1, total - 1))
            pct = 0.35 + 0.53 * t + rng.uniform(-0.05, 0.05)
            pct = max(0.3, min(0.9, pct))
            rise = rng.choice((0.0, 0.0, 1.0, 2.0, -2.0, 3.0)) if t > 0.15 else 0.0
            rise = min(rise, a["jump_height"] * 0.6)
            reach = jump_reach(a, rise, g) or jump_reach(a, 0.0, g)
            gap = pct * reach
            last = j == jumps_per_stage - 1
            size = 12.0 if last else max(4.0, round(10.0 - 5.0 * t))
            heading += rng.uniform(-0.5, 0.5)
            heading = max(-1.0, min(1.0, heading))
            d = gap + prev_size / 2.0 + size / 2.0
            # axis-aligned platforms: step mostly along +X, drift along Z (gap measured edge to edge on X)
            x += d
            z += heading * 3.0
            y += rise
            pid = "s%d_j%d" % (s + 1, j + 1)
            b.box("platform", (round(x, 2), round(y - 0.5, 2), round(z, 2)), (size, 1, size), id=pid, attrs={"order": order, "checkpoint": last, "stage": s + 1})
            plats.append({"id": pid, "pos": [round(x, 2), round(y - 0.5, 2), round(z, 2)], "size": [size, 1, size], "checkpoint": last})
            if last:
                b.marker("checkpoint", (x, y + 0.5, z), id="cp_stage%d" % (s + 1), index=s + 1, key=True)
            prev_size = size
            order += 1
    b.marker("objective", (x, y + 0.5, z), id="finish")
    b.box("killzone", (x / 2.0, y / 2.0 - 40, z / 2.0), (x + 200, 4, 400), id="void_reset", collide=False)
    b.d["course"] = {"platforms": plats}
    b.d["meta"]["rationale"] = "%d stages x %d jumps; gaps ramp from 35%% to 88%% of the kinematic reach; landings shrink from 10 to 5 studs; checkpoint each stage." % (stages, jumps_per_stage)
    return b


def sim_hub(profile, seed=1, zones=5, **kw):
    """Simulator hub: spawn plaza with shops, gated zones fanning out in unlock order."""
    m = _m(profile)
    rng = random.Random(seed)
    v = m["travel_speed"]
    plaza = snap(max(60.0, 4.5 * v), 2)
    zone = snap(max(70.0, 5 * v), 2)
    path = snap(m["door_width_min"] * 1.4, 2)
    b = Builder(kw.get("name") or "sim_hub_s%d" % seed, meta={"template": "sim_hub", "seed": seed, "zones": zones,
                "rationale": "Plaza %.0f wide: first interaction within ~%.0f s of spawn; zones in a fan so each locked zone is visible from the hub." % (plaza, plaza / 2 / v)})
    b.floor(-plaza / 2, -plaza / 2, plaza / 2, plaza / 2, id="plaza")
    b.marker("spawn", (0, 0.5, plaza * 0.3), id="spawn_hub", yaw=180)
    for k, name in enumerate(("sell", "upgrades", "pets", "rebirth")):
        ax = -plaza * 0.35 + k * plaza * 0.7 / 3.0
        b.block(ax, plaza * 0.42, 10, 6, 10, kind="building", id="shop_%s" % name, group="Shops")
        b.marker("shop", (ax, 0.5, plaza * 0.42 - 7), id=name, note="loop-return station")
    b.marker("landmark", (0, 30, 0), id="lm_hub")
    for k in range(zones):
        a = math.pi * (0.15 + 0.7 * k / max(1, zones - 1))
        d = plaza / 2 + path * 2 + zone / 2 + k * 6
        cx, cz = d * math.cos(a), -d * math.sin(a)
        b.floor(cx - zone / 2, cz - zone / 2, cx + zone / 2, cz + zone / 2, id="zone%d" % (k + 1), group="Zones", color=[110 + 25 * k, 200 - 20 * k, 120])
        sx, sz = (plaza / 2 - 2) * math.cos(a), -(plaza / 2 - 2) * math.sin(a)
        ex, ez = cx - (zone / 2 - 2) * math.cos(a), cz + (zone / 2 - 2) * math.sin(a)
        L = math.hypot(ex - sx, ez - sz)
        b.box("floor", ((sx + ex) / 2, -0.5, (sz + ez) / 2), (L + 2 * path, 1, path), yaw=math.degrees(math.atan2(-(ez - sz), ex - sx)), id="path%d" % (k + 1), group="Paths")
        b.marker("poi", (cx, 0.5, cz), id="zone%d_field" % (k + 1), unlock_order=k + 1)
        b.marker("landmark", (cx, 20 + 6 * k, cz), id="lm_zone%d" % (k + 1), note="aspirational silhouette, taller per tier")
        for _ in range(6):
            b.block(cx + rng.uniform(-zone * 0.4, zone * 0.4), cz + rng.uniform(-zone * 0.4, zone * 0.4), 3, 3, 3, kind="prop", layer="gameplay", group="Resources", tags=["Resource"])
    # continuous ground under the plaza, paths and zones so the joins between angled pieces leave no holes
    xs = [e["pos"][0] for e in b.d["elements"]]
    zs = [e["pos"][2] for e in b.d["elements"]]
    b.floor(min(xs) - zone, min(zs) - zone, max(xs) + zone, max(zs) + zone, y=-0.1, kind="terrain", id="ground", color=[96, 140, 90])
    return b


def open_world(profile, seed=1, size=None, pois=12, **kw):
    """Open-world block-in: districts, Poisson-spaced POIs, roads (tree plus loops), occluding hills, a tall landmark."""
    m = _m(profile)
    rng = random.Random(seed)
    v = m["travel_speed"]
    S = float(size or snap(math.sqrt(m.get("playable_area_target", 300000)), 8))
    S = max(S, 40 * v)
    half = S / 2.0
    b = Builder(kw.get("name") or "open_world_s%d" % seed, meta={"template": "open_world", "seed": seed,
                "rationale": "%.0f-stud square; POIs at least %.0f s of travel apart; one landmark visible from every district." % (S, S * 0.22 / v)})
    names = ("meadow", "ruins", "forest", "quarry")
    cols = ([120, 180, 110], [170, 160, 140], [70, 130, 80], [150, 140, 130])
    for k, (sx, sz) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        b.floor(min(0, sx * half), min(0, sz * half), max(0, sx * half), max(0, sz * half), kind="terrain", id="district_%s" % names[k], color=cols[k], group="Districts")
    mind = S * 0.22
    pts = []
    tries = 0
    while len(pts) < pois and tries < 4000:
        tries += 1
        p = (rng.uniform(-half * 0.88, half * 0.88), rng.uniform(-half * 0.88, half * 0.88))
        if all(math.dist(p, q) >= mind for q in pts) and math.hypot(*p) > S * 0.08:
            pts.append(p)
    b.block(0, 0, 16, 16, 90, kind="building", id="landmark_tower", group="Landmarks")
    b.marker("landmark", (0, 92, 0), id="lm_tower", note="weenie: visible from every district")
    b.marker("spawn", (-half * 0.8, 0.5, half * 0.8), id="spawn_start")
    for k, (x, z) in enumerate(pts):
        danger = round(min(1.0, math.hypot(x + half * 0.8, z - half * 0.8) / (S * 1.1)), 2)
        b.marker("poi", (x, 0.5, z), id="poi%d" % (k + 1), danger=danger, district=names[(1 if x > 0 else 0) + (2 if z > 0 else 0)])
        b.block(x + 8, z, 10, 10, 8 + 10 * danger, kind="building", group="POIs")
        b.block(x - 6, z + 6, 4, 4, 4, kind="cover", group="POIs")
    # roads: minimum spanning tree over POIs + spawn, plus the two shortest extra links (loops)
    nodes = [(-half * 0.8, half * 0.8)] + pts
    inn, edges = {0}, []
    while len(inn) < len(nodes):
        best = min(((math.dist(nodes[i], nodes[j]), i, j) for i in inn for j in range(len(nodes)) if j not in inn))
        edges.append((best[1], best[2]))
        inn.add(best[2])
    extra = sorted((math.dist(nodes[i], nodes[j]), i, j) for i in range(len(nodes)) for j in range(i + 1, len(nodes))
                   if (i, j) not in edges and (j, i) not in edges)[:3]
    edges += [(i, j) for (_, i, j) in extra]
    for (i, j) in edges:
        (x0, z0), (x1, z1) = nodes[i], nodes[j]
        L = math.hypot(x1 - x0, z1 - z0)
        b.box("road", ((x0 + x1) / 2, 0.1, (z0 + z1) / 2), (L, 0.2, 14), yaw=math.degrees(math.atan2(-(z1 - z0), x1 - x0)), group="Roads", collide=False)
    # occluders in three sizes between neighbouring POIs (hide what is behind, invite going around or over)
    for (i, j) in edges[:len(edges) // 2]:
        (x0, z0), (x1, z1) = nodes[i], nodes[j]
        mx, mz = (x0 + x1) / 2 + rng.uniform(-30, 30), (z0 + z1) / 2 + rng.uniform(-30, 30)
        hgt = rng.choice((14, 26, 44))
        b.ramp(mx, mz - hgt, hgt * 2.2, hgt * 2, hgt, yaw=0, kind="terrain", group="Hills")
        b.ramp(mx, mz + hgt, hgt * 2.2, hgt * 2, hgt, yaw=180, kind="terrain", group="Hills")
    return b


TEMPLATES = {"lanes": lanes, "arena_ffa": arena_ffa, "hub_spoke": hub_spoke, "circuit": circuit,
             "obby_linear": obby_linear, "sim_hub": sim_hub, "open_world": open_world}


def generate(template, profile, seed=1, **params):
    if template not in TEMPLATES:
        raise ValueError("unknown template '%s'. Available: %s" % (template, ", ".join(sorted(TEMPLATES))))
    return TEMPLATES[template](profile, seed=seed, **params)
