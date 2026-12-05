#!/usr/bin/env python3
"""Build a performance report (Markdown + self-contained HTML) from PerfKit outputs.

    python generate_report.py perf-out/*.json --title "Arena audit" \
        --genre hero_shooter --tier low_mobile --out report.md --html report.html

Every input is recognised by its "schema" field, so pass whatever was
collected: game profile, audits, script_audit, benchmarks, comparisons, memory
cycles, network taps, stress runs. `--notes notes.json` adds what only the
agent knows: {"summary": "...", "untested": [...], "risks": [...],
"findings": [...], "changes": [...]}.

The report separates measured findings from static analysis, estimates and
assumptions, ranks findings by severity then evidence strength, and gives an
overall score only when enough measured data exists.
"""
from __future__ import annotations

import argparse
import glob
import html
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_common import METRICS, PROVENANCE_RANK, SEVERITIES, SEVERITY_RANK, check_budget, fmt, load_budget, load_json, unwrap  # noqa: E402

# category, effort (S/M/L), gameplay or visual consequence to check
PREFIX_INFO = [
    ("render.particles", "rendering", "S", "Visual: effect density changes. Keep gameplay telegraphs and hit feedback at full strength."),
    ("render.lights", "rendering", "S", "Visual: scene mood changes when shadows are removed; review with the art owner."),
    ("render.transparency", "rendering", "M", "Visual: materials change appearance; check glass, water and VFX."),
    ("render.fidelity", "rendering", "S", "Visual: distant meshes use lower detail."),
    ("render.", "rendering", "M", "Visual: review the affected area in game after the change."),
    ("ui.", "rendering", "M", "Usability: confirm layout, scrolling and input still behave (coordinate with roblox-ui-design)."),
    ("physics.unanchored", "physics", "S", "Gameplay: anchoring changes how objects react; confirm they are decorative first."),
    ("physics.", "physics", "M", "Gameplay feel: retest movement, collisions and anything that touches these parts."),
    ("npc.network_owner", "npc", "S", "Security and feel: server ownership stops client control of NPCs but adds server physics cost."),
    ("npc.", "npc", "L", "Gameplay: NPC behaviour and animation must be re-verified at the target population."),
    ("network.", "network", "M", "Responsiveness: lower rates or unreliable delivery must not delay or drop gameplay-critical events."),
    ("streaming.", "loading", "L", "Correctness: client code may reference instances that are not loaded; run the streaming failure tests."),
    ("instances.", "loading", "M", "None expected for unused content; verify nothing references removed instances."),
    ("memory.", "memory", "M", "Correctness: cleanup must not destroy objects still in use."),
    ("bench.", "frame_stability", "M", "Depends on the fix chosen."),
]
RULE_INFO = {
    "busy-loop-no-yield": ("maintainability", "S", "None: the loop currently blocks its thread."),
    "remote-in-hot-path": ("network", "M", "Responsiveness: batching adds up to one tick of delay; keep critical events immediate."),
    "per-frame-expensive-call": ("maintainability", "M", "Correctness: cached data must be kept in sync with the events that change it."),
    "connect-in-hot-path": ("memory", "S", "None expected."),
    "connection-leak-risk": ("memory", "S", "Correctness: disconnecting too early stops the handler."),
    "unbounded-table-growth": ("memory", "S", "Correctness: evicted entries must not still be needed."),
    "pathfinding-in-loop": ("npc", "M", "Gameplay: NPCs react more slowly to moving targets when paths are reused."),
    "nested-loop-scan": ("server", "M", "Correctness: the lookup structure must be updated when entities move or despawn."),
    "all-pairs-distance": ("server", "M", "Correctness: spatial cell size must cover the query radius."),
    "repeated-descendant-scan": ("maintainability", "S", "None expected."),
    "clone-without-cleanup": ("memory", "S", "Visual: effects must live long enough to finish."),
    "spawn-in-hot-path": ("maintainability", "S", "Ordering: inline work runs in a different order than spawned work."),
    "ui-write-per-frame": ("rendering", "S", "None expected."),
    "polling-loop": ("maintainability", "S", "None expected."),
    "table-copy-in-hot-path": ("maintainability", "S", "Correctness: reused tables must not be retained by callers."),
    "deoptimizing-call": ("maintainability", "M", "Behaviour depends on what the environment trick was for."),
    "legacy-scheduler": ("maintainability", "S", "Timing: task.wait resumes sooner than wait."),
    "instance-new-parent-arg": ("maintainability", "S", "None expected."),
    "server-side-cosmetics": ("network", "M", "Visual: effects play per client; late joiners will not see past effects."),
    "client-trusted-value": ("network", "M", "Security: this is an exploit risk, fix regardless of performance."),
    "streaming-unsafe-reference": ("loading", "M", "Correctness: required before enabling instance streaming."),
}
CATEGORIES = {
    "mobile": ("Mobile responsiveness", 15),
    "desktop": ("Desktop responsiveness", 10),
    "frame_stability": ("Frame-time stability", 12),
    "server": ("Server scalability", 12),
    "memory": ("Memory stability", 12),
    "network": ("Network efficiency", 10),
    "rendering": ("Rendering efficiency", 9),
    "physics": ("Physics efficiency", 6),
    "npc": ("NPC scalability", 5),
    "loading": ("Loading performance", 5),
    "maintainability": ("Optimization maintainability", 4),
}
PENALTY = {"critical": 45, "high": 22, "medium": 9, "low": 2}


