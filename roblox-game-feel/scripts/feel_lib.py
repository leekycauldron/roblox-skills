"""Shared helpers for the roblox-game-feel Python tools: loading tool results,
applying a feel profile, scoring, and before/after comparison.

Standard library only, so the skill runs on any machine with Python 3.9+.
"""
from __future__ import annotations

import json
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = SKILL_ROOT / "schemas"

SEVERITY_PENALTY = {"critical": 30.0, "major": 14.0, "minor": 5.0, "info": 0.0}
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}
CONFIDENCE_FACTOR = {"high": 1.0, "medium": 0.75, "low": 0.5}
# Pattern matches on source are leads, not proof: they count for less, and
# together they can never take more than this many points off a category.
HEURISTIC_FACTOR = 0.7
HEURISTIC_CAP = 30.0
MAX_SUBJECTIVE_ADJUST = 15.0

# Which category each tool is the primary evidence for.
TOOL_CATEGORY = {
    "input_latency_audit": "input",
    "movement_audit": "movement",
    "combat_audit": "combat",
    "animation_audit": "animation",
    "camera_audit": "camera",
    "vfx_audit": "visual",
    "audio_audit": "audio",
    "physics_audit": "physics",
    "mobile_audit": "mobile",
    "network_audit": "network",
    "gameplay_telemetry": "pacing",
    "performance_audit": "performance",
}

SCAN_TOOLS = ("source_scan", "static_scan")

# Metrics where a smaller number is plainly better. Anything else (speeds,
# jump height, acceleration time, FOV, attack startup) is a design choice and
# is reported as "changed", never as better or worse.
LOWER_IS_BETTER = (
    "input_to_", "remote_rtt", "ping_ms", "frame_ms", "heartbeat_ms", "hitches",
    "unanswered", "without_feedback", "repeat_identical", "fling", "jitter",
    "small_buttons", "conflict", "_cv_pct", "occluded", "events_per_s",
    "memory_mb", "idle_gap", "time_to_first", "kbps", "ungrouped",
    "created_per_s", "damage_to_feedback", "overlapping",
)


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def genre_profiles():
    return load_json(SCHEMAS / "genre_profiles.json")


def load_raw_results(run_dir):
    """Read every tool result in <run_dir>/raw. Returns (results, problems)."""
    results, problems = [], []
    raw = Path(run_dir) / "raw"
    if not raw.is_dir():
        return results, [f"no raw/ folder in {run_dir}"]
    for path in sorted(raw.glob("*.json")):
        try:
            data = load_json(path)
        except (ValueError, OSError) as err:
            problems.append(f"{path.name}: unreadable ({err})")
            continue
        # execute_luau returns the JSON as a string; agents sometimes save it
        # still wrapped in quotes.
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                problems.append(f"{path.name}: contains a string that is not JSON")
                continue
        if not isinstance(data, dict) or "tool" not in data:
            problems.append(f"{path.name}: not a tool result (no 'tool' key)")
            continue
        data.setdefault("metrics", {})
        data.setdefault("findings", [])
        if isinstance(data["metrics"], list):  # empty Luau table encodes as []
            data["metrics"] = {}
        if not isinstance(data["findings"], list):
            data["findings"] = []
        data["_file"] = path.name
        if not data.get("ok", True):
            problems.append(f"{path.name}: tool reported failure: {data.get('error', 'unknown error')}")
        results.append(data)
    return results, problems


def resolve_profile(feel_profile):
    """Merge a feel profile over its genre defaults. Returns weights (summing
    to 100), targets and the genre key actually used."""
    profiles = genre_profiles()
    feel_profile = feel_profile or {}
    genre = feel_profile.get("genre", "default")
    if genre not in profiles["genres"]:
        genre = "default"
    base = profiles["genres"][genre]
    weights = dict(profiles["genres"]["default"]["weights"])
    weights.update(base["weights"])
    for cat, value in (feel_profile.get("weights") or {}).items():
        if cat in weights:
            weights[cat] = max(0.0, float(value))
    total = sum(weights.values()) or 1.0
    weights = {cat: value * 100.0 / total for cat, value in weights.items()}

    targets = dict(profiles["universal_targets"])
    targets.update(base.get("targets", {}))
    for key, value in (feel_profile.get("targets") or {}).items():
        if value is None:
            targets.pop(key, None)
        else:
            merged = dict(targets.get(key, {}))
            merged.update(value)
            targets[key] = merged
    return {"genre": genre, "weights": weights, "targets": targets,
            "labels": profiles["category_labels"], "categories": profiles["categories"]}


def flatten_metrics(results):
    flat = {}
    for result in results:
        for key, value in result["metrics"].items():
            flat[f"{result['tool']}.{key}"] = value
    return flat


