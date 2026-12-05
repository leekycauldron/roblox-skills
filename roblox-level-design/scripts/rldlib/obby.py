"""Obstacle-course jump-sequence check against the measured jump envelope.

Difficulty bands as a percentage of the archetype's maximum reach are adapted (re-implemented)
from the MIT-licensed LevelDesignSkill by Scouten2. Analytical estimate: validate in Play mode.
"""
import math

from .findings import finding
from .model import jump_reach, travel_speed

BANDS = [(40, "intro"), (75, "routine"), (90, "skill"), (100, "expert"), (130, "DEAD ZONE (looks possible, is not)"), (1e9, "impossible")]


def band_of(pct):
    for limit, name in BANDS:
        if pct <= limit:
            return name
    return "impossible"


def course_from_layout(layout):
    c = layout.data.get("course")
    if c:
        return c
    plats = [e for e in layout.elements if e.kind == "platform" or "ObbyPlatform" in e.tags]
    plats.sort(key=lambda e: e.attrs.get("order", 1e9))
    if len(plats) < 2 or any("order" not in e.attrs for e in plats):
        raise ValueError("no course: add layout.course.platforms, or platform elements with an 'order' attribute")
    return {"platforms": [{"id": e.id, "pos": list(e.pos), "size": list(e.size), "checkpoint": bool(e.attrs.get("checkpoint"))} for e in plats]}