def info_for(finding_id: str):
    for prefix, cat, effort, risk in PREFIX_INFO:
        if finding_id.startswith(prefix):
            return cat, effort, risk
    return "maintainability", "M", "Review the affected system after the change."


class Report:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.findings: list[dict] = []
        self.profile: dict | None = None
        self.benchmarks: list[dict] = []
        self.comparisons: list[dict] = []
        self.memory: list[dict] = []
        self.taps: list[dict] = []
        self.audits: dict[str, dict] = {}
        self.static: dict | None = None
        self.selftests: list[dict] = []
        self.sources: list[str] = []
        self.notes: dict = {}
        self.budget = load_budget(args.budget, args.genre, args.tier)

    # Ingestion -----------------------------------------------------------
    def add_finding(self, f: dict, source: str) -> None:
        fid = f.get("id") or f.get("rule") or "note"
        if f.get("rule"):
            category, effort, risk = RULE_INFO.get(f["rule"], ("maintainability", "M", ""))
            where = [f"{f['file']}:{f['line']}"]
            detail = f"{f['message']}" + (f" Context: {f['context']}." if f.get("context") else "")
            detail += f" `{f['snippet']}`" if f.get("snippet") else ""
        else:
            category, effort, risk = info_for(fid)
            where = f.get("instances") or []
            detail = f.get("detail", "")
        self.findings.append(
            {
                "id": fid,
                "severity": f.get("severity", "low"),
                "title": f.get("title", fid),
                "detail": detail,
                "fix": f.get("fix", ""),
                "provenance": f.get("provenance", "static"),
                "confidence": f.get("confidence"),
                "where": where,
                "source": source,
                "category": f.get("category", category),
                "effort": f.get("effort", effort),
                "risk": f.get("gameplayRisk", risk),
            }
        )

    def ingest(self, path: str) -> None:
        data = unwrap(load_json(path))
        if not isinstance(data, dict):
            return
        schema = data.get("schema", "")
        name = Path(path).name
        self.sources.append(f"{name} ({schema or 'unknown'})")
        if schema == "perfkit.audit/1":
            for section, content in data.get("sections", {}).items():
                self.ingest_section(section, content, f"{name}:{section}", data.get("context"))
        elif schema == "perfkit.performance_profile/1":
            self.profile = data
        elif schema == "perfkit.script_audit/1":
            self.static = data
            for f in data.get("findings", []):
                self.add_finding(f, "script_audit")
        elif schema == "perfkit.benchmark/1":
            self.benchmarks.append(data)
        elif schema == "perfkit.comparison/1":
            self.comparisons.append(data)
        elif schema in ("perfkit.memory_cycles/1", "perfkit.memory_series/1"):
            self.memory.append(data)
            suspected = data.get("leakSuspected", [])
            if suspected:
                rows = [next(r for r in data["results"] if r["metric"] == m) for m in suspected]
                parts = [f"{r['metric']} +{fmt(r['growth'])} ({fmt(r['slopePerStep'], 3)} {data.get('unit', '')}, r2 {r['r2']})" for r in rows]
                self.add_finding(
                    {
                        "id": "memory.leak_suspected",
                        "severity": "high",
                        "title": f"Growth that does not level off across {data.get('cycles', data.get('samples'))} steps: {', '.join(suspected[:4])}",
                        "detail": f"Measured on the {data.get('context')}. " + "; ".join(parts[:6]) + ". Evidence to investigate, not proof of a leak.",
                        "fix": "Find what is created each cycle and confirm it is released: destroy instances, disconnect connections, clear per-round tables. Re-run the same cycles to confirm the metric goes flat.",
                        "provenance": "measured",
                    },
                    name,
                )
        elif schema == "perfkit.network_tap/1":
            self.taps.append(data)
            for f in data.get("findings", []):
                self.add_finding(f, name)
        elif schema == "perfkit.selftest/1":
            self.selftests.append(data)
        elif schema.startswith("perfkit."):
            self.ingest_section(schema.split(".")[1].split("/")[0], data, name, data.get("context"))

    def ingest_section(self, section: str, content: dict, source: str, context: str | None) -> None:
        if not isinstance(content, dict) or content.get("error"):
            return
        if content.get("schema") == "perfkit.performance_profile/1":
            self.profile = content
            return
        self.audits[f"{section} ({context or content.get('context', '?')})"] = content
        for f in content.get("findings", []):
            self.add_finding(f, source)

    def finish(self) -> None:
        for f in self.notes.get("findings", []):
            self.add_finding(f, "agent notes")
        # Budget findings from benchmarks.
        for bench in self.benchmarks:
            context = bench.get("environment", {}).get("context", "client")
            limits = self.budget["server" if context == "server" else "client"]
            for stage in bench.get("aggregate", []):
                means = {m: v["mean"] for m, v in stage["metrics"].items()}
                for c in check_budget(means, limits):
                    if not c["pass"]:
                        label = METRICS.get(c["metric"], {}).get("label", c["metric"])
                        self.add_finding(
                            {
                                "id": "bench.budget",
                                "severity": "high" if c["metric"] in ("fpsMean", "frameP95Ms", "heartbeatTimeMs", "frameMedianMs") else "medium",
                                "title": f"{label} is {fmt(c['value'])} in stage '{stage['name']}' ({context}); budget {c['limit']}",
                                "detail": f"Benchmark '{bench.get('name')}', {stage['metrics'][c['metric']].get('trials', 1)} trial(s), budget {self.budget['genre']}/{self.budget['tier']}.",
                                "fix": "Use the stage that fails to reproduce the load, then attribute the time with the MicroProfiler before choosing a fix.",
                                "provenance": "measured",
                                "category": "server" if context == "server" else "frame_stability",
                            },
                            f"benchmark:{bench.get('name')}",
                        )
        # Deduplicate identical findings reported from two contexts.
        seen, unique = set(), []
        for f in self.findings:
            key = (f["id"], f["title"])
            if key not in seen:
                seen.add(key)
                unique.append(f)
        unique.sort(key=lambda f: (SEVERITY_RANK.get(f["severity"], 9), PROVENANCE_RANK.get(f["provenance"], 9), f["title"]))
        self.findings = unique

    # Scoring ---------------------------------------------------------------
    def scores(self) -> dict:
        result = {}
        client_runs = [b for b in self.benchmarks if b.get("environment", {}).get("context") == "client"]
        server_runs = [b for b in self.benchmarks if b.get("environment", {}).get("context") == "server"]
        device_runs = [b for b in client_runs if not b.get("environment", {}).get("isStudio", True)]

        def worst_stage(runs, limits):
            worst = None
            for b in runs:
                for stage in b.get("aggregate", []):
                    means = {m: v["mean"] for m, v in stage["metrics"].items()}
                    checks = check_budget(means, limits)
                    if checks:
                        ratio = sum(1 for c in checks if c["pass"]) / len(checks)
                        worst = ratio if worst is None else min(worst, ratio)
            return worst

        measured = {
            "mobile": (worst_stage(device_runs, self.budget["client"]) if self.args.tier != "desktop" else None, "needs a benchmark from a physical mobile device (Studio runs do not count)"),
            "desktop": (worst_stage(client_runs, load_budget(self.args.budget, self.args.genre, "desktop")["client"]), "needs a client benchmark"),
            "server": (worst_stage(server_runs, self.budget["server"]), "needs a server benchmark under the intended workload"),
        }
        stability = None
        for b in client_runs + server_runs:
            for stage in b.get("aggregate", []):
                m = stage["metrics"]
                if "frameP99Ms" in m and "frameMedianMs" in m and m["frameMedianMs"]["mean"] > 0:
                    ratio = m["frameP99Ms"]["mean"] / m["frameMedianMs"]["mean"]
                    s = max(0.0, min(1.0, 1 - (ratio - 1.15) / 1.85))  # 1.15x -> 100, 3x -> 0
                    stability = s if stability is None else min(stability, s)
        measured["frame_stability"] = (stability, "needs a benchmark")
        measured["memory"] = (1.0 if self.memory else None, "needs a memory.cycles or memory.watch run")
        measured["network"] = (1.0 if self.taps else None, "needs a network.tap run during representative play")

        for key, (label, weight) in CATEGORIES.items():
            findings = [f for f in self.findings if f["category"] == key]
            penalty = sum(PENALTY.get(f["severity"], 0) for f in findings)
            base, why = measured.get(key, (None, None))
            has_measured = base is not None or any(f["provenance"] == "measured" for f in findings)
            if key in measured and base is None:
                result[key] = {"label": label, "weight": weight, "score": None, "basis": "not scored: " + why, "findings": len(findings)}
                continue
            start = 100 * (base if base is not None else 1.0)
            score = max(0, round(start - penalty))
            basis = "measured" if has_measured else "static analysis only (heuristic)"
            if not findings and key not in measured:
                audited = any(k.startswith({"rendering": "rendering", "physics": "physics", "npc": "npc", "loading": "streaming"}.get(key, "~")) for k in self.audits)
                if key != "maintainability" and not audited:
                    result[key] = {"label": label, "weight": weight, "score": None, "basis": "not scored: the matching audit was not run", "findings": 0}
                    continue
                if key == "maintainability" and not self.static:
                    result[key] = {"label": label, "weight": weight, "score": None, "basis": "not scored: script_audit was not run", "findings": 0}
                    continue
            result[key] = {"label": label, "weight": weight, "score": score, "basis": basis, "findings": len(findings)}
        scored = {k: v for k, v in result.items() if v["score"] is not None}
        weight_scored = sum(v["weight"] for v in scored.values())
        measured_weight = sum(v["weight"] for v in scored.values() if v["basis"] == "measured")
        overall = None
        reason = ""
        studio_only = bool(self.benchmarks) and all(b.get("environment", {}).get("isStudio", True) for b in self.benchmarks)
        if studio_only and not self.args.allow_studio_score:
            reason = (
                "Overall score withheld: every benchmark was taken in Studio, which does not represent player devices or live servers. "
                "Category scores below are still shown. Re-run with --allow-studio-score to print a Studio-only overall figure."
            )
        elif weight_scored >= 60 and measured_weight >= 30 and measured["desktop"][0] is not None:
            overall = round(sum(v["score"] * v["weight"] for v in scored.values()) / weight_scored)
        else:
            reason = (
                f"Overall score withheld: scored categories cover {weight_scored}% of the rubric "
                f"({measured_weight}% from measurements). It needs 60% coverage, 30% measured, and a client benchmark."
            )
        return {"categories": result, "overall": overall, "reason": reason, "coverage": weight_scored, "measuredCoverage": measured_weight}


