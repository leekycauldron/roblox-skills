"""Target-seeking tuner. Proposes parameter changes; never edits the game.

Each objective pairs a measurable target with one parameter to scale:
  {"metric": "milestone:unlock:area_core", "target_minutes": 60,
   "parameter": "unlocks.area_core.cost", "tolerance": 0.1}
The tuner bisects a scale factor (log space) on the reference player until the
metric is within tolerance, then moves on. Objectives are solved in order of
target time because later milestones depend on earlier ones, and the whole list
is run twice so earlier fixes are re-checked after later ones.
"""
from __future__ import annotations

import copy
import math

from . import num
from .engine import Economy, reference_run
from .profile import detect_number_mode, targets_for
from .progression import analyze_progression

SECTIONS = ("upgrades", "unlocks", "prestige", "sources", "sinks", "currencies", "events")


class TuneError(ValueError):
    pass


def _resolve(profile, path):
    parts = path.split(".")
    if len(parts) < 3:
        raise TuneError("parameter path must look like 'upgrades.<id>.cost.base', got %r" % path)
    sec, iid, rest = parts[0], parts[1], parts[2:]
    if sec == "gachas":
        pool = (profile.get("collectibles") or {}).get("gachas", [])
    elif sec in SECTIONS:
        pool = profile.get(sec, [])
    else:
        raise TuneError("unknown section %r in %r" % (sec, path))
    obj = next((x for x in pool if x.get("id") == iid), None)
    if obj is None:
        raise TuneError("no %s with id %r" % (sec, iid))
    for k in rest[:-1]:
        obj = _step(obj, k, path)
    key = rest[-1]
    if isinstance(obj, list):
        if not key.isdigit() or int(key) >= len(obj):
            raise TuneError("path %r does not exist" % path)
        return obj, int(key)
    if not isinstance(obj, dict) or key not in obj:
        raise TuneError("path %r does not exist" % path)
    return obj, key


def _step(obj, k, path):
    if isinstance(obj, list) and k.isdigit() and int(k) < len(obj):
        return obj[int(k)]
    if isinstance(obj, dict) and k in obj:
        return obj[k]
    raise TuneError("path %r does not exist" % path)


def get_param(profile, path):
    obj, key = _resolve(profile, path)
    v = obj[key]
    if isinstance(v, dict):
        raise TuneError("%r is a curve object; point at a numeric field such as '%s.base'" % (path, path))
    return v


def set_param(profile, path, value):
    obj, key = _resolve(profile, path)
    obj[key] = value


def cost_path(profile, item_id):
    """The natural 'price level' parameter of an item."""
    for sec in ("upgrades", "unlocks", "prestige", "sinks"):
        for x in profile.get(sec, []):
            if x.get("id") == item_id and x.get("cost") is not None:
                c = x["cost"]
                if not isinstance(c, dict):
                    return "%s.%s.cost" % (sec, item_id)
                for k in ("base", "value", "multiplier"):
                    if k in c:
                        return "%s.%s.cost.%s" % (sec, item_id, k)
                return None
    for g in (profile.get("collectibles") or {}).get("gachas", []):
        if g.get("id") == item_id and g.get("cost") is not None:
            return "gachas.%s.cost" % item_id
    return None


def measure(profile, catalog, metric, minutes, targets=None):
    if metric == "max_forced_wait_ratio":
        # worst (forced wait / allowed wait) over the run; 1.0 is exactly on the target line
        T = targets_for(profile, targets)
        prog = analyze_progression(profile, catalog, minutes=minutes, targets=targets, check_paths=False)
        worst = 0.0
        for g in prog["gaps"]:
            allowed = max(T["max_wait_base_minutes"], T["max_wait_fraction_of_playtime"] * g["start"])
            worst = max(worst, g["gap"] / allowed)
        return worst
    num.set_mode(detect_number_mode(profile))
    eco = Economy(profile, catalog, use_events=False)
    res, sim = reference_run(eco, minutes=minutes)
    if metric.startswith("milestone:"):
        key = metric.split(":", 1)[1]
        return res["milestones"].get(key, (math.inf,))[0]
    if metric.startswith("gap_before:"):
        # longest forced wait (nothing affordable) while saving for this item, as the cliff detector measures it
        key = metric.split(":", 1)[1]
        prev, worst = 0.0, None
        for d in res["decisions"]:
            if d["kind"] == "sink":
                continue
            if d["id"] == key or d.get("blocked_on") == key:
                forced = min(d["t"] - prev, d.get("min_wait", d["t"] - prev))
                worst = forced if worst is None else max(worst, forced)
            prev = d["t"]
        if key not in sim.st.lv:
            nxt, wait, _cost = sim.choose()
            if nxt is not None and (nxt.id == key or sim._last[4] == key) and math.isfinite(wait):
                pending = sim._forced_acc + (min(wait, sim._last[3]) if sim._forced_open else 0.0)
                worst = pending if worst is None else max(worst, pending)
        return math.inf if worst is None else worst
    if metric == "first_purchase":
        return res["milestones"].get("first_purchase", (math.inf,))[0]
    raise TuneError("unknown metric %r (use milestone:<key>, gap_before:<id>, first_purchase or max_forced_wait_ratio)" % metric)


