#!/usr/bin/env python3
"""Design and evaluate controlled experiments (A/B tests).

  design    Sample size, duration and a pre-registration checklist from an experiment spec
            (schemas/experiment_schema.json). Run BEFORE launching.
  evaluate  Effect sizes, confidence intervals, p-values, sample-ratio check, guardrails,
            multiple-comparison correction, novelty check and a verdict. Refuses to call a winner
            before the planned sample is reached unless a strict interim threshold is met.

Data for `evaluate`: one row per user (player_id, variant, one column per metric; optional
exposure_date), or an aggregate table (variant, users, and for each metric either <m>_successes
or <m>_mean and <m>_sd).

Examples:
  python analyze_experiments.py design --spec experiment.json --out out/
  python analyze_experiments.py evaluate --spec experiment.json --data exp_users.csv --out out/
  python analyze_experiments.py evaluate --spec experiment.json --data exp_users.csv --interim --out out/
"""
from __future__ import annotations

import argparse
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts, stats  # noqa: E402
from ralib.io import DataError, emit, md_table, num, pct, read_table, to_number  # noqa: E402
from ralib.schema import load_and_validate  # noqa: E402

REQUIRED_DESIGN_FIELDS = ["hypothesis", "control", "treatments", "randomization_unit", "primary_metric", "guardrails",
                          "stopping_criteria", "confounders"]


def design(spec: dict) -> dict:
    pm = spec["primary_metric"]
    alpha, power = spec.get("alpha", 0.05), spec.get("power", 0.8)
    arms = 1 + len(spec["treatments"])
    comparisons = len(spec["treatments"])
    if pm["type"] == "proportion":
        n = stats.sample_size_proportions(pm["baseline"], pm["mde_relative"], alpha, power, comparisons)
    else:
        if not pm.get("sd"):
            raise DataError("primary_metric.sd is required for a 'mean' metric (take it from historical data)")
        n = stats.sample_size_means(pm["sd"], abs(pm["baseline"] * pm["mde_relative"]), alpha, power, comparisons)
    daily = spec.get("expected_daily_eligible_users")
    min_days, max_days = spec.get("min_duration_days", 14), spec.get("max_duration_days", 60)
    warnings, days, achievable = [], None, None
    if daily:
        raw = math.ceil(n * arms / daily)
        days = max(min_days, math.ceil(raw / 7) * 7)  # whole weeks: weekday and weekend players both represented
        if days > max_days:
            per_arm = int(daily * max_days / arms)
            achievable = stats.mde_for_sample(pm["baseline"], per_arm, alpha, power) if pm["type"] == "proportion" else None
            warnings.append(f"Needs {days} days at {daily:,} eligible users/day, beyond the {max_days}-day cap. "
                            + (f"In {max_days} days the smallest detectable relative change is about {achievable * 100:.1f}%. " if achievable else "")
                            + "Options: accept a larger MDE, pick a higher-baseline metric closer to the change, or widen eligibility.")
    else:
        warnings.append("expected_daily_eligible_users not set: duration cannot be estimated.")
    missing = [f for f in REQUIRED_DESIGN_FIELDS if not spec.get(f)]
    if missing:
        warnings.append(f"Spec is missing pre-registration fields: {missing}. Fill them in before launch.")
    if spec.get("randomization_unit") != "player":
        warnings.append("Randomization unit is not 'player': analysis here assumes independent players. Server- or session-level "
                        "assignment needs cluster-aware analysis and a larger sample.")
    if len(spec.get("secondary_metrics", [])) > 5:
        warnings.append("More than five secondary metrics: expect false positives even after correction; trim the list.")
    return {
        "experiment": spec["id"], "hypothesis": spec.get("hypothesis"), "arms": arms,
        "alpha": alpha, "power": power, "bonferroni_comparisons": comparisons,
        "primary_metric": pm, "required_users_per_arm": n, "required_users_total": n * arms,
        "expected_daily_eligible_users": daily, "planned_duration_days": days, "achievable_mde_at_max_duration": achievable,
        "allocation": spec.get("allocation") or {v: 1 for v in [spec["control"]] + spec["treatments"]},
        "rules": [
            f"Fix the sample size ({n:,} per arm) and duration before launch; do not stop early because a result looks good.",
            "Assign by stable hash of UserId + experiment id on the server; a player keeps the same variant across sessions and servers.",
            "Log exposure when the player first meets the changed feature, not at join, so unexposed players do not dilute the effect.",
            "Change nothing else for the exposed population while the test runs (updates, ad pushes, events): record any that happen.",
            "One interim look at most, using --interim (strict threshold). Guardrail breaches may stop the test at any time.",
        ],
        "warnings": warnings,
    }