# Rendering -------------------------------------------------------------------

def md_table(headers: list[str], rows: list[list], align: str | None = None) -> list[str]:
    if not rows:
        return []
    sep = "|" + "|".join((":---" if (not align or align[i] == "l") else "---:") for i in range(len(headers))) + "|"
    out = ["| " + " | ".join(headers) + " |", sep]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return out


def field_value(node) -> str:
    if isinstance(node, dict) and "provenance" in node:
        v = node.get("value")
        return f"{fmt(v) if v is not None else 'not set'} _({node['provenance']})_"
    return fmt(node)


def render_markdown(rep: Report, scores: dict) -> str:
    a = rep.args
    out: list[str] = [f"# {a.title}", ""]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out.append(f"Generated {now} by roblox-performance. Budget: `{rep.budget['genre']}` / `{rep.budget['tier']}`.")
    out.append("")
    counts = {s: sum(1 for f in rep.findings if f["severity"] == s) for s in SEVERITIES}
    by_prov = {}
    for f in rep.findings:
        by_prov[f["provenance"]] = by_prov.get(f["provenance"], 0) + 1

    out += ["## Executive summary", ""]
    if rep.notes.get("summary"):
        out += [rep.notes["summary"], ""]
    out.append(
        f"- Findings: **{counts['critical']} critical, {counts['high']} high, {counts['medium']} medium, {counts['low']} low**"
        f" ({', '.join(f'{n} {p}' for p, n in sorted(by_prov.items(), key=lambda kv: PROVENANCE_RANK.get(kv[0], 9))) or 'none'})."
    )
    if scores["overall"] is not None:
        out.append(f"- Overall score: **{scores['overall']}/100** (heuristic rubric, {scores['measuredCoverage']}% of weight from measurements; not a prediction of device performance).")
    else:
        out.append(f"- {scores['reason']}")
    for c in rep.comparisons:
        out.append(f"- Before/after ({c['context']}): {c['summary']}")
    top = [f for f in rep.findings if f["severity"] in ("critical", "high")][:5]
    if top:
        out += ["", "Highest-impact items:", ""]
        out += [f"{i}. **{f['title']}** ({f['severity']}, {f['provenance']})" for i, f in enumerate(top, 1)]
    out.append("")

    out += ["## Test environment", ""]
    if rep.benchmarks:
        rows = []
        for b in rep.benchmarks:
            e = b.get("environment", {})
            rows.append([
                b.get("name"), e.get("context"), "Studio" if e.get("isStudio") else "live", e.get("device") or "not recorded",
                e.get("graphicsQuality") or e.get("savedQualityLevel") or "n/a", e.get("players"), e.get("map") or "n/a",
                e.get("build") or f"place v{e.get('placeVersion')}", b.get("config", {}).get("trials"), b.get("startedUtc"),
            ])
        out += md_table(["Benchmark", "Context", "Where", "Device", "Graphics", "Players", "Map", "Build", "Trials", "Started"], rows)
        conf = sorted({c for b in rep.benchmarks for c in b.get("confounders", [])})
        if conf:
            out += ["", "Known confounding factors:", ""] + [f"- {c}" for c in conf]
    else:
        out.append("No benchmark was supplied: this report contains no frame-time measurements.")
    out += ["", "Inputs: " + "; ".join(rep.sources), ""]

    if rep.profile:
        p = rep.profile
        out += ["## Game performance profile", "", "Values are labelled measured / config / static / assumption / unavailable.", ""]
        rows = [
            ["Genre", field_value(p.get("genre"))],
            ["Max server population", field_value(p.get("population", {}).get("maxPlayers"))],
            ["Target devices", field_value(p.get("targetDevices"))],
        ]
        for key, label in [("concurrentNpcs", "Expected concurrent NPCs"), ("concurrentProjectiles", "Expected concurrent projectiles"),
                           ("simultaneousAbilities", "Max simultaneous abilities"), ("visibleInstances", "Expected visible instances"),
                           ("sessionMinutes", "Expected session (minutes)"), ("latencyCriticalActions", "Latency-critical actions")]:
            rows.append([label, field_value(p.get("expected", {}).get(key))])
        ext = p.get("world", {}).get("mapExtent")
        if ext:
            rows.append(["Map dimensions (studs)", f"{fmt(ext.get('studsX'))} x {fmt(ext.get('studsY'))} x {fmt(ext.get('studsZ'))} _(static)_"])
        rows.append(["Workspace parts", field_value(p.get("world", {}).get("workspaceParts"))])
        rows.append(["Physics complexity", field_value(p.get("physicsComplexity"))])
        rows.append(["Streaming", ", ".join(f"{k}={fmt(v)}" for k, v in (p.get("streaming") or {}).items()) + " _(config)_"])
        rows.append(["Lighting", ", ".join(f"{k}={field_value(v)}" for k, v in (p.get("lighting") or {}).items())])
        net = p.get("network", {})
        rows.append(["Network", f"RemoteEvents {field_value(net.get('remoteEvents'))}, Unreliable {field_value(net.get('unreliableRemoteEvents'))}, RemoteFunctions {field_value(net.get('remoteFunctions'))}; architecture {field_value(net.get('architecture'))}"])
        rows.append(["Camera", field_value(p.get("camera"))])
        out += md_table(["Item", "Value"], rows) + [""]

    out += ["## Performance budget compliance", ""]
    any_budget = False
    for b in rep.benchmarks:
        context = b.get("environment", {}).get("context", "client")
        limits = rep.budget["server" if context == "server" else "client"]
        rows = []
        for stage in b.get("aggregate", []):
            means = {m: v["mean"] for m, v in stage["metrics"].items()}
            for c in check_budget(means, limits):
                rows.append([stage["name"], METRICS.get(c["metric"], {}).get("label", c["metric"]), fmt(c["value"]), c["limit"], "pass" if c["pass"] else "**FAIL**"])
        if rows:
            any_budget = True
            out += [f"### {b.get('name')} ({context})", ""] + md_table(["Stage", "Metric", "Measured", "Budget", "Result"], rows, "lllll") + [""]
    if not any_budget:
        out += ["No benchmark metrics to check against the budget.", ""]

    if rep.benchmarks:
        out += ["## Measurements", ""]
        for b in rep.benchmarks:
            rows = []
            for stage in b.get("aggregate", []):
                m = stage["metrics"]

                def v(key):
                    return fmt(m[key]["mean"]) if key in m else "n/a"

                rows.append([stage["name"], v("fpsMean"), v("frameMedianMs"), v("frameP95Ms"), v("frameP99Ms"), v("frameMaxMs"), v("overBudgetPct"),
                             v("heartbeatTimeMs"), v("physicsStepMs"), v("totalMemoryMb"), v("dataSendKbps"), v("instanceCount")])
            out += [f"### {b.get('name')} ({b.get('environment', {}).get('context')}, mean of {b.get('config', {}).get('trials')} trial(s))", ""]
            out += md_table(["Stage", "Avg FPS", "Median ms", "P95 ms", "P99 ms", "Max ms", "Over budget %", "Heartbeat ms", "Physics ms", "Memory MB", "Send kbps", "Instances"], rows, "lrrrrrrrrrrr")
            synthetic = [s["name"] for s in b.get("trials", [{}])[0].get("stages", []) if s.get("synthetic")]
            if synthetic:
                out += ["", f"Synthetic workload stages (not real players): {', '.join(synthetic)}."]
            out.append("")

    for c in rep.comparisons:
        out += [f"## Before and after ({c['context']})", "", f"**{c['summary']}**", ""]
        if c.get("incompatibilities"):
            out += ["Environments differ, so no improvement is claimed:", ""] + [f"- {p}" for p in c["incompatibilities"]] + [""]
        for stage in c["stages"]:
            rows = [[r["label"], f"{fmt(r['baseline'])} {r['unit']}", f"{fmt(r['candidate'])} {r['unit']}",
                     f"{r['delta']:+.2f}" + ("" if r["pct"] is None else f" ({r['pct']:+.1f}%)"), r["verdict"]]
                    for r in stage["metrics"] if r["verdict"] != "no-change" or r["metric"] in ("fpsMean", "frameP95Ms", "frameP99Ms", "heartbeatTimeMs")]
            if rows:
                out += [f"### {stage['name']}", ""] + md_table(["Metric", "Before", "After", "Change", "Verdict"], rows, "lrrrl") + [""]

    if rep.notes.get("changes"):
        out += ["## Changes applied", ""] + [f"- {c}" for c in rep.notes["changes"]] + [""]

    out += ["## Findings", ""]
    if not rep.findings:
        out += ["No findings from the supplied inputs.", ""]
    shown_low = 0
    for sev in SEVERITIES:
        group = [f for f in rep.findings if f["severity"] == sev]
        if not group:
            continue
        out += [f"### {sev.capitalize()} ({len(group)})", ""]
        if sev == "low":
            # Low findings are listed compactly so they do not bury the rest.
            for f in group[: a.max_low]:
                loc = f" - {f['where'][0]}" if f["where"] else ""
                out.append(f"- {f['title']}{loc} _({f['provenance']})_")
                shown_low += 1
            if len(group) > a.max_low:
                out.append(f"- ... {len(group) - a.max_low} more low-severity items (see the JSON inputs)")
            out.append("")
            continue
        for i, f in enumerate(group, 1):
            conf = f", confidence {f['confidence']}" if f.get("confidence") else ""
            out += [f"#### {sev[0].upper()}{i}. {f['title']}", ""]
            out.append(f"- Evidence: **{f['provenance']}**{conf}; source `{f['source']}`")
            if f["detail"]:
                out.append(f"- Detail: {f['detail']}")
            if f["where"]:
                out.append("- Where: " + "; ".join(f"`{w}`" for w in f["where"][:8]))
            if f["fix"]:
                out.append(f"- Recommended fix: {f['fix']}")
            out.append(f"- Effort: {f['effort']} (S = hours, M = days, L = a week or more)")
            if f["risk"]:
                out.append(f"- Check after fixing: {f['risk']}")
            out.append("")

    if rep.memory:
        out += ["## Memory and lifecycle", ""]
        for m in rep.memory:
            out.append(f"Run on {m.get('context')}: {m.get('cycles', m.get('samples'))} steps, {m.get('metricsTracked')} metrics tracked, {m.get('stableMetrics')} stable.")
            rows = [[r["metric"], r["verdict"], fmt(r.get("afterWarmup")), fmt(r.get("last")), fmt(r.get("growth")), fmt(r.get("slopePerStep"), 3), fmt(r.get("r2"))]
                    for r in m.get("results", [])[:15]]
            out += [""] + md_table(["Metric", "Verdict", "After warm-up", "End", "Growth", f"Slope {m.get('unit', '')}", "r2"], rows, "llrrrrr") + [""]
            out += [f"- {c}" for c in m.get("caveats", [])] + [""]

    if rep.taps:
        out += ["## Network", ""]
        for t in rep.taps:
            mc = t.get("measuredConnection", {})
            out.append(
                f"Tap on {t['context']} ({t['direction']}), {fmt(t['durationS'])} s, {t['players']} player(s): {fmt(t['callsPerSec'])} remote calls/s, "
                f"~{fmt(t['estBytesPerSec'])} B/s estimated. Measured connection: send {fmt((mc.get('DataSendKbps') or {}).get('mean'))} kbps, "
                f"receive {fmt((mc.get('DataReceiveKbps') or {}).get('mean'))} kbps."
            )
            rows = [[r["path"], r["class"], r["calls"], fmt(r["callsPerSec"]), r["peakCallsInOneSecond"], fmt(r["estBytesPerSec"]), r["estMaxPayload"]] for r in t.get("remotes", [])[:12]]
            out += [""] + md_table(["Remote", "Class", "Calls", "Calls/s", "Peak in 1 s", "Est. B/s", "Est. max payload"], rows, "llrrrrr")
            out += ["", f"Byte figures are {t.get('byteFiguresAre')}. RemoteFunctions not counted: {t.get('remoteFunctionsNotTapped')}.", ""]

    out += ["## Scores", "", "Heuristic rubric. A category is scored only when its inputs exist; scores from static analysis alone say nothing about real device performance.", ""]
    rows = [[v["label"], v["weight"], "not scored" if v["score"] is None else v["score"], v["basis"], v["findings"]] for v in scores["categories"].values()]
    out += md_table(["Category", "Weight", "Score", "Basis", "Findings"], rows, "lrrlr")
    out += ["", f"**Overall: {scores['overall']}/100**" if scores["overall"] is not None else f"**{scores['reason']}**", ""]

    out += ["## Remaining risks and untested scenarios", ""]
    risks = list(rep.notes.get("risks", []))
    untested = list(rep.notes.get("untested", []))
    if not any(not b.get("environment", {}).get("isStudio", True) for b in rep.benchmarks):
        untested.append("No measurement from a physical device: mobile frame rate, thermal behaviour and memory limits are unverified.")
    if not any((b.get("environment", {}).get("players") or 0) > 1 for b in rep.benchmarks):
        untested.append("No multi-client run: per-player replication, character load and real network conditions are unverified.")
    if not rep.memory:
        untested.append("No repeated-cycle memory run (respawn, rounds, UI open/close).")
    if not rep.taps:
        untested.append("No remote traffic capture during representative play.")
    unavailable = sorted({u for s in rep.audits.values() for u in s.get("unavailable", [])})
    if risks:
        out += ["Risks:", ""] + [f"- {r}" for r in risks] + [""]
    out += ["Untested:", ""] + [f"- {u}" for u in untested] + [""]
    if unavailable:
        out += ["Data that could not be read in this environment:", ""] + [f"- {u}" for u in unavailable] + [""]
    for st in rep.selftests:
        out.append(f"PerfKit self-test in this place: {st['passed']}/{st['total']} passed.")
    return "\n".join(out) + "\n"


