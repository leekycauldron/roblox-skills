#!/usr/bin/env python3
"""Build and check the implementation handoff.

  build_handoff.py scaffold --dir planning [--force]   create implementation-plan.md from the template;
                                                       state-derived blocks are filled, narrative is {{FILL}}
  build_handoff.py fields   --dir planning             list the narrative fields still to write, numbered
  build_handoff.py fill     --dir planning --from f    write them from a JSON list (in order) or {"3": "text"} object
  build_handoff.py refresh  --dir planning             re-render the AUTO blocks after the state or tasks change
  build_handoff.py check    --dir planning             completeness and consistency; exit 1 on errors
  build_handoff.py prompt   --dir planning [--out f]   write execution-prompt.md (the paste-ready handoff)

The narrative is written by the planner; scope, decisions, unresolved items and work packages are
rendered from project-state.json and execution-plan.json so they cannot drift from what was approved.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import planner_lib as L  # noqa: E402

PLAN_FILE = "implementation-plan.md"
EXEC_FILE = "execution-plan.json"
STATE_FILE = "project-state.json"
PROMPT_FILE = "execution-prompt.md"
SECTIONS = ["A. Executive brief", "B. Gameplay specification", "C. Content specification",
            "D. Economy and monetization", "E. Technical requirements", "F. Visual and UI requirements",
            "G. Scope boundaries", "H. Validation requirements", "I. Execution instructions"]
AUTO_BLOCKS = ["unresolved", "brief", "reuse", "scope", "ledger", "validation", "execution"]
# A handoff must not lean on a conversation the reader cannot see.
CONVERSATION_REFS = [
    r"\bas (we |you |i )?(discussed|agreed|talked about)\b", r"\bas mentioned (earlier|above|before|previously)\b",
    r"\b(earlier|previously|above) in (this|the|our) (chat|conversation|session|thread)\b",
    r"\bsee (the |our )?(chat|conversation|transcript|brainstorm)\b", r"\bper our (chat|conversation|discussion)\b",
    r"\bthe founder('s)? (earlier|previous) message\b", r"\bfrom (the|our) (brainstorm|planning conversation)\b",
]
BRIEF_LABELS = [
    ("pitch", "One-sentence pitch"), ("core_concept", "Core concept"), ("target_audience", "Target audience"),
    ("commercial_hypothesis", "Commercial hypothesis"), ("core_loop", "Core mechanic and loop"),
    ("satisfaction_hook", "Why the action is satisfying"), ("immediate_reward", "Immediate reward"),
    ("long_term_goal", "Long-term aspiration"), ("differentiator", "Differentiator"),
    ("first_seconds_clarity", "Understood within seconds because"), ("solo_viability", "With one player"),
    ("progression", "Progression"), ("economy", "Economy"), ("monetization", "Monetization"),
    ("multiplayer", "Multiplayer"), ("visual_direction", "Visual direction"), ("ui_requirements", "UI"),
    ("platform_input", "Platforms and input"), ("technical_constraints", "Technical constraints"),
    ("success_criteria", "Validation success criteria"),
]


def cell(text) -> str:
    return str(text if text not in (None, "") else "-").replace("|", "/").replace("\n", " ")


def bullets(items, empty="- none") -> str:
    items = [i for i in (items or []) if i]
    return "\n".join(f"- {i}" for i in items) if items else empty


def render_unresolved(st, plan) -> str:
    rd = L.readiness(st)
    if rd["ready"]:
        return ("Every essential planning question was settled before this plan was written. What is still open is "
                "listed in section G and is safe to settle during the build.")
    lines = ["> **Forced handoff: this plan was generated before planning was complete.** The items below were not",
             "> decided. Do not invent answers for them. Where one blocks a task, choose the smallest reversible",
             "> default, label it ASSUMED in your final report, and carry on; where it changes how the game plays, ask.",
             ">"]
    lines += [f"> - {b}" for b in rd["blockers"]]
    return "\n".join(lines)


def render_brief(st, plan) -> str:
    p = st["project"]
    track = {"track1": "Track 1 (commercial experiment)", "track2": "Track 2 (ambitious project, founder-authorized)",
             "undecided": "undecided"}[p["track"]]
    kind = {"new_game": "new game", "live_update": "update to an existing live game"}[p["kind"]]
    rows = [("Game title", p["working_title"], "-"), ("Development track", f"{track}; {kind}", "-")]
    for key, label in BRIEF_LABELS:
        f = st["brief"].get(key)
        rows.append((label, f["value"], f["status"]) if f else (label, "not decided", "UNRESOLVED"))
    dev = st["budgets"].get("development", {})
    hours = dev.get("elapsed_hours")
    rows.append(("Development budget", f"{hours:g} h elapsed" + (f" ({dev['note']})" if dev.get("note") else "")
                 if hours is not None else "not set", dev.get("status", "UNRESOLVED")))
    out = ["| | | Status |", "|---|---|---|"] + [f"| {cell(a)} | {cell(b)} | {c} |" for a, b, c in rows]
    return "\n".join(out)


def render_reuse(st, plan) -> str:
    lines = ["**Shared game facts (each specialist skill builds its own game profile from these; do not ask the "
             "founder for them again).**", "", "| Fact | Value |", "|---|---|"]
    for key, label in (("target_audience", "Audience"), ("platform_input", "Platforms and input")):
        f = st["brief"].get(key)
        lines.append(f"| {label} | {cell(f['value']) + ' [' + f['status'] + ']' if f else 'not decided'} |")
    for key, value in st.get("facts", {}).items():
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {cell(value)} |")
    if not st.get("facts"):
        lines.append("| Genre, camera, players per server, session length, intended feel | not recorded: derive them "
                     "from sections A and B, state your choices in the final report |")
    lines.append("")
    cb = st.get("codebase", {})
    if cb:
        lines += ["**Recorded codebase facts (verify them):** "
                  + "; ".join(f"{k}: {v}" for k, v in cb.items() if v), ""]
    lines += ["**Reusable systems.**", ""]
    if st.get("reuse"):
        lines += ["| System | Decision | Source | Note |", "|---|---|---|---|"]
        lines += [f"| {cell(r['system'])} | {r['decision']} | {cell(r.get('source'))} | {cell(r.get('note'))} |"
                  for r in st["reuse"]]
    else:
        lines.append("None recorded. Inspect the repository for existing data, currency, shop, UI and analytics "
                     "modules before writing new ones; reuse what works, and do not import a whole system where "
                     "a few lines would do.")
    if st.get("dependencies"):
        lines += ["", "**Dependencies.**", "", "| Needed | Kind | Status | Note |", "|---|---|---|---|"]
        lines += [f"| {cell(d['text'])} | {d.get('kind', '-')} | {d['status']} | {cell(d.get('note'))} |"
                  for d in st["dependencies"]]
    auth = st.get("authorizations", {})
    words = {"edit_source": "edit source files in the repository", "build_in_studio": "create and modify instances in the development place",
             "install_temp_tooling": "install the specialist skills' temporary tooling in the place (removed afterwards)",
             "save_place": "save the place file"}
    lines += ["", "**Authorizations from the founder.**", ""]
    for key, text in words.items():
        value = auth.get(key, "ask")
        lines.append(f"- {text}: **{value}**" + (" (not answered: ask the founder before the first time)" if value == "ask" else ""))
    return "\n".join(lines)


def _feature_rows(features):
    rows = ["| Id | Feature | What it is | Status | Skills | Estimate |", "|---|---|---|---|---|---|"]
    for f in features:
        est = f"{f['agent_hours']:g} h agent" if f.get("agent_hours") is not None else "-"
        if f.get("human_hours"):
            est += f" + {f['human_hours']:g} h human"
        what = (f.get("description") or "-") + (f" Condition: {f['condition']}." if f.get("condition") else "")
        rows.append(f"| {f['id']} | {cell(f['name'])} | {cell(what)} | {f['status']} | "
                    f"{cell(', '.join(f.get('specialists', [])))} | {est} |")
    return rows


def render_scope(st, plan) -> str:
    feats = st["features"]
    active = [f for f in feats if f["status"] not in L.OUT_OF_SCOPE and f["status"] != "PROPOSED"]
    waiting = [f for f in feats if f["status"] == "PROPOSED"]
    lines = ["**Required for launch (P0). Build these and only these.**", ""]
    p0 = [f for f in active if f["priority"] == "P0"]
    lines += _feature_rows(p0) if p0 else ["None defined."]
    p1 = [f for f in active if f["priority"] == "P1"]
    lines += ["", "**Optional (P1). Only if every P0 item is done, tested and inside the budget.**", ""]
    lines += _feature_rows(p1) if p1 else ["None."]
    later = [f for f in active if f["priority"] in ("P2", "P3")] + [f for f in feats if f["status"] == "DEFERRED"]
    if waiting:
        lines += ["", "**Awaiting the founder's approval (PROPOSED). Not approved: do not build any of these unless the "
                      "founder says yes during the build.**", ""]
        lines += [f"- {f['id']} {f['name']} [{f['priority']}]" + (f": {f['description']}" if f.get("description") else "")
                  + (f" ({f['note']})" if f.get("note") else "") for f in waiting]
    lines += ["", "**Explicitly excluded from this build (deferred or post-validation). Do not build or stub these.**", ""]
    lines += [f"- {f['id']} {f['name']} [{f['priority']}]" + (f": {f['note']}" if f.get("note") else "") for f in later] or ["None."]
    lines += [f"- {d['id']} {d['statement']}" for d in st["decisions"] if d["status"] == "DEFERRED"]
    rejected = [f"- {f['id']} {f['name']}" + (f": {f['note']}" if f.get("note") else "") for f in feats if f["status"] == "REJECTED"]
    rejected += [f"- {d['id']} {d['statement']}" for d in st["decisions"] if d["status"] == "REJECTED"]
    lines += ["", "**Rejected directions. Do not reintroduce.**", ""] + (rejected or ["None."])
    return "\n".join(lines)


def render_ledger(st, plan) -> str:
    lines = ["### Decision ledger", ""]
    groups = (("CONFIRMED", "Confirmed by the founder"), ("ASSUMED", "Assumed defaults (change if wrong, and report it)"),
              ("DELEGATED", "Delegated to execution"))
    for status, title in groups:
        group = [d for d in st["decisions"] if d["status"] == status]
        lines += [f"**{title}**", ""]
        lines += [f"- {d['id']} ({d['topic']})" + (f" -> {d['delegate_to']}" if d.get("delegate_to") else "")
                  + f": {d['statement']}" + (f" Condition: {d['condition']}." if d.get("condition") else "")
                  for d in group] or ["- none"]
        lines.append("")
    lines += ["**Unresolved or unapproved. Do not treat any of these as decided.**", ""]
    open_items = [f"- {d['id']} ({d['topic']}) UNRESOLVED: {d['statement']}" for d in st["decisions"] if d["status"] == "UNRESOLVED"]
    open_items += [f"- {d['id']} ({d['topic']}) PROPOSED, not approved: {d['statement']}" for d in st["decisions"] if d["status"] == "PROPOSED"]
    open_items += [f"- {q['id']} open question (priority {q['priority']}): {q['text']}" for q in st["questions"] if q["status"] == "open"]
    open_items += [f"- brief.{k} PROPOSED, not approved: {f['value']}" for k, f in st["brief"].items() if f["status"] == "PROPOSED"]
    lines += open_items or ["- none"]
    if st.get("risks"):
        lines += ["", "**Risks**", "", "| Id | Risk | Severity | Mitigation | Status |", "|---|---|---|---|---|"]
        lines += [f"| {r['id']} | {cell(r['text'])} | {r['severity']} | {cell(r.get('mitigation'))} | {r.get('status', 'open')} |"
                  for r in st["risks"]]
    evidence = [(c.get("evidence", "unvalidated"), f"{c['name']} ({c.get('relation', 'competitor')}): {c.get('note', '')}",
                 c.get("source"), c.get("as_of")) for c in st.get("competitors", [])]
    evidence += [(r["evidence"], r["finding"], r.get("source"), r.get("as_of")) for r in st.get("research", [])]
    if evidence:
        lines += ["", "**Market evidence (class of evidence stated for each line)**", ""]
        for cls, text, source, as_of in evidence:
            tail = "; ".join(x for x in (source, as_of) if x)
            lines.append(f"- [{cls}] {text}" + (f" ({tail})" if tail else ""))
    return "\n".join(lines)


def render_validation(st, plan) -> str:
    val = st["budgets"].get("validation", {})
    spend = val.get("ad_spend")
    brief = st["brief"]

    def b(key):
        f = brief.get(key)
        return f"{f['value']} [{f['status']}]" if f else "not decided [UNRESOLVED]"

    spend_text = f"{spend:g} {val.get('currency', '')}".strip() if spend is not None else "not set"
    window = val.get("window_days")
    lines = [f"- **Acquisition budget:** {spend_text} [{val.get('status', 'UNRESOLVED')}]",
             f"- **Validation window:** up to {window} day(s) (a maximum, not a target)" if window else "- **Validation window:** not set",
             f"- **Commercial hypothesis:** {b('commercial_hypothesis')}",
             f"- **Success criteria:** {b('success_criteria')}"]
    return "\n".join(lines)


def render_package(task, st) -> str:
    tmpl = L.read_text(L.TEMPLATES / "specialist-task.md")
    decisions = {d["id"]: d for d in st["decisions"]}
    features = {f["id"]: f for f in st["features"]}
    owns = [f"file: `{p}`" for p in task["owns"].get("files", [])] + \
           [f"Studio instance: `{p}`" for p in task["owns"].get("studio_instances", [])]
    access = task.get("studio_access", "none")
    studio = {"none": "none (works from files only)", "read": "read-only", "write": "writes to the place (edit mode)",
              "playtest": "needs a play session; exclusive use of the Studio while it runs"}[access]
    if access != "none" and task.get("studio_slot", "main") != "main":
        studio += f"; Studio instance '{task['studio_slot']}'"
    minutes = f"{task['time_budget_minutes']} min agent" + (f", {task['human_minutes']} min founder" if task.get("human_minutes") else "")
    values = {
        "id": task["id"], "title": task["title"], "skill": f"`{task['skill']}`",
        "mode": f" ({task['mode']})" if task.get("mode") else "", "kind": task["kind"], "wave": str(task["wave"]),
        "depends_on": ", ".join(task["depends_on"]) or "nothing", "time": minutes, "studio": studio,
        "objective": task["objective"], "inputs": bullets(task["inputs"]),
        "decisions": bullets([f"{i}: {decisions[i]['statement']} [{decisions[i]['status']}]" if i in decisions else f"{i}: (unknown)"
                              for i in task.get("decisions", [])], "- the plan as a whole; no task-specific decisions"),
        "features": bullets([f"{i}: {features[i]['name']}" + (f" - {features[i]['description']}" if features[i].get("description") else "")
                             if i in features else f"{i}: (unknown)" for i in task.get("features", [])], "- none directly"),
        "contracts": bullets(task.get("contracts", [])), "owns": bullets(owns, "- nothing (analysis or report only)"),
        "outputs": bullets(task["outputs"]), "acceptance": bullets(task["acceptance"]),
        "out_of_scope": bullets(task["out_of_scope"], "- anything not listed above"),
        "integration": bullets(task["integration"]),
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), tmpl).strip()


def render_execution(st, plan) -> str:
    if plan is None:
        return ("{{FILL: no planning/execution-plan.json yet. Write it (schemas/execution-plan.schema.json), run "
                "validate_execution_plan.py, then build_handoff.py refresh}}")
    _, warnings, info = L.check_plan(plan, st)
    lines = ["### Shared contracts (lead-owned, fixed in wave 0)", ""]
    lines += [f"- **{c['id']}** {c.get('name', '')} ({c['kind']}): {c['spec']}" for c in plan.get("shared_contracts", [])] or ["- none defined; the lead defines them in wave 0"]
    lead = plan["lead"]["owns"]
    lines += ["", "**Lead-owned paths:** " + (", ".join(f"`{p}`" for p in lead.get("files", []) + lead.get("studio_instances", [])) or "none listed")]
    if plan["lead"].get("notes"):
        lines.append(plan["lead"]["notes"])
    lines += ["", "### Waves", "", "Tasks in one wave may run concurrently. A wave starts when the previous one is integrated.", "",
              "| Wave | Task | Skill | Kind | Depends on | Studio | Minutes |", "|---|---|---|---|---|---|---|"]
    for t in sorted(plan["tasks"], key=lambda t: (t["wave"], t["id"])):
        lines.append(f"| {t['wave']} | {t['id']} {cell(t['title'])} | {t['skill']} | {t['kind']} | "
                     f"{', '.join(t['depends_on']) or '-'} | {t.get('studio_access', 'none')} | {t['time_budget_minutes']} |")
    if info:
        lines += ["", f"Agent time: about {info['parallel_minutes']} min if every wave runs in parallel, "
                      f"{info['sequential_minutes']} min if run one task at a time. Founder time: about {info['human_minutes']} min."]
    if warnings:
        lines += ["", "**Coordination notes**", ""] + [f"- {w}" for w in warnings]
    lines += ["", "### Ownership", "", "| Task | Files | Studio instances |", "|---|---|---|"]
    for t in sorted(plan["tasks"], key=lambda t: t["id"]):
        files = ", ".join(f"`{p}`" for p in t["owns"].get("files", [])) or "-"
        inst = ", ".join(f"`{p}`" for p in t["owns"].get("studio_instances", [])) or "-"
        lines.append(f"| {t['id']} | {files} | {inst} |")
    lines += ["", "### Work packages", ""]
    for t in sorted(plan["tasks"], key=lambda t: (t["wave"], t["id"])):
        lines += [render_package(t, st), ""]
    return "\n".join(lines).rstrip()


RENDERERS = {"unresolved": render_unresolved, "brief": render_brief, "reuse": render_reuse, "scope": render_scope,
             "ledger": render_ledger, "validation": render_validation, "execution": render_execution}


def block_re(name: str):
    return re.compile(rf"(<!-- AUTO:{name} -->\n)(.*?)(\n?<!-- /AUTO:{name} -->)", re.S)


def fill_blocks(text: str, st, plan) -> str:
    for name in AUTO_BLOCKS:
        body = RENDERERS[name](st, plan)
        text, n = block_re(name).subn(lambda m: m.group(1) + body + "\n<!-- /AUTO:" + name + " -->", text)
        if n == 0:
            raise SystemExit(f"{PLAN_FILE} has lost its <!-- AUTO:{name} --> block; restore it from the template")
    return text


def load_all(directory: Path, need_plan_file=False):
    st_path = directory / STATE_FILE
    if not st_path.exists():
        sys.exit(f"No {st_path}")
    st = L.load_json(st_path)
    errors, _ = L.check_state(st)
    if errors:
        sys.exit("project-state.json is invalid:\n  - " + "\n  - ".join(errors))
    plan = L.load_json(directory / EXEC_FILE) if (directory / EXEC_FILE).exists() else None
    if need_plan_file and not (directory / PLAN_FILE).exists():
        sys.exit(f"No {directory / PLAN_FILE}; run scaffold first")
    return st, plan


def cmd_scaffold(args):
    directory = Path(args.dir)
    st, plan = load_all(directory)
    target = directory / PLAN_FILE
    if target.exists() and not args.force:
        sys.exit(f"{target} exists. Use refresh to update its AUTO blocks, or --force to start over.")
    text = L.read_text(L.TEMPLATES / "implementation-plan.md").replace("{{TITLE}}", st["project"]["working_title"])
    L.write_text(target, fill_blocks(text, st, plan))
    print(f"Wrote {target}: {text.count('{{FILL')} narrative field(s) to write. "
          + ("" if plan else f"No {EXEC_FILE} yet: write it, then refresh."))


FILL_RE = re.compile(r"\{\{FILL[^}]*\}\}")


def list_fields(text: str) -> list:
    """Each remaining {{FILL}}: (match, section letter, label, guidance)."""
    out = []
    for m in FILL_RE.finditer(text):
        heads = re.findall(r"(?m)^## ([A-I])\. ", text[:m.start()])
        line_start = text.rfind("\n", 0, m.start()) + 1
        label = text[line_start:m.start()].strip().strip("*").rstrip(".") or "(whole block)"
        out.append((m, heads[-1] if heads else "-", label, m.group(0)[2:-2].replace("FILL:", "").strip()))
    return out


def cmd_fields(args):
    directory = Path(args.dir)
    load_all(directory, need_plan_file=True)
    fields = list_fields(L.read_text(directory / PLAN_FILE))
    for i, (_, section, label, guidance) in enumerate(fields, 1):
        print(f"{i}. [{section}] {label}: {guidance}")
    print(f"{len(fields)} field(s) to write. Put the texts in a JSON list in this order (or an object keyed by "
          "number) and run: build_handoff.py fill --dir <dir> --from <file>")


def cmd_fill(args):
    directory = Path(args.dir)
    load_all(directory, need_plan_file=True)
    target = directory / PLAN_FILE
    text = L.read_text(target)
    fields = list_fields(text)
    data = L.load_json(args.source)
    if isinstance(data, list):
        if len(data) != len(fields):
            sys.exit(f"{len(fields)} field(s) remain in the plan but {args.source} has {len(data)} entries; "
                     "run 'fields' to see them, or use an object keyed by number")
        data = {str(i): v for i, v in enumerate(data, 1)}
    bad = [k for k in data if not k.isdigit() or not 1 <= int(k) <= len(fields)]
    if bad:
        sys.exit(f"no field numbered {', '.join(bad)}; there are {len(fields)}")
    for key in sorted(data, key=int, reverse=True):        # back to front keeps offsets valid
        m, _, label, _ = fields[int(key) - 1]
        value = str(data[key]).strip("\n")
        if "\n" in value and label != "(whole block)":   # tables and lists need their own paragraph
            value = "\n\n" + value
        text = text[:m.start()] + value + text[m.end():]
    L.write_text(target, text)
    print(f"Filled {len(data)} field(s); {len(FILL_RE.findall(text))} remain. Next: build_handoff.py check")


def cmd_refresh(args):
    directory = Path(args.dir)
    st, plan = load_all(directory, need_plan_file=True)
    target = directory / PLAN_FILE
    L.write_text(target, fill_blocks(L.read_text(target), st, plan))
    print(f"Refreshed AUTO blocks in {target}")


def check(directory: Path):
    st, plan = load_all(directory, need_plan_file=True)
    errors, warnings = [], []
    text = L.read_text(directory / PLAN_FILE)
    for section in SECTIONS:
        if not re.search(rf"^## {re.escape(section)}\s*$", text, re.M):
            errors.append(f"missing section '## {section}'")
    for m in re.finditer(r"\{\{(FILL[^}]*|[A-Z_]+)\}\}", text):
        line = text.count("\n", 0, m.start()) + 1
        errors.append(f"line {line}: unfilled placeholder {m.group(0)[:70]}")
    for name in AUTO_BLOCKS:
        m = block_re(name).search(text)
        if not m:
            errors.append(f"AUTO block '{name}' is missing")
        elif m.group(2).strip() != RENDERERS[name](st, plan).strip():
            errors.append(f"AUTO block '{name}' is out of date with the state or tasks: run build_handoff.py refresh")
    narrative = text
    for name in AUTO_BLOCKS:
        narrative = block_re(name).sub("", narrative)
    for i, line in enumerate(text.splitlines(), 1):
        for pattern in CONVERSATION_REFS:
            if re.search(pattern, line, re.I):
                errors.append(f"line {i}: refers to a conversation the reader cannot see: '{line.strip()[:80]}'")
                break
    for m in re.finditer(r"\b(TBD|TODO|FIXME)\b", narrative):
        line = narrative.count("\n", 0, m.start()) + 1
        errors.append(f"narrative contains '{m.group(1)}' (near narrative line {line}): decide it, mark it ASSUMED or "
                      "DELEGATED, or record it as an open question in the state")
    for name in sorted({f["name"] for f in st["features"] if f["status"] in L.OUT_OF_SCOPE}):
        if re.search(rf"\b{re.escape(name)}\b", narrative, re.I):
            warnings.append(f"narrative mentions deferred or rejected feature '{name}': make sure it is only named as excluded")
    if plan is None:
        errors.append(f"no {EXEC_FILE}: the handoff needs work packages")
    else:
        plan_errors, plan_warnings, _ = L.check_plan(plan, st)
        errors += [f"execution plan: {e}" for e in plan_errors]
        warnings += [f"execution plan: {w}" for w in plan_warnings]
    rd = L.readiness(st)
    if not rd["ready"]:
        warnings.append(f"forced handoff: readiness gate not passed ({len(rd['blockers'])} blocker(s)); "
                        "they are listed at the top of the plan as unresolved")
    return st, plan, text, errors, warnings, rd


def cmd_check(args):
    _, _, text, errors, warnings, _ = check(Path(args.dir))
    for e in errors:
        print(f"error: {e}")
    for w in warnings:
        print(f"warning: {w}")
    print(f"{len(text):,} characters. " + ("OK: handoff is complete" if not errors else "FAILED"))
    sys.exit(0 if not errors else 1)


def cmd_prompt(args):
    directory = Path(args.dir)
    st, plan, text, errors, warnings, rd = check(directory)
    if errors:
        for e in errors:
            print(f"error: {e}")
        sys.exit("Handoff is not complete; fix the errors above (unresolved planning questions are allowed, gaps in the document are not).")
    _, info = L.check_deps(plan)
    track = {"track1": "Track 1 commercial experiment", "track2": "Track 2 project", "undecided": "track undecided"}[st["project"]["track"]]
    forced = "" if rd["ready"] else (" **This is a forced handoff:** some planning questions were left open; "
                                     "they are listed at the top of the plan and must not be treated as decided.")
    values = {"TITLE": st["project"]["working_title"], "TRACK": track, "LAUNCH_COUNT": str(len(L.launch_features(st))),
              "TASK_COUNT": str(info["task_count"]), "WAVE_COUNT": str(len(info["waves"])),
              "PARALLEL_MIN": str(info["parallel_minutes"]), "SEQUENTIAL_MIN": str(info["sequential_minutes"]),
              "HUMAN_MIN": str(info["human_minutes"]), "FORCED_NOTE": forced,
              "PLAN": re.sub(r"<!-- /?AUTO:\w+ -->\n?", "", text).strip()}
    prompt = L.read_text(L.TEMPLATES / "execution-prompt.md")
    prompt = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], prompt)
    out = Path(args.out) if args.out else directory / PROMPT_FILE
    L.write_text(out, prompt)
    st["handoff"] = {"plan_path": str((directory / PLAN_FILE).as_posix()), "prompt_path": str(out.as_posix()),
                     "generated_at": L.now(), "forced": not rd["ready"]}
    st["project"]["status"] = "plan_generated"
    st["project"]["updated"] = L.now()
    st["history"].append({"at": L.now(), "type": "handoff",
                          "summary": "Execution prompt generated" + (" (forced, readiness not passed)" if not rd["ready"] else "")})
    L.save_json(directory / STATE_FILE, st)
    for w in warnings:
        print(f"warning: {w}")
    print(f"Wrote {out} ({len(prompt):,} characters). Paste its contents into a new coding session.")


def main():
    L.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("scaffold", cmd_scaffold), ("fields", cmd_fields), ("fill", cmd_fill), ("refresh", cmd_refresh),
                     ("check", cmd_check), ("prompt", cmd_prompt)):
        p = sub.add_parser(name)
        p.add_argument("--dir", default="planning")
        if name == "scaffold":
            p.add_argument("--force", action="store_true")
        if name == "prompt":
            p.add_argument("--out")
        if name == "fill":
            p.add_argument("--from", dest="source", required=True)
        p.set_defaults(fn=fn)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
