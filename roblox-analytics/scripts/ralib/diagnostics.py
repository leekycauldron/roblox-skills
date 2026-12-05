"""Diagnostic reasoning: turn metric patterns into testable hypotheses, never into verdicts.

Each diagnosis carries observed evidence, competing explanations, a confidence level, what to
investigate next, a proposed intervention, the measurable outcome expected if the hypothesis is
right, and which studio skill owns the fix.

"Low" and "high" are judged against the game profile's `benchmarks` (your own targets, the
Creator Dashboard's similar-experience percentiles, or the game's own history). Without a
benchmark a metric has no level and the patterns that need it stay silent: the report then
lists the benchmark as missing information instead of guessing.
"""
from __future__ import annotations

from .io import num, pct

CONF_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.4}


def level(value, bench: dict | None):
    """'low' | 'ok' | 'high' | None (unknown)."""
    if value is None or not bench:
        return None
    weak, strong = bench.get("weak"), bench.get("strong")
    if weak is None and strong is None:
        return None
    if weak is not None and value < weak:
        return "low"
    if strong is not None and value >= strong:
        return "high"
    return "ok"


def _d(pattern, title, evidence, competing, confidence, investigate, intervention, outcome, owner, impact, effort, risk, validate_days):
    return {"pattern": pattern, "title": title, "status": "hypothesis (untested)", "observed_evidence": evidence,
            "competing_explanations": competing, "confidence": confidence, "recommended_investigation": investigate,
            "proposed_intervention": intervention, "expected_measurable_outcome": outcome, "owner_skill": owner,
            "impact": impact, "effort": effort, "risk": risk, "days_to_validate": validate_days}