CSS = """
:root{--surface:#fcfcfb;--page:#f9f9f7;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--grid:#e1e0d9;--axis:#c3c2b7;--series:#2a78d6;--good:#0ca30c;--warning:#fab219;--serious:#ec835a;--critical:#d03b3b}
@media (prefers-color-scheme:dark){:root{--surface:#1a1a19;--page:#0d0d0d;--ink:#f0efec;--ink2:#c3c2b7;--grid:#2c2c2a;--axis:#383835;--series:#3987e5}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 16px 64px}h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 10px;padding-top:14px;border-top:1px solid var(--grid)}h3{font-size:16px;margin:22px 0 8px}h4{font-size:15px;margin:18px 0 6px}
p,li{color:var(--ink2)}strong,h1,h2,h3,h4{color:var(--ink)}code{background:var(--surface);border:1px solid var(--grid);border-radius:4px;padding:0 4px;font-size:13px}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;background:var(--surface);font-size:13.5px;margin:8px 0}th,td{padding:6px 10px;border-bottom:1px solid var(--grid);text-align:left;vertical-align:top}th{color:var(--ink2);font-weight:600}td.r,th.r{text-align:right;font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0}.tile{background:var(--surface);border:1px solid var(--grid);border-radius:8px;padding:12px 14px}.tile b{display:block;font-size:26px;color:var(--ink)}.tile span{font-size:12.5px;color:var(--ink2)}
.sev{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;color:var(--ink)}.sev i{width:10px;height:10px;border-radius:2px;display:inline-block}
.chart{background:var(--surface);border:1px solid var(--grid);border-radius:8px;padding:12px;margin:10px 0}.chart text{fill:var(--ink2);font-size:11.5px}.chart .v{fill:var(--ink)}.bar{fill:var(--series)}.bar:hover{opacity:.8}.budget{stroke:var(--ink2);stroke-dasharray:4 3}
"""
SEV_COLOR = {"critical": "var(--critical)", "high": "var(--serious)", "medium": "var(--warning)", "low": "var(--muted)"}