def analyse(course, profile, opts=None):
    opts = opts or {}
    arch = profile["archetypes"][0]
    g = profile["world"]["gravity"]
    v = travel_speed(arch)
    plats = course["platforms"]
    rows, findings = [], []
    t_since_cp, t_total = 0.0, 0.0
    worst_cp = 0.0
    prev_pct = None
    min_cp_gap = float(opts.get("min_checkpoint_seconds", 10.0))
    max_cp_gap = float(opts.get("max_checkpoint_seconds", 45.0))
    for a, b in zip(plats, plats[1:]):
        dx = max(0.0, abs(a["pos"][0] - b["pos"][0]) - (a["size"][0] + b["size"][0]) / 2.0)
        dz = max(0.0, abs(a["pos"][2] - b["pos"][2]) - (a["size"][2] + b["size"][2]) / 2.0)
        gap = math.hypot(dx, dz)
        dy = (b["pos"][1] + b["size"][1] / 2.0) - (a["pos"][1] + a["size"][1] / 2.0)
        reach = jump_reach(arch, dy, g)
        land = min(b["size"][0], b["size"][2])
        if reach is None:
            pct, band = float("inf"), "impossible"
        elif gap <= 0.01 and dy <= arch["step_height"]:
            pct, band = 0.0, "walk"
        else:
            pct = 100.0 * gap / reach if reach > 0 else float("inf")
            band = band_of(pct)
        centre_d = math.dist(a["pos"], b["pos"])
        seg_t = centre_d / v
        t_total += seg_t
        t_since_cp += seg_t
        row = {"from": a["id"], "to": b["id"], "gap": round(gap, 2), "rise": round(dy, 2),
               "reach": None if reach is None else round(reach, 2), "percent_of_reach": None if pct == float("inf") else round(pct, 1),
               "band": band, "landing_min_size": round(land, 1), "landing_in_player_widths": round(land / (2 * arch["radius"]), 1),
               "t": round(t_total, 1)}
        rows.append(row)
        mid = [(a["pos"][k] + b["pos"][k]) / 2.0 for k in range(3)]
        if band == "impossible":
            findings.append(finding(
                "obby_impossible_jump", "critical", mid, "Jump %s -> %s is beyond the measured envelope (gap %.1f, rise %.1f)" % (a["id"], b["id"], gap, dy),
                row, "Shorten the gap to <= %.1f studs at this rise, or lower the target." % ((reach or 0) * 0.9), method="nav-estimate",
                false_positive="Intended to need a power-up, trampoline or wall-hop: declare that mechanic in the profile."))
        elif band.startswith("DEAD"):
            findings.append(finding(
                "obby_dead_zone_jump", "critical", mid, "Jump %s -> %s sits at %.0f%% of reach: it looks makeable but is not" % (a["id"], b["id"], pct),
                row, "Move it under 90% (fair) or past 150% (clearly impossible, so players look for another way).", method="nav-estimate"))
        elif pct > 90 and land < 3 * 2 * arch["radius"]:
            findings.append(finding(
                "obby_precision_stack", "minor", mid, "Expert-range jump (%.0f%%) onto a landing only %.1f player-widths wide" % (pct, land / (2 * arch["radius"])),
                row, "Do not stack maximum distance with minimum landing size, especially on touch controls.", method="nav-estimate"))
        if prev_pct is not None and pct != float("inf") and pct - prev_pct > 35 and pct > 60:
            findings.append(finding(
                "obby_difficulty_spike", "minor", mid, "Difficulty jumps from %.0f%% to %.0f%% of reach in one step" % (prev_pct, pct), row,
                "Insert an intermediate jump or move this one later in the course.", method="nav-estimate"))
        if pct != float("inf"):
            prev_pct = pct
        if b.get("checkpoint"):
            if t_since_cp < min_cp_gap and len(rows) > 1:
                findings.append(finding("obby_checkpoint_close", "info", b["pos"], "Checkpoint %s only %.0f s after the previous one" % (b["id"], t_since_cp),
                                        {"seconds": round(t_since_cp, 1)}, "Fine for onboarding; later stages can space checkpoints further apart.", method="nav-estimate"))
            worst_cp = max(worst_cp, t_since_cp)
            t_since_cp = 0.0
    worst_cp = max(worst_cp, t_since_cp)
    if worst_cp > max_cp_gap:
        findings.append(finding(
            "obby_checkpoint_gap", "major", plats[-1]["pos"], "%.0f s of clean play between checkpoints (limit %.0f)" % (worst_cp, max_cp_gap),
            {"seconds": round(worst_cp, 1), "limit": max_cp_gap}, "Add a checkpoint after each cluster of skill-check jumps.", method="nav-estimate",
            false_positive="Time is a no-mistake traversal estimate; real attempts take several times longer."))
    pcts = [r["percent_of_reach"] for r in rows if r["percent_of_reach"] is not None and r["band"] != "walk"]
    # ramp: later third should be harder than the first third
    third = max(1, len(pcts) // 3)
    ramp = (sum(pcts[-third:]) / third - sum(pcts[:third]) / third) if pcts else 0.0
    if len(pcts) >= 6 and ramp < 5.0:
        findings.append(finding(
            "obby_flat_difficulty", "minor", plats[len(plats) // 2]["pos"], "No difficulty ramp: last third averages %+.0f points vs the first third" % ramp,
            {"ramp_points": round(ramp, 1)}, "Teach with intro-band jumps, then climb through routine to skill-check bands.", method="nav-estimate"))
    metrics = {
        "obby.jumps": len(pcts), "obby.max_percent": max(pcts) if pcts else None,
        "obby.mean_percent": round(sum(pcts) / len(pcts), 1) if pcts else None,
        "obby.impossible": sum(1 for r in rows if r["band"] == "impossible"),
        "obby.dead_zone": sum(1 for r in rows if r["band"].startswith("DEAD")),
        "obby.spikes": sum(1 for f in findings if f["type"] == "obby_difficulty_spike"),
        "obby.ramp_points": round(ramp, 1),
        "obby.checkpoint_gap_max_seconds": round(worst_cp, 1),
        "obby.clean_run_seconds": round(t_total, 1),
        "obby.band_counts": {b: sum(1 for r in rows if r["band"] == b) for b in sorted({r["band"] for r in rows})},
    }
    env = {"archetype": arch["name"], "walk_speed": v, "jump_height": arch["jump_height"],
           "flat_reach": round(jump_reach(arch, 0.0, g), 2), "max_rise": arch["jump_height"],
           "note": "Kinematic envelope; measure real reach in Play mode (air control and custom controllers change it)."}
    return {"schema": "rld.obby/1", "envelope": env, "rows": rows, "metrics": metrics, "findings": findings}
