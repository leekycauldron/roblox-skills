#!/usr/bin/env python3
"""Project-state manager for roblox-game-planner.

  planner.py init     --dir planning --title "Color Tile Challenge" [--track track1] [--kind new_game]
  planner.py apply    --dir planning [--ops-file ops.json]     (ops as a JSON list on stdin otherwise)
  planner.py status   --dir planning [--full] [--json]
  planner.py ready    --dir planning [--json]                  exit 0 ready, 1 not ready
  planner.py scope    --dir planning [--json]
  planner.py check    --dir planning                           validate + regenerate the Markdown views
  planner.py snapshot --dir planning [--out file]              portable copy of the state
  planner.py resume   --dir planning [--from snapshot.md]      restore and print where planning stands

`apply` is all-or-nothing: if any op fails or the result breaks a rule, nothing is saved.
Ops (one JSON object each): brief, set, decide, change, confirm, defer, reject, ask, answer,
feature, add, note. See workflows/project-state-management.md.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import planner_lib as L  # noqa: E402

STATE_FILE = "project-state.json"
SETTABLE = ("project.working_title", "project.track", "project.kind", "project.status",
            "project.track2_authorization", "budgets.", "codebase.", "authorizations.", "facts.", "handoff.")


class OpError(Exception):
    pass


def hist(st, type_, summary, ref=None, frm=None, to=None, reason=None):
    entry = {"at": L.now(), "type": type_, "summary": summary}
    if ref:
        entry["ref"] = ref
    if frm is not None:
        entry["from"] = frm
    if to is not None:
        entry["to"] = to
    if reason:
        entry["reason"] = reason
    st["history"].append(entry)


def need(op, *keys):
    for k in keys:
        if op.get(k) in (None, ""):
            raise OpError(f"op '{op.get('op')}' needs '{k}'")


def op_brief(st, op):
    need(op, "key", "value")
    key = op["key"]
    if key not in L.BRIEF_KEYS:
        raise OpError(f"unknown brief key '{key}'. Keys: {', '.join(L.BRIEF_KEYS)}")
    old = st["brief"].get(key)
    new = {"value": op["value"], "status": op.get("status", "PROPOSED"), "updated": L.now()}
    if op.get("founder_said"):
        new["founder_said"] = op["founder_said"]
    st["brief"][key] = new
    if old and old.get("value") != new["value"]:
        hist(st, "change", f"brief.{key} changed", f"brief.{key}", old.get("value"), new["value"], op.get("reason"))
    elif old and old.get("status") != new["status"]:
        hist(st, "status", f"brief.{key} {old.get('status')} -> {new['status']}", f"brief.{key}")
    else:
        hist(st, "record", f"brief.{key} = {new['value']} [{new['status']}]", f"brief.{key}")
    return f"brief.{key} [{new['status']}]"


def op_set(st, op):
    need(op, "path")
    path = op["path"]
    if "value" not in op:
        raise OpError("op 'set' needs 'value'")
    if not any(path == p or (p.endswith(".") and path.startswith(p)) for p in SETTABLE):
        raise OpError(f"'{path}' is not settable; allowed: {', '.join(SETTABLE)}")
    parts = path.split(".")
    node = st
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    old = node.get(parts[-1])
    node[parts[-1]] = op["value"]
    if path == "project.track" and op["value"] == "track1" and st["budgets"].get("development", {}).get("elapsed_hours") is None:
        st["budgets"]["development"] = {"elapsed_hours": 5, "status": "ASSUMED",
                                        "note": "Aspirational Track 1 default, not a requirement"}
    hist(st, "change" if old not in (None, "") and old != op["value"] else "record",
         f"{path} = {op['value']}", path, old, op["value"], op.get("reason"))
    return f"{path} = {op['value']}"


def _new_item(st, coll, fields):
    item = {"id": L.next_id(st, coll)}
    item.update({k: v for k, v in fields.items() if v is not None})
    item["created"] = item["updated"] = L.now()
    st[coll].append(item)
    return item


def op_decide(st, op):
    need(op, "topic", "statement")
    item = _new_item(st, "decisions", {
        "topic": op["topic"], "statement": op["statement"], "status": op.get("status", "PROPOSED"),
        "founder_said": op.get("founder_said"), "rationale": op.get("rationale"),
        "delegate_to": op.get("delegate_to"), "conflicts_with": op.get("conflicts_with"),
        "condition": op.get("condition")})
    hist(st, "record", f"{item['id']} [{item['status']}] {item['statement']}", item["id"])
    msg = f"{item['id']} [{item['status']}] {item['topic']}"
    if op.get("answers"):
        coll, q = L.find_item(st, op["answers"])
        if coll != "questions":
            raise OpError(f"'answers' must be a question id, got {op['answers']}")
        q["status"] = "delegated" if item["status"] == "DELEGATED" else "answered"
        q["answer"] = item["statement"]
        q.setdefault("decision_ids", []).append(item["id"])
        q["updated"] = L.now()
        msg += f", closes {q['id']}"
    return msg


def op_change(st, op, forced_fields=None, verb="change"):
    need(op, "id")
    coll, item = L.find_item(st, op["id"])
    if not item:
        raise OpError(f"unknown id {op['id']}")
    fields = dict(op.get("fields") or {})
    for k in ("statement", "status", "priority", "founder_said", "name", "text", "mitigation", "severity",
              "agent_hours", "human_hours", "delegate_to", "specialists", "description", "note", "conflicts_with",
              "condition", "answer", "depends_on", "reuse", "rationale", "source", "decision"):
        if k in op:
            fields[k] = op[k]
    fields.update(forced_fields or {})
    fields.pop("id", None)
    fields.pop("created", None)
    if not fields:
        raise OpError(f"op '{verb}' on {op['id']} changes nothing")
    label = item.get("name") or item.get("statement") or item.get("text") or item.get("system") or item["id"]
    for k, v in fields.items():
        old = item.get(k)
        if old != v:
            hist(st, "change", f"{item['id']} ({label}): {k} changed", item["id"], old, v, op.get("reason"))
        item[k] = v
    item["updated"] = L.now()
    if coll == "decisions" and "statement" in fields:
        for q in st["questions"]:        # keep the recorded answer in step with the decision that gave it
            if item["id"] in q.get("decision_ids", []):
                q["answer"] = item["statement"]
                q["updated"] = L.now()
    return f"{item['id']} {verb}: {', '.join(fields)}"


def op_confirm(st, op):
    need(op, "id", "founder_said")
    return op_change(st, op, {"status": "CONFIRMED", "founder_said": op["founder_said"]}, "confirm")


def op_defer(st, op):
    need(op, "id")
    coll, item = L.find_item(st, op["id"])
    forced = {"status": "DEFERRED"}
    if coll == "features":
        forced["priority"] = op.get("priority") or ("P2" if item["priority"] in ("P0", "P1") else item["priority"])
    return op_change(st, op, forced, "defer")


def op_reject(st, op):
    need(op, "id")
    coll, item = L.find_item(st, op["id"])
    forced = {"status": "REJECTED"}
    if coll == "features" and item["priority"] in ("P0", "P1"):
        forced["priority"] = "P3"
    return op_change(st, op, forced, "reject")


def op_ask(st, op):
    need(op, "text")
    key = L.norm_text(op["text"])
    for q in st["questions"]:
        if L.norm_text(q["text"]) == key:
            answer = f"; answer: {q['answer']}" if q.get("answer") else ""
            return f"not added: already asked as {q['id']} ({q['status']}{answer})"
    item = _new_item(st, "questions", {"text": op["text"], "priority": op.get("priority", "B"), "status": "open"})
    hist(st, "question", f"{item['id']} opened: {item['text']}", item["id"])
    return f"{item['id']} open (priority {item['priority']})"


def op_answer(st, op):
    need(op, "id", "answer")
    coll, q = L.find_item(st, op["id"])
    if coll != "questions":
        raise OpError(f"{op['id']} is not a question")
    q["answer"] = op["answer"]
    q["status"] = op.get("status", "answered")
    q["updated"] = L.now()
    hist(st, "answer", f"{q['id']} {q['status']}: {q['answer']}", q["id"])
    return f"{q['id']} {q['status']}"


def op_feature(st, op):
    need(op, "name", "priority")
    item = _new_item(st, "features", {
        "name": op["name"], "description": op.get("description"), "priority": op["priority"],
        "status": op.get("status", "PROPOSED"), "founder_said": op.get("founder_said"),
        "specialists": op.get("specialists"), "agent_hours": op.get("agent_hours"),
        "human_hours": op.get("human_hours"), "depends_on": op.get("depends_on"),
        "reuse": op.get("reuse"), "note": op.get("note"), "condition": op.get("condition")})
    hist(st, "record", f"{item['id']} feature {item['name']} [{item['priority']}/{item['status']}]", item["id"])
    return f"{item['id']} {item['name']} [{item['priority']}/{item['status']}]"


def op_add(st, op):
    need(op, "to", "item")
    coll = op["to"]
    if coll not in ("risks", "reuse", "competitors", "research", "dependencies"):
        raise OpError("op 'add' takes to = risks | reuse | competitors | research | dependencies")
    fields = dict(op["item"])
    if coll == "risks":
        fields.setdefault("status", "open")
    item = _new_item(st, coll, fields)
    label = item.get("text") or item.get("system") or item.get("name") or item.get("finding") or ""
    hist(st, "record", f"{item['id']} {coll[:-1] if coll.endswith('s') else coll}: {label}", item["id"])
    return f"{item['id']} added to {coll}"


def op_note(st, op):
    need(op, "summary")
    hist(st, "note", op["summary"])
    return "noted"


OPS = {"brief": op_brief, "set": op_set, "decide": op_decide, "change": op_change, "confirm": op_confirm,
       "defer": op_defer, "reject": op_reject, "ask": op_ask, "answer": op_answer, "feature": op_feature,
       "add": op_add, "note": op_note}


def apply_ops(st: dict, ops: list):
    """Apply ops to a copy. Returns (new_state, messages). Raises OpError; the input is never modified."""
    new = copy.deepcopy(st)
    messages = []
    if not isinstance(ops, list):
        raise OpError("ops must be a JSON list")
    for i, op in enumerate(ops):
        if not isinstance(op, dict) or op.get("op") not in OPS:
            raise OpError(f"op #{i + 1}: unknown op {op.get('op') if isinstance(op, dict) else op!r}; "
                          f"known: {', '.join(OPS)}")
        try:
            messages.append(OPS[op["op"]](new, op))
        except OpError as e:
            raise OpError(f"op #{i + 1} ({op['op']}): {e}") from None
    if new["project"]["status"] == "intake" and ops:
        new["project"]["status"] = "planning"
    new["project"]["updated"] = L.now()
    errors, _ = L.check_state(new)
    if errors:
        raise OpError("result breaks state rules, nothing saved:\n  - " + "\n  - ".join(errors))
    return new, messages


# ---------------------------------------------------------------- views

def _tag(item):
    return f"[{item.get('status', '?')}]"


def render_decisions(st) -> str:
    lines = [f"# Decisions: {st['project']['working_title']}", "",
             "Generated from project-state.json by planner.py. Do not edit; change the state instead.", ""]
    if st["brief"]:
        lines += ["## Brief", "", "| Field | Value | Status |", "|---|---|---|"]
        for key in L.BRIEF_KEYS:
            if key in st["brief"]:
                f = st["brief"][key]
                lines.append(f"| {key} | {f['value'].replace('|', '/')} | {f['status']} |")
        lines.append("")
    for status in ("CONFIRMED", "ASSUMED", "DELEGATED", "PROPOSED", "UNRESOLVED"):
        group = [d for d in st["decisions"] if d["status"] == status]
        if not group:
            continue
        lines += [f"## {status.capitalize()}", ""]
        for d in group:
            extra = f" -> {d['delegate_to']}" if d.get("delegate_to") else ""
            said = f' (founder: "{d["founder_said"]}")' if d.get("founder_said") else ""
            lines.append(f"- **{d['id']}** ({d['topic']}){extra}: {d['statement']}{said}")
        lines.append("")
    changes = [h for h in st["history"] if h["type"] == "change"]
    if changes:
        lines += ["## What changed", ""]
        for h in changes[-40:]:
            reason = f" Reason: {h['reason']}" if h.get("reason") else ""
            lines.append(f"- {h['at']} {h['summary']}: `{h.get('from')}` -> `{h.get('to')}`.{reason}")
        lines.append("")
    return "\n".join(lines)


def render_questions(st) -> str:
    lines = [f"# Open questions: {st['project']['working_title']}", "",
             "Generated from project-state.json by planner.py.", ""]
    opens = sorted((q for q in st["questions"] if q["status"] == "open"),
                   key=lambda q: (L.PRIORITY_ORDER.get(q["priority"], 1), q["id"]))
    lines += ["## Open", ""] + ([f"- **{q['id']}** (priority {q['priority']}): {q['text']}" for q in opens] or ["None."])
    closed = [q for q in st["questions"] if q["status"] != "open"]
    lines += ["", "## Already answered (do not ask again)", ""]
    lines += [f"- **{q['id']}** {q['text']} -> {q.get('answer') or q['status']} [{q['status']}]" for q in closed] or ["None."]
    return "\n".join(lines)


def render_deferred(st) -> str:
    lines = [f"# Deferred and rejected: {st['project']['working_title']}", "",
             "Generated from project-state.json by planner.py. Nothing here is in launch scope.", ""]
    for status, title in (("DEFERRED", "Deferred (possible later)"), ("REJECTED", "Rejected (do not build)")):
        lines += [f"## {title}", ""]
        rows = [f"- **{f['id']}** {f['name']} [{f['priority']}]" + (f": {f['note']}" if f.get("note") else "")
                for f in st["features"] if f["status"] == status]
        rows += [f"- **{d['id']}** ({d['topic']}) {d['statement']}" for d in st["decisions"] if d["status"] == status]
        lines += rows or ["None."]
        lines.append("")
    later = [f for f in st["features"] if f["priority"] in ("P2", "P3") and f["status"] not in L.OUT_OF_SCOPE]
    if later:
        lines += ["## Post-validation backlog (P2/P3)", ""] + [f"- **{f['id']}** {f['name']} [{f['priority']}]" for f in later]
    return "\n".join(lines)


def render_views(directory: Path, st: dict) -> None:
    L.write_text(directory / "decisions.md", render_decisions(st))
    L.write_text(directory / "open-questions.md", render_questions(st))
    L.write_text(directory / "deferred-ideas.md", render_deferred(st))


def status_text(st: dict, full: bool = False) -> str:
    p = st["project"]
    sc = L.scope(st)
    rd = L.readiness(st)
    counts = {}
    for d in st["decisions"]:
        counts[d["status"]] = counts.get(d["status"], 0) + 1
    lines = [f"{p['working_title']} ({p['id']}) | {p['track']} | {p['kind']} | status: {p['status']}"]
    settled = [k for k in L.BRIEF_KEYS if st["brief"].get(k, {}).get("status") in L.SETTLED]
    lines.append(f"brief: {len(settled)}/{len(L.BRIEF_KEYS)} settled; decisions: "
                 + (", ".join(f"{v} {k}" for k, v in sorted(counts.items())) or "none"))
    budget = sc["budget_elapsed_hours"]
    lines.append(f"scope: {sc['launch_count']} P0 feature(s), {sc['agent_hours']} agent h + {sc['human_hours']} human h, "
                 f"about {sc['elapsed_low']}-{sc['elapsed_high']} h elapsed vs budget "
                 f"{budget if budget is not None else 'unset'} h ({sc['verdict']})")
    opens = [q for q in st["questions"] if q["status"] == "open"]
    lines.append(f"open questions: {len(opens)} ({sum(1 for q in opens if q['priority'] == 'A')} priority A)")
    lines.append("readiness: " + ("READY" if rd["ready"] else f"NOT READY ({len(rd['blockers'])} blocker(s))"))
    if rd["next_question"]:
        lines.append(f"next: {rd['next_question']}")
    if not full:
        return "\n".join(lines)
    lines += ["", "BRIEF"]
    for key in L.BRIEF_KEYS:
        f = st["brief"].get(key)
        lines.append(f"  {key}: " + (f"{f['value']} {_tag(f)}" if f else "(not set)"))
    for title, coll, fmt in (
        ("FEATURES", "features", lambda f: f"{f['id']} [{f['priority']}/{f['status']}] {f['name']}"
            + (f" ({f.get('agent_hours')}h agent)" if f.get("agent_hours") is not None else "")),
        ("DECISIONS", "decisions", lambda d: f"{d['id']} [{d['status']}] ({d['topic']}) {d['statement']}"),
        ("QUESTIONS", "questions", lambda q: f"{q['id']} [{q['status']}/{q['priority']}] {q['text']}"
            + (f" -> {q['answer']}" if q.get("answer") else "")),
        ("RISKS", "risks", lambda r: f"{r['id']} [{r['severity']}/{r.get('status', 'open')}] {r['text']}"
            + (f" | mitigation: {r['mitigation']}" if r.get("mitigation") else "")),
        ("REUSE", "reuse", lambda r: f"{r['id']} [{r['decision']}] {r['system']}" + (f" ({r['source']})" if r.get("source") else "")),
        ("RESEARCH", "research", lambda r: f"{r['id']} [{r['evidence']}] {r['finding']}"),
    ):
        if st.get(coll):
            lines += ["", title] + ["  " + fmt(i) for i in st[coll]]
    if rd["blockers"]:
        lines += ["", "BLOCKERS"] + ["  - " + b for b in rd["blockers"]]
    if rd["warnings"]:
        lines += ["", "WARNINGS"] + ["  - " + w for w in rd["warnings"]]
    return "\n".join(lines)


# ---------------------------------------------------------------- commands

def state_path(args) -> Path:
    return Path(args.dir) / STATE_FILE


def load_state(args) -> dict:
    path = state_path(args)
    if not path.exists():
        sys.exit(f"No state at {path}. Start one with: planner.py init --dir {args.dir} --title \"...\"")
    return L.load_json(path)


def cmd_init(args):
    path = state_path(args)
    if path.exists() and not args.force:
        sys.exit(f"{path} already exists. Use resume to continue it, or --force to overwrite.")
    st = L.load_json(L.TEMPLATES / "project-state.json")
    slug = args.id or re.sub(r"[^a-z0-9]+", "-", args.title.lower()).strip("-") or "new-game"
    st["project"].update({"id": slug, "working_title": args.title, "track": args.track, "kind": args.kind,
                          "created": L.now(), "updated": L.now()})
    if args.track == "track1":
        st["budgets"]["development"] = {"elapsed_hours": 5, "status": "ASSUMED",
                                        "note": "Aspirational Track 1 default, not a requirement"}
    hist(st, "record", f"Planning started: {args.title} ({args.track}, {args.kind})")
    errors, _ = L.check_state(st)
    if errors:
        sys.exit("\n".join(errors))
    L.save_json(path, st)
    render_views(Path(args.dir), st)
    print(f"Created {path}\n{status_text(st)}")


def cmd_apply(args):
    st = load_state(args)
    raw = L.read_text(args.ops_file) if args.ops_file else sys.stdin.buffer.read().decode("utf-8-sig")
    try:
        ops = json.loads(raw)
    except json.JSONDecodeError as e:
        sys.exit(f"ops are not valid JSON: {e}")
    if isinstance(ops, dict):
        ops = [ops]
    try:
        new, messages = apply_ops(st, ops)
    except OpError as e:
        sys.exit(f"REJECTED: {e}")
    L.save_json(state_path(args), new)
    render_views(Path(args.dir), new)
    print("\n".join(messages))
    _, warnings = L.check_state(new)
    for w in warnings:
        print(f"warning: {w}")
    rd = L.readiness(new)
    print("readiness: " + ("READY" if rd["ready"] else f"not ready ({len(rd['blockers'])} blocker(s))"))
    if rd["next_question"]:
        print(f"next: {rd['next_question']}")


def cmd_status(args):
    st = load_state(args)
    if args.json:
        print(json.dumps({"project": st["project"], "scope": L.scope(st), "readiness": L.readiness(st)}, indent=2))
    else:
        print(status_text(st, args.full))


def cmd_ready(args):
    st = load_state(args)
    rd = L.readiness(st)
    if args.json:
        print(json.dumps(rd, indent=2))
    else:
        print("READY: planning is sufficient for implementation." if rd["ready"] else "NOT READY")
        for title, key in (("Blockers", "blockers"), ("Warnings", "warnings"),
                           ("Delegated to execution", "delegated"),
                           ("Still open, not blocking (ask the founder at handoff if only they can answer)", "open_nonblocking")):
            if rd[key]:
                print(f"\n{title}:")
                for line in rd[key]:
                    print(f"  - {line}")
        if rd["next_question"]:
            print(f"\nnext: {rd['next_question']}")
    sys.exit(0 if rd["ready"] else 1)


def cmd_scope(args):
    st = load_state(args)
    sc = L.scope(st)
    if args.json:
        print(json.dumps(sc, indent=2))
        return
    print(f"Launch scope (P0): {sc['launch_count']} feature(s)")
    for prio in ("P0", "P1", "P2", "P3"):
        if prio in sc["by_priority"]:
            b = sc["by_priority"][prio]
            print(f"  {prio}: {b['count']} feature(s), {b['agent_hours']:g} agent h, {b['human_hours']:g} human h")
    print(f"Agent execution: {sc['agent_hours']} h | human intervention: {sc['human_hours']} h | "
          f"elapsed: {sc['elapsed_low']}-{sc['elapsed_high']} h ({sc['lanes_assumed']} parallel lane(s) assumed)")
    budget = sc["budget_elapsed_hours"]
    print(f"Budget: {budget if budget is not None else 'unset'} h elapsed -> {sc['verdict'].upper()}")
    if sc["unestimated"]:
        print("No estimate: " + ", ".join(sc["unestimated"]))
    if sc["verdict"] in ("over", "at_risk"):
        print("Largest launch features (cut or defer candidates):")
        for c in sc["cut_candidates"]:
            print(f"  {c['id']} {c['name']}: {c['hours']:g} h [{c['status']}]")
    print(f"({sc['method']})")


def cmd_check(args):
    st = load_state(args)
    errors, warnings = L.check_state(st)
    for e in errors:
        print(f"error: {e}")
    for w in warnings:
        print(f"warning: {w}")
    if errors:
        sys.exit(1)
    render_views(Path(args.dir), st)
    print(f"OK: state valid, views regenerated in {args.dir}")


def cmd_snapshot(args):
    st = load_state(args)
    text = (f"# Planning snapshot: {st['project']['working_title']} ({L.now()})\n\n"
            "Restore with `planner.py resume --dir planning --from <this file>`, or paste into a planning "
            "session and say \"resume from this snapshot\".\n\n```json\n"
            + json.dumps(st, ensure_ascii=False, separators=(",", ":")) + "\n```\n")
    if args.out:
        L.write_text(args.out, text)
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_resume(args):
    path = state_path(args)
    if args.source:
        raw = L.read_text(args.source)
        m = re.search(r"```json\s*(\{.*?\})\s*```", raw, re.S)
        try:
            st = json.loads(m.group(1) if m else raw)
        except json.JSONDecodeError as e:
            sys.exit(f"Could not read a state from {args.source}: {e}")
        errors, _ = L.check_state(st)
        if errors:
            sys.exit("Snapshot is not a valid state:\n  - " + "\n  - ".join(errors))
        if path.exists() and not args.force:
            sys.exit(f"{path} already exists; pass --force to replace it with the snapshot.")
        hist(st, "note", f"Resumed from snapshot {Path(args.source).name}")
        L.save_json(path, st)
    st = load_state(args)
    errors, warnings = L.check_state(st)
    if errors:
        sys.exit("State is invalid:\n  - " + "\n  - ".join(errors))
    render_views(Path(args.dir), st)
    print(status_text(st, full=True))
    last = [h for h in st["history"] if h["type"] != "note"][-5:]
    if last:
        print("\nLAST CHANGES")
        for h in last:
            print(f"  {h['at']} {h['summary']}")


def main():
    L.utf8_stdio()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.add_argument("--dir", default="planning", help="planning directory (default: planning)")
        p.set_defaults(fn=fn)
        return p

    p = add("init", cmd_init)
    p.add_argument("--title", required=True)
    p.add_argument("--id")
    p.add_argument("--track", choices=["track1", "track2", "undecided"], default="undecided")
    p.add_argument("--kind", choices=["new_game", "live_update"], default="new_game")
    p.add_argument("--force", action="store_true")
    p = add("apply", cmd_apply)
    p.add_argument("--ops-file")
    p = add("status", cmd_status)
    p.add_argument("--full", action="store_true")
    p.add_argument("--json", action="store_true")
    p = add("ready", cmd_ready)
    p.add_argument("--json", action="store_true")
    p = add("scope", cmd_scope)
    p.add_argument("--json", action="store_true")
    add("check", cmd_check)
    p = add("snapshot", cmd_snapshot)
    p.add_argument("--out")
    p = add("resume", cmd_resume)
    p.add_argument("--from", dest="source")
    p.add_argument("--force", action="store_true")
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