def design_markdown(d: dict) -> str:
    pm = d["primary_metric"]
    L = [f"# Experiment plan: {d['experiment']}", "", f"**Hypothesis:** {d['hypothesis']}", "",
         md_table(["Item", "Value"], [
             ["Primary metric", f"{pm['name']} ({pm['type']}), baseline {pm['baseline']}, MDE {pm['mde_relative'] * 100:+.0f}% relative"],
             ["Alpha / power", f"{d['alpha']} / {d['power']}" + (f" (Bonferroni over {d['bonferroni_comparisons']} treatments)" if d["bonferroni_comparisons"] > 1 else "")],
             ["Users required per arm", f"{d['required_users_per_arm']:,}"], ["Users required in total", f"{d['required_users_total']:,}"],
             ["Eligible users per day (expected)", num(d["expected_daily_eligible_users"])],
             ["Planned duration", f"{d['planned_duration_days']} days" if d["planned_duration_days"] else "unknown"],
             ["Allocation", ", ".join(f"{k}: {v}" for k, v in d["allocation"].items())]]),
         "", "## Rules for a valid test"] + [f"- {r}" for r in d["rules"]]
    if d["warnings"]:
        L += ["", "## Warnings"] + [f"- {w}" for w in d["warnings"]]
    return "\n".join(L) + "\n"


# ---------- evaluation ----------

def load_groups(rows: list[dict], metrics: list[dict]) -> dict:
    """-> {variant: {'users': n, 'metrics': {name: {'values': [...]} | {'successes','n'} | {'mean','sd','n'}}, 'dates': {...}}}"""
    if not rows:
        raise DataError("experiment data is empty")
    cols = set(rows[0])
    if "variant" not in cols:
        raise DataError(f"experiment data needs a 'variant' column (found {sorted(cols)})")
    groups: dict = defaultdict(lambda: {"users": 0, "metrics": defaultdict(dict), "by_date": defaultdict(lambda: defaultdict(list))})
    aggregate = "users" in cols and "player_id" not in cols
    for r in rows:
        g = groups[str(r["variant"])]
        if aggregate:
            g["users"] += int(to_number(r["users"]) or 0)
            for m in metrics:
                name = m["name"]
                if f"{name}_successes" in cols:
                    g["metrics"][name] = {"successes": to_number(r[f"{name}_successes"]), "n": to_number(r["users"])}
                elif f"{name}_mean" in cols:
                    g["metrics"][name] = {"mean": to_number(r[f"{name}_mean"]), "sd": to_number(r.get(f"{name}_sd")), "n": to_number(r["users"])}
        else:
            g["users"] += 1
            for m in metrics:
                v = to_number(r.get(m["name"]))
                if v is not None:
                    g["metrics"][m["name"]].setdefault("values", []).append(v)
                    if r.get("exposure_date"):
                        g["by_date"][m["name"]][str(r["exposure_date"])[:10]].append(v)
    return dict(groups)


