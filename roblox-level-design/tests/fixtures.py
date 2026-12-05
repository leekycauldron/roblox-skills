"""Synthetic test environments: healthy controls and one planted defect each.

Every defect returns PLANTED[defect] = (expected finding type(s), (x, y, z) of the planted problem,
tolerance in studs) so tests can check detection AND coordinate accuracy.
"""
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from rldlib.model import Builder  # noqa: E402

H = 14.0

ARENA_PROFILE = {
    "name": "test-arena", "genre": "competitive_shooter",
    "players": {"max": 12, "typical": 8},
    "modes": [{"name": "tdm", "teams": 2}],
    "combat": {"short_range": 25, "mid_range": 60, "long_range": 110, "max_sightline": 140},
    "respawn": {"protection_seconds": 3, "mode": "team"},
    "archetypes": [{"name": "soldier"}],
}

HERO_PROFILE = dict(ARENA_PROFILE, name="test-hero", genre="hero_shooter", archetypes=[
    {"name": "soldier"},
    {"name": "leaper", "jump_height": 12.0},
    {"name": "flyer", "can_fly": True, "fly_speed": 20.0},
    {"name": "blinker", "teleport": {"range": 30, "cooldown": 8, "time": 0.3, "requires_los": True}},
])

PLANTED = {
    "exposed_spawn": (("exposed_spawn", "spawn_sees_spawn"), (-70.0, 0.0, 0.0), 12.0),
    "long_sightline": (("long_sightline",), (0.0, 0.0, -35.0), 90.0),
    "inaccessible_platform": (("unreachable_marker",), (0.0, 12.0, -6.0), 4.0),
    "narrow_choke": (("chokepoint",), (0.0, 0.0, 30.0), 6.0),
    "dead_end": (("dead_end",), (44.0, 0.0, 92.0), 10.0),
    "unequal_traversal": (("unequal_traversal",), (30.0, 0.0, 30.0), 12.0),
    "mobility_shortcut": (("mobility_shortcut",), (0.0, 0.0, -38.0), 40.0),
    "no_cover": (("exposed_crossing",), (0.0, 0.0, 0.0), 60.0),
    "nav_obstruction": (("unreachable_marker",), (0.0, 0.0, 30.0), 4.0),
    "bad_collision": (("collision_walkthrough", "collision_invisible"), (-52.0, 7.0, -8.0), 4.0),
    "clutter": (("clutter",), (0.0, 0.0, 0.0), 80.0),
    "player_trap": (("player_trap",), (60.0, -8.0, 0.0), 8.0),
}