def _scaled(value, scale):
    if isinstance(value, str):
        return num.out(num.parse(value) * num.parse(scale))
    out = value * scale
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer() and abs(value) >= 100):
        mag = 10 ** max(0, int(math.floor(math.log10(abs(out)))) - 2) if out else 1
        out = round(out / mag) * mag
        return int(out) if abs(out) < 2 ** 53 else out
    return float("%.4g" % out)


def solve(profile, catalog, objective, minutes, max_iter=40, targets=None):
    metric = objective["metric"]
    target = float(objective["target_minutes"] if "target_minutes" in objective else objective["target"])
    path = objective.get("parameter")
    tol = float(objective.get("tolerance", 0.1))
    lo_s, hi_s = float(objective.get("min_scale", 0.001)), float(objective.get("max_scale", 1000.0))
    if target >= minutes and metric != "max_forced_wait_ratio":
        raise TuneError("target %.0f min for %s is beyond the simulation horizon %.0f min; raise --minutes" % (target, metric, minutes))
    original = get_param(profile, path)
    cur = measure(profile, catalog, metric, minutes, targets)
    rec = {"metric": metric, "parameter": path, "target_minutes": target, "before_minutes": cur if math.isfinite(cur) else None,
           "old_value": original, "new_value": original, "scale": 1.0, "status": "already within tolerance"}
    if math.isfinite(cur) and abs(cur - target) <= tol * target:
        rec["after_minutes"] = cur
        return rec

    def f(scale):
        trial = copy.deepcopy(profile)
        set_param(trial, path, _scaled(original, scale))
        return measure(trial, catalog, metric, minutes, targets)

    f_lo, f_hi = f(lo_s), f(hi_s)
    increasing = f_hi >= f_lo
    if not ((min(f_lo, f_hi) <= target <= max(f_lo, f_hi))):
        rec["status"] = "target not reachable by scaling this parameter between %.3gx and %.3gx (metric ranges %s to %s)" % (
            lo_s, hi_s, num.fmt_minutes(min(f_lo, f_hi)), num.fmt_minutes(max(f_lo, f_hi)))
        rec["after_minutes"] = rec["before_minutes"]
        return rec
    a, b = math.log(lo_s), math.log(hi_s)
    best = (None, math.inf)
    for _ in range(max_iter):
        mid = 0.5 * (a + b)
        s = math.exp(mid)
        v = f(s)
        err = abs(v - target) if math.isfinite(v) else math.inf
        if err < best[1]:
            best = (s, err, v)
        if err <= tol * target:
            break
        if (v < target) == increasing:
            a = mid
        else:
            b = mid
    s = best[0]
    new = _scaled(original, s)
    set_param(profile, path, new)
    after = measure(profile, catalog, metric, minutes, targets)
    rec.update({"new_value": new, "scale": s, "after_minutes": after if math.isfinite(after) else None,
                "status": "solved" if (math.isfinite(after) and abs(after - target) <= tol * target * 1.5) else "best effort (metric is not smooth in this parameter)"})
    return rec