def _summary(cell: dict, mtype: str):
    if "values" in cell:
        vals = cell["values"]
        if mtype == "proportion":
            return {"k": sum(1 for v in vals if v > 0), "n": len(vals)}
        m, sd = stats.mean_sd(vals)
        return {"mean": m, "sd": sd, "n": len(vals), "values": vals}
    if "successes" in cell:
        return {"k": cell["successes"], "n": cell["n"]}
    if "mean" in cell:
        return {"mean": cell["mean"], "sd": cell["sd"], "n": cell["n"]}
    return None


def compare(control: dict, treat: dict, metric: dict, conf: float) -> dict | None:
    mtype = metric["type"]
    a, b = _summary(control["metrics"].get(metric["name"], {}), mtype), _summary(treat["metrics"].get(metric["name"], {}), mtype)
    if not a or not b:
        return None
    if mtype == "proportion":
        t = stats.two_proportion_test(a["k"], a["n"], b["k"], b["n"], conf)
        return {"metric": metric["name"], "type": mtype, "control": t["p1"], "treatment": t["p2"], "n_control": a["n"], "n_treatment": b["n"],
                "diff": t["diff"], "diff_ci": t["diff_ci"], "relative_lift": t["relative_lift"], "relative_lift_ci": t["relative_lift_ci"],
                "p_value": t["p_value"]}
    t = stats.welch_test(a["mean"], a["sd"], a["n"], b["mean"], b["sd"], b["n"], conf)
    ci, method = t.get("diff_ci"), "Welch t"
    if "values" in a and "values" in b and max(a["n"], b["n"]) <= 200000:
        ci, method = stats.bootstrap_mean_diff_ci(a["values"], b["values"], conf, 1000), "bootstrap (heavy-tailed metric)"
    rel_ci = (ci[0] / a["mean"], ci[1] / a["mean"]) if ci and ci[0] is not None and a["mean"] else None
    return {"metric": metric["name"], "type": mtype, "control": a["mean"], "treatment": b["mean"], "n_control": a["n"], "n_treatment": b["n"],
            "diff": t.get("diff"), "diff_ci": ci, "ci_method": method, "relative_lift": t.get("relative_lift"), "relative_lift_ci": rel_ci,
            "p_value": t.get("p_value")}


def novelty_check(control: dict, treat: dict, metric: dict) -> dict | None:
    name = metric["name"]
    dates = sorted(set(control["by_date"].get(name, {})) & set(treat["by_date"].get(name, {})))
    if len(dates) < 6:
        return None
    half = len(dates) // 2

    def lift(ds):
        c = [v for d in ds for v in control["by_date"][name][d]]
        t = [v for d in ds for v in treat["by_date"][name][d]]
        mc, mt = sum(c) / len(c), sum(t) / len(t)
        return (mt - mc) / mc if mc else None
    early, late = lift(dates[:half]), lift(dates[half:])
    fading = early is not None and late is not None and early > 0 and late < 0.5 * early
    return {"early_lift": early, "late_lift": late, "fading": fading, "split": dates[half]}


