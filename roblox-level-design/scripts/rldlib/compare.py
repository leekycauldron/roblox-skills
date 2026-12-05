"""Before/after comparison of two analysis files (same profile, same quality settings)."""
import math

from . import scoring

# Fallback directions for metrics not present in any rubric.
EXTRA_DIR = {
    "sight.longest": -1, "sight.exposure_median": -1, "spawn.exposed": -1, "spawn.visible_share_mean": -1,
    "spawn.enemy_reach_seconds_min": 1, "space.chokepoints": -1, "trav.mobility_shortcuts": -1, "space.loops": 1,
    "track.lap_seconds_racing_line": 0, "track.length": 0, "space.walkable_area": 0, "space.regions": 0, "spawn.count": 0,
}
FAIRNESS_KEYS = ["trav.asymmetry_max", "trav.unequal", "spawn.visible_share_max", "spawn.enemy_los_seconds_min", "spawn.critical",
                 "spawn.exposed", "trav.mobility_shortcuts", "trav.mobility_best_ratio", "sight.dominant_positions", "space.route_diversity_min"]


def _dir(key, dirs):
    return dirs.get(key, EXTRA_DIR.get(key))


def _verdict(key, a, b, dirs, rel_eps=0.05, abs_eps=1e-6):
    if a is None or b is None or isinstance(a, (dict, list)) or isinstance(b, (dict, list)):
        return "n/a"
    if isinstance(a, bool) or isinstance(b, bool):
        a, b = float(a), float(b)
    d = b - a
    if abs(d) <= max(abs_eps, rel_eps * max(abs(a), abs(b), 1e-9)):
        return "unchanged"
    direction = _dir(key, dirs)
    if direction in (None, 0):
        return "changed"
    if isinstance(direction, tuple):
        _, lo, hi = direction
        da = 0.0 if lo <= a <= hi else min(abs(a - lo), abs(a - hi))
        db = 0.0 if lo <= b <= hi else min(abs(b - lo), abs(b - hi))
        if abs(da - db) <= 0.05 * max(hi - lo, 1e-9):   # ignore a hair's breadth outside the range
            return "changed (within target)" if db <= 0.05 * max(hi - lo, 1e-9) else "changed"
        return "improved" if db < da else "regressed"
    return "improved" if d * direction > 0 else "regressed"


def match_findings(before, after, radius=14.0):
    used = set()
    persisted, resolved = [], []
    for f in before:
        hit = None
        for k, g in enumerate(after):
            if k in used or g["type"] != f["type"]:
                continue
            if f["pos"] is None or g["pos"] is None:
                if f["pos"] is None and g["pos"] is None:
                    hit = k
                    break
                continue
            if math.dist(f["pos"], g["pos"]) <= radius:
                hit = k
                break
        if hit is None:
            resolved.append(f)
        else:
            used.add(hit)
            persisted.append((f, after[hit]))
    new = [g for k, g in enumerate(after) if k not in used]
    return persisted, resolved, new