def diagnose(k: dict, profile: dict, extras: dict | None = None) -> tuple[list[dict], list[str]]:
    """k: KPI dict (see kpis.period_kpis plus optional qptr/impressions). Returns (diagnoses, missing_benchmarks)."""
    extras = extras or {}
    B = profile.get("benchmarks") or {}
    expected_session = (profile.get("expected_session_minutes") or 0) * 60 or None
    session_bench = B.get("median_session_seconds") or ({"weak": 0.5 * expected_session, "strong": expected_session} if expected_session else None)
    L = {
        "qptr": level(k.get("qptr"), B.get("qptr")),
        "impressions": level(k.get("impressions_per_day"), B.get("impressions_per_day")),
        "session": level(k.get("median_session_seconds"), session_bench),
        "first_session": level(k.get("median_first_session_seconds"), B.get("median_first_session_seconds") or session_bench),
        "d1": level(k.get("d1_retention"), B.get("d1_retention")),
        "d7": level(k.get("d7_retention"), B.get("d7_retention")),
        "payer": level(k.get("payer_conversion_daily"), B.get("payer_conversion_daily")),
    }
    missing = [name for name, key in (("qptr", "qptr"), ("median_session_seconds or expected_session_minutes", "session"),
                                      ("d1_retention", "d1"), ("d7_retention", "d7"), ("payer_conversion_daily", "payer"))
               if L[key] is None and (k.get({"session": "median_session_seconds", "payer": "payer_conversion_daily", "d1": "d1_retention",
                                             "d7": "d7_retention", "qptr": "qptr"}[key]) is not None)]
    small = (k.get("d1_n") or 0) < 300
    conf = "low" if small else "medium"
    out = []
    bn = extras.get("bottleneck")

    step_weak = (B.get("onboarding_step_conversion") or {}).get("weak")
    if bn and bn.get("is_early") and step_weak is not None and bn["step_conversion"] is not None and bn["step_conversion"] < step_weak:
        out.append(_d("poor_onboarding", "Players leave during onboarding",
                      [f"Only {pct(bn['step_conversion'])} of players go from '{bn['from']}' to '{bn['to']}' ({bn['users_lost']:,.0f} lost, "
                       f"{pct(bn.get('share_of_all_losses'))} of all funnel losses)" if bn else "first onboarding step conversion is below the configured weak threshold",
                       f"Median first session {num((k.get('median_first_session_seconds') or 0) / 60, 1)} min; "
                       f"{pct(k.get('short_first_session_share'))} of first sessions end within 3 minutes"],
                      ["Loading time or a crash before the step (roblox-performance / roblox-qa), not the design of the step",
                       "The step's event fires late or not at all on some devices (instrumentation)",
                       "Traffic quality: players arriving from a misleading thumbnail leave regardless of onboarding"],
                      conf, ["Split the funnel by device and by acquisition source", "Watch 10 new-player sessions around that step",
                             "Check time-to-step and error events before it"],
                      "Shorten or remove what stands between joining and the first meaningful action; test with an A/B experiment",
                      f"Step conversion '{bn['from']} → {bn['to']}' rises and D1 retention of new cohorts rises with it" if bn else "First-step conversion and D1 rise",
                      "roblox-ui-design / roblox-game-feel", 5, 2, 2, 14))

    if L["impressions"] in ("ok", "high") and L["qptr"] == "low":
        out.append(_d("high_impressions_low_qptr", "Players see the experience but do not start a qualified play",
                      [f"Impressions per day {num(k.get('impressions_per_day'))}; qualified play-through rate {pct(k.get('qptr'), 2)} is below the configured weak threshold"],
                      ["Thumbnail/icon does not communicate the gameplay", "Impressions are shown to an audience that does not fit the genre",
                       "Players join but bounce before the qualified threshold (then it is an onboarding/loading problem)"],
                      conf, ["Compare QPTR by thumbnail (Roblox thumbnail personalization) and by traffic source", "Check first-play bounce rate and loading time"],
                      "Test new thumbnails/icon that show the core loop in one frame", "QPTR rises without first-session length falling",
                      "roblox-ui-design", 4, 1, 1, 14))

    if L["qptr"] in ("ok", "high") and L["first_session"] == "low":
        out.append(_d("high_qptr_low_session", "Players start but leave quickly",
                      [f"QPTR {pct(k.get('qptr'), 2)} is healthy but median first session is {num((k.get('median_first_session_seconds') or 0) / 60, 1)} min"],
                      ["Onboarding friction or unclear first goal", "Long loading or waiting for a round/match", "The ad or thumbnail promised something the game does not deliver"],
                      conf, ["Onboarding funnel by step and device", "Time from join to first meaningful action", "Compare paid vs organic first sessions"],
                      "Get players into the core loop faster; align thumbnails with real gameplay", "Median first session and D1 rise; QPTR holds",
                      "roblox-ui-design / roblox-performance", 5, 3, 2, 14))
    elif L["first_session"] == "low" and not any(d["pattern"] == "poor_onboarding" for d in out):
        out.append(_d("low_first_session_engagement", "First sessions are short even though onboarding steps are completed",
                      [f"Median first session {num((k.get('median_first_session_seconds') or 0) / 60, 1)} min against an expected {num((expected_session or 0) / 60, 0)} min; "
                       f"{pct(k.get('short_first_session_share'))} of first sessions end within 3 minutes",
                       f"Gameplay participation rate {pct(k.get('participation_rate'))}" if k.get("participation_rate") is not None else "No round/gameplay participation events to corroborate"],
                      ["The core loop is not engaging in its first minutes (game feel, pacing, rewards)", "Waiting time before play (matchmaking, round timers, empty servers)",
                       "Session-length instrumentation ends sessions early (check session_end firing)"],
                      conf, ["Time to first round start and first reward", "Share of new players who complete one core-loop cycle", "Server fill at join time"],
                      "Shorten time-to-fun and add an early, visible reward; verify with an experiment", "Median first session and round completion rate rise",
                      "roblox-game-feel", 5, 3, 2, 14))

    if L["session"] in ("ok", "high") and L["d1"] == "low":
        out.append(_d("high_session_low_d1", "Sessions are long but players do not come back",
                      [f"Median session {num((k.get('median_session_seconds') or 0) / 60, 1)} min; D1 retention {pct(k.get('d1_retention'))} (n = {k.get('d1_n', 0):,})"],
                      ["Nothing persists or is left unfinished at the end of a session", "The first session exhausts the available content",
                       "The session ends on a frustrating or final-feeling moment", "Players are mostly one-off traffic (paid or event-driven)"],
                      conf, ["What players were doing in their last 2 minutes on day 0", "D1 by progression milestone reached", "D1 for paid vs organic cohorts"],
                      "Add persistent goals and a reason to return tomorrow (daily reward, unfinished objective, timed unlock)",
                      "D1 rises for new cohorts with session length roughly unchanged", "roblox-economy", 5, 3, 2, 14))

    if L["d1"] in ("ok", "high") and L["d7"] in ("ok", "high", None) and L["payer"] == "low":
        out.append(_d("high_retention_low_payer", "Players stay but few pay",
                      [f"D1 {pct(k.get('d1_retention'))}, D7 {pct(k.get('d7_retention'))}; daily payer conversion {pct(k.get('payer_conversion_daily'), 2)} is below the configured weak threshold"]
                      + ([f"Product exposure: {extras['exposure_note']}"] if extras.get("exposure_note") else []),
                      ["Players rarely see the offers (placement, timing)", "Offers do not solve a problem players have (weak value)", "Prices do not fit the audience",
                       "The audience skews to players with little Robux"],
                      conf, ["Share of active players who open the shop; view-to-purchase by product", "Progress point at which first purchases happen",
                             "Roblox Price Optimization / regional pricing status"],
                      "Surface the best-converting product at the moment its benefit is felt; improve the value explanation. No pressure tactics.",
                      "Shop views per player and payer conversion rise; retention does not fall (guardrail)", "roblox-economy / roblox-ui-design", 4, 2, 3, 21))

    fin = extras.get("financial")
    if fin and fin.get("revenue_usd") and fin.get("profit_usd") is not None and fin["profit_usd"] < 0 and not fin.get("ad_spend_usd"):
        out.append(_d("high_revenue_negative_profit", "Revenue does not cover fixed costs",
                      [f"USD-equivalent revenue ${num(fin['revenue_usd'])} vs operating costs ${num(fin.get('other_costs_usd'))} and no ad spend: "
                       f"operating result ${num(fin['profit_usd'])}"],
                      ["The audience is too small for the cost base (a retention/acquisition problem upstream)", "Revenue per active player is low (a monetization problem)",
                       "Costs listed in the profile include one-offs that will not recur"],
                      "medium", ["Break-even DAU from forecast_revenue.py against current DAU", "Which listed costs are truly fixed"],
                      "Treat this as a consequence: fix the upstream retention or monetization problem first and avoid adding fixed costs until break-even DAU is in reach",
                      "DAU or ARPDAU rises until USD-equivalent revenue exceeds fixed costs", "roblox-analytics (owner decision)", 3, 3, 1, 28))
    elif fin and fin.get("revenue_usd") and fin.get("profit_usd") is not None and fin["profit_usd"] < 0:
        out.append(_d("high_revenue_negative_profit", "Revenue does not cover costs",
                      [f"USD-equivalent revenue ${num(fin['revenue_usd'])} vs ad spend ${num(fin.get('ad_spend_usd'))} and other costs ${num(fin.get('other_costs_usd'))}: "
                       f"operating result ${num(fin['profit_usd'])}"]
                      + ([f"Blended ROAS {fin['roas']:.2f}"] if fin.get("roas") is not None else []),
                      ["Acquisition cost exceeds what acquired players return", "Fixed operating costs are too high for the current audience size",
                       "Revenue is recognised but not yet cashable (hold/payout delay) — a cash problem rather than a margin problem"],
                      "medium", ["ROAS and D1/D7 by campaign and creative", "Break-even DAU and break-even CPA from forecast_revenue.py", "Which costs are fixed vs variable"],
                      "Cut or pause campaigns below break-even ROAS; fix retention/monetization before scaling spend",
                      "Contribution margin turns positive; ad payback period falls inside the cash runway", "roblox-analytics (owner decision)", 5, 1, 2, 7))

    tr = extras.get("dau_trend")
    if tr and tr.get("decline") is not None and tr["decline"] <= -0.5:
        out.append(_d("strong_launch_rapid_decline", "Strong start followed by a rapid decline",
                      [f"Average DAU fell from {num(tr['early'])} (first week) to {num(tr['late'])} (latest week): {tr['decline'] * 100:+.0f}%"]
                      + ([f"Paid share of new users: {pct(tr['paid_share'])}"] if tr.get("paid_share") is not None else []),
                      ["Launch traffic was low-quality or paid and never retained", "Players exhausted the content", "Recommendation exposure fell as engagement signals weakened",
                       "A competing release or seasonal dip"],
                      conf, ["Retention by first-play week", "New users per day by acquisition source over time", "Impressions and QPTR trend", "Days since last content update"],
                      "Stabilise retention before buying traffic; plan content cadence around when cohorts run out of goals",
                      "D7 of new cohorts stops falling; organic new users per day stabilises", "roblox-analytics → roblox-economy / roblox-level-design", 4, 4, 3, 28))

    for cur, e in (extras.get("economy") or {}).items():
        if e.get("inflation_flag"):
            out.append(_d("economy_inflation", f"Soft currency '{cur}' is inflating",
                          [f"Sources {num(e['total_sourced'])} vs sinks {num(e['total_sunk'])} (ratio {num(e['source_sink_ratio'], 2)})",
                           f"Median balance grew {pct(e['weekly_balance_growth'])} per week ({num(e['median_balance_first_week'])} → {num(e['median_balance_last_week'])})"],
                          ["Balances rise simply because the player base is ageing", "A recent reward change or exploit is minting currency", "Sinks exist but are not instrumented"],
                          "medium", ["Balance at fixed player age (day 0, 3, 7) across cohorts", "Top sources by transaction type over time", "Any reward multipliers or exploits since the growth began"],
                          "Add or strengthen sinks and review faucet rates", "Source/sink ratio returns toward 1 and age-matched balances stop climbing",
                          "roblox-economy (roblox-qa if an exploit is suspected)", 3, 3, 3, 21))

    pq = extras.get("paid_vs_organic")
    if pq and pq.get("p_value") is not None and pq["p_value"] < 0.05 and pq["diff"] < 0 and pq["organic_d1"] and pq["diff"] / pq["organic_d1"] <= -0.25:
        out.append(_d("paid_cohort_quality_gap", "Paid players retain much worse than organic players",
                      [f"D1 paid {pct(pq['paid_d1'])} (n = {pq['paid_n']:,}) vs organic {pct(pq['organic_d1'])} (n = {pq['organic_n']:,}), p = {pq['p_value']:.4f}"],
                      ["Creative attracts the wrong audience", "Targeting (device/age/region) differs from the organic mix", "Paid players land in emptier servers or at worse times"],
                      "medium", ["D1 by creative and audience", "Device/region mix of paid vs organic"], "Replace low-quality creatives; narrow targeting toward the organic profile",
                      "Paid D1 moves toward organic D1; cost per retained player falls", "roblox-analytics / roblox-ui-design (creatives)", 4, 2, 1, 14))
    return out, missing


