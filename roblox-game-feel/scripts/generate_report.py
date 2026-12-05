#!/usr/bin/env python3
"""Merge a run's tool results into a scored audit and a Markdown report.

    python scripts/generate_report.py <run_dir> [--profile feel_profile.json]
        [--game-profile game_profile.json] [--baseline <other_run_dir>]

Reads   <run_dir>/raw/*.json            (one file per tool result)
Writes  <run_dir>/audit_results.json    (schemas/audit_results.json, 'audit')
        <run_dir>/report.md
        <run_dir>/charts/*.svg
        <run_dir>/traversal_capabilities.json   (when movement was measured)

--profile defaults to <run_dir>/feel_profile.json when that file exists.
The executive summary and anything subjective are the agent's to write: put
them in <run_dir>/summary.md (prepended to the report) and in the feel
profile's 'assessments'.
"""
from __future__ import annotations

import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feel_lib  # noqa: E402
import generate_charts  # noqa: E402

BASIS_LABEL = {"measured": "measured", "static": "read from the place", "target": "measured vs target",
               "heuristic": "code pattern (verify)", "subjective": "design judgement"}


def build_audit(run_dir, feel_profile=None):
    results, problems = feel_lib.load_raw_results(run_dir)
    profile = feel_lib.resolve_profile(feel_profile)
    metrics = feel_lib.flatten_metrics(results)
    findings = feel_lib.collect_findings(results, feel_profile)
    findings += feel_lib.target_findings(metrics, profile["targets"])
    findings = feel_lib.sort_findings(findings)
    scores = feel_lib.score(results, findings, profile, feel_profile)
    limitations = list(problems)
    for result in results:
        for note in result.get("limitations") or []:
            entry = f"{result['tool']}: {note}"
            if entry not in limitations:
                limitations.append(entry)
    if not any(r.get("datamodel") in ("Client", "Server") for r in results):
        limitations.append("No runtime measurements in this run: every score rests on static inspection and code patterns.")
    return {
        "schema_version": 1,
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "game_name": (feel_profile or {}).get("game_name", ""),
        "genre": profile["genre"],
        "intended_experience": (feel_profile or {}).get("intended_experience", ""),
        "tools_run": [{"tool": r["tool"], "datamodel": r.get("datamodel"), "mode": r.get("mode"), "ok": r.get("ok", True)} for r in results],
        "scores": scores,
        "metrics": metrics,
        "findings": findings,
        "traversal": feel_lib.traversal(metrics),
        "limitations": limitations,
        "_labels": profile["labels"],
        "_targets": profile["targets"],
    }


def cell(value):
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.3g}" if abs(value) < 1000 else f"{value:,.0f}"
    return str(value).replace("|", "/").replace("\n", " ")


def fact(entry):
    if isinstance(entry, dict) and "value" in entry:
        note = entry.get("source", "")
        if entry.get("evidence"):
            note += f", {entry['evidence']}"
        return f"{cell(entry['value'])} ({note})"
    return cell(entry)


def profile_section(game_profile):
    lines = ["## Game-feel profile", ""]
    if not game_profile:
        return lines + ["No game profile was supplied. Run `inspect_gameplay.luau`, confirm the genre and intended experience with the team, and save `game_profile.json` next to the raw results.", ""]
    lines += ["Each fact is marked intended (stated by the team), measured (by a tool) or inferred (the agent's reading).", "",
              "| Area | Fact | Value |", "|---|---|---|"]
    for area, block in game_profile.items():
        if not isinstance(block, dict):
            continue
        for key, entry in block.items():
            if isinstance(entry, list):
                entry = ", ".join(str(item.get("name", item)) if isinstance(item, dict) else str(item) for item in entry)
            lines.append(f"| {area} | {key.replace('_', ' ')} | {fact(entry)} |")
    return lines + [""]