def evaluate(spec: dict, rows: list[dict], interim: bool = False, days_run: int | None = None) -> dict:
    conf_alpha = spec.get("alpha", 0.05)
    pm = spec["primary_metric"]
    secondary = spec.get("secondary_metrics", [])
    guardrails = spec.get("guardrails", [])
    all_metrics = [pm] + secondary + guardrails
    groups = load_groups(rows, all_metrics)
    control_name = spec["control"]
    if control_name not in groups:
        raise DataError(f"Control variant '{control_name}' not found in data (variants present: {sorted(groups)})")
    treatments = [t for t in spec["treatments"] if t in groups]
    if not treatments:
        raise DataError(f"No treatment variant from the spec found in data (variants present: {sorted(groups)})")
    plan = design(spec)
    required = plan["required_users_per_arm"]
    alloc = plan["allocation"]
    names = [control_name] + treatments
    srm = stats.srm_test([groups[n]["users"] for n in names], [alloc.get(n, 1) for n in names])
    alpha_primary = conf_alpha / len(spec["treatments"])
    if days_run is None:
        dates = {d for g in groups.values() for m in g["by_date"].values() for d in m}
        days_run = len(dates) or None
    min_days = spec.get("min_duration_days", 14)

    results = []
    for tname in treatments:
        c, t = groups[control_name], groups[tname]
        primary = compare(c, t, pm, 1 - alpha_primary)
        if primary is None:
            raise DataError(f"Primary metric column '{pm['name']}' not found in the data")
        n_min = min(primary["n_control"], primary["n_treatment"])
        info = min(1.0, n_min / required)
        reached = n_min >= required and (days_run is None or days_run >= min_days)
        # O'Brien-Fleming-style boundary for an early look
        z_final = NormalDist().inv_cdf(1 - alpha_primary / 2)
        alpha_interim = 2 * (1 - NormalDist().cdf(z_final / math.sqrt(info))) if info > 0 else 0.0
        want_up = pm.get("direction", "increase") == "increase"
        good_direction = (primary["diff"] or 0) > 0 if want_up else (primary["diff"] or 0) < 0
        p = primary["p_value"]

        sec = [r for r in (compare(c, t, m, 1 - conf_alpha) for m in secondary) if r]
        for r, adj in zip(sec, stats.holm([r["p_value"] for r in sec])):
            r["p_adjusted"] = adj
            r["significant"] = adj is not None and adj < conf_alpha
        guards = []
        for gm in guardrails:
            r = compare(c, t, gm, 1 - conf_alpha)
            if not r:
                guards.append({"metric": gm["name"], "status": "not_measured"})
                continue
            harm_is_down = gm.get("direction", "increase") == "increase"  # the metric should not fall (or rise) too far
            rel = r["relative_lift"]
            harm = -(rel or 0) if harm_is_down else (rel or 0)
            limit = gm.get("max_relative_harm", 0.05)
            ci = r.get("relative_lift_ci")
            worst = None if not ci or ci[0] is None else (-ci[0] if harm_is_down else ci[1])
            if harm >= limit and r["p_value"] is not None and r["p_value"] < conf_alpha:
                status = "breached"
            elif worst is not None and worst >= limit:
                status = "at_risk"  # harm of this size cannot be ruled out
            else:
                status = "ok"
            guards.append({**r, "status": status, "max_relative_harm": limit, "worst_case_harm": worst})
        breached = [g for g in guards if g["status"] == "breached"]
        nov = novelty_check(c, t, pm)

        mde = pm["mde_relative"]
        rel_ci = primary.get("relative_lift_ci")
        if srm["mismatch"]:
            verdict, reason = "invalid", (f"Sample-ratio mismatch (p = {srm['p_value']:.2g}): variants did not receive the planned share of users. "
                                          "Assignment or exposure logging is broken; fix and rerun. Results below are not trustworthy.")
        elif breached:
            verdict, reason = "do_not_ship", "Guardrail breached: " + ", ".join(g["metric"] for g in breached)
        elif not reached:
            if interim and p is not None and p < alpha_interim and good_direction:
                verdict, reason = "treatment_wins_early", (f"Interim look at {info:.0%} of planned sample: p = {p:.2g} is below the strict interim "
                                                           f"threshold {alpha_interim:.2g}. Confirm guardrails before shipping.")
            else:
                short = []
                if n_min < required:
                    short.append(f"{n_min:,.0f} of {required:,} users per arm ({info:.0%})")
                if days_run is not None and days_run < min_days:
                    short.append(f"{days_run} of {min_days} days")
                verdict, reason = "inconclusive_keep_running", ("Planned sample not reached (" + "; ".join(short) + "). "
                                                                + (f"p = {p:.3f} now means little: results this early swing widely." if p is not None else ""))
        elif p is not None and p < alpha_primary and good_direction:
            verdict, reason = "treatment_wins", f"Primary metric moved in the intended direction, p = {p:.2g} < {alpha_primary:.3g}, guardrails not breached."
        elif p is not None and p < alpha_primary:
            verdict, reason = "treatment_loses", f"Primary metric moved the wrong way, p = {p:.2g}."
        elif rel_ci and rel_ci[0] is not None and -abs(mde) < rel_ci[0] and rel_ci[1] < abs(mde):
            verdict, reason = "no_meaningful_effect", (f"Planned sample reached; the interval ({rel_ci[0] * 100:+.1f}% to {rel_ci[1] * 100:+.1f}%) "
                                                       f"rules out an effect as large as the MDE (±{abs(mde) * 100:.0f}%).")
        else:
            verdict, reason = "inconclusive", (f"Planned sample reached but p = {p:.3f} ≥ {alpha_primary:.3g}. The data are compatible with no effect "
                                               "and with an effect of the planned size; no winner can be declared.")
        if nov and nov["fading"] and verdict.startswith("treatment_wins"):
            reason += f" Caution: lift fell from {nov['early_lift'] * 100:+.1f}% to {nov['late_lift'] * 100:+.1f}% after {nov['split']} (possible novelty effect)."
        results.append({"treatment": tname, "verdict": verdict, "reason": reason, "primary": primary, "alpha_primary": alpha_primary,
                        "information_fraction": info, "interim_threshold": alpha_interim, "sample_reached": reached,
                        "secondary": sec, "guardrails": guards, "novelty": nov})
    return {"experiment": spec["id"], "hypothesis": spec.get("hypothesis"), "control": control_name,
            "users": {n: groups[n]["users"] for n in names}, "srm": srm, "required_users_per_arm": required,
            "days_run": days_run, "min_duration_days": min_days, "interim_mode": interim, "results": results,
            "confounders_to_review": spec.get("confounders", []),
            "notes": ["A non-significant result is not proof of no effect; read the confidence interval.",
                      "Secondary metrics are exploratory (Holm-adjusted). Do not pick a winner from them.",
                      "Statistical significance does not make an effect large enough to matter: compare the interval with the MDE."]}