def bar_chart(title: str, rows: list[tuple[str, float]], unit: str, budget: float | None) -> str:
    """Horizontal single-series bars with an optional budget reference line."""
    if not rows:
        return ""
    label_w, bar_w, row_h = 190, 520, 26
    top = max([v for _, v in rows] + ([budget] if budget else [])) * 1.12 or 1
    height = len(rows) * row_h + 34
    parts = [f'<div class="chart" role="img" aria-label="{html.escape(title)}"><strong>{html.escape(title)}</strong>',
             f'<svg viewBox="0 0 {label_w + bar_w + 70} {height}" width="100%">']
    for i, (name, value) in enumerate(rows):
        y = i * row_h + 8
        w = max(1.0, value / top * bar_w)
        parts.append(f'<text x="{label_w - 8}" y="{y + 13}" text-anchor="end">{html.escape(name[:28])}</text>')
        parts.append(f'<rect class="bar" x="{label_w}" y="{y}" width="{w:.1f}" height="16" rx="4"><title>{html.escape(name)}: {fmt(value)} {unit}</title></rect>')
        parts.append(f'<text class="v" x="{label_w + w + 6:.1f}" y="{y + 13}">{fmt(value)} {unit}</text>')
    if budget:
        x = label_w + budget / top * bar_w
        parts.append(f'<line class="budget" x1="{x:.1f}" x2="{x:.1f}" y1="2" y2="{height - 22}"/>')
        parts.append(f'<text x="{x:.1f}" y="{height - 6}" text-anchor="middle">budget {fmt(budget)} {unit}</text>')
    parts.append(f'<line x1="{label_w}" x2="{label_w}" y1="2" y2="{height - 22}" stroke="var(--axis)"/></svg></div>')
    return "".join(parts)