def render(audit, game_profile, charts, summary_text, comparison):
    labels = audit["_labels"]
    scores = audit["scores"]
    out = [f"# Game feel audit{': ' + audit['game_name'] if audit['game_name'] else ''}", "",
           f"Generated {audit['generated_at']}. Genre profile: **{audit['genre']}**.", ""]

    out += ["## Executive summary", ""]
    if summary_text:
        out += [summary_text.strip(), ""]
    scored = [f for f in audit["findings"] if f.get("severity") != "info" and not f.get("suppressed")]
    counts = {sev: sum(1 for f in scored if f["severity"] == sev) for sev in ("critical", "major", "minor")}
    overall = "not scored" if scores["overall"] is None else f"**{scores['overall']:.0f} / 100**"
    out += [f"- Overall score: {overall}, covering {scores['coverage_pct']:.0f}% of this genre's weight.",
            f"- Findings: {counts['critical']} critical, {counts['major']} major, {counts['minor']} minor "
            f"({sum(1 for f in scored if f.get('basis') in ('measured', 'static', 'target'))} from measurement or the place itself, "
            f"{sum(1 for f in scored if f.get('basis') == 'heuristic')} from code patterns that still need a human or agent to confirm)."]
    if audit["intended_experience"]:
        out.append(f"- Intended experience: {audit['intended_experience']}")
    out += ["", "The score is a weighted checklist of known feel problems. It is useful for tracking one game over time; "
            "it is not a validated predictor of enjoyment, retention or revenue.", ""]

    out += profile_section(game_profile)

    out += ["## Scores", "", "| Category | Score | Weight | Evidence | Measured findings | Code-pattern findings | Reviewer adjustment |",
            "|---|---|---|---|---|---|---|"]
    evidence_label = {"runtime": "runtime measurement", "static": "static inspection only", "scan": "code scan only",
                      "subjective": "reviewer judgement", "none": "not assessed"}
    for cat, entry in scores["categories"].items():
        if entry["weight"] == 0 and entry["coverage"] == "none":
            continue
        adjust = f"{entry['subjective_adjust']:+.0f}" if entry["subjective_adjust"] else ""
        if entry["coverage"] == "subjective":
            adjust = "score set by reviewer"
        out.append(f"| {labels.get(cat, cat)} | {cell(entry['score'])} | {entry['weight']:.0f} | {evidence_label[entry['coverage']]} | "
                   f"{entry['measured_findings']} | {entry['heuristic_findings']} | {adjust} |")
    out.append("")
    notes = [(labels.get(cat, cat), entry["rationale"]) for cat, entry in scores["categories"].items() if entry.get("rationale")]
    if notes:
        out += ["Reviewer notes (subjective):", ""] + [f"- {name}: {text}" for name, text in notes] + [""]

    if comparison:
        out += ["## Before and after", ""]
        before, after = comparison["overall"]["before"], comparison["overall"]["after"]
        if before is not None and after is not None:
            out += [f"Overall score {before:.0f} to {after:.0f}.", ""]
        changed = [r for r in comparison["metrics"] if r["verdict"] != "same"]
        if changed:
            out += ["| Metric | Before | After | Change | Verdict |", "|---|---|---|---|---|"]
            for row in changed:
                pct = f" ({row['pct']:+.0f}%)" if row["pct"] is not None else ""
                out.append(f"| {row['metric']} | {cell(row['before'])} | {cell(row['after'])} | {row['delta']:+.3g}{pct} | {row['verdict']} |")
            out.append("")
        else:
            out += ["No metric moved by more than run-to-run noise (5%).", ""]
        out += ["'changed' marks metrics where neither direction is better in general (speeds, jump height, attack timing); judge them against the intended feel.", ""]
        if comparison["resolved"]:
            out += ["Resolved: " + ", ".join(comparison["resolved"]) + ".", ""]
        if comparison["introduced"]:
            out += ["Newly introduced: " + ", ".join(comparison["introduced"]) + ".", ""]
        if comparison["regressions"]:
            out += ["Regressions to look at before keeping the change: " + ", ".join(comparison["regressions"]) + ".", ""]

    out += ["## Findings", ""]
    visible = [f for f in audit["findings"] if not f.get("suppressed") and f.get("severity") != "info"]
    if not visible:
        out += ["No problems found by the tools that ran. See Limitations for what was not covered.", ""]
    for index, finding in enumerate(visible, 1):
        out += [f"### {index}. [{finding['severity']}] {finding['title']}", "",
                f"- Category: {labels.get(finding['category'], finding['category'])}. Basis: {BASIS_LABEL.get(finding.get('basis'), finding.get('basis'))}. "
                f"Confidence: {finding.get('confidence', 'medium')}. Effort: {finding.get('effort', 'not estimated')}."]
        if finding.get("system"):
            out.append(f"- Affected system: `{finding['system']}`")
        if finding.get("evidence"):
            out.append(f"- Evidence: `{finding['evidence']}`")
        if finding.get("detail"):
            out.append(f"- Why it matters: {finding['detail']}")
        if finding.get("fix"):
            out.append(f"- Recommended fix: {finding['fix']}")
        if finding.get("expected_effect"):
            out.append(f"- Expected effect: {finding['expected_effect']}")
        out.append("")
    quiet = [f for f in audit["findings"] if f.get("suppressed") or f.get("severity") == "info"]
    if quiet:
        out += ["### Not scored", ""]
        for finding in quiet:
            why = f"intentional: {finding['suppressed']}" if finding.get("suppressed") else "context only"
            where = f" at `{finding['system']}`" if finding.get("system") else ""
            out.append(f"- {finding['title']}{where} ({why})")
        out.append("")

    out += ["## Measurements", ""]
    if audit["metrics"]:
        out += ["| Metric | Value | Target |", "|---|---|---|"]
        for key, value in sorted(audit["metrics"].items()):
            target = audit["_targets"].get(key)
            wanted = ""
            if target:
                bits = ([f">= {target['min']:g}"] if "min" in target else []) + ([f"<= {target['max']:g}"] if "max" in target else [])
                wanted = " and ".join(bits)
            out.append(f"| {key} | {cell(value)} | {wanted} |")
        out.append("")
    else:
        out += ["No metrics were recorded.", ""]
    if charts:
        out += ["### Charts", ""]
        for _, _, path, title in charts:
            out += [f"![{title}]({path})", ""]

    out += ["## Limitations and untested assumptions", ""]
    out += [f"- {note}" for note in audit["limitations"]] or ["- None recorded."]
    out += ["- Timing is measured inside the engine. It does not include touch-panel, display or OS latency, which need a high-speed camera or hardware probe.",
            "- Studio playtests run on a development machine. Confirm device-dependent results (frame time, touch reach, thermal throttling) on real phones.", ""]
    ran = ", ".join(f"{t['tool']} ({t['datamodel'] or 'unknown'})" for t in audit["tools_run"]) or "none"
    out += [f"Tools run: {ran}.", ""]
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir")
    parser.add_argument("--profile", help="feel_profile.json (default: <run_dir>/feel_profile.json if present)")
    parser.add_argument("--game-profile", help="game_profile.json (default: <run_dir>/game_profile.json if present)")
    parser.add_argument("--baseline", help="an earlier run directory to compare against")
    args = parser.parse_args(argv)

    run_dir = Path(args.run_dir)
    if not (run_dir / "raw").is_dir():
        parser.error(f"{run_dir} has no raw/ folder. Save each tool result as {run_dir}/raw/<tool>.json first.")

    def optional(path_arg, default_name):
        path = Path(path_arg) if path_arg else run_dir / default_name
        return feel_lib.load_json(path) if path.is_file() else None

    feel_profile = optional(args.profile, "feel_profile.json")
    game_profile = optional(args.game_profile, "game_profile.json")
    audit = build_audit(run_dir, feel_profile)
    if not audit["tools_run"]:
        parser.error(f"no readable tool results in {run_dir / 'raw'}")

    comparison = None
    if args.baseline:
        base_profile = feel_profile
        base_file = Path(args.baseline) / "feel_profile.json"
        if not args.profile and base_file.is_file():
            base_profile = feel_lib.load_json(base_file)
        comparison = feel_lib.compare(build_audit(args.baseline, base_profile), audit)
        audit["comparison"] = comparison

    charts = generate_charts.render_run(run_dir, args.baseline)
    summary_file = run_dir / "summary.md"
    summary_text = summary_file.read_text(encoding="utf-8") if summary_file.is_file() else ""
    report = render(audit, game_profile, charts, summary_text, comparison)

    public = {key: value for key, value in audit.items() if not key.startswith("_")}
    feel_lib.write_json(run_dir / "audit_results.json", public)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    if audit["traversal"]:
        feel_lib.write_json(run_dir / "traversal_capabilities.json",
                            {"schema_version": 1, "generated_at": audit["generated_at"], "character": audit["traversal"]})

    overall = audit["scores"]["overall"]
    print(f"report: {run_dir / 'report.md'}")
    print(f"overall: {'not scored' if overall is None else overall} (coverage {audit['scores']['coverage_pct']:.0f}%), "
          f"{len([f for f in audit['findings'] if f.get('severity') != 'info'])} findings, {len(charts)} charts")
    if comparison and comparison["regressions"]:
        print("regressions: " + ", ".join(comparison["regressions"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