def _fmt(v, mtype):
    return pct(v, 2) if mtype == "proportion" else num(v, 3)


def evaluate_markdown(res: dict) -> str:
    L = [f"# Experiment report: {res['experiment']}", "", f"**Hypothesis:** {res['hypothesis']}", "",
         f"- Users: " + ", ".join(f"{k} {v:,}" for k, v in res["users"].items()) + f" (planned {res['required_users_per_arm']:,} per arm)",
         f"- Days run: {res['days_run'] if res['days_run'] is not None else 'not supplied'} (minimum {res['min_duration_days']})",
         f"- Sample-ratio check: " + ("**MISMATCH**" if res["srm"]["mismatch"] else "ok") + (f" (p = {res['srm']['p_value']:.3g})" if res["srm"]["p_value"] is not None else "")]
    for r in res["results"]:
        p = r["primary"]
        rel = p.get("relative_lift")
        rci = p.get("relative_lift_ci")
        L += ["", f"## {r['treatment']} vs {res['control']}: **{r['verdict']}**", "", r["reason"], "",
              md_table(["Metric", "Role", "Control", "Treatment", "Relative change", "95% CI (relative)", "p", "Status"],
                       [[p["metric"], "primary", _fmt(p["control"], p["type"]), _fmt(p["treatment"], p["type"]),
                         "n/a" if rel is None else f"{rel * 100:+.1f}%",
                         "n/a" if not rci or rci[0] is None else f"{rci[0] * 100:+.1f}% to {rci[1] * 100:+.1f}%",
                         "n/a" if p["p_value"] is None else f"{p['p_value']:.4f}", f"alpha {r['alpha_primary']:.3g}"]]
                       + [[s["metric"], "secondary", _fmt(s["control"], s["type"]), _fmt(s["treatment"], s["type"]),
                           "n/a" if s["relative_lift"] is None else f"{s['relative_lift'] * 100:+.1f}%",
                           "n/a" if not s.get("relative_lift_ci") or s["relative_lift_ci"][0] is None else f"{s['relative_lift_ci'][0] * 100:+.1f}% to {s['relative_lift_ci'][1] * 100:+.1f}%",
                           "n/a" if s["p_adjusted"] is None else f"{s['p_adjusted']:.4f} (adj.)", "significant" if s["significant"] else "not significant"] for s in r["secondary"]]
                       + [[g["metric"], "guardrail", _fmt(g.get("control"), g.get("type", "mean")), _fmt(g.get("treatment"), g.get("type", "mean")),
                           "n/a" if g.get("relative_lift") is None else f"{g['relative_lift'] * 100:+.1f}%",
                           "n/a" if not g.get("relative_lift_ci") or g["relative_lift_ci"][0] is None else f"{g['relative_lift_ci'][0] * 100:+.1f}% to {g['relative_lift_ci'][1] * 100:+.1f}%",
                           "n/a" if g.get("p_value") is None else f"{g['p_value']:.4f}", g["status"]] for g in r["guardrails"]])]
        if r["novelty"] and r["verdict"].startswith("treatment_wins"):
            n = r["novelty"]
            L.append(f"\nNovelty check: lift {n['early_lift'] * 100:+.1f}% in the first half of exposure dates vs {n['late_lift'] * 100:+.1f}% in the second"
                     + (" — **fading**." if n["fading"] else "."))
    if res["confounders_to_review"]:
        L += ["", "## Confounders to rule out before acting"] + [f"- {c}" for c in res["confounders_to_review"]]
    L += ["", "## Reading this report"] + [f"- {n}" for n in res["notes"]]
    return "\n".join(L) + "\n"