def auto_objectives(profile, catalog, minutes, targets=None, fix=("onboarding", "cliffs")):
    """Derive objectives from detector findings: pull cliffs and slow onboarding back to their allowed values."""
    T = targets_for(profile, targets)
    prog = analyze_progression(profile, catalog, minutes=minutes, targets=targets, check_paths=False)
    objs = []
    if "onboarding" in fix:
        for f in prog["findings"]:
            if f["code"] == "ONBOARD_SLOW_FIRST_PURCHASE":
                item = f["evidence"].get("item")
                path = cost_path(profile, item) if item else None
                if path:
                    objs.append({"metric": "first_purchase", "target_minutes": T["first_purchase_max_minutes"] * 0.8,
                                 "parameter": path, "tolerance": 0.2, "reason": f["title"]})
    if "cliffs" in fix:
        for f in prog["findings"]:
            if f["code"] in ("PROGRESSION_CLIFF", "EXCESSIVE_WAIT") and f["severity"] in ("High", "Medium"):
                item = f["evidence"].get("next")
                path = cost_path(profile, item)
                pending_stage = (f["evidence"].get("main_unlocks_not_yet_reached") or [None])[0]
                stage_path = cost_path(profile, pending_stage) if pending_stage else None
                if stage_path and f["code"] == "PROGRESSION_CLIFF":
                    # a cliff means the next stage is priced out of reach: reprice the stage, not the stopgap
                    # upgrade the player happened to be saving for
                    if not any(o["parameter"] == stage_path for o in objs):
                        objs.append({"metric": "max_forced_wait_ratio", "target_minutes": 0.85, "parameter": stage_path,
                                     "tolerance": 0.15, "reason": f["title"] + " (next stage: %s)" % pending_stage,
                                     "_start": f["evidence"]["start_minute"]})
                elif path and not path.startswith("sinks.") and not any(o["parameter"] == path for o in objs):
                    objs.append({"metric": "gap_before:" + item, "target_minutes": f["evidence"]["allowed_minutes"] * 0.9,
                                 "parameter": path, "tolerance": 0.15, "reason": f["title"],
                                 "_start": f["evidence"]["start_minute"]})
    objs.sort(key=lambda o: o.get("_start", 0))
    for o in objs:
        o.pop("_start", None)
    return objs, prog


def optimize(profile, catalog=None, objectives=None, minutes=600.0, targets=None, passes=2, fix=("onboarding", "cliffs")):
    work = copy.deepcopy(profile)
    before = analyze_progression(profile, catalog, minutes=minutes, targets=targets, check_paths=False)
    auto = objectives is None
    if auto:
        objectives, _ = auto_objectives(work, catalog, minutes, targets, fix)
    objectives = sorted(objectives, key=lambda o: o["target_minutes"]) if not auto else objectives
    changes = {}
    log = []
    for p in range(passes):
        for o in objectives:
            try:
                rec = solve(work, catalog, o, minutes, targets=targets)
            except TuneError as e:
                rec = {"metric": o["metric"], "parameter": o.get("parameter"), "status": "error: %s" % e}
            rec["pass"] = p + 1
            rec["reason"] = o.get("reason")
            log.append(rec)
            if rec.get("new_value") is not None and rec.get("parameter"):
                prev = changes.get(rec["parameter"], {})
                first = prev.get("old_value", rec.get("old_value"))
                status = prev["status"] if (prev and rec["status"] == "already within tolerance") else rec["status"]
                changes[rec["parameter"]] = {"parameter": rec["parameter"], "old_value": first, "new_value": rec["new_value"],
                                             "metric": rec["metric"], "target_minutes": rec.get("target_minutes"),
                                             "result_minutes": rec.get("after_minutes"), "status": status, "reason": o.get("reason")}
        if auto and p + 1 < passes:
            more, _ = auto_objectives(work, catalog, minutes, targets, fix)
            objectives = more or objectives
            if not more:
                break
    final_changes = [c for c in changes.values() if c["old_value"] != c["new_value"]]
    for c in final_changes:
        try:
            c["scale"] = num.to_float(num.parse(c["new_value"]) / num.parse(c["old_value"]))
        except Exception:
            c["scale"] = None
    after = analyze_progression(work, catalog, minutes=minutes, targets=targets, check_paths=False)

    def summary(p):
        sev = {}
        for f in p["findings"]:
            sev[f["severity"]] = sev.get(f["severity"], 0) + 1
        return {"measurements": p["measurements"], "findings_by_severity": sev,
                "finding_codes": sorted({f["code"] for f in p["findings"]}),
                "milestones": {m["key"]: m["play_minutes"] for m in p["milestones"] if m["key"].startswith(("unlock:", "all_main", "first_", "prestige:"))}}

    meta = work.setdefault("meta", {})
    meta["profile_version"] = str(meta.get("profile_version", "0")) + "+proposed"
    return {
        "schema_version": "1.0", "kind": "optimization", "horizon_minutes": minutes,
        "status": "PROPOSAL ONLY - nothing in the game or the original profile was changed",
        "objectives": objectives, "changes": final_changes, "log": log,
        "before": summary(before), "after": summary(after),
        "resolved_codes": sorted(set(summary(before)["finding_codes"]) - set(summary(after)["finding_codes"])),
        "new_codes": sorted(set(summary(after)["finding_codes"]) - set(summary(before)["finding_codes"])),
        "proposed_profile": work,
        "next_steps": ["Review each change with the designer.", "Re-run player_simulator.py on the proposed profile to check the behavioural spread.",
                       "Apply to the game's config only after explicit authorization, then re-inspect and re-simulate."],
    }