def target_findings(metrics, targets):
    """Compare measured metrics with the profile's target ranges."""
    found = []
    for key, target in sorted(targets.items()):
        value = metrics.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        low, high = target.get("min"), target.get("max")
        if (low is None or value >= low) and (high is None or value <= high):
            continue
        tool, _, metric = key.partition(".")
        if low is not None and high is not None:
            wanted = f"between {low:g} and {high:g}"
        elif high is not None:
            wanted = f"at most {high:g}"
        else:
            wanted = f"at least {low:g}"
        found.append({
            "id": "TARGET_" + metric.upper(),
            "category": TOOL_CATEGORY.get(tool, "coherence"),
            "severity": target.get("severity", "minor"),
            "basis": "target",
            "confidence": "high",
            "title": f"{metric} is {value:g}; this genre profile wants {wanted}",
            "detail": target.get("why", ""),
            "evidence": f"{key} = {value:g}",
            "tool": tool,
            "fix": "Tune toward the target, or set this target to null in the feel profile if the current value is the intended feel.",
        })
    return found


def collect_findings(results, feel_profile):
    """All findings from all tools, tagged with their tool, suppressions applied."""
    suppress = {}
    for entry in (feel_profile or {}).get("suppress", []) or []:
        suppress[(entry["id"], entry.get("system"))] = entry["reason"]
    findings = []
    for result in results:
        for finding in result["findings"]:
            if not isinstance(finding, dict) or "id" not in finding:
                continue
            item = dict(finding)
            item.setdefault("tool", result["tool"])
            item.setdefault("severity", "minor")
            item.setdefault("basis", "heuristic")
            item.setdefault("confidence", "medium")
            item.setdefault("category", TOOL_CATEGORY.get(result["tool"], "coherence"))
            item.setdefault("title", item["id"])
            reason = suppress.get((item["id"], item.get("system")), suppress.get((item["id"], None)))
            if reason:
                item["suppressed"] = reason
            findings.append(item)
    return findings


def sort_findings(findings):
    return sorted(findings, key=lambda f: (SEVERITY_ORDER.get(f.get("severity"), 9),
                                           0 if f.get("basis") in ("measured", "static", "target") else 1,
                                           f.get("category", ""), f.get("id", "")))


def score(results, findings, profile, feel_profile):
    """Category scores and the weighted overall score.

    A category starts at 100 and loses points per finding. It is 'assessed'
    only when something actually looked at it: its primary tool ran, a finding
    landed in it, or a reviewer supplied a score. Unassessed categories are
    left out of the overall score, and coverage says how much weight that was.
    """
    assessments = (feel_profile or {}).get("assessments") or {}
    runtime_tools = {r["tool"] for r in results if r.get("ok", True) and r.get("datamodel") in ("Client", "Server")}
    any_tools = {r["tool"] for r in results if r.get("ok", True)}
    # A code scan looks at the categories its rules cover, so a clean scan is
    # evidence too (weak evidence, labelled as such), not an absence of evidence.
    scanned = set()
    if any_tools & set(SCAN_TOOLS):
        scanned = {rule["category"] for rule in load_json(SCHEMAS / "source_rules.json")["rules"]}
    categories = {}
    for cat in profile["categories"]:
        mine = [f for f in findings if f.get("category") == cat and not f.get("suppressed")]
        scored = [f for f in mine if f.get("severity") != "info"]
        primary = [tool for tool, tool_cat in TOOL_CATEGORY.items() if tool_cat == cat]
        if any(tool in runtime_tools for tool in primary):
            coverage = "runtime"
        elif any(tool in any_tools for tool in primary) or any(f.get("basis") != "heuristic" for f in scored):
            coverage = "static"
        elif cat in scanned or scored:
            coverage = "scan"
        else:
            coverage = "none"

        solid, heuristic, seen = 0.0, 0.0, {}
        for finding in scored:
            seen[finding["id"]] = seen.get(finding["id"], 0) + 1
            penalty = SEVERITY_PENALTY.get(finding.get("severity"), 0.0)
            penalty *= CONFIDENCE_FACTOR.get(finding.get("confidence"), 0.75)
            penalty *= 0.5 ** (seen[finding["id"]] - 1)  # repeats of one problem count less each time
            if finding.get("basis") == "heuristic":
                heuristic += penalty * HEURISTIC_FACTOR
            else:
                solid += penalty
        value = 100.0 - solid - min(heuristic, HEURISTIC_CAP)

        assessment = assessments.get(cat) or {}
        adjust = 0.0
        if "score" in assessment:
            value = float(assessment["score"])
            coverage = "subjective" if coverage == "none" else coverage
        elif "adjust" in assessment and coverage != "none":
            adjust = max(-MAX_SUBJECTIVE_ADJUST, min(MAX_SUBJECTIVE_ADJUST, float(assessment["adjust"])))
            value += adjust
        assessed = coverage != "none" and profile["weights"].get(cat, 0) > 0
        categories[cat] = {
            "score": round(max(0.0, min(100.0, value)), 1) if coverage != "none" else None,
            "weight": round(profile["weights"].get(cat, 0.0), 1),
            "assessed": assessed,
            "coverage": coverage,
            "measured_findings": sum(1 for f in scored if f.get("basis") in ("measured", "static", "target")),
            "heuristic_findings": sum(1 for f in scored if f.get("basis") == "heuristic"),
            "subjective_adjust": adjust,
            "rationale": assessment.get("rationale"),
        }
    weight_sum = sum(c["weight"] for c in categories.values() if c["assessed"])
    overall = None
    if weight_sum > 0:
        overall = round(sum(c["score"] * c["weight"] for c in categories.values() if c["assessed"]) / weight_sum, 1)
    return {"overall": overall, "coverage_pct": round(weight_sum, 1), "categories": categories}


