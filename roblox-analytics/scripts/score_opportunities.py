#!/usr/bin/env python3
"""Rank market opportunities with configurable weights and an evidence-quality check.

Input JSON (see templates/opportunities.example.json):
  { "as_of": "YYYY-MM-DD",
    "weights": { "market_demand": 0.25, ... },                # any positive numbers; normalized
    "opportunities": [ { "name": "...", "track": 1,
        "scores": { "<criterion>": { "score": 1-5, "rationale": "...",
                     "evidence": [ { "stat": "...", "value": "...", "source": "...", "date": "YYYY-MM-DD",
                                     "reliability": "official|third_party_sampled|modelled_estimate|anecdotal" } ] } },
        "comparables": [ { "name": "...", "status": "growing|stable|declining|failed", "source": "...", "date": "..." } ] } ] }

Every criterion is scored 1-5 where 5 is MOST favourable (so short development time = 5 and
low maintenance cost = 5). The script does not create scores: it checks that each is backed
by dated, sourced evidence, weights them, and shows how fragile the ranking is.

Example:
  python score_opportunities.py --in research/opportunities.json --out out/
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib import charts  # noqa: E402
from ralib.io import DataError, emit, load_json, md_table  # noqa: E402

CRITERIA = ["market_demand", "monetization_potential", "development_time", "retention_potential", "competitive_opportunity",
            "maintenance_cost", "advertising_potential"]
RELIABILITY = {"official": 1.0, "third_party_sampled": 0.7, "modelled_estimate": 0.4, "anecdotal": 0.2}


def normalize(weights: dict) -> dict:
    w = {c: float(weights.get(c, 0)) for c in CRITERIA}
    total = sum(w.values())
    if total <= 0:
        raise DataError(f"weights must contain at least one positive value among {CRITERIA}")
    return {c: v / total for c, v in w.items()}


def weighted(scores: dict, w: dict) -> float:
    return sum(w[c] * scores[c] for c in CRITERIA if c in scores) / (sum(w[c] for c in CRITERIA if c in scores) or 1)


def score(doc: dict, today: date | None = None, max_age_days: int = 90) -> dict:
    today = today or date.today()
    w = normalize(doc.get("weights") or {c: 1 for c in CRITERIA})
    opps = doc.get("opportunities") or []
    if not opps:
        raise DataError("no opportunities in the input file")
    results = []
    for o in opps:
        scores, issues, quality = {}, [], []
        for c in CRITERIA:
            entry = (o.get("scores") or {}).get(c)
            if entry is None:
                issues.append(f"{c}: not scored (excluded from this opportunity's weighted score)")
                continue
            s = entry.get("score")
            if not isinstance(s, (int, float)) or not 1 <= s <= 5:
                raise DataError(f"{o.get('name')}: score for {c} must be 1-5, got {s!r}")
            scores[c] = float(s)
            ev = entry.get("evidence") or []
            if not ev:
                issues.append(f"{c}: no evidence cited — score is an opinion")
                quality.append(0.0)
                continue
            best = 0.0
            for e in ev:
                if not e.get("source") or not e.get("date"):
                    issues.append(f"{c}: evidence '{e.get('stat', '?')}' lacks a source or date")
                    continue
                rel = RELIABILITY.get(e.get("reliability"), 0.2)
                age = (today - date.fromisoformat(e["date"])).days
                if age > max_age_days:
                    issues.append(f"{c}: evidence '{e.get('stat')}' is {age} days old")
                    rel *= 0.5
                if c == "monetization_potential" and e.get("reliability") in ("modelled_estimate", "anecdotal"):
                    issues.append(f"{c}: '{e.get('stat')}' is an estimate, not verified revenue")
                if e.get("reliability") not in RELIABILITY:
                    issues.append(f"{c}: evidence '{e.get('stat')}' has no valid reliability label")
                best = max(best, rel)
            quality.append(best)
        comps = o.get("comparables") or []
        statuses = {str(c.get("status", "")).lower() for c in comps}
        if not comps:
            issues.append("no comparable experiences listed: demand is unproven")
        elif not statuses & {"declining", "failed"}:
            issues.append("comparables include no declining or failed experiences: survivorship bias likely")
        if o.get("claims_unoccupied") and len(comps) < 5:
            issues.append("claims the niche is unoccupied on fewer than five comparables searched: not enough evidence for that claim")
        evq = sum(quality) / len(CRITERIA)
        results.append({"name": o.get("name"), "track": o.get("track"), "summary": o.get("summary"), "scores": scores,
                        "weighted_score": weighted(scores, w), "evidence_quality": evq,
                        "confidence": "high" if evq >= 0.7 else "medium" if evq >= 0.4 else "low",
                        "criteria_scored": len(scores), "comparables": len(comps), "issues": issues})
    results.sort(key=lambda r: -r["weighted_score"])
    for i, r in enumerate(results, 1):
        r["rank"] = i
    # ranking robustness: move each weight ±50% and see whether the leader changes
    flips = []
    if len(results) > 1:
        for c in CRITERIA:
            for f in (0.5, 1.5):
                w2 = normalize({**w, c: w[c] * f})
                leader = max(results, key=lambda r: weighted(r["scores"], w2))["name"]
                if leader != results[0]["name"]:
                    flips.append({"criterion": c, "weight_factor": f, "new_leader": leader})
    margin = (results[0]["weighted_score"] - results[1]["weighted_score"]) if len(results) > 1 else None
    notes = ["Scores are judgements; this tool checks their evidence and arithmetic, it does not validate the judgement.",
             "Public CCU, visits and pass catalogs are not revenue. Third-party revenue figures are modelled estimates."]
    if results[0]["confidence"] == "low":
        notes.insert(0, f"The top-ranked option ('{results[0]['name']}') rests on weak evidence. Close its evidence gaps before acting on the rank.")
    track2 = [r["name"] for r in results if r.get("track") == 2]
    if track2:
        notes.append(f"Track 2 concepts ({', '.join(track2)}) may also need to meet funding criteria if the portfolio "
                     "defines them (see generate_report.py --portfolio).")
    return {"synthetic": bool(doc.get("synthetic")), "as_of": doc.get("as_of"), "weights": w, "ranking": results,
            "robustness": {"leader_margin": margin, "leader_changes": flips,
                           "verdict": "single candidate" if len(results) < 2 else ("robust" if not flips else "fragile: the leader depends on the weights")},
            "notes": notes}


def to_markdown(res: dict) -> str:
    L = (['> **PLACEHOLDER EXAMPLE DATA** — invented numbers to demonstrate the tool. Not real market evidence.', ""] if res.get("synthetic") else []) + ["# Opportunity ranking", "", f"- Evidence as of: {res['as_of'] or 'not stated'}",
         "- Weights: " + ", ".join(f"{c} {v:.0%}" for c, v in res["weights"].items() if v), "",
         md_table(["Rank", "Opportunity", "Track", "Weighted score (1-5)", "Evidence confidence", "Criteria scored", "Comparables"],
                  [[r["rank"], r["name"], r.get("track") or "", f"{r['weighted_score']:.2f}", r["confidence"], f"{r['criteria_scored']}/{len(CRITERIA)}",
                    r["comparables"]] for r in res["ranking"]]), ""]
    rb = res["robustness"]
    L.append(f"**Ranking robustness: {rb['verdict']}**" + (f" (leader ahead by {rb['leader_margin']:.2f})" if rb["leader_margin"] is not None else ""))
    for f in rb["leader_changes"][:6]:
        L.append(f"- If the weight on {f['criterion']} were ×{f['weight_factor']}, **{f['new_leader']}** would lead.")
    for r in res["ranking"]:
        L += ["", f"## {r['rank']}. {r['name']}", r.get("summary") or "",
              md_table(["Criterion", "Score"], [[c, r["scores"].get(c, "not scored")] for c in CRITERIA])]
        if r["issues"]:
            L += ["", "Evidence gaps:"] + [f"- {i}" for i in r["issues"]]
    L += ["", "## Notes"] + [f"- {n}" for n in res["notes"]]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--max-evidence-age-days", type=int, default=90)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        res = score(load_json(a.inp), max_age_days=a.max_evidence_age_days)
        if a.out and charts.available():
            res["charts"] = [charts.bar_chart(Path(a.out) / "opportunity_scores.png", "Opportunity ranking (weighted score, 1-5)",
                                              [r["name"] for r in res["ranking"]], [r["weighted_score"] for r in res["ranking"]],
                                              "Weighted score", charts.footer(f"evidence as of {res['as_of']}", "opportunity file",
                                                                              note="Label = evidence confidence"),
                                              horizontal=True, annotations=[r["confidence"] for r in res["ranking"]])]
        emit("opportunities", res, to_markdown(res), a.out)
        return 0
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
