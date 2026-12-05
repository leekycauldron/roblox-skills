"""The full audit pipeline: every analyzer on one profile, merged into one bundle."""
from __future__ import annotations

import os

from . import num
from .charts import build_all
from .cli import findings_csv, today, write_csv
from .collect import analyze_collection
from .exploits import load_sources, profile_exploit_checks, scan_sources
from .findings import sort_findings
from .finance import ad_unit_economics, forecast
from .flows import analyze_flows
from .monetize import all_products, compare_spending, monetization_analysis, pricing_analysis
from .profile import profile_hash, validate_profile, ProfileError, write_json
from .progression import analyze_progression
from .rates import load_rates
from .report import write_report
from .rubric import maintenance_findings, score
from .runner import simulate_population

LIMITATIONS = [
    "The analysis is only as accurate as the economy profile. Values that were not traced to server-authoritative code are listed as unknowns.",
    "Simulated players follow simple purchase heuristics and configured session patterns; they do not model churn, social play, skill growth or boredom.",
    "Prestige decisions ignore the value of what is reset, so simulated players may prestige earlier or later than real optimisers.",
    "Each purchasable has one price in one currency; multi-currency prices must be approximated.",
    "Trading markets are not simulated: item supply and currency faucets are measured, but player-to-player prices are not.",
    "Rubric scores are design heuristics and have not been validated against retention or revenue.",
]


def run_audit(profile, catalog=None, players=None, minutes=600.0, n_players=1000, days=30, seed=1, workers=1,
              targets=None, code_path=None, forecast_inputs=None, ads_inputs=None, rates=None, compare_spend=False,
              mode_label="AUDIT", weights=None, extra=None):
    errors, warnings = validate_profile(profile, catalog)
    if errors:
        raise ProfileError(errors)
    rates = rates or load_rates()
    bundle = {"schema_version": "1.0", "kind": "audit", "mode": mode_label, "generated": today(),
              "profile": {"name": profile["meta"]["name"], "version": profile["meta"].get("profile_version"),
                          "genre": profile["meta"].get("genre"), "hash": profile_hash(profile)},
              "profile_data": profile, "warnings": list(warnings) + list(rates.get("_warnings", []))}
    coverage = {"profile"}
    F = []

    prog = analyze_progression(profile, catalog, minutes=minutes, targets=targets)
    bundle["progression"] = prog
    F += prog["findings"]
    coverage.add("progression")

    sim = None
    if n_players and players:
        sim = simulate_population(profile, catalog, players, n_players, days, seed, workers)
        bundle["simulation"] = sim
        infl = analyze_flows(profile, sim, catalog, targets)
        bundle["inflation"] = infl
        F += infl["findings"]
        coverage.add("inflation")

    if (profile.get("collectibles") or {}).get("gachas"):
        col = analyze_collection(profile, catalog, targets, seed=seed,
                                 income_per_minute={c: v for c, v in prog["measurements"]["final_income_by_currency"].items() if v})
        bundle["collection"] = col
        F += col["findings"]
        coverage.add("collection")

    if all_products(profile, catalog):
        pr = pricing_analysis(profile, catalog, rates, targets)
        mon = monetization_analysis(profile, catalog, targets, minutes, rates, progression=prog)
        bundle["pricing"], bundle["monetization"] = pr, mon
        F += pr["findings"] + mon["findings"]
        coverage.add("monetization")
        if compare_spend and players:
            bundle["spending_comparison"] = compare_spending(profile, catalog, players, min(n_players or 300, 600), days, seed, workers)
    elif profile["meta"].get("genre") in ("competitive", "shooter"):
        coverage.add("monetization")

    F += profile_exploit_checks(profile, catalog)
    if code_path:
        ex = scan_sources(load_sources(code_path))
        bundle["exploits"] = ex
        F += ex["findings"]
        coverage.add("exploit_code")

    if forecast_inputs:
        fc = forecast(forecast_inputs, rates)
        bundle["forecast"] = fc
        F += fc["findings"]
    if ads_inputs:
        ads = ad_unit_economics(ads_inputs, rates, targets)
        bundle["ads"] = ads
        F += ads["findings"]
        coverage.add("ads")
    for k, v in (extra or {}).items():
        bundle[k] = v
        if isinstance(v, dict) and v.get("findings"):
            F += v["findings"]
        if k == "update":
            coverage.add("update")
    if profile.get("events") and "update" not in coverage:
        pass
    F += maintenance_findings(profile, catalog)

    # de-duplicate identical findings raised by two analyzers
    seen, uniq = set(), []
    for f in F:
        key = (f["code"], f.get("location"), f["title"])
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    bundle["findings"] = sort_findings(uniq)
    bundle["rubric"] = score(bundle["findings"], profile["meta"].get("genre", "other"), coverage, weights)
    bundle["coverage"] = sorted(coverage)
    assumptions = ["Progression timings use a reference player: %s." % prog["reference_player"]]
    if sim:
        assumptions += sim.get("assumptions", [])
    if bundle.get("forecast"):
        assumptions += bundle["forecast"]["assumptions"]
    bundle["assumptions"] = assumptions
    lim = list(LIMITATIONS)
    if not code_path:
        lim.append("No Luau source was scanned, so transaction-level exploit checks did not run.")
    if not sim:
        lim.append("No population simulation ran, so inflation and distribution results are missing.")
    if not (forecast_inputs or ads_inputs):
        lim.append("No analytics or forecast inputs were supplied; revenue and advertising viability were not assessed.")
    bundle["limitations"] = lim
    return bundle