def metric_direction(key):
    name = key.split(".", 1)[-1]
    if name.startswith("attack_"):
        return "neutral"
    return "lower" if any(token in name for token in LOWER_IS_BETTER) else "neutral"


def compare(baseline, current):
    """Before/after comparison of two merged audits."""
    rows = []
    for key in sorted(set(baseline["metrics"]) & set(current["metrics"])):
        before, after = baseline["metrics"][key], current["metrics"][key]
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (before, after)):
            continue
        delta = after - before
        direction = metric_direction(key)
        # Ignore changes inside run-to-run noise: 5 percent or a tiny absolute step.
        noise = max(abs(before) * 0.05, 0.01)
        # Latency and ping are quantised to the frame (about 17 ms), so a few
        # milliseconds either way is not a change. Frame-time metrics are exempt:
        # there a few milliseconds is the whole signal.
        if "_ms" in key and "frame_ms" not in key and "heartbeat_ms" not in key:
            noise = max(noise, 5.0)
        # Percentages near zero swing by large ratios between identical runs.
        if key.endswith("_pct"):
            noise = max(noise, 1.0)
        if abs(delta) <= noise:
            verdict = "same"
        elif direction == "lower":
            verdict = "better" if delta < 0 else "worse"
        else:
            verdict = "changed"
        rows.append({"metric": key, "before": before, "after": after, "delta": round(delta, 4),
                     "pct": round(delta / before * 100.0, 1) if before else None, "verdict": verdict})

    def keys(audit):
        return {(f["id"], f.get("system", "")) for f in audit["findings"]
                if f.get("severity") != "info" and not f.get("suppressed")}

    before_keys, after_keys = keys(baseline), keys(current)
    score_rows = {}
    for cat, entry in current["scores"]["categories"].items():
        old = baseline["scores"]["categories"].get(cat, {}).get("score")
        if entry.get("score") is not None and old is not None:
            score_rows[cat] = {"before": old, "after": entry["score"], "delta": round(entry["score"] - old, 1)}
    return {
        "metrics": rows,
        "scores": score_rows,
        "overall": {"before": baseline["scores"]["overall"], "after": current["scores"]["overall"]},
        "resolved": sorted(f"{i} {s}".strip() for i, s in before_keys - after_keys),
        "introduced": sorted(f"{i} {s}".strip() for i, s in after_keys - before_keys),
        "regressions": [r["metric"] for r in rows if r["verdict"] == "worse"],
    }


def traversal(metrics):
    """Measured movement capabilities in the shape roblox-level-design consumes."""
    wanted = {
        "walk_speed_studs_s": "movement_audit.max_speed_studs_s",
        "time_to_max_speed_s": "movement_audit.time_to_max_speed_s",
        "stop_distance_studs": "movement_audit.stop_distance_studs",
        "jump_height_studs": "movement_audit.jump_height_studs",
        "jump_air_time_s": "movement_audit.jump_air_time_s",
        "jump_distance_studs": "movement_audit.jump_distance_studs",
        "character_height_studs": "inspect_gameplay.character_height_studs",
        "character_width_studs": "inspect_gameplay.character_width_studs",
        "max_slope_deg": "inspect_gameplay.max_slope_deg",
    }
    out = {}
    for name, key in wanted.items():
        if isinstance(metrics.get(key), (int, float)):
            source = "measured" if key.startswith("movement_audit") else "static"
            out[name] = {"value": metrics[key], "source": "measured" if source == "measured" else "inferred",
                         "evidence": key}
    return out