def arena(defect=None):
    """Mirrored two-team, three-lane arena, 200 x 100 studs. West = team A, east = team B."""
    b = Builder("arena_%s" % (defect or "control"), meta={"fixture": True, "defect": defect})
    if defect == "player_trap":
        # floor with a 12 x 12 pit at (60, 0)
        b.floor(-100, -50, 54, 50)
        b.floor(66, -50, 100, 50)
        b.floor(54, -50, 66, -6)
        b.floor(54, 6, 66, 50)
        b.floor(54, -6, 66, 6, y=-8.0, id="pit_floor")
    else:
        b.floor(-100, -50, 100, 50)
    b.wall(-100, -50, 100, -50, H, kind="boundary_wall")
    if defect == "dead_end":
        b.wall(-100, 50, 40, 50, H, kind="boundary_wall")
        b.wall(48, 50, 100, 50, H, kind="boundary_wall")
        b.floor(40, 50, 48, 96)
        b.wall(40, 50, 40, 96, H)
        b.wall(48, 50, 48, 96, H)
        b.wall(40, 96, 48, 96, H)
    else:
        b.wall(-100, 50, 100, 50, H, kind="boundary_wall")
    b.wall(-100, -50, -100, 50, H, kind="boundary_wall")
    b.wall(100, -50, 100, 50, H, kind="boundary_wall")
    for s, team in ((-1, "A"), (1, "B")):
        exposed = defect == "exposed_spawn" and team == "A"
        xw = s * 82
        b.wall(xw, -50, xw, -34, H)
        b.wall(xw, 34, xw, 50, H)
        if not exposed:
            b.wall(xw, -24, xw, 24, H)
            b.wall(s * 88, -16, xw, -16, H)
            b.wall(s * 88, 16, xw, 16, H)
        if exposed:
            for z in (-8, 0, 8):
                b.marker("spawn", (-70, 0.5, z), team=team, yaw=90 * -s)
        else:
            for z in (-8, 0, 8):
                b.marker("spawn", (s * 93, 0.5, z), team=team, yaw=90 * -s)
        if defect == "nav_obstruction" and team == "A":
            b.block(xw, -29, 3, 10, 10, kind="prop", id="blocker_n")
            b.block(xw, 29, 3, 10, 10, kind="prop", id="blocker_s")
    if defect != "no_cover":
        for zs in (-1, 1):
            z = zs * 20
            for (x0, x1) in ((-70, -34), (-22, -6), (6, 22), (34, 70)):
                b.wall(x0, z, x1, z, H)
        if defect not in ("narrow_choke", "inaccessible_platform"):
            b.block(0, 0, 16, 16, 12, kind="building", id="centre_block")
        for s in (-1, 1):
            if not (defect == "exposed_spawn" and s == -1):
                b.wall(s * 52, -20, s * 52, 4, H, id="mid_baffle_a_%d" % s)
                b.wall(s * 40, -4, s * 40, 20, H, id="mid_baffle_b_%d" % s)
            for zs in (-1, 1):
                if defect == "long_sightline" and zs == -1:
                    continue
                b.wall(s * 55, zs * 20, s * 55, zs * 38, H)
                b.wall(s * 12, zs * 38, s * 12, zs * 50, H)
                b.wall(s * 34, zs * 32, s * 34, zs * 50, H)
        crates = [(60, 10), (60, -12), (36, -12), (18, 10), (66, 42), (44, 26), (24, 44), (70, 28), (4, 26)]
        for (x, z) in crates:
            for s in (-1, 1):
                for zs in ((1,) if abs(z) < 20 else (-1, 1)):
                    if defect == "long_sightline" and zs == -1 and abs(z) > 20:
                        continue
                    b.block(s * x, zs * z, 4, 4, 4, kind="cover")
    if defect == "unequal_traversal":
        b.marker("objective", (30, 0.5, -30), id="obj_n", team="neutral")
        b.marker("objective", (30, 0.5, 30), id="obj_s", team="neutral")
    elif defect == "narrow_choke":
        b.marker("objective", (-20, 0.5, -30), id="obj_n", team="A")
        b.marker("objective", (20, 0.5, 30), id="obj_s", team="B")
    else:
        b.marker("objective", (0, 0.5, -30), id="obj_n", team="neutral")
        b.marker("objective", (0, 0.5, 30), id="obj_s", team="neutral")
    if defect == "inaccessible_platform":
        b.box("platform", (0, 11.5, -6), (14, 1, 14), id="high_platform")
        for (x, z) in ((-6, -12), (6, -12), (-6, 0), (6, 0)):
            b.block(x, z, 2, 2, 11, kind="prop")
        b.marker("objective", (0, 12.5, -6), id="obj_high", team="neutral")
    if defect == "narrow_choke":
        b.wall(0, -50, 0, 28, H, id="divider_n", thick=2.0)
        b.wall(0, 32, 0, 50, H, id="divider_s", thick=2.0)
    if defect == "mobility_shortcut":
        # vault around obj_n: tall on three sides, door on the EAST side; a 9-stud, 4-thick low wall on the WEST
        b.remove(lambda e: e["kind"] == "cover" and abs(e["pos"][0]) < 30 and e["pos"][2] < -20)
        b.remove(lambda e: e["kind"] == "wall" and abs(abs(e["pos"][0]) - 12) < 0.1 and e["pos"][2] < -20)
        b.wall(-16, -24, 16, -24, H, id="vault_s")
        b.wall(16, -50, 16, -40, H, id="vault_e1")
        b.wall(16, -32, 16, -24, H, id="vault_e2")
        b.box("wall", (-16, 4.5, -37), (4, 9, 26), id="vault_low_w")
    if defect == "bad_collision":
        b.remove(lambda e: e.get("id") == "mid_baffle_a_-1")
        b.wall(-52, -20, -52, 4, H, id="ghost_wall", collide=False)
        b.box("prop", (45, 4, 30), (8, 8, 8), id="invisible_box", transparency=1.0)
    if defect == "clutter":
        rng = random.Random(7)
        for k in range(600):
            x, z = rng.uniform(-78, 78), rng.uniform(-48, 48)
            b.block(x, z, rng.choice((1, 2, 2, 3)), rng.choice((1, 2, 3)), rng.choice((1, 2, 3, 5)), kind="prop",
                    layer="decor", shape=rng.choice(("box", "box", "mesh")), attrs={"triangles": rng.choice((200, 800, 4000))})
    return b


def multifloor():
    """Healthy two-storey control: an upper deck stacked directly over the ground floor, joined by a ramp."""
    b = Builder("multifloor_control", meta={"fixture": True})
    b.floor(-40, -30, 40, 30)
    for (x0, z0, x1, z1) in ((-40, -30, 40, -30), (-40, 30, 40, 30), (-40, -30, -40, 30), (40, -30, 40, 30)):
        b.wall(x0, z0, x1, z1, 30, kind="boundary_wall")
    b.box("platform", (10, 13.5, 0), (40, 1, 40), id="upper_deck")     # top at y = 14, spans x -10..30
    for (x, z) in ((-8, -18), (-8, 18), (28, -18), (28, 18)):
        b.block(x, z, 2, 2, 13, kind="prop")
    b.ramp(-24, 0, 12, 28, 14, yaw=90, id="ramp_up")                    # rises towards +X, x -38..-10
    b.marker("spawn", (-34, 0.5, -20), team="A")
    b.marker("spawn", (34, 0.5, 20), team="B")
    b.marker("objective", (10, 14.5, 0), id="obj_upper", team="neutral")
    b.marker("objective", (10, 0.5, 0), id="obj_lower", team="neutral")
    return b