def md_to_html(md: str) -> str:
    """Small Markdown subset renderer (headings, lists, tables, bold, code, italics)."""
    import re

    def inline(text: str) -> str:
        text = html.escape(text)
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<![\w])_([^_]+)_(?![\w])", r"<em>\1</em>", text)
        return text

    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1]):
            aligns = ["r" if c.strip().endswith(":") else "" for c in lines[i + 1].strip("|").split("|")]
            head = [c.strip() for c in line.strip("|").split("|")]
            out.append('<div class="wrap"><table><thead><tr>' + "".join(f'<th class="{a}">{inline(h)}</th>' for h, a in zip(head, aligns)) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", lines[i].strip()[1:-1])]
                out.append("<tr>" + "".join(f'<td class="{aligns[k] if k < len(aligns) else ""}">{inline(c)}</td>' for k, c in enumerate(cells)) + "</tr>")
                i += 1
            out.append("</tbody></table></div>")
            continue
        m = re.match(r"^(#{1,4}) (.*)", line)
        if m:
            out.append(f"<h{len(m.group(1))}>{inline(m.group(2))}</h{len(m.group(1))}>")
        elif re.match(r"^(- |\d+\. )", line):
            tag = "ul" if line.startswith("- ") else "ol"
            out.append(f"<{tag}>")
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i]):
                out.append("<li>" + inline(re.sub(r"^(- |\d+\. )", "", lines[i])) + "</li>")
                i += 1
            out.append(f"</{tag}>")
            continue
        elif line.strip():
            out.append(f"<p>{inline(line)}</p>")
        i += 1
    return "\n".join(out)


