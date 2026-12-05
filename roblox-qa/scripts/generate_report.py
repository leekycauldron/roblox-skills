#!/usr/bin/env python3
"""Build the QA report and release recommendation from roblox-qa output files.

    python scripts/generate_report.py --qa-dir <project>/qa [--baseline <old results.json>]
                                      [--gate <release_gate.json>] [--bugs]

Reads from <qa-dir>/out: results_*.json (test runs), static_analysis.json, remote_audit.json,
ui_audit.json, static_tools.json. Reads <qa-dir>/triage.json and <qa-dir>/game_profile.json
when present. Writes <qa-dir>/out/qa_report.md and qa_report.json, and with --bugs one
draft bug report per confirmed finding under <qa-dir>/bugs/.

Every number in the report is counted from those files. Nothing is estimated.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

SEVERITIES = ["P0", "P1", "P2", "P3", "P4"]
EXECUTED = {"passed", "failed", "error", "timeout", "xfail", "xpass"}

# Gate areas -> test suites that provide runtime evidence for them.
DEFAULT_GATE = {
    "areas": {
        "core_gameplay": {"suites": ["lifecycle", "respawn"], "required": True},
        "runtime_errors": {"suites": ["lifecycle"], "required": True},
        "security": {"artifact": "remote_audit.json", "required": True},
        "multiplayer": {"suites": ["multiplayer"], "required": "if_multiplayer"},
        "persistence": {"suites": ["datastore"], "required": "if_persistence"},
        "monetization": {"suites": ["purchases"], "required": "if_monetization"},
        "economy": {"suites": ["economy"], "required": False},
        "state_machines": {"suites": ["state"], "required": False},
        "memory": {"suites": ["memory"], "required": False},
        "mobile_ui": {"artifact": "ui_audit.json", "required": True},
        "static_analysis": {"artifact": "static_analysis.json", "required": True},
        "regression": {"project_suites": True, "required": False},
    },
    "block_on": ["P0", "P1"],
    "conditional_on": ["P2"],
    "max_unexplained_failures": 0,
}

BUILTIN_SUITES = {"lifecycle", "respawn", "remotes", "datastore", "purchases", "economy", "multiplayer", "physics", "state", "memory"}


def load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def finding_key(f: dict) -> str:
    """Stable identity across runs: system + title with volatile numbers removed."""
    title = f.get("title", "")
    # One script error seen by several tests (startup, late join, simultaneous join) is one bug.
    m = re.match(r"^(?:Client )?[Ss]cript error[^:]*: (.*)$", title)
    if m:
        return "script-error|" + re.sub(r"\d+", "#", m.group(1))
    return (f.get("system") or "") + "|" + re.sub(r"\d+", "#", title)


def bug_id(key: str) -> str:
    return "BUG-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:6].upper()


def apply_triage(findings: list[dict], triage: list[dict]) -> None:
    for f in findings:
        f["severity"] = f.get("severityHint") or "P3"
        f["status"] = "open"
        for rule in triage or []:
            if rule.get("match") and rule["match"].lower() in f.get("title", "").lower():
                f["severity"] = rule.get("severity", f["severity"])
                f["status"] = rule.get("status", f["status"])
                f["triageNote"] = rule.get("note")
                f["triaged"] = True


def collect(qa_dir: Path, triage, only_runs: list[str] | None):
    out = qa_dir / "out"
    runs = []
    for path in sorted(out.glob("results_*.json")):
        data = load(path)
        if not data or "tests" not in data:
            continue
        if only_runs and not any(r in path.name for r in only_runs):
            continue
        data["_file"] = path.name
        runs.append(data)
    tests: dict[str, dict] = {}
    findings: dict[str, dict] = {}
    limitations: list[str] = []
    for run in runs:  # later runs replace earlier results for the same test id
        for t in run["tests"]:
            t = dict(t)
            t["run"] = run["run"].get("id")
            t["verification"] = t.get("verification") or run["run"].get("verification")
            tests[t["id"]] = t
        for lim in run.get("limitations") or []:
            if lim not in limitations:
                limitations.append(lim)
    live_ids = {(t["run"], fid) for t in tests.values() for fid in t.get("findings") or []}
    for run in runs:
        for f in run.get("findings") or []:
            if (run["run"].get("id"), f.get("id")) not in live_ids:
                continue  # superseded by a later run of the same test
            key = finding_key(f)
            cur = findings.get(key)
            if cur is None:
                f = dict(f)
                f["key"] = key
                f["bugId"] = bug_id(key)
                f["occurrences"] = 1
                f["tests"] = [f.get("test")]
                f["run"] = run["run"].get("id")
                findings[key] = f
            else:
                cur["occurrences"] += 1
                if f.get("test") not in cur["tests"]:
                    cur["tests"].append(f.get("test"))
                rank = {"confirmed": 0, "suspected": 1, "info": 2}
                if rank.get(f.get("confidence"), 3) < rank.get(cur.get("confidence"), 3):
                    cur["confidence"] = f["confidence"]
    flist = list(findings.values())
    apply_triage(flist, triage)
    return runs, tests, flist, limitations


def decide(gate: dict, tests: dict, findings: list[dict], artifacts: dict, profile: dict | None, runs: list[dict]):
    reasons, missing = [], []
    by_suite: dict[str, dict] = {}
    for t in tests.values():
        s = by_suite.setdefault(t["suite"], {"executed": 0, "blocked": 0, "skipped": 0})
        if t["status"] in EXECUTED:
            s["executed"] += 1
        elif t["status"] == "blocked":
            s["blocked"] += 1
        else:
            s["skipped"] += 1
    systems = ((profile or {}).get("systems") or {})
    max_players = ((profile or {}).get("server") or {}).get("maxPlayers", 2)
    multi = any((r["run"].get("playersAtEnd") or 0) >= 2 or (r["run"].get("playersRequested") or 0) >= 2 for r in runs)

    def needed(spec) -> bool:
        req = spec.get("required")
        if req == "if_multiplayer":
            return max_players > 1
        if req == "if_persistence":
            return bool(systems.get("persistence", {}).get("present", True))
        if req == "if_monetization":
            return bool(systems.get("monetization", {}).get("present", True))
        return bool(req)

    coverage = {}
    for area, spec in gate["areas"].items():
        if "artifact" in spec:
            covered = artifacts.get(spec["artifact"]) is not None and not (artifacts[spec["artifact"]] or {}).get("blocked")
            detail = spec["artifact"] + (" present" if covered else " missing or blocked")
        elif spec.get("project_suites"):
            n = sum(v["executed"] for k, v in by_suite.items() if k not in BUILTIN_SUITES)
            covered, detail = n > 0, f"{n} project regression tests executed"
        else:
            n = sum(by_suite.get(s, {}).get("executed", 0) for s in spec["suites"])
            b = sum(by_suite.get(s, {}).get("blocked", 0) for s in spec["suites"])
            covered, detail = n > 0, f"{n} tests executed, {b} blocked"
            if area == "multiplayer" and covered and not multi:
                covered, detail = False, "no run had 2 or more clients"
        coverage[area] = {"covered": covered, "required": needed(spec), "detail": detail}
        if needed(spec) and not covered:
            missing.append(f"{area}: {detail}")

    open_confirmed = [f for f in findings if f["confidence"] == "confirmed" and f["status"] == "open"]
    waived = [f for f in findings if f["status"] == "waived"]
    blockers = sorted([f for f in open_confirmed if f["severity"] in gate["block_on"]], key=lambda f: (f["severity"], f["title"]))
    conditional = [f for f in open_confirmed if f["severity"] in gate["conditional_on"]]
    suspected_high = [f for f in findings if f["confidence"] == "suspected" and f["status"] == "open" and f["severity"] in ("P0", "P1")]
    unexplained = [t for t in tests.values() if t["status"] in ("failed", "error", "timeout", "xpass") and not t.get("findings")]

    if blockers:
        status = "BLOCKED"
        p0 = [f for f in blockers if f["severity"] == "P0"]
        if p0:
            reasons.append(f"{len(p0)} unresolved confirmed P0 defect(s)")
        p1 = [f for f in blockers if f["severity"] == "P1"]
        if p1:
            reasons.append(f"{len(p1)} unresolved confirmed P1 defect(s) pending explicit review")
    elif not tests:
        status = "INSUFFICIENT TEST COVERAGE"
        reasons.append("no test run results found; static inspection alone cannot support a release decision")
    elif missing:
        status = "INSUFFICIENT TEST COVERAGE"
        reasons.append("required areas without runtime evidence: " + "; ".join(missing))
    elif conditional or suspected_high or len(unexplained) > gate["max_unexplained_failures"] or waived:
        status = "CONDITIONAL PASS"
        if conditional:
            reasons.append(f"{len(conditional)} open confirmed P2 defect(s) to evaluate for gameplay and business impact")
        if suspected_high:
            reasons.append(f"{len(suspected_high)} suspected P0/P1 finding(s) not yet confirmed or dismissed")
        if unexplained:
            reasons.append(f"{len(unexplained)} failing test(s) without a triaged cause")
        if waived:
            reasons.append(f"{len(waived)} finding(s) waived by review")
    else:
        status = "PASS"
        reasons.append("no open confirmed P0-P2 defects and every required area has runtime evidence")
    if blockers and missing:
        reasons.append("also missing coverage: " + "; ".join(missing))
    return status, reasons, coverage, blockers, unexplained


def severity_counts(findings, confidence):
    c = {s: 0 for s in SEVERITIES}
    for f in findings:
        if f["confidence"] == confidence and f["status"] == "open":
            c[f["severity"]] = c.get(f["severity"], 0) + 1
    return c


def short(v, limit=700) -> str:
    s = json.dumps(v, ensure_ascii=False, indent=2) if not isinstance(v, str) else v
    return s if len(s) <= limit else s[:limit] + "\n... (truncated; full evidence in the results file)"


def compare(baseline: dict, tests: dict, findings: list[dict]):
    old_tests = {t["id"]: t["status"] for t in baseline.get("tests", [])}
    old_keys = {finding_key(f) for f in baseline.get("findings", []) if f.get("confidence") == "confirmed"}
    new_keys = {f["key"] for f in findings if f["confidence"] == "confirmed"}
    changed = []
    for tid, t in sorted(tests.items()):
        if tid in old_tests and old_tests[tid] != t["status"]:
            changed.append((tid, old_tests[tid], t["status"]))
    return {
        "statusChanges": changed,
        "resolved": sorted(old_keys - new_keys),
        "new": sorted(new_keys - old_keys),
        "persisting": sorted(old_keys & new_keys),
        "testsOnlyInBaseline": sorted(set(old_tests) - set(tests)),
    }


def write_bug(bugs_dir: Path, f: dict, env: str) -> Path:
    bug = {
        "schema": "roblox-qa/bug-report@1",
        "id": f["bugId"],
        "title": f["title"],
        "severity": f["severity"],
        "severityTriaged": bool(f.get("triaged")),
        "affectedSystem": f.get("system"),
        "environment": env,
        "preconditions": "TODO: state the setup the reproduction needs (players, balances, round state)",
        "reproductionSteps": [f"Run test {t} (shared.RobloxQA.run{{ tests = {{ \"{t}\" }} }})" for t in f["tests"] if t],
        "expectedBehaviour": "TODO",
        "actualBehaviour": f["title"],
        "evidence": f.get("evidence"),
        "files": f.get("files") or [],
        "rootCause": {"status": "unconfirmed", "description": "TODO: confirm in the source before fixing"},
        "recommendedFix": f.get("recommendation"),
        "regressionTest": {"exists": True, "tests": [t for t in f["tests"] if t]},
        "verificationStatus": "reproduced-by-automated-test",
        "reproductionConfidence": "high" if f["confidence"] == "confirmed" else "medium",
        "expectedFrequency": "TODO", "affectedPlayers": "TODO", "businessImpact": "TODO",
        "blocksRelease": f["severity"] in ("P0", "P1"),
    }
    bugs_dir.mkdir(parents=True, exist_ok=True)
    path = bugs_dir / f"{f['bugId']}.json"
    if not path.exists():  # never overwrite a report someone has completed
        path.write_text(json.dumps(bug, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--qa-dir", default="qa")
    ap.add_argument("--runs", nargs="*", help="only include result files whose name contains one of these")
    ap.add_argument("--baseline", help="an earlier results_*.json to compare against")
    ap.add_argument("--gate", help="release gate configuration (schemas/release_gate.json)")
    ap.add_argument("--bugs", action="store_true", help="write draft bug reports for confirmed findings")
    ap.add_argument("--title", default="QA report")
    args = ap.parse_args()

    qa_dir = Path(args.qa_dir)
    out = qa_dir / "out"
    gate = json.loads(json.dumps(DEFAULT_GATE))
    if args.gate:
        custom = load(Path(args.gate)) or {}
        gate["areas"].update(custom.get("areas", {}))
        for k in ("block_on", "conditional_on", "max_unexplained_failures"):
            if k in custom:
                gate[k] = custom[k]
    triage = load(qa_dir / "triage.json") or []
    profile = load(qa_dir / "game_profile.json") or load(out / "profile_draft.json")
    draft = load(out / "profile_draft.json")
    if profile is not None and draft and "systems" not in profile:
        profile = {**draft, **profile}
    artifacts = {n: load(out / n) for n in ("static_analysis.json", "remote_audit.json", "ui_audit.json", "static_tools.json")}

    runs, tests, findings, limitations = collect(qa_dir, triage, args.runs)
    status, reasons, coverage, blockers, unexplained = decide(gate, tests, findings, artifacts, profile, runs)

    counts = {}
    for t in tests.values():
        counts[t["status"]] = counts.get(t["status"], 0) + 1
    executed = sum(v for k, v in counts.items() if k in EXECUTED)
    confirmed = sorted([f for f in findings if f["confidence"] == "confirmed"], key=lambda f: (f["severity"], f["title"]))
    suspected = sorted([f for f in findings if f["confidence"] == "suspected"], key=lambda f: (f["severity"], f["title"]))
    info = [f for f in findings if f["confidence"] == "info"]
    sev = severity_counts(findings, "confirmed")
    env = "; ".join(sorted({f"{r['run'].get('environment')} ({r['run'].get('verification')})" for r in runs})) or "no runtime run"
    place = runs[-1]["run"].get("place", {}) if runs else (profile or {}).get("place", {})

    L: list[str] = []
    L.append(f"# {args.title}")
    L.append("")
    L.append(f"Generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} from files in `{out.as_posix()}`.")
    L.append("")
    L.append("```")
    L.append(f"RELEASE STATUS: {status}")
    L.append("")
    L.append(f"Tests executed: {executed}")
    L.append(f"Passed: {counts.get('passed', 0)}")
    L.append(f"Failed: {counts.get('failed', 0) + counts.get('error', 0) + counts.get('timeout', 0) + counts.get('xpass', 0)}")
    L.append(f"Skipped: {counts.get('skipped', 0)}   Blocked: {counts.get('blocked', 0)}   Expected failures: {counts.get('xfail', 0)}")
    L.append("")
    L.append("Confirmed open defects: " + "  ".join(f"{s}: {sev[s]}" for s in SEVERITIES))
    L.append("```")
    L.append("")
    L.append("## Executive summary")
    L.append("")
    for r in reasons:
        L.append(f"- {r}")
    if blockers:
        L.append(f"- Primary blocker: **{blockers[0]['title']}** ({blockers[0]['bugId']}, {blockers[0]['severity']})")
    L.append("- A passing suite shows the tested behaviours work; it does not show the game is free of bugs.")
    L.append("")
    L.append("## Test environment")
    L.append("")
    L.append(f"- Place: {place.get('name')} (PlaceId {place.get('placeId')}, version {place.get('version')})")
    L.append(f"- Environment: {env}")
    for r in runs:
        ru = r["run"]
        inst = ru.get("instrumentation", {})
        L.append(f"- Run `{ru.get('id')}`: {ru.get('playersAtEnd')} clients at end, seed {ru.get('seed')}, {ru.get('durationSec')}s, "
                 f"DataStore mock {'on' if inst.get('datastoreMock') else 'off'}, Marketplace mock {'on' if inst.get('marketplaceMock') else 'off'}"
                 + (f", network {ru['network']}" if ru.get("network") else ""))
    L.append("")
    L.append("## Coverage by release-gate area")
    L.append("")
    L.append("| Area | Required | Runtime evidence | Detail |")
    L.append("|---|---|---|---|")
    for area, c in coverage.items():
        L.append(f"| {area} | {'yes' if c['required'] else 'no'} | {'yes' if c['covered'] else '**no**'} | {c['detail']} |")
    L.append("")
    L.append("## Confirmed defects")
    L.append("")
    if not confirmed:
        L.append("None confirmed by the tests that ran.")
    for f in confirmed:
        L.append(f"### {f['bugId']} [{f['severity']}{'' if f.get('triaged') else ' (tool hint, not triaged)'}] {f['title']}")
        L.append("")
        L.append(f"- System: {f.get('system')}  |  Status: {f['status']}  |  Verification: {f.get('verification')}")
        L.append(f"- Reproduced by: {', '.join(t for t in f['tests'] if t)}")
        if f.get("recommendation"):
            L.append(f"- Recommended fix: {f['recommendation']}")
        if f.get("triageNote"):
            L.append(f"- Triage note: {f['triageNote']}")
        L.append("")
        L.append("```json")
        L.append(short(f.get("evidence")))
        L.append("```")
        L.append("")
    L.append("## Suspected defects (need confirmation)")
    L.append("")
    if not suspected:
        L.append("None.")
    for f in suspected:
        L.append(f"- **[{f['severity']}] {f['title']}** ({', '.join(t for t in f['tests'] if t)}). {f.get('recommendation') or ''}")
    L.append("")
    if info:
        L.append("## Observations")
        L.append("")
        for f in info:
            L.append(f"- {f['title']} ({', '.join(t for t in f['tests'] if t)})")
        L.append("")
    L.append("## Recommended fix order")
    L.append("")
    order = [f for f in confirmed if f["status"] == "open"]
    if not order:
        L.append("Nothing to fix from confirmed findings.")
    for i, f in enumerate(order, 1):
        L.append(f"{i}. {f['bugId']} [{f['severity']}] {f['title']}")
    L.append("")
    L.append("## Tests")
    L.append("")
    L.append("| Test | Status | Seconds | Note |")
    L.append("|---|---|---|---|")
    for tid in sorted(tests):
        t = tests[tid]
        note = (t.get("message") or "").replace("|", "/").replace("\n", " ")[:140]
        L.append(f"| {tid} | {t['status']} | {t.get('durationSec', '')} | {note} |")
    L.append("")
    if unexplained:
        L.append("Failing tests with no finding attached (investigate before release): " + ", ".join(t["id"] for t in unexplained))
        L.append("")
    L.append("## Static inspection (not executed)")
    L.append("")
    sa = artifacts["static_analysis.json"]
    if sa:
        c = sa.get("counts", {})
        L.append(f"- Heuristic analysis of {sa.get('scriptsAnalyzed')} scripts: {c.get('defect', 0)} defects, {c.get('risk', 0)} risks, {c.get('style', 0)} style notes.")
        for f in [x for x in sa.get("findings", []) if x.get("class") == "defect"][:15]:
            L.append(f"  - [defect {f.get('rule')}] {f.get('script')}:{f.get('line')} {f.get('detail')}")
    else:
        L.append("- Static analysis was not run.")
    ra = artifacts["remote_audit.json"]
    if ra:
        L.append(f"- Remote audit: {len(ra.get('remotes', []))} remotes, {len(ra.get('findings', []))} static risk findings.")
    ui = artifacts["ui_audit.json"]
    if ui:
        if ui.get("blocked"):
            L.append(f"- UI audit blocked: {ui['blocked']}")
        else:
            kinds: dict[str, set] = {}
            for i in ui.get("issues", []):
                kinds.setdefault(i["kind"], set()).add(i.get("element"))
            L.append(f"- UI audit on {len(ui.get('devices', []))} simulated device views: "
                     + (", ".join(f"{k}: {len(v)} elements" for k, v in sorted(kinds.items())) or "no issues"))
    st = artifacts["static_tools.json"]
    if st:
        for tool, r in st.get("tools", {}).items():
            L.append(f"- {tool}: {r.get('status')}" + (f", {r.get('issues')} issues" if r.get("issues") is not None else ""))
    L.append("")
    cmp_result = None
    if args.baseline:
        base = load(Path(args.baseline))
        if base:
            cmp_result = compare(base, tests, findings)
            L.append(f"## Before and after (baseline `{Path(args.baseline).name}`)")
            L.append("")
            L.append(f"- Confirmed defects resolved: {len(cmp_result['resolved'])}; new: {len(cmp_result['new'])}; persisting: {len(cmp_result['persisting'])}")
            for tid, old, new in cmp_result["statusChanges"]:
                L.append(f"- {tid}: {old} -> {new}")
            for k in cmp_result["new"]:
                L.append(f"- NEW: {k.split('|', 1)[1]}")
            for k in cmp_result["resolved"]:
                L.append(f"- resolved: {k.split('|', 1)[1]}")
            if cmp_result["testsOnlyInBaseline"]:
                L.append(f"- Not rerun, so not verified: {', '.join(cmp_result['testsOnlyInBaseline'])}")
            L.append("")
    L.append("## Coverage limitations")
    L.append("")
    for lim in limitations:
        L.append(f"- {lim}")
    blocked = [t for t in tests.values() if t["status"] == "blocked"]
    skipped = [t for t in tests.values() if t["status"] == "skipped"]
    for t in blocked:
        L.append(f"- Blocked: {t['id']} ({t.get('message')})")
    for t in skipped:
        L.append(f"- Skipped: {t['id']} ({t.get('message')})")
    for a in (sa, ra, ui):
        for lim in (a or {}).get("limitations", []):
            L.append(f"- {lim}")
    L.append("- Tests ran in Roblox Studio, not on production servers or real devices.")
    L.append("")

    out.mkdir(parents=True, exist_ok=True)
    (out / "qa_report.md").write_text("\n".join(L), encoding="utf-8")
    report = {
        "schema": "roblox-qa/report@1", "releaseStatus": status, "reasons": reasons, "counts": counts, "testsExecuted": executed,
        "severityConfirmedOpen": sev, "coverage": coverage,
        "confirmed": [{k: f.get(k) for k in ("bugId", "title", "severity", "status", "system", "tests", "triaged")} for f in confirmed],
        "suspected": [{k: f.get(k) for k in ("bugId", "title", "severity", "status", "system", "tests")} for f in suspected],
        "comparison": cmp_result, "runs": [r["run"].get("id") for r in runs],
    }
    (out / "qa_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.bugs:
        for f in confirmed:
            if f["status"] == "open":
                write_bug(qa_dir / "bugs", f, env)

    print(f"RELEASE STATUS: {status}")
    for r in reasons:
        print(f"  - {r}")
    print(f"tests executed {executed}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print("confirmed open: " + " ".join(f"{s}:{sev[s]}" for s in SEVERITIES) + f" | suspected: {len(suspected)}")
    print(f"report: {(out / 'qa_report.md').as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