def make_chart(res: dict, out: str) -> list[str]:
    if not charts.available():
        return []
    labels, vals, lo, hi = [], [], [], []
    for r in res["results"]:
        for m in [r["primary"]] + r["secondary"]:
            ci = m.get("relative_lift_ci")
            if m.get("relative_lift") is None or not ci or ci[0] is None:
                continue
            labels.append(f"{r['treatment']}: {m['metric']}")
            vals.append(m["relative_lift"])
            lo.append(m["relative_lift"] - ci[0])
            hi.append(ci[1] - m["relative_lift"])
    if not labels:
        return []
    c = charts.bar_chart(Path(out) / f"experiment_{res['experiment']}.png", f"Experiment {res['experiment']}: relative change vs control",
                         labels, vals, "Relative change (95% CI)", charts.footer(f"{res['days_run']} days" if res["days_run"] else "", "experiment data",
                                                                                 ", ".join(f"{k} n={v:,}" for k, v in res["users"].items()),
                                                                                 "Intervals crossing 0 are not significant"),
                         errors=[lo, hi], pct_axis=True, horizontal=True)
    return [c] if c else []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("design")
    d.add_argument("--spec", required=True)
    d.add_argument("--out")
    e = sub.add_parser("evaluate")
    e.add_argument("--spec", required=True)
    e.add_argument("--data", required=True)
    e.add_argument("--interim", action="store_true", help="this is a planned interim look (strict threshold applies)")
    e.add_argument("--days-run", type=int)
    e.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        spec = load_and_validate(a.spec, "experiment_schema")
        if a.cmd == "design":
            res = design(spec)
            emit(f"experiment_plan_{spec['id']}", res, design_markdown(res), a.out)
        else:
            res = evaluate(spec, read_table(a.data), a.interim, a.days_run)
            if a.out:
                res["charts"] = make_chart(res, a.out)
            emit(f"experiment_{spec['id']}", res, evaluate_markdown(res), a.out)
        return 0
    except (DataError, ValueError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
