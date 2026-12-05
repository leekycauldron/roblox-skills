"""Finding records shared by every analysis."""

SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}

# What each provenance label means (shown in every report).
METHODS = {
    "offline-obb-raycast": "Analytical estimate: rays cast against exported/planned oriented boxes and wedges (meshes, unions, terrain approximated).",
    "engine-raycast": "Measured in Studio with WorldRoot:Raycast against real collision geometry.",
    "nav-estimate": "Analytical estimate: kinematic travel-time model on a ray-sampled navigation grid.",
    "pathfinding-service": "Simulated: Roblox PathfindingService path length / default agent.",
    "play-measured": "Empirical: measured by moving a character in Play mode.",
    "telemetry": "Empirical: recorded from real play sessions.",
    "static-census": "Static complexity estimate from instance properties; not a runtime measurement.",
    "heuristic": "Rule-of-thumb classification; treat as a prompt for human review.",
    "track-model": "Analytical estimate: point-mass vehicle model on the track centreline.",
}


def finding(ftype, severity, pos, title, evidence=None, recommendation=None, method="offline-obb-raycast",
            confidence="medium", false_positive=None, level=None, refs=None):
    return {
        "type": ftype,
        "severity": severity,
        "title": title,
        "pos": [round(float(v), 1) for v in pos] if pos is not None else None,
        "level": level,
        "evidence": evidence or {},
        "method": method,
        "confidence": confidence,
        "recommendation": recommendation,
        "false_positive_check": false_positive,
        "refs": refs or [],
    }


def sort_findings(fs):
    fs.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), f["type"], f["pos"] or [0, 0, 0]))
    for i, f in enumerate(fs):
        f["id"] = "F%02d" % (i + 1)
    return fs


def cluster_points(idx, pos_of, radius):
    """Greedy spatial clustering of indices. Returns list of lists."""
    left = list(idx)
    out = []
    r2 = radius * radius
    while left:
        seed = left.pop(0)
        grp = [seed]
        changed = True
        while changed:
            changed = False
            rest = []
            for j in left:
                pj = pos_of(j)
                hit = False
                for g in grp[-40:]:
                    pg = pos_of(g)
                    if (pj[0] - pg[0]) ** 2 + (pj[1] - pg[1]) ** 2 + (pj[2] - pg[2]) ** 2 <= r2:
                        hit = True
                        break
                if hit:
                    grp.append(j)
                    changed = True
                else:
                    rest.append(j)
            left = rest
        out.append(grp)
    return out


def centroid(points):
    n = float(len(points)) or 1.0
    return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n, sum(p[2] for p in points) / n)