def prioritise(diagnoses: list[dict]) -> list[dict]:
    """Rank by impact x confidence / effort, lightly penalising risk and slow validation."""
    recs = []
    for d in diagnoses:
        score = d["impact"] * CONF_WEIGHT[d["confidence"]] / d["effort"] * (1 - 0.08 * (d["risk"] - 1)) * (1 - min(0.3, d["days_to_validate"] / 200))
        recs.append({"priority_score": round(score, 2), "action": d["proposed_intervention"], "addresses": d["title"],
                     "expected_impact": d["impact"], "effort": d["effort"], "confidence": d["confidence"], "risk": d["risk"],
                     "days_to_validate": d["days_to_validate"], "owner_skill": d["owner_skill"],
                     "success_metric": d["expected_measurable_outcome"]})
    recs.sort(key=lambda r: -r["priority_score"])
    for i, r in enumerate(recs, 1):
        r["rank"] = i
    return recs


def handoff(d: dict, k: dict) -> dict:
    """Structured handoff to the studio skill that owns the fix."""
    return {"to_skill": d["owner_skill"], "problem": d["title"], "evidence": d["observed_evidence"],
            "relevant_metrics": {m: k.get(m) for m in ("d1_retention", "d7_retention", "median_first_session_seconds",
                                                       "payer_conversion_daily", "arpdau_robux") if k.get(m) is not None},
            "suspected_causes": d["competing_explanations"], "status": d["status"],
            "acceptance_criteria": [d["expected_measurable_outcome"], "Measured by roblox-analytics on cohorts that started after the change, "
                                    "ideally via an A/B experiment; guardrail metrics must not regress"]}