# ------------------------------------------------------------------------------------------------
# racing
# ------------------------------------------------------------------------------------------------
TRACK_PROFILE = {
    "name": "test-kart", "genre": "racing", "players": {"max": 12, "typical": 8},
    "archetypes": [{"name": "kart", "vehicle": {"top_speed": 90.0, "accel": 45.0, "brake": 90.0, "lateral_accel": 70.0,
                                                 "width": 6.0, "length": 9.0, "drift": True}}],
}

TRACK_PLANTED = {
    "unsafe_ramp": (("unsafe_jump",), (23.0, 12.0, -45.0), 12.0),
    "invalid_checkpoint": (("checkpoint_order", "checkpoint_off_track", "checkpoint_narrow"), (0.0, 0.0, 0.0), 400.0),
    "unintended_shortcut": (("track_shortcut",), (0.0, 0.0, 0.0), 80.0),
}


def track(defect=None):
    """Kart circuit ~1,000 studs: stadium loop with an infield chicane and one jump on the back straight."""
    import math
    b = Builder("track_%s" % (defect or "control"), meta={"fixture": True, "defect": defect})
    pts = []
    R, half = 45.0, 170.0
    # south straight (z = +R) heading +X, east hairpin, north straight heading -X, west hairpin
    for k in range(0, 11):
        pts.append((-half + k * (2 * half / 10.0), 0.0, R))
    for k in range(1, 12):
        a = math.pi / 2 - k * math.pi / 12.0
        pts.append((half + R * math.cos(a), 0.0, R * math.sin(a)))
    for k in range(1, 11):
        pts.append((half - k * (2 * half / 10.0), 0.0, -R))
    for k in range(1, 12):
        a = -math.pi / 2 - k * math.pi / 12.0
        pts.append((-half + R * math.cos(a), 0.0, R * math.sin(a)))
    pts = pts[:-1]
    if defect == "unintended_shortcut":
        # pinch the two straights together in the middle with no wall between them
        pts = [(x, y, (z * (0.16 if abs(x) < 60 else 1.0))) for (x, y, z) in pts]
    width = 30.0
    b.d["track"] = {"centerline": [[round(v, 2) for v in p] for p in pts], "width": width, "closed": True, "walls": defect != "unintended_shortcut"}
    b.floor(-half - R - 30, -R - 30, half + R + 30, R + 30, y=0.0, kind="road", id="ground")
    n = len(pts)
    cps = [0, n // 8, n // 4, 3 * n // 8, n // 2, 5 * n // 8, 3 * n // 4, 7 * n // 8]
    if defect == "unintended_shortcut":
        cps = [3, 29]          # both on the pinched straights' outer ends: nothing guards the cut
    order = list(range(len(cps)))
    for k, pi in enumerate(cps):
        p = pts[pi]
        q = pts[(pi + 1) % n]
        yaw = math.degrees(math.atan2(-(q[2] - p[2]), q[0] - p[0]))
        cw = width + 4
        pos = [p[0], 2.0, p[2]]
        idx = order[k]
        if defect == "invalid_checkpoint":
            if k == 2:
                cw = 10.0                      # narrower than the track: can be driven around
            if k == 5:
                pos = [p[0] + 0.0, 2.0, p[2] + 60.0]   # nowhere near the track
            if k == 6:
                idx = 7
            if k == 7:
                idx = 6                        # swapped order
        b.marker("checkpoint", pos, id="cp%d" % k, index=idx, yaw=round(yaw, 1), width=cw)
    # jump on the north straight (heading -X) near x = 0
    ramp_run, ramp_rise = (14.0, 12.0) if defect == "unsafe_ramp" else (24.0, 5.0)
    gap = 30.0 if defect == "unsafe_ramp" else 6.0
    if defect == "unintended_shortcut":
        return b
    b.ramp(30, -R, width - 4, ramp_run, ramp_rise, yaw=-90, id="jump_ramp", kind="ramp", tags=["Jump"])
    b.marker("jump", (30 - ramp_run / 2.0, ramp_rise, -R), id="jump1", heading=[-1, 0, 0],
             ramp_angle=round(math.degrees(math.atan2(ramp_rise, ramp_run)), 1),
             landing_start=[30 - ramp_run / 2.0 - gap, 0, -R], landing_length=20.0 if defect == "unsafe_ramp" else 120.0)
    if defect == "unsafe_ramp":
        # a wall just past the short landing pad
        b.wall(30 - ramp_run / 2.0 - 75, -R - 15, 30 - ramp_run / 2.0 - 75, -R + 15, 10, id="post_landing_wall")
    return b


ARENA_DEFECTS = ["exposed_spawn", "long_sightline", "inaccessible_platform", "narrow_choke", "dead_end", "unequal_traversal",
                 "mobility_shortcut", "no_cover", "nav_obstruction", "bad_collision", "clutter", "player_trap"]
TRACK_DEFECTS = ["unsafe_ramp", "invalid_checkpoint", "unintended_shortcut"]
