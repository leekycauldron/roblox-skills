#!/usr/bin/env python3
"""Compare two PerfKit benchmark result files (before vs after).

    python compare_benchmarks.py baseline.json candidate.json \
        --genre hero_shooter --tier desktop --json comparison.json --md comparison.md

Refuses to compare runs from incompatible environments (different context,
device, graphics quality, player count, or scenario) unless --force is given,
in which case every result is marked as not comparable.

A change counts as an improvement or regression only when it is larger than
all of: the threshold percentage, twice the run-to-run noise, and a small
absolute floor per metric. With a single trial there is no noise estimate, so
changes are reported as "unverified" unless they are at least three times the
threshold. Nothing here claims an optimization worked; it reports what the
measurements support.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_common import INFO_METRICS, METRICS, check_budget, fmt, load_budget, load_json, unwrap, write_json  # noqa: E402

ENV_KEYS = ["context", "isStudio", "device", "graphicsQuality", "savedQualityLevel", "players", "map", "networkSimulation", "viewport"]


def stage_key(stage: dict) -> str:
    spec = {k: v for k, v in stage.items() if k != "name"}
    return json.dumps(spec, sort_keys=True)


def compatibility(base: dict, cand: dict) -> list[str]:
    problems = []
    be, ce = base.get("environment", {}), cand.get("environment", {})
    for key in ENV_KEYS:
        if be.get(key) != ce.get(key):
            problems.append(f"environment.{key}: baseline={be.get(key)!r} candidate={ce.get(key)!r}")
    bs = [stage_key(s) for s in base.get("config", {}).get("stages", [])]
    cs = [stage_key(s) for s in cand.get("config", {}).get("stages", [])]
    if bs != cs:
        problems.append("scenario: stage list or stage parameters differ")
    if base.get("config", {}).get("budgetMs") != cand.get("config", {}).get("budgetMs"):
        problems.append("config.budgetMs differs (changes spike counts)")
    return problems


def judge(name: str, b: dict, c: dict, threshold_pct: float, sigma: float) -> dict:
    meta = METRICS.get(name, {"label": name, "unit": "", "better": "lower", "floor": 0.0})
    bm, cm = b["mean"], c["mean"]
    delta = cm - bm
    pct = (delta / bm * 100) if bm else (0.0 if delta == 0 else float("inf"))
    trials = min(b.get("trials", 1), c.get("trials", 1))
    noise = max(b.get("stdev", 0.0), c.get("stdev", 0.0))
    needed = max(abs(bm) * threshold_pct / 100, sigma * noise, meta["floor"])
    direction = -1 if meta["better"] == "higher" else 1  # positive `worse` means regression
    worse = delta * direction
    if abs(delta) <= needed:
        verdict = "no-change"
    elif trials < 2 and abs(delta) < 3 * max(abs(bm) * threshold_pct / 100, meta["floor"]):
        verdict = "unverified"
    else:
        verdict = "regression" if worse > 0 else "improvement"
    return {
        "metric": name,
        "label": meta["label"],
        "unit": meta["unit"],
        "baseline": bm,
        "candidate": cm,
        "delta": round(delta, 4),
        "pct": None if pct in (float("inf"), float("-inf")) else round(pct, 2),
        "noise": round(noise, 4),
        "neededDelta": round(needed, 4),
        "trials": trials,
        "verdict": verdict,
    }


def scope_stats(bench: dict, stage_name: str) -> dict[str, dict]:
    """Named-scope timings (RuntimeProfiler.scope / custom stages) per stage, across trials."""
    series: dict[str, list[float]] = {}
    for trial in bench.get("trials", []):
        for stage in trial.get("stages", []):
            if stage.get("name") == stage_name:
                for scope in stage.get("scopes") or []:
                    series.setdefault(scope["name"], []).append(scope["meanMs"])
    out = {}
    for name, values in series.items():
        mean = sum(values) / len(values)
        var = sum((v - mean) ** 2 for v in values) / len(values)
        out[name] = {"mean": round(mean, 4), "stdev": round(var ** 0.5, 4), "trials": len(values)}
    return out


def compare(base: dict, cand: dict, budget: dict | None, threshold_pct: float, sigma: float, forced: bool) -> dict:
    problems = compatibility(base, cand)
    context = cand.get("environment", {}).get("context", "client")
    limits = (budget or {}).get("server" if context == "server" else "client", {})
    out = {
        "schema": "perfkit.comparison/1",
        "baseline": {"name": base.get("name"), "startedUtc": base.get("startedUtc"), "build": base.get("environment", {}).get("build")},
        "candidate": {"name": cand.get("name"), "startedUtc": cand.get("startedUtc"), "build": cand.get("environment", {}).get("build")},
        "context": context,
        "comparable": not problems,
        "incompatibilities": problems,
        "forced": forced and bool(problems),
        "thresholdPct": threshold_pct,
        "noiseSigma": sigma,
        "budget": {"genre": budget["genre"], "tier": budget["tier"]} if budget else None,
        "stages": [],
        "confounders": sorted(set(base.get("confounders", []) + cand.get("confounders", []))),
    }
    cand_stages = {s["name"]: s for s in cand.get("aggregate", [])}
    totals = {"improvement": 0, "regression": 0, "no-change": 0, "unverified": 0}
    budget_failures = 0
    for bstage in base.get("aggregate", []):
        cstage = cand_stages.get(bstage["name"])
        if not cstage:
            continue
        rows = []
        for metric, bvals in bstage["metrics"].items():
            if metric in INFO_METRICS or metric not in cstage["metrics"]:
                continue
            row = judge(metric, bvals, cstage["metrics"][metric], threshold_pct, sigma)
            if problems:
                row["verdict"] = "not-comparable"
            else:
                totals[row["verdict"]] += 1
            rows.append(row)
        bscopes, cscopes = scope_stats(base, bstage["name"]), scope_stats(cand, bstage["name"])
        scope_rows = []
        for scope_name, bvals in bscopes.items():
            if scope_name in cscopes:
                METRICS[f"scope:{scope_name}"] = {"label": f"Scope {scope_name} (mean per call)", "unit": "ms", "better": "lower", "floor": 0.05}
                row = judge(f"scope:{scope_name}", bvals, cscopes[scope_name], threshold_pct, sigma)
                if problems:
                    row["verdict"] = "not-comparable"
                else:
                    totals[row["verdict"]] += 1
                scope_rows.append(row)
        order = list(METRICS)
        rows.sort(key=lambda r: order.index(r["metric"]) if r["metric"] in order else 99)
        rows = scope_rows + rows
        cand_means = {m: v["mean"] for m, v in cstage["metrics"].items()}
        base_means = {m: v["mean"] for m, v in bstage["metrics"].items()}
        checks = check_budget(cand_means, limits) if limits else []
        base_pass = {c["metric"]: c["pass"] for c in (check_budget(base_means, limits) if limits else [])}
        for c in checks:
            c["baselinePass"] = base_pass.get(c["metric"])
            if not c["pass"]:
                budget_failures += 1
        out["stages"].append({"name": bstage["name"], "type": bstage.get("type"), "metrics": rows, "budget": checks})
    out["totals"] = totals
    out["budgetFailures"] = budget_failures
    if problems:
        out["summary"] = "Runs are NOT comparable; no improvement or regression is claimed."
    elif totals["regression"] and totals["improvement"]:
        out["summary"] = f"Mixed: {totals['improvement']} metric(s) improved and {totals['regression']} regressed."
    elif totals["regression"]:
        out["summary"] = f"Regression: {totals['regression']} metric(s) got worse beyond noise."
    elif totals["improvement"]:
        out["summary"] = f"Improvement supported by measurements on {totals['improvement']} metric(s); none regressed."
    elif totals["unverified"]:
        out["summary"] = "Changes are within what a single trial can confirm: run at least 3 trials each."
    else:
        out["summary"] = "No measurable change."
    return out


ARROW = {"improvement": "better", "regression": "WORSE", "no-change": "same", "unverified": "unverified", "not-comparable": "n/c"}


def to_markdown(result: dict) -> str:
    lines = [f"# Benchmark comparison ({result['context']})", ""]
    lines.append(f"**{result['summary']}**")
    lines.append("")
    lines.append(f"- Baseline: `{result['baseline']['name']}` {result['baseline'].get('build') or ''} ({result['baseline'].get('startedUtc')})")
    lines.append(f"- Candidate: `{result['candidate']['name']}` {result['candidate'].get('build') or ''} ({result['candidate'].get('startedUtc')})")
    lines.append(f"- Change threshold: {result['thresholdPct']}% and {result['noiseSigma']}x run-to-run noise")
    if result["incompatibilities"]:
        lines += ["", "## Environments differ", ""] + [f"- {p}" for p in result["incompatibilities"]]
    for stage in result["stages"]:
        lines += ["", f"## Stage: {stage['name']}", "", "| Metric | Baseline | Candidate | Change | Noise | Verdict |", "|---|---:|---:|---:|---:|---|"]
        for r in stage["metrics"]:
            pct = "" if r["pct"] is None else f" ({r['pct']:+.1f}%)"
            lines.append(
                f"| {r['label']} | {fmt(r['baseline'])} {r['unit']} | {fmt(r['candidate'])} {r['unit']} | {r['delta']:+.2f}{pct} | {fmt(r['noise'])} | {ARROW[r['verdict']]} |"
            )
        if stage["budget"]:
            lines += ["", "| Budget check | Candidate | Limit | Result | Baseline |", "|---|---:|---|---|---|"]
            for c in stage["budget"]:
                was = "" if c.get("baselinePass") is None else ("pass" if c["baselinePass"] else "FAIL")
                lines.append(f"| {METRICS.get(c['metric'], {}).get('label', c['metric'])} | {fmt(c['value'])} | {c['limit']} | {'pass' if c['pass'] else 'FAIL'} | {was} |")
    if result["confounders"]:
        lines += ["", "## Known confounding factors", ""] + [f"- {c}" for c in result["confounders"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--budget", help="budget file (default: assets/budgets/presets.json)")
    parser.add_argument("--genre")
    parser.add_argument("--tier", choices=["desktop", "mid_mobile", "low_mobile"], default="desktop")
    parser.add_argument("--no-budget", action="store_true")
    parser.add_argument("--threshold-pct", type=float)
    parser.add_argument("--force", action="store_true", help="compare even if environments differ (results marked not comparable)")
    parser.add_argument("--json")
    parser.add_argument("--md")
    parser.add_argument("--fail-on-regression", action="store_true")
    args = parser.parse_args(argv)

    base, cand = unwrap(load_json(args.baseline)), unwrap(load_json(args.candidate))
    for label, data in (("baseline", base), ("candidate", cand)):
        if data.get("schema") != "perfkit.benchmark/1":
            print(f"error: {label} is not a perfkit.benchmark/1 file", file=sys.stderr)
            return 2
    budget = None if args.no_budget else load_budget(args.budget, args.genre, args.tier)
    reg = (budget or {}).get("regression", {})
    threshold = args.threshold_pct if args.threshold_pct is not None else reg.get("thresholdPct", 5)
    result = compare(base, cand, budget, threshold, reg.get("noiseSigma", 2), args.force)
    if result["incompatibilities"] and not args.force:
        print("error: these runs are not comparable:", file=sys.stderr)
        for p in result["incompatibilities"]:
            print(f"  - {p}", file=sys.stderr)
        print("Re-run the benchmark in a matching environment, or pass --force to see the numbers anyway.", file=sys.stderr)
        return 2
    md = to_markdown(result)
    if args.json:
        write_json(args.json, result)
    if args.md:
        Path(args.md).write_text(md, encoding="utf-8")
    print(md)
    if args.fail_on_regression and (result["totals"]["regression"] or result["budgetFailures"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