def run(before, after, rubric=None):
    warnings = []
    for k in ("quality",):
        if before.get(k) != after.get(k):
            warnings.append("analysis quality differs (%s vs %s): deltas include sampling noise" % (before.get(k), after.get(k)))
    if (before.get("profile") or {}).get("name") != (after.get("profile") or {}).get("name"):
        warnings.append("different game profiles were used; travel times and thresholds are not comparable")
    if (before.get("nav") or {}).get("cell_size") != (after.get("nav") or {}).get("cell_size"):
        warnings.append("different nav cell sizes; widths and areas are not directly comparable")
    dirs = scoring.directions(rubric)
    if not rubric:
        warnings.append("no rubric given: metrics whose ideal is a genre-specific range are reported as 'changed' without a verdict")
    rows = []
    keys = sorted(set(before.get("metrics", {})) | set(after.get("metrics", {})))
    for k in keys:
        a, b = before["metrics"].get(k), after["metrics"].get(k)
        if isinstance(a, dict) or isinstance(b, dict):
            continue
        v = _verdict(k, a, b, dirs)
        rows.append({"metric": k, "before": a, "after": b,
                     "delta": (round(b - a, 3) if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) else None),
                     "verdict": v})
    persisted, resolved, new = match_findings(before.get("findings", []), after.get("findings", []))
    sev_rank = {"critical": 3, "major": 2, "minor": 1, "info": 0}
    worsened = [(a, b) for (a, b) in persisted if sev_rank[b["severity"]] > sev_rank[a["severity"]]]
    eased = [(a, b) for (a, b) in persisted if sev_rank[b["severity"]] < sev_rank[a["severity"]]]
    regress = [r for r in rows if r["verdict"] == "regressed"]
    improve = [r for r in rows if r["verdict"] == "improved"]
    new_serious = [f for f in new if f["severity"] in ("critical", "major")]
    res_serious = [f for f in resolved if f["severity"] in ("critical", "major")]
    fair = [r for r in rows if r["metric"] in FAIRNESS_KEYS]
    f_imp = sum(1 for r in fair if r["verdict"] == "improved")
    f_reg = sum(1 for r in fair if r["verdict"] == "regressed")
    fair_types = ("unequal_traversal", "exposed_spawn", "spawn_sees_spawn", "mobility_shortcut", "dominant_position", "spawn_rush")
    f_new = [f for f in new if f["type"] in fair_types and f["severity"] in ("critical", "major")]
    f_res = [f for f in resolved if f["type"] in fair_types and f["severity"] in ("critical", "major")]
    if f_reg == 0 and not f_new and (f_imp or f_res):
        fverdict = "improved"
    elif (f_reg or f_new) and not (f_imp or f_res):
        fverdict = "regressed"
    elif f_reg or f_new:
        fverdict = "mixed"
    else:
        fverdict = "no measurable change"
    out = {
        "schema": "rld.compare/1", "before": before.get("layout"), "after": after.get("layout"), "warnings": warnings,
        "metrics": rows,
        "findings": {
            "resolved": resolved, "new": new,
            "persisted": len(persisted), "worsened": [b for (a, b) in worsened], "eased": [b for (a, b) in eased],
        },
        "summary": {
            "metrics_improved": len(improve), "metrics_regressed": len(regress),
            "findings_resolved": len(resolved), "findings_new": len(new),
            "serious_resolved": len(res_serious), "serious_new": len(new_serious),
            "regressions": [r["metric"] for r in regress] + ["new %s: %s" % (f["severity"], f["title"]) for f in new_serious],
        },
        "competitive_fairness": {
            "verdict": fverdict, "metrics": fair,
            "resolved": [f["title"] for f in f_res], "new": [f["title"] for f in f_new],
            "basis": "Geometric and travel-time measurements only. Confirm with mirrored-side playtests (win rate by side, first-contact position).",
        },
    }
    if rubric:
        sa = scoring.score(before["metrics"], rubric, findings=before.get("findings"))
        sb = scoring.score(after["metrics"], rubric, findings=after.get("findings"))
        out["scores"] = {"before": sa["overall"], "after": sb["overall"], "coverage": [sa["coverage"], sb["coverage"]],
                         "categories": [{"id": a["id"], "before": a["score"], "after": b["score"]} for a, b in zip(sa["categories"], sb["categories"])],
                         "disclaimer": scoring.DISCLAIMER}
    return out


def to_markdown(c):
    L = ["# Map comparison: %s -> %s" % (c["before"], c["after"]), ""]
    for w in c["warnings"]:
        L.append("> WARNING: %s" % w)
    s = c["summary"]
    L += ["", "**Competitive fairness: %s.** %s" % (c["competitive_fairness"]["verdict"], c["competitive_fairness"]["basis"]), "",
          "- Metrics improved: %d, regressed: %d" % (s["metrics_improved"], s["metrics_regressed"]),
          "- Findings resolved: %d (%d serious), new: %d (%d serious)" % (s["findings_resolved"], s["serious_resolved"], s["findings_new"], s["serious_new"])]
    if c.get("scores"):
        L.append("- Rubric score: %s -> %s (heuristic; coverage %.0f%% / %.0f%%)" % (c["scores"]["before"], c["scores"]["after"],
                                                                                    c["scores"]["coverage"][0] * 100, c["scores"]["coverage"][1] * 100))
    if s["regressions"]:
        L += ["", "## Regressions"] + ["- %s" % r for r in s["regressions"]]
    L += ["", "## Metric changes", "", "| Metric | Before | After | Delta | Verdict |", "|---|---|---|---|---|"]
    for r in c["metrics"]:
        if r["verdict"] in ("unchanged", "n/a"):
            continue
        L.append("| %s | %s | %s | %s | %s |" % (r["metric"], r["before"], r["after"], "" if r["delta"] is None else "%+g" % r["delta"], r["verdict"]))
    for title, key in (("Resolved findings", "resolved"), ("New findings", "new"), ("Worsened findings", "worsened")):
        fs = c["findings"][key]
        if fs:
            L += ["", "## %s" % title] + ["- [%s] %s at %s" % (f["severity"], f["title"], f["pos"]) for f in fs]
    return "\n".join(L) + "\n"
