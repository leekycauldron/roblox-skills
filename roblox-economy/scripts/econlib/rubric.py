"""Economy scoring rubric. Scores are structured heuristics: a transparent sum of
finding penalties per category, weighted by genre. They do not predict revenue."""
from __future__ import annotations

from .findings import RUBRIC_CATEGORIES, finding, sort_findings
from .profile import load_template, read_json

LABELS = {
    "onboarding_reward_speed": "Onboarding reward speed", "progression_clarity": "Progression clarity",
    "reward_satisfaction": "Reward satisfaction", "upgrade_meaningfulness": "Upgrade meaningfulness",
    "long_term_progression": "Long-term progression", "economic_stability": "Economic stability",
    "currency_usefulness": "Currency usefulness", "monetization_value": "Monetization value",
    "competitive_fairness": "Competitive fairness", "collection_depth": "Collection depth",
    "update_sustainability": "Update sustainability", "exploit_resistance": "Exploit resistance",
    "advertising_viability": "Advertising viability", "maintenance_requirements": "Maintenance requirements",
}
# which analyses must have run for a category to count as assessed
NEEDS = {
    "onboarding_reward_speed": ("progression",), "progression_clarity": ("progression",), "reward_satisfaction": ("progression",),
    "upgrade_meaningfulness": ("progression",), "long_term_progression": ("progression",),
    "economic_stability": ("inflation",), "currency_usefulness": ("inflation",),
    "monetization_value": ("monetization",), "competitive_fairness": ("monetization",),
    "collection_depth": ("collection",), "update_sustainability": ("update",),
    "exploit_resistance": ("exploit_code",), "advertising_viability": ("ads",), "maintenance_requirements": ("profile",),
}


def maintenance_findings(profile, catalog=None):
    F = []
    meta = profile.get("meta", {})
    ncur = len([c for c in profile.get("currencies", []) if c.get("kind") != "xp"])
    if ncur > 4:
        F.append(finding("COMPLEXITY_CURRENCIES", "Medium", "maintenance_requirements", "%d currencies" % ncur,
                         "Each currency needs its own sources, sinks, UI and balancing pass. On a phone screen more than three or four is hard to follow. Confirm each one does a job no other currency could.",
                         location="profile:currencies"))
    unknowns = meta.get("unknowns", [])
    if unknowns:
        F.append(finding("PROFILE_UNKNOWNS", "Medium" if len(unknowns) > 3 else "Low", "maintenance_requirements",
                         "%d parts of the economy could not be traced to code" % len(unknowns),
                         "; ".join(unknowns[:6]), location="profile:meta.unknowns", confidence="high"))
    if not meta.get("profile_version"):
        F.append(finding("PROFILE_UNVERSIONED", "Low", "maintenance_requirements", "Profile has no version",
                         "Set meta.profile_version and bump it with every economy change so results can be compared across updates.",
                         location="profile:meta"))
    ents, with_ref = 0, 0
    for sec in ("sources", "upgrades", "unlocks", "prestige", "sinks"):
        for x in profile.get(sec, []):
            ents += 1
            with_ref += 1 if x.get("source_ref") else 0
    discovered = [d for d in meta.get("discovered_from", []) if "hand-written" not in d and "example" not in d and "design" not in d]
    if discovered and ents >= 4 and with_ref / ents < 0.5:
        F.append(finding("PROFILE_UNTRACED", "Medium", "maintenance_requirements",
                         "Only %d of %d economy entries cite the code they came from" % (with_ref, ents),
                         "Without source_ref a recommendation cannot point at the script or config to change, and nobody can re-verify the profile after an update.",
                         location="profile", confidence="high"))
    refs = set()
    for sec in ("sources", "upgrades", "unlocks", "prestige", "sinks"):
        for x in profile.get(sec, []):
            if x.get("source_ref"):
                refs.add(str(x["source_ref"]).split(":")[0])
    if len(refs) > 6:
        F.append(finding("CONFIG_SCATTERED", "Medium", "maintenance_requirements",
                         "Economy values are spread over %d files" % len(refs),
                         "Balancing requires touching many scripts. Centralise prices, rates and multipliers in one data module that both server and UI read.",
                         evidence={"files": sorted(refs)[:12]}, location="profile"))
    mults = {}
    for sec in ("upgrades", "unlocks", "prestige", "events"):
        for x in profile.get(sec, []):
            for e in x.get("effects", []) or []:
                if e.get("stat") == "income_mult":
                    mults.setdefault(e.get("target", "*"), []).append(x["id"])
    for p in list(profile.get("products", [])) + list((catalog or {}).get("products", [])):
        for e in p.get("effects", []) or []:
            if e.get("stat") == "income_mult":
                mults.setdefault(e.get("target", "*"), []).append(p["id"])
    worst = max(mults.items(), key=lambda kv: len(kv[1])) if mults else None
    if worst and len(worst[1]) > 8:
        F.append(finding("COMPLEXITY_MULTIPLIERS", "Low", "maintenance_requirements",
                         "%d separate multipliers affect %s" % (len(worst[1]), worst[0]),
                         "Many stacking multipliers are hard to reason about and easy to break with one new addition.",
                         evidence={"sources": worst[1]}, location="profile"))
    return F


