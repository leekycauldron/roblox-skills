"""Finding records shared by every analyzer.

status:
  confirmed    - follows directly from the profile / a calculation / code that was read
  potential    - a static heuristic matched; needs a human or agent trace to confirm
  hypothetical - depends on an assumption (simulated behaviour, forecast input)
"""
from __future__ import annotations

SEVERITIES = ("Critical", "High", "Medium", "Low")
SEV_RANK = {s: i for i, s in enumerate(SEVERITIES)}

RUBRIC_CATEGORIES = (
    "onboarding_reward_speed",
    "progression_clarity",
    "reward_satisfaction",
    "upgrade_meaningfulness",
    "long_term_progression",
    "economic_stability",
    "currency_usefulness",
    "monetization_value",
    "competitive_fairness",
    "collection_depth",
    "update_sustainability",
    "exploit_resistance",
    "advertising_viability",
    "maintenance_requirements",
)


def finding(code, severity, category, title, detail, evidence=None, location=None,
            recommendation=None, confidence="medium", status="confirmed", source=None):
    if severity not in SEV_RANK:
        raise ValueError("bad severity %r" % severity)
    if category not in RUBRIC_CATEGORIES:
        raise ValueError("bad rubric category %r" % category)
    return {
        "code": code,
        "severity": severity,
        "category": category,
        "title": title,
        "detail": detail,
        "evidence": evidence or {},
        "location": location,
        "recommendation": recommendation,
        "confidence": confidence,
        "status": status,
        "source": source,
    }


def sort_findings(items):
    return sorted(items, key=lambda f: (SEV_RANK.get(f["severity"], 9), f["code"], str(f.get("location"))))


def has(items, code):
    return any(f["code"] == code for f in items)


def codes(items):
    return sorted({f["code"] for f in items})


def count_by_severity(items):
    out = {s: 0 for s in SEVERITIES}
    for f in items:
        out[f["severity"]] = out.get(f["severity"], 0) + 1
    return out