def render_html(rep: Report, scores: dict, md: str) -> str:
    counts = {s: sum(1 for f in rep.findings if f["severity"] == s) for s in SEVERITIES}
    tiles = ['<div class="tiles">']
    overall = f"{scores['overall']}/100" if scores["overall"] is not None else "n/a"
    tiles.append(f'<div class="tile"><b>{overall}</b><span>overall score (heuristic)</span></div>')
    for s in SEVERITIES:
        tiles.append(f'<div class="tile"><b>{counts[s]}</b><span class="sev"><i style="background:{SEV_COLOR[s]}"></i>{s} findings</span></div>')
    tiles.append("</div>")
    charts = []
    for b in rep.benchmarks:
        context = b.get("environment", {}).get("context", "client")
        limits = rep.budget["server" if context == "server" else "client"]
        for metric, unit in (("frameP95Ms", "ms"), ("heartbeatTimeMs", "ms")) if context == "server" else (("frameP95Ms", "ms"), ("frameP99Ms", "ms")):
            rows = [(s["name"], s["metrics"][metric]["mean"]) for s in b.get("aggregate", []) if metric in s["metrics"]]
            build = b.get("environment", {}).get("build")
            where = f"{context}, {build}" if build else context
            charts.append(bar_chart(f"{METRICS[metric]['label']} by stage: {b.get('name')} ({where})", rows, unit, (limits.get(metric) or {}).get("max")))
    scored = [(v["label"], v["score"]) for v in scores["categories"].values() if v["score"] is not None]
    if scored:
        charts.append(bar_chart("Category scores (heuristic, out of 100)", scored, "", None))
    body = md_to_html(md)
    # Place tiles and charts after the executive summary heading block.
    marker = "<h2>Test environment</h2>"
    visuals = "".join(tiles) + "".join(charts)
    body = body.replace(marker, visuals + marker, 1) if marker in body else visuals + body
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(rep.args.title)}</title><style>{CSS}</style></head><body><main>{body}</main></body></html>"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", help="PerfKit JSON outputs (globs allowed)")
    parser.add_argument("--title", default="Roblox performance report")
    parser.add_argument("--notes", help="JSON with summary / untested / risks / findings / changes")
    parser.add_argument("--budget")
    parser.add_argument("--genre")
    parser.add_argument("--tier", choices=["desktop", "mid_mobile", "low_mobile"], default="desktop")
    parser.add_argument("--out", default="performance_report.md")
    parser.add_argument("--html")
    parser.add_argument("--json", help="also write findings and scores as JSON")
    parser.add_argument("--max-low", type=int, default=10, help="low-severity findings listed")
    parser.add_argument("--allow-studio-score", action="store_true", help="print an overall score even when all benchmarks are from Studio")
    args = parser.parse_args(argv)

    rep = Report(args)
    if args.notes:
        rep.notes = load_json(args.notes)
    paths: list[str] = []
    for pattern in args.inputs:
        matches = sorted(glob.glob(pattern))
        paths.extend(matches if matches else [pattern])
    for path in paths:
        if Path(path).name in ("bridge.json",) or (args.notes and Path(path).resolve() == Path(args.notes).resolve()):
            continue
        try:
            rep.ingest(path)
        except (OSError, ValueError, KeyError) as exc:
            print(f"warning: skipped {path}: {exc}", file=sys.stderr)
    rep.finish()
    scores = rep.scores()
    md = render_markdown(rep, scores)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(md, encoding="utf-8")
    print(f"wrote {args.out} ({len(rep.findings)} findings)")
    if args.html:
        Path(args.html).write_text(render_html(rep, scores, md), encoding="utf-8")
        print(f"wrote {args.html}")
    if args.json:
        from perf_common import write_json

        write_json(args.json, {"schema": "perfkit.report/1", "findings": rep.findings, "scores": scores, "budget": rep.budget})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