def load_weights(path=None):
    return read_json(path) if path else load_template("rubric_weights.json")


def score(findings, genre="other", coverage=(), weights=None, measurements=None):
    W = weights or load_weights()
    base = dict(W.get("default", {}))
    base.update(W.get("genres", {}).get(genre, {}))
    pen, sf, cf, decay = W["penalties"], W["status_factor"], W["confidence_factor"], float(W.get("repeat_decay", 0.5))
    coverage = set(coverage)
    cats = {}
    for c in RUBRIC_CATEGORIES:
        assessed = all(n in coverage for n in NEEDS[c])
        fs = sort_findings([f for f in findings if f["category"] == c])
        if not assessed and fs:
            assessed, partial = True, True
        else:
            partial = False
        total, seen, items = 0.0, {}, []
        for f in fs:
            k = seen.get(f["code"], 0)
            seen[f["code"]] = k + 1
            p = pen[f["severity"]] * sf.get(f.get("status", "confirmed"), 1.0) * cf.get(f.get("confidence", "medium"), 1.0) * (decay ** k)
            total += p
            items.append({"code": f["code"], "severity": f["severity"], "title": f["title"], "penalty": round(p, 1)})
        s = max(0.0, 100.0 - total) if assessed else None
        if s is None:
            expl = "Not assessed: needs %s." % ", ".join(NEEDS[c])
        elif not items:
            expl = "No issues found by the checks that ran."
        else:
            expl = "%d finding(s); largest: %s (-%.0f)." % (len(items), items[0]["title"], items[0]["penalty"])
        if partial:
            expl += " Partial: only profile-level checks ran for this category."
        cats[c] = {"label": LABELS[c], "score": round(s, 1) if s is not None else None, "weight": base.get(c, 0),
                   "assessed": assessed, "partial": partial, "findings": items, "explanation": expl,
                   "measurements": (measurements or {}).get(c, {})}
    used = [(c, v) for c, v in cats.items() if v["assessed"] and v["weight"] > 0]
    wsum = sum(v["weight"] for _, v in used)
    overall = sum(v["score"] * v["weight"] for _, v in used) / wsum if wsum else None
    crit = sum(1 for f in findings if f["severity"] == "Critical")
    return {
        "schema_version": "1.0", "kind": "rubric", "genre": genre,
        "overall": round(overall, 1) if overall is not None else None,
        "band": _band(overall, crit), "critical_findings": crit,
        "categories": cats, "assessed": [c for c, _ in used],
        "not_assessed": [c for c, v in cats.items() if not v["assessed"]],
        "note": "Heuristic score: 100 minus weighted finding penalties in each assessed category. It ranks design risk; it does not predict retention or revenue. Any Critical finding should be handled regardless of the score.",
    }


def _band(overall, crit):
    if overall is None:
        return "not scored"
    if crit:
        return "blocked by critical findings"
    if overall >= 85:
        return "healthy"
    if overall >= 70:
        return "workable, with known weaknesses"
    if overall >= 50:
        return "needs rebalancing"
    return "structurally unsound"