def write_outputs(bundle, out_dir):
    """Write audit.json, CSV tables, charts and the report into out_dir."""
    os.makedirs(out_dir, exist_ok=True)
    charts = build_all(bundle, os.path.join(out_dir, "charts"))
    bundle["charts"] = [{k: c[k] for k in ("file", "title", "caption", "section")} for c in charts]
    paths = write_report(bundle, out_dir, charts)
    slim = {k: v for k, v in bundle.items() if k != "profile_data"}
    write_json(os.path.join(out_dir, "audit.json"), slim)
    findings_csv(os.path.join(out_dir, "findings.csv"), bundle["findings"])
    prog = bundle.get("progression") or {}
    if prog.get("upgrades"):
        cols = ["id", "currency", "levels_bought", "first_bought_minute", "first_cost", "gain_at_first", "payback_first", "payback_median",
                "spend_share", "choice_share", "next_payback", "opportunity_cost_minutes", "verdict"]
        write_csv(os.path.join(out_dir, "upgrades.csv"), cols, [[u.get(c) for c in cols] for u in prog["upgrades"]])
    if prog.get("timeline"):
        write_csv(os.path.join(out_dir, "reference_timeline.csv"), ["minute", "balance", "income_per_minute", "power", "event"],
                  [[p["t"], p["bal"], p["rate"], p["power"], p["event"]] for p in prog["timeline"]])
    sim = bundle.get("simulation") or {}
    if sim.get("archetypes"):
        rows = []
        for scope, g in [("overall", sim["overall"])] + list(sim["archetypes"].items()):
            for k, m in (g.get("milestones") or {}).items():
                pm = m["play_minutes"]
                rows.append([scope, k, g.get("n"), m["reached_share"], pm["p10"], pm["p25"], pm["p50"], pm["p75"], pm["p90"], m["real_days"]["p50"]])
        write_csv(os.path.join(out_dir, "milestones.csv"),
                  ["scope", "milestone", "players", "reached_share", "play_min_p10", "play_min_p25", "play_min_p50", "play_min_p75", "play_min_p90", "real_days_p50"], rows)
    paths["json"] = os.path.join(out_dir, "audit.json")
    return paths


def headline(bundle):
    r = bundle["rubric"]
    lines = ["%s - %s" % (bundle["profile"]["name"], bundle["mode"]),
             "Rubric: %s/100 (%s); assessed %d of %d categories" % (r["overall"], r["band"], len(r["assessed"]), len(r["categories"]))]
    m = (bundle.get("progression") or {}).get("measurements") or {}
    if m:
        lines.append("First purchase %s | longest forced wait %s at %s | all main unlocks %s"
                     % (num.fmt_minutes(m.get("time_to_first_purchase")), num.fmt_minutes(m.get("max_gap")),
                        num.fmt_minutes(m.get("max_gap_at")), num.fmt_minutes(m.get("time_to_all_main_unlocks"))))
    return lines
