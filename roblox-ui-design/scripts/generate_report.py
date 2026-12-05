#!/usr/bin/env python3
"""Turn audit results into a scored, prioritised Markdown report.

    python scripts/generate_report.py --results .nrui-out/matrix.json .nrui-out/play_iphone13.json \\
        --genre simulator --judgments judgments.json \\
        --screenshot "iPhone 13 (annotated)=shots/iphone13.annotated.png" \\
        --title "Pet Grove HUD audit" -o reports/pet-grove-audit.md --json reports/pet-grove-audit.json

Inputs
    --results     one or more files produced by run_audit (roblox.ui_audit/1)
                  or device_matrix (roblox.ui_matrix/1). Findings are merged.
    --judgments   optional JSON with the reviewer's scores for the categories
                  that automation cannot measure:
                  { "visual_hierarchy": { "score": 70, "evidence": "…what in which screenshot…" }, … }
                  Use { "score": null, "na": true } for a category that does not apply.
    --states      optional JSON from state_audit.checklist()
    --genre       selects category weights from schemas/scoring.json

Every score is labelled with how it was obtained (measured / reviewer judgment /
both / not assessed). Categories that were not assessed are left out of the
overall score and the report says how much of the rubric the number covers.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nrui_common import ROOT, load_json  # noqa: E402

SEV_ORDER = {"error": 0, "warn": 1, "info": 2}


def load_inputs(paths: list[str]) -> dict:
    findings: dict[tuple, dict] = {}
    devices: list[dict] = []
    limitations: list[str] = []
    perf = None
    stats: dict = {}
    modes: set[str] = set()
    ran: set[str] = set()
    has_matrix = False
    for p in paths:
        data = load_json(p)
        schema = data.get("schema", "")
        if schema.partition(".")[2].startswith("ui_matrix"):
            has_matrix = True
            # the matrix runs every snapshot audit; it never samples runtime performance
            ran |= {"layout", "overlap", "safe_area", "touch", "typography", "contrast", "consistency", "composition"}
            devices += data.get("devices", [])
            modes.add("edit")
            for f in data.get("findings", []):
                key = (f["rule"], f.get("path"))
                cur = findings.get(key)
                if not cur:
                    findings[key] = dict(f)
                else:
                    cur["devices"] = sorted(set(cur.get("devices", [])) | set(f.get("devices", [])))
        elif schema.partition(".")[2].startswith("ui_audit"):
            meta = data["meta"]
            label = meta.get("label") or (meta.get("device") or {}).get("name") or f"{meta['viewport']['w']}x{meta['viewport']['h']}"
            modes.add(meta.get("mode", "?"))
            devices.append({
                "device": f"{label} [{meta.get('mode')}]",
                "viewport": f"{meta['viewport']['w']}x{meta['viewport']['h']}",
                "error": data["summary"].get("error", 0), "warn": data["summary"].get("warn", 0),
                "info": data["summary"].get("info", 0), "visible": meta.get("counts", {}).get("shown"),
            })
            for f in data.get("findings", []):
                key = (f["rule"], f.get("path"))
                cur = findings.get(key)
                if not cur:
                    cur = findings[key] = dict(f)
                    cur["devices"] = []
                elif SEV_ORDER[f["severity"]] < SEV_ORDER[cur["severity"]]:
                    cur.update({k: f[k] for k in ("severity", "message") if k in f})
                cur["devices"] = sorted(set(cur.get("devices", [])) | {label})
            audits = data.get("audits", {})
            if meta.get("mode") == "static-source":
                ran.add("source")
            ran |= {k for k in audits if k != "performance"}
            sampled = audits.get("performance", {}).get("sampled")
            if sampled and "skipped" not in sampled:
                perf = sampled
                ran.add("performance")
            for key in ("composition", "contrast", "consistency", "typography", "performance"):
                if key in audits:
                    value = audits[key].get("stats") or audits[key].get("static")
                    if value:
                        stats.setdefault(key, value)
        else:
            raise SystemExit(f"{p}: unrecognised schema {schema!r}")
        for lim in data.get("limitations", []):
            if lim not in limitations:
                limitations.append(lim)
    return {"findings": list(findings.values()), "devices": devices, "limitations": limitations, "perf": perf,
            "stats": stats, "modes": modes, "has_matrix": has_matrix, "ran": ran}


def matches(rule: str, patterns: list[str]) -> bool:
    return any(rule == p or (p.endswith((".", "_")) and rule.startswith(p)) for p in patterns)


def score(inputs: dict, scoring: dict, genre: str, judgments: dict) -> dict:
    weights = scoring["weights"].get(genre) or scoring["weights"]["default"]
    penalty, cap = scoring["penalty"], scoring["ruleCap"]
    rows = []
    for key, cat in scoring["categories"].items():
        hits = [f for f in inputs["findings"] if matches(f["rule"], cat["rules"])]
        by_rule: dict[str, float] = {}
        for f in hits:
            by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + penalty.get(f["severity"], 0)
        deduction = sum(min(cap, v) for v in by_rule.values())
        objective = max(0, 100 - deduction)
        j = judgments.get(key) or {}
        j_score = j.get("score")
        row = {"key": key, "title": cat["title"], "kind": cat["kind"], "weight": weights.get(key, 0),
               "findings": len(hits), "errors": sum(1 for f in hits if f["severity"] == "error"),
               "objective": objective, "judgment": j_score, "evidence": j.get("evidence"), "notes": []}
        measured_ok = True
        feeds = cat.get("audits", [])
        # no audit that feeds this category ran: its measured part is unknown, not perfect
        unmeasured = bool(feeds) and not (set(feeds) & inputs["ran"])
        if cat.get("requires") == "matrix" and not inputs["has_matrix"] and len(inputs["devices"]) < 2:
            row["notes"].append("one device only; run the device matrix")
        if cat.get("requires") == "sample" and not inputs["perf"]:
            measured_ok = False
            row["notes"].append("no runtime sample; static structure checks only")
        if j.get("na"):
            row.update(score=None, basis="not applicable")
        elif unmeasured and cat["kind"] == "objective":
            row.update(score=None, basis="not assessed (the audits for this did not run)")
        elif unmeasured and cat["kind"] == "mixed":
            if j_score is None:
                row.update(score=None, basis="not assessed (the audits for this did not run)")
            else:
                row.update(score=max(0, min(100, j_score)), basis="reviewer judgment only (audits did not run)")
        elif cat["kind"] == "objective":
            if cat.get("requires") == "sample" and not measured_ok and not hits:
                row.update(score=None, basis="not assessed (needs a Play-mode sample)")
            else:
                row.update(score=objective, basis="measured" if measured_ok else "measured (partial)")
        elif cat["kind"] == "subjective":
            if j_score is None:
                row.update(score=None, basis="not assessed (needs a screenshot review)")
            else:
                row.update(score=max(0, min(100, j_score)), basis="reviewer judgment")
        else:  # mixed
            if j_score is None:
                row.update(score=objective, basis="measured half only")
                row["notes"].append("no reviewer judgment supplied")
            else:
                row.update(score=round(0.5 * objective + 0.5 * max(0, min(100, j_score))), basis="measured + reviewer judgment")
        rows.append(row)
    assessed = [r for r in rows if r["score"] is not None and r["weight"] > 0]
    applicable_weight = sum(r["weight"] for r in rows if r["basis"] != "not applicable")
    w = sum(r["weight"] for r in assessed)
    overall = round(sum(r["score"] * r["weight"] for r in assessed) / w, 1) if w else None
    coverage = round(100 * w / applicable_weight) if applicable_weight else 0
    grade = next((g["label"] for g in scoring["grades"] if overall is not None and overall >= g["min"]), "n/a")
    return {"rows": rows, "overall": overall, "coverage": coverage, "grade": grade, "genre": genre if genre in scoring["weights"] else "default"}


def prioritise(findings: list[dict], scoring: dict, weights: dict, device_count: int) -> list[dict]:
    def category_weight(rule: str) -> float:
        best = 0
        for key, cat in scoring["categories"].items():
            if matches(rule, cat["rules"]):
                best = max(best, weights.get(key, 0))
        return best

    groups: dict[str, dict] = {}
    for f in findings:
        g = groups.setdefault(f["rule"], {"rule": f["rule"], "severity": f["severity"], "items": [], "fix": f.get("fix"), "devices": set()})
        if SEV_ORDER[f["severity"]] < SEV_ORDER[g["severity"]]:
            g["severity"] = f["severity"]
        g["items"].append(f)
        g["devices"] |= set(f.get("devices") or [])
    out = []
    for g in groups.values():
        reach = len(g["devices"]) / device_count if device_count else 1
        sev = {"error": 100, "warn": 40, "info": 8}[g["severity"]]
        g["priority"] = round(sev + 20 * min(1, reach) + 2 * category_weight(g["rule"]) + min(15, len(g["items"])), 1)
        g["devices"] = sorted(g["devices"])
        out.append(g)
    out.sort(key=lambda g: -g["priority"])
    return out


def render(args, inputs: dict, result: dict, groups: list[dict], judgments: dict, states: dict | None) -> str:
    L: list[str] = []
    add = L.append
    counts = {s: sum(1 for f in inputs["findings"] if f["severity"] == s) for s in ("error", "warn", "info")}
    add(f"# {args.title}")
    add("")
    add(f"Generated {_dt.date.today().isoformat()} by roblox-ui-design `generate_report.py`. "
        f"Inputs: {', '.join(Path(p).name for p in args.results)}. Mode(s): {', '.join(sorted(inputs['modes']))}.")
    add("")
    if result["overall"] is None:
        add("## Score: not available")
    else:
        add(f"## Score: {result['overall']} / 100 - {result['grade']}")
    add("")
    add(f"Covers **{result['coverage']}%** of the rubric by weight (genre weights: `{result['genre']}`). "
        f"Findings: **{counts['error']} errors**, {counts['warn']} warnings, {counts['info']} notes "
        f"across {len(inputs['devices'])} device/state run(s).")
    add("")
    add("> Scores are a heuristic for comparing iterations of the same interface. They are not validated "
        "predictors of retention, revenue or conversion, and passing the automated checks does not establish "
        "accessibility compliance.")
    add("")
    add("| Category | Score | Weight | How it was obtained | Findings | Notes |")
    add("|---|---|---|---|---|---|")
    for r in result["rows"]:
        s = "-" if r["score"] is None else str(r["score"])
        add(f"| {r['title']} | {s} | {r['weight']} | {r['basis']} | {r['findings']} ({r['errors']} err) | {'; '.join(r['notes'])} |")
    add("")
    judged = [r for r in result["rows"] if r["judgment"] is not None]
    if judged:
        add("### Reviewer judgments")
        add("")
        add("These scores are design judgments made from rendered screenshots, not measurements.")
        add("")
        for r in judged:
            add(f"- **{r['title']}: {r['judgment']}** - {r['evidence'] or 'no evidence recorded'}")
        add("")
    missing = [r["title"] for r in result["rows"] if r["score"] is None and r["basis"] != "not applicable"]
    if missing:
        add(f"**Not assessed:** {', '.join(missing)}. See the rubric (`references/ui-scoring-rubric.md`) for how to assess them.")
        add("")

    if args.screenshot:
        add("## Screenshots")
        add("")
        out_dir = Path(args.output).resolve().parent
        for spec in args.screenshot:
            label, _, path = spec.partition("=")
            if not path:
                label, path = Path(spec).stem, spec
            if not Path(path).exists():
                add(f"- {label}: *file not found ({path}); no screenshot was captured for this view.*")
                continue
            try:
                rel = Path(path).resolve().relative_to(out_dir).as_posix()
            except ValueError:
                rel = Path(path).resolve().as_posix()
            add(f"**{label}**")
            add("")
            add(f"![{label}]({rel})")
            add("")
    else:
        add("## Screenshots")
        add("")
        add("*No screenshots were supplied to this report, so no visual inspection is claimed.*")
        add("")

    add("## Prioritised recommendations")
    add("")
    if not groups:
        add("No findings.")
    for i, g in enumerate(groups[: args.top], 1):
        items = sorted(g["items"], key=lambda f: SEV_ORDER[f["severity"]])
        where = f" - on {', '.join(g['devices'][:6])}{'…' if len(g['devices']) > 6 else ''}" if g["devices"] else ""
        add(f"### {i}. `{g['rule']}` - {g['severity']} x{len(items)}{where}")
        add("")
        if g["fix"]:
            add(f"**Fix:** {g['fix']}")
            add("")
        for f in items[:6]:
            basis = "" if f.get("basis", "measured") == "measured" else f" *({f['basis']})*"
            add(f"- `{f.get('path')}` - {f['message']}{basis}")
        if len(items) > 6:
            add(f"- …and {len(items) - 6} more")
        add("")
    if len(groups) > args.top:
        add(f"*{len(groups) - args.top} lower-priority rule(s) omitted; see the JSON output.*")
        add("")

    add("## Devices and states audited")
    add("")
    add("| Run | Viewport | Errors | Warnings | Notes | Visible elements |")
    add("|---|---|---|---|---|---|")
    for d in inputs["devices"]:
        add(f"| {d['device']} | {d['viewport']} | {d['error']} | {d['warn']} | {d['info']} | {d.get('visible', '')} |")
    add("")
    if states:
        add("### Game states")
        add("")
        cap = states.get("captured", [])
        add("Captured: " + (", ".join(f"{c['state']} ({c['error']}E/{c['warn']}W)" for c in cap) if cap else "none") + ".")
        if states.get("missing"):
            add("")
            add("**Not validated:** " + ", ".join(states["missing"]) + ".")
        add("")
    else:
        add("*Game-state validation (empty inventory, failed purchase, respawn, …) was not part of this run.*")
        add("")

    add("## Measurements")
    add("")
    perf = inputs["perf"]
    if perf:
        add(f"**Runtime sample** ({perf.get('basis')}): {perf['seconds']}s, frame {perf['frameMsAvg']} ms avg / {perf['frameMsP95']} ms p95, "
            f"{perf['propertyChangesPerSecond']} UI property changes/s, {perf['layoutChangesPerSecond']} layout changes/s, "
            f"{perf['perFrameInstances']} instance(s) updated every frame, {perf['hiddenInstancesUpdating']} updating while hidden, "
            f"GUI memory {perf.get('guiMemoryMb')} MB.")
    else:
        add("**Runtime sample:** none. No frame-time or memory figure is reported; structural counts below are static.")
    add("")
    for key, title in (("performance", "Structure (static)"), ("composition", "Composition"), ("contrast", "Contrast basis counts"),
                       ("consistency", "Consistency")):
        if key in inputs["stats"]:
            add(f"**{title}:** `{json.dumps(inputs['stats'][key], separators=(', ', ': '))}`")
            add("")

    add("## Limitations of this audit")
    add("")
    for lim in inputs["limitations"]:
        add(f"- {lim}")
    add("")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", nargs="+", required=True)
    ap.add_argument("--genre", default="default")
    ap.add_argument("--judgments")
    ap.add_argument("--states")
    ap.add_argument("--scoring", default=str(ROOT / "schemas" / "scoring.json"))
    ap.add_argument("--screenshot", action="append", help='"Label=path.png" (repeatable)')
    ap.add_argument("--title", default="UI audit report")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--json")
    args = ap.parse_args()

    scoring = load_json(args.scoring)
    judgments = load_json(args.judgments) if args.judgments else {}
    states = load_json(args.states) if args.states else None
    inputs = load_inputs(args.results)
    result = score(inputs, scoring, args.genre, judgments)
    weights = scoring["weights"].get(args.genre) or scoring["weights"]["default"]
    groups = prioritise(inputs["findings"], scoring, weights, len(inputs["devices"]))
    text = render(args, inputs, result, groups, judgments, states)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {out}  overall={result['overall']} coverage={result['coverage']}%")
    if args.json:
        payload = {
            "schema": "roblox.ui_report/1", "title": args.title, "genre": result["genre"], "overall": result["overall"],
            "coverage": result["coverage"], "grade": result["grade"],
            "categories": [{k: r[k] for k in ("key", "title", "score", "weight", "basis", "findings", "errors", "judgment")} for r in result["rows"]],
            "recommendations": [{"rule": g["rule"], "severity": g["severity"], "count": len(g["items"]), "priority": g["priority"],
                                 "devices": g["devices"], "fix": g["fix"]} for g in groups],
        }
        Path(args.json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
