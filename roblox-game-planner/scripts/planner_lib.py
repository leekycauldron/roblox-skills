"""Shared library for the roblox-game-planner tools. Python 3.9+, standard library only.

Holds: JSON IO, a small JSON-Schema validator (the subset the schemas in ../schemas use),
project-state consistency rules, scope and readiness evaluation, and execution-plan checks.
The CLIs (planner.py, validate_*.py, build_handoff.py) are thin wrappers around this file.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schemas"
TEMPLATES = ROOT / "templates"

SPECIALISTS = [
    "roblox-level-design", "roblox-game-feel", "roblox-ui-design", "roblox-economy",
    "roblox-qa", "roblox-performance", "roblox-analytics",
]
STATUSES = ["CONFIRMED", "PROPOSED", "ASSUMED", "DELEGATED", "UNRESOLVED", "DEFERRED", "REJECTED"]
SETTLED = {"CONFIRMED", "ASSUMED", "DELEGATED"}  # good enough to build on
OUT_OF_SCOPE = {"DEFERRED", "REJECTED"}

BRIEF_KEYS = [
    "pitch", "core_concept", "target_audience", "core_loop", "satisfaction_hook",
    "immediate_reward", "long_term_goal", "differentiator", "first_seconds_clarity",
    "solo_viability", "progression", "economy", "monetization", "multiplayer",
    "visual_direction", "ui_requirements", "platform_input", "technical_constraints",
    "commercial_hypothesis", "success_criteria",
]
# Priority A: planning is not ready until each of these is CONFIRMED, ASSUMED or DELEGATED.
CRITICAL = [
    ("core_loop", "What does the player do over and over?"),
    ("satisfaction_hook", "What makes that action satisfying the tenth time?"),
    ("immediate_reward", "What does the player get right after the action?"),
    ("long_term_goal", "What is the player working toward over many sessions?"),
    ("differentiator", "What makes this distinguishable from games already on Roblox?"),
    ("solo_viability", "Does it work with one player alone on a server?"),
    ("progression", "How does the player get stronger or further?"),
    ("monetization", "What will it sell (passes, products), in one line?"),
    ("platform_input", "Which devices and inputs must work at launch?"),
    ("success_criteria", "What result in the validation window means scale, iterate or stop?"),
]
COLLECTIONS = {
    "decisions": "D", "questions": "Q", "features": "F", "risks": "R",
    "reuse": "RU", "competitors": "C", "research": "RS", "dependencies": "DEP",
}
PRIORITY_ORDER = {"A": 0, "B": 1, "C": 2}


# ---------------------------------------------------------------- IO

def now() -> str:
    return os.environ.get("PLANNER_NOW") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def write_text(path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text if text.endswith("\n") else text + "\n")


def read_text(path) -> str:
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


# ---------------------------------------------------------------- mini JSON Schema

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
          "array": list, "object": dict, "null": type(None)}
_schema_cache: dict = {}


def load_schema(name: str) -> dict:
    if name not in _schema_cache:
        _schema_cache[name] = load_json(SCHEMAS / name)
    return _schema_cache[name]


def _is_type(inst, t: str) -> bool:
    if t in ("integer", "number") and isinstance(inst, bool):
        return False
    return isinstance(inst, _TYPES[t])


def _check(inst, sch: dict, path: str, root: dict, errs: list) -> None:
    ref = sch.get("$ref")
    if ref:
        if ref.startswith("#/"):
            target = root
            for part in ref[2:].split("/"):
                target = target[part]
            _check(inst, target, path, root, errs)
        else:
            other = load_schema(ref)
            _check(inst, other, path, other, errs)
        return
    t = sch.get("type")
    if t:
        types = t if isinstance(t, list) else [t]
        if not any(_is_type(inst, x) for x in types):
            errs.append(f"{path or '$'}: expected {'/'.join(types)}, got {type(inst).__name__}")
            return
    if "enum" in sch and inst not in sch["enum"]:
        errs.append(f"{path or '$'}: {inst!r} is not one of {sch['enum']}")
    if "const" in sch and inst != sch["const"]:
        errs.append(f"{path or '$'}: must be {sch['const']!r}")
    if isinstance(inst, str):
        if len(inst) < sch.get("minLength", 0):
            errs.append(f"{path or '$'}: shorter than {sch['minLength']} characters")
        if "pattern" in sch and not re.search(sch["pattern"], inst):
            errs.append(f"{path or '$'}: {inst!r} does not match {sch['pattern']}")
    if isinstance(inst, (int, float)) and not isinstance(inst, bool):
        if "minimum" in sch and inst < sch["minimum"]:
            errs.append(f"{path or '$'}: {inst} is below {sch['minimum']}")
    if isinstance(inst, list):
        if len(inst) < sch.get("minItems", 0):
            errs.append(f"{path or '$'}: needs at least {sch['minItems']} item(s)")
        if "items" in sch:
            for i, item in enumerate(inst):
                _check(item, sch["items"], f"{path}[{i}]", root, errs)
    if isinstance(inst, dict):
        props = sch.get("properties", {})
        for key in sch.get("required", []):
            if key not in inst:
                errs.append(f"{path or '$'}: missing required '{key}'")
        for key, value in inst.items():
            if key in props:
                _check(value, props[key], f"{path}.{key}" if path else key, root, errs)
            elif sch.get("additionalProperties") is False:
                errs.append(f"{path or '$'}: unknown field '{key}'")
            elif isinstance(sch.get("additionalProperties"), dict):
                _check(value, sch["additionalProperties"], f"{path}.{key}" if path else key, root, errs)
    for sub in sch.get("allOf", []):
        _check(inst, sub, path, root, errs)
    if "if" in sch:
        probe: list = []
        _check(inst, sch["if"], path, root, probe)
        branch = sch.get("then") if not probe else sch.get("else")
        if branch:
            _check(inst, branch, path, root, errs)


def validate_schema(instance, schema_name: str) -> list:
    schema = load_schema(schema_name)
    errs: list = []
    _check(instance, schema, "", schema, errs)
    return errs


# ---------------------------------------------------------------- state helpers

def find_item(st: dict, item_id: str):
    for coll in COLLECTIONS:
        for item in st.get(coll, []):
            if item.get("id") == item_id:
                return coll, item
    return None, None


def next_id(st: dict, coll: str) -> str:
    prefix = COLLECTIONS[coll]
    top = 0
    for item in st.get(coll, []):
        m = re.match(rf"^{prefix}-(\d+)$", item.get("id", ""))
        if m:
            top = max(top, int(m.group(1)))
    return f"{prefix}-{top + 1:03d}"


def launch_features(st: dict) -> list:
    return [f for f in st.get("features", []) if f.get("priority") == "P0" and f.get("status") not in OUT_OF_SCOPE]


def norm_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


# ---------------------------------------------------------------- state rules

def check_state(st: dict):
    """Return (errors, warnings). Errors mean the state must not be saved or handed off."""
    errors = validate_schema(st, "project-state.schema.json")
    warnings: list = []
    if errors:
        return errors, warnings

    seen: set = set()
    for coll in COLLECTIONS:
        for item in st.get(coll, []):
            if item["id"] in seen:
                errors.append(f"{item['id']}: duplicate id")
            seen.add(item["id"])

    project = st["project"]
    if project["track"] == "track2" and not project.get("track2_authorization"):
        errors.append("project.track is track2 but project.track2_authorization is empty: "
                      "Track 2 needs the founder's explicit authorization, quoted")

    for key, field in st.get("brief", {}).items():
        if field.get("status") == "CONFIRMED" and not field.get("founder_said"):
            errors.append(f"brief.{key}: CONFIRMED needs founder_said (what the founder said that approved it)")
        if field.get("status") in SETTLED and not (field.get("value") or "").strip():
            errors.append(f"brief.{key}: status {field['status']} with an empty value")

    decisions = {d["id"]: d for d in st.get("decisions", [])}
    conflict_pairs: set = set()
    for d in decisions.values():
        if d["status"] == "CONFIRMED" and not d.get("founder_said"):
            errors.append(f"{d['id']}: CONFIRMED needs founder_said (brainstorming is not approval)")
        if d["status"] == "DELEGATED" and not d.get("delegate_to"):
            errors.append(f"{d['id']}: DELEGATED needs delegate_to (a specialist skill or 'lead')")
        for other_id in d.get("conflicts_with", []):
            other = decisions.get(other_id)
            if not other:
                errors.append(f"{d['id']}: conflicts_with unknown decision {other_id}")
            elif d["status"] == "CONFIRMED" and other["status"] == "CONFIRMED":
                pair = tuple(sorted((d["id"], other_id)))
                if pair not in conflict_pairs:
                    conflict_pairs.add(pair)
                    errors.append(f"{pair[0]} and {pair[1]}: both CONFIRMED but marked as conflicting; "
                                  "ask the founder which one stands, then reject or change the other")

    features = {f["id"]: f for f in st.get("features", [])}
    for f in features.values():
        if f["status"] == "CONFIRMED" and not f.get("founder_said"):
            errors.append(f"{f['id']} ({f['name']}): CONFIRMED needs founder_said")
        if f["status"] in OUT_OF_SCOPE and f["priority"] in ("P0", "P1"):
            errors.append(f"{f['id']} ({f['name']}): {f['status']} but priority {f['priority']}; "
                          "deferred or rejected features cannot sit in launch scope (use P2/P3)")
        for dep in f.get("depends_on", []):
            target = features.get(dep)
            if not target:
                errors.append(f"{f['id']}: depends_on unknown feature {dep}")
            elif f["priority"] == "P0" and f["status"] not in OUT_OF_SCOPE and (
                    target["priority"] != "P0" or target["status"] in OUT_OF_SCOPE):
                errors.append(f"{f['id']} ({f['name']}) is launch scope but depends on {dep} "
                              f"({target['name']}), which is {target['priority']}/{target['status']}")

    open_texts: dict = {}
    for q in st.get("questions", []):
        if q["status"] == "answered" and not (q.get("answer") or "").strip():
            errors.append(f"{q['id']}: answered without an answer")
        if q["status"] == "open":
            key = norm_text(q["text"])
            if key in open_texts:
                warnings.append(f"{q['id']} repeats open question {open_texts[key]}")
            open_texts[key] = q["id"]

    if project["status"] in ("ready", "plan_generated", "handed_off") and not st.get("handoff", {}).get("forced"):
        if not readiness(st, _skip_state_check=True)["ready"]:
            warnings.append(f"project.status is {project['status']} but the readiness gate does not pass")
    return errors, warnings


# ---------------------------------------------------------------- scope and readiness

def scope(st: dict) -> dict:
    by_priority: dict = {}
    for f in st.get("features", []):
        if f["status"] in OUT_OF_SCOPE:
            continue
        slot = by_priority.setdefault(f["priority"], {"count": 0, "agent_hours": 0.0, "human_hours": 0.0})
        slot["count"] += 1
        slot["agent_hours"] += f.get("agent_hours") or 0
        slot["human_hours"] += f.get("human_hours") or 0
    launch = launch_features(st)
    agent = sum(f.get("agent_hours") or 0 for f in launch)
    human = sum(f.get("human_hours") or 0 for f in launch)
    skills = {s for f in launch for s in f.get("specialists", [])}
    lanes = max(1, min(3, len(skills)))
    low = human + (agent / lanes) * 1.3   # parallel lanes plus integration and review overhead
    high = human + agent                  # everything in sequence
    budget = st.get("budgets", {}).get("development", {}).get("elapsed_hours")
    verdict = "no_budget"
    if budget is not None:
        verdict = "over" if low > budget else ("at_risk" if high > budget else "within")
    unestimated = [f["id"] for f in launch if f.get("agent_hours") is None]
    cut = sorted((f for f in launch), key=lambda f: -((f.get("agent_hours") or 0) + (f.get("human_hours") or 0)))
    return {
        "by_priority": by_priority, "launch_count": len(launch),
        "agent_hours": round(agent, 2), "human_hours": round(human, 2),
        "elapsed_low": round(low, 2), "elapsed_high": round(high, 2), "lanes_assumed": lanes,
        "budget_elapsed_hours": budget, "verdict": verdict, "unestimated": unestimated,
        "cut_candidates": [{"id": f["id"], "name": f["name"],
                            "hours": (f.get("agent_hours") or 0) + (f.get("human_hours") or 0),
                            "status": f["status"]} for f in cut][:5],
        "method": "heuristic from feature estimates: elapsed_low = human + agent/lanes*1.3, elapsed_high = human + agent; "
                  "once tasks exist, validate_execution_plan.py gives the timing from task budgets, and that one counts",
    }


def readiness(st: dict, _skip_state_check: bool = False) -> dict:
    blockers: list = []
    warnings: list = []
    if not _skip_state_check:
        errs, warns = check_state(st)
        blockers += [f"state error: {e}" for e in errs]
        warnings += warns
        if errs:
            return {"ready": False, "blockers": blockers, "warnings": warnings, "delegated": [], "open_nonblocking": [], "next_question": None}

    project = st["project"]
    track = project["track"]
    if track == "undecided":
        blockers.append("Development track is undecided. Ask: Track 1 experiment, or an authorized Track 2 project?")
    brief = st.get("brief", {})
    for key, question in CRITICAL:
        field = brief.get(key) or {}
        if key == "success_criteria" and track == "track2":
            continue
        if field.get("status") not in SETTLED or not (field.get("value") or "").strip():
            state_word = field.get("status") or "missing"
            blockers.append(f"brief.{key} is {state_word}. Ask: {question}")
    for q in st.get("questions", []):
        if q["status"] == "open" and q.get("priority", "B") == "A":
            blockers.append(f"{q['id']} (priority A) is open: {q['text']}")
    live = {d["id"]: d for d in st.get("decisions", []) if d["status"] not in OUT_OF_SCOPE}
    seen_pairs: set = set()
    for d in live.values():
        for other_id in d.get("conflicts_with", []):
            pair = tuple(sorted((d["id"], other_id)))
            if other_id in live and pair not in seen_pairs:
                seen_pairs.add(pair)
                blockers.append(f"{pair[0]} and {pair[1]} contradict each other and neither is rejected or deferred. "
                                "Ask: which one stands?")
    launch = launch_features(st)
    if not launch:
        blockers.append("No P0 features: the launch scope is empty")
    for f in launch:
        if f["status"] == "PROPOSED":
            blockers.append(f"{f['id']} ({f['name']}) is P0 but only PROPOSED: get approval, or mark ASSUMED, or defer it")
    for r in st.get("risks", []):
        if r.get("severity") == "high" and r.get("status", "open") == "open" and not (r.get("mitigation") or "").strip():
            blockers.append(f"{r['id']} high risk without mitigation: {r['text']}")
    sc = scope(st)
    if sc["verdict"] == "over":
        blockers.append(f"Launch scope needs about {sc['elapsed_low']}-{sc['elapsed_high']} h elapsed against a "
                        f"{sc['budget_elapsed_hours']} h budget: cut or defer features (planner.py scope)")
    elif sc["verdict"] == "at_risk":
        warnings.append(f"Launch scope fits the {sc['budget_elapsed_hours']} h budget only with parallel execution "
                        f"({sc['elapsed_low']}-{sc['elapsed_high']} h)")
    elif sc["verdict"] == "no_budget":
        warnings.append("No development budget recorded")
    if sc["unestimated"]:
        warnings.append("P0 features without an effort estimate: " + ", ".join(sc["unestimated"]))
    if track == "track1" and st.get("budgets", {}).get("validation", {}).get("ad_spend") is None:
        warnings.append("No validation (acquisition) budget recorded; the plan will list it as unresolved")
    for key, value in st.get("authorizations", {}).items():
        if value == "ask":
            warnings.append(f"authorizations.{key} not granted: the execution session must ask before doing it")

    delegated = [f"{d['id']} -> {d['delegate_to']}: {d['statement']}"
                 for d in st.get("decisions", []) if d["status"] == "DELEGATED"]
    still_open = [f"{q['id']} (priority {q.get('priority', 'B')}): {q['text']}"
                  for q in st.get("questions", []) if q["status"] == "open" and q.get("priority", "B") != "A"]
    codebase = st.get("codebase", {})
    if not codebase.get("path") and not codebase.get("studio_place"):
        warnings.append("No repository path or Studio place recorded (codebase.path, codebase.studio_place): "
                        "the execution session will have to find or ask for them")
    result = {"ready": not blockers, "blockers": blockers, "warnings": warnings, "delegated": delegated,
              "open_nonblocking": still_open}
    result["next_question"] = next_question(st, blockers)
    return result


def next_question(st: dict, blockers=None):
    opens = [q for q in st.get("questions", []) if q["status"] == "open"]
    opens.sort(key=lambda q: (PRIORITY_ORDER.get(q.get("priority", "B"), 1), q["id"]))
    if opens and opens[0].get("priority", "B") == "A":
        return f"{opens[0]['id']}: {opens[0]['text']}"
    for b in blockers or []:
        if "Ask: " in b:
            return b.split("Ask: ", 1)[1]
    if blockers:
        return blockers[0]
    if opens:
        return f"{opens[0]['id']} (optional, priority {opens[0].get('priority', 'B')}): {opens[0]['text']}"
    return None


# ---------------------------------------------------------------- execution plan

def check_deps(plan: dict):
    """Dependency graph checks. Returns (errors, info)."""
    errors: list = []
    tasks = plan.get("tasks", [])
    by: dict = {}
    for t in tasks:
        if t["id"] in by:
            errors.append(f"{t['id']}: duplicate task id")
        by[t["id"]] = t
    for t in tasks:
        for dep in t.get("depends_on", []):
            if dep == t["id"]:
                errors.append(f"{t['id']}: depends on itself")
            elif dep not in by:
                errors.append(f"{t['id']}: depends on unknown task {dep}")
            elif by[dep]["wave"] >= t["wave"]:
                errors.append(f"{t['id']} (wave {t['wave']}) depends on {dep} (wave {by[dep]['wave']}): "
                              "a dependency must be in an earlier wave")
    colour: dict = {}

    def visit(node: str, trail: list) -> None:
        colour[node] = 1
        for dep in by[node].get("depends_on", []):
            if dep not in by or dep == node:
                continue
            if colour.get(dep) == 1:
                cycle = trail[trail.index(dep):] + [dep] if dep in trail else [node, dep]
                errors.append("dependency cycle: " + " -> ".join(cycle))
            elif colour.get(dep) is None:
                visit(dep, trail + [dep])
        colour[node] = 2

    for task_id in by:
        if colour.get(task_id) is None:
            visit(task_id, [task_id])

    waves: dict = {}
    for t in tasks:
        waves.setdefault(t["wave"], []).append(t["id"])
    parallel = sum(max(by[i].get("time_budget_minutes", 0) for i in ids) for ids in waves.values())
    sequential = sum(t.get("time_budget_minutes", 0) for t in tasks)
    human = sum(t.get("human_minutes", 0) for t in tasks)
    info = {"waves": {str(k): waves[k] for k in sorted(waves)}, "parallel_minutes": parallel,
            "sequential_minutes": sequential, "human_minutes": human, "task_count": len(tasks)}
    return errors, info


def _norm_path(p: str, sep: str) -> list:
    p = p.strip().replace("\\", "/")
    p = re.sub(r"(/\*\*?|\.\*)$", "", p).strip("/")
    if sep == ".":
        p = p.replace("/", ".")
    return [seg for seg in p.lower().split(sep) if seg]


def _overlap(a: str, b: str, sep: str) -> bool:
    x, y = _norm_path(a, sep), _norm_path(b, sep)
    n = min(len(x), len(y))
    return n > 0 and x[:n] == y[:n]


def check_plan(plan: dict, st: dict | None = None):
    """Full execution-plan validation. Returns (errors, warnings, info)."""
    errors = validate_schema(plan, "execution-plan.schema.json")
    warnings: list = []
    if errors:
        return errors, warnings, {}
    dep_errors, info = check_deps(plan)
    errors += dep_errors
    tasks = plan["tasks"]

    contracts = {c["id"] for c in plan.get("shared_contracts", [])}
    for t in tasks:
        for c in t.get("contracts", []):
            if c not in contracts:
                errors.append(f"{t['id']}: uses unknown shared contract {c}")

    lead_owns = plan.get("lead", {}).get("owns", {})
    for t in tasks:
        if t["skill"] == "lead":
            continue
        for kind, sep in (("files", "/"), ("studio_instances", ".")):
            for mine in t.get("owns", {}).get(kind, []):
                for shared in lead_owns.get(kind, []):
                    if _overlap(mine, shared, sep):
                        errors.append(f"{t['id']} owns '{mine}', which overlaps lead-owned '{shared}': "
                                      "specialists must not change shared architecture; route it through a lead task")

    by_wave: dict = {}
    for t in tasks:
        by_wave.setdefault(t["wave"], []).append(t)
    for wave, group in sorted(by_wave.items()):
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                for kind, sep in (("files", "/"), ("studio_instances", ".")):
                    for pa in a.get("owns", {}).get(kind, []):
                        for pb in b.get("owns", {}).get(kind, []):
                            if _overlap(pa, pb, sep):
                                errors.append(f"wave {wave}: {a['id']} and {b['id']} both own '{pa}' / '{pb}' "
                                              f"({kind}); give it to one task or put them in different waves")
        for a in group:
            for b in group:
                if a is not b and any(re.search(rf"\b{re.escape(b['id'])}\b", text) for text in a.get("inputs", [])):
                    warnings.append(f"wave {wave}: {a['id']} lists an input from {b['id']}, which runs in the same wave; "
                                    "fix that input in a wave 0 contract, give a stub, or move one task")
        slots: dict = {}
        for t in group:
            access = t.get("studio_access", "none")
            if access != "none":
                slots.setdefault(t.get("studio_slot", "main"), []).append((t["id"], access))
        for slot, users in slots.items():
            players = [i for i, a in users if a == "playtest"]
            writers = [i for i, a in users if a == "write"]
            if len(players) > 1:
                errors.append(f"wave {wave}: {', '.join(players)} all need a playtest in Studio '{slot}'; one Studio "
                              "runs one play session, so put them in separate waves or give each its own studio_slot")
            elif players and writers:
                errors.append(f"wave {wave}: {players[0]} playtests in Studio '{slot}' while {', '.join(writers)} "
                              "write to it; separate the waves")
            elif len(writers) > 1:
                warnings.append(f"wave {wave}: {', '.join(writers)} write to Studio '{slot}' concurrently; instance "
                                "ownership is disjoint, but git worktrees do not isolate a shared place, so the lead "
                                "must apply these one at a time unless each agent has its own Studio")

    kinds = [t["kind"] for t in tasks]
    builds = kinds.count("build")
    if any(len(g) > 1 for g in by_wave.values()) and "foundation" not in kinds:
        errors.append("parallel waves exist but there is no 'foundation' task: the lead must fix shared contracts first")
    if builds >= 2 and "integration" not in kinds:
        errors.append("two or more build tasks but no 'integration' task: nobody owns connecting the pieces")
    if "review" not in kinds:
        errors.append("no 'review' task: nothing verifies the build (assign roblox-qa or a lead test pass)")
    for t in tasks:
        if t["kind"] in ("foundation", "integration") and t["skill"] != "lead":
            errors.append(f"{t['id']}: {t['kind']} tasks belong to the lead, not {t['skill']}")

    if st is not None:
        features = {f["id"]: f for f in st.get("features", [])}
        decisions = {d["id"]: d for d in st.get("decisions", [])}
        covered: set = set()
        for t in tasks:
            for fid in t.get("features", []):
                f = features.get(fid)
                if not f:
                    errors.append(f"{t['id']}: references unknown feature {fid}")
                    continue
                covered.add(fid)
                if f["status"] in OUT_OF_SCOPE:
                    errors.append(f"{t['id']}: builds {fid} ({f['name']}), which is {f['status']}")
                elif f["status"] == "PROPOSED":
                    errors.append(f"{t['id']}: builds {fid} ({f['name']}), which is only PROPOSED (not approved)")
                elif f["priority"] in ("P2", "P3"):
                    errors.append(f"{t['id']}: builds {fid} ({f['name']}), which is {f['priority']} (post-validation)")
                elif f["priority"] == "P1" and f["status"] != "CONFIRMED":
                    warnings.append(f"{t['id']}: builds P1 feature {fid} ({f['name']}); Track 1 defaults to P0 only")
            for did in t.get("decisions", []):
                d = decisions.get(did)
                if not d:
                    errors.append(f"{t['id']}: references unknown decision {did}")
                elif d["status"] in OUT_OF_SCOPE or d["status"] == "PROPOSED":
                    errors.append(f"{t['id']}: relies on {did}, which is {d['status']}")
            if t["kind"] == "build" and not t.get("features"):
                warnings.append(f"{t['id']}: build task not tied to any feature")
        for f in launch_features(st):
            if f["id"] in covered:
                continue
            if f["status"] == "PROPOSED":
                warnings.append(f"launch feature {f['id']} ({f['name']}) is PROPOSED and no task builds it: the plan "
                                "lists it as awaiting the founder's approval")
            else:
                errors.append(f"launch feature {f['id']} ({f['name']}) is not assigned to any task")
        if st["project"]["track"] == "track1" and not any(t["skill"] == "roblox-analytics" for t in tasks):
            warnings.append("Track 1 plan without a roblox-analytics task: the validation funnel will not be instrumented")
        budget = st.get("budgets", {}).get("development", {}).get("elapsed_hours")
        if budget is not None and info:
            parallel = (info["parallel_minutes"] + info["human_minutes"]) / 60
            sequential = (info["sequential_minutes"] + info["human_minutes"]) / 60
            if parallel > budget:
                warnings.append(f"task budgets give about {parallel:.1f} h elapsed even with every wave in parallel, "
                                f"against a {budget:g} h budget: cut scope")
            elif sequential > budget:
                warnings.append(f"task budgets fit the {budget:g} h budget only if waves run in parallel "
                                f"({parallel:.1f} h parallel, {sequential:.1f} h one task at a time, "
                                f"both including {info['human_minutes']} min of the founder's own time): give a cut order")
    return errors, warnings, info
