"""Configurable, evidence-gated map scoring.

A score is a HEURISTIC SUMMARY of the measurements in an analysis file. It is not a validated
predictor of retention, revenue or enjoyment, and no overall score is produced unless enough of
the rubric's weight is backed by evidence.
"""
import json
import os

RUBRIC_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "templates", "rubrics"))
DISCLAIMER = ("Heuristic rubric score from geometric and static measurements. Not a prediction of retention, revenue or player enjoyment. "
              "Categories without evidence are excluded and listed; human playtests remain required.")


class RubricError(ValueError):
    pass


def list_rubrics():
    return sorted(f[:-5] for f in os.listdir(RUBRIC_DIR) if f.endswith(".json")) if os.path.isdir(RUBRIC_DIR) else []


def load_rubric(name_or_path):
    path = name_or_path if os.path.exists(name_or_path) else os.path.join(RUBRIC_DIR, name_or_path + ".json")
    if not os.path.exists(path):
        raise RubricError("rubric '%s' not found. Available: %s" % (name_or_path, ", ".join(list_rubrics())))
    with open(path, "r", encoding="utf-8") as f:
        r = json.load(f)
    validate_rubric(r)
    return r


def validate_rubric(r):
    cats = r.get("categories")
    if not isinstance(cats, list) or not cats:
        raise RubricError("rubric needs a non-empty 'categories' list")
    total = 0.0
    for c in cats:
        if "id" not in c or not isinstance(c.get("weight"), (int, float)) or c["weight"] < 0:
            raise RubricError("each category needs an id and a non-negative numeric weight")
        total += c["weight"]
        for m in c.get("metrics", []):
            if "key" not in m:
                raise RubricError("metric in '%s' has no key" % c["id"])
            if not (("good" in m and "bad" in m) or "target" in m):
                raise RubricError("metric '%s' needs good+bad or target" % m["key"])
            if "good" in m and m["good"] == m["bad"]:
                raise RubricError("metric '%s': good and bad must differ" % m["key"])
    if total <= 0:
        raise RubricError("category weights sum to zero")
    return True


def metric_score(m, v):
    """0..1 for one metric value under its rule."""
    if isinstance(v, bool):
        v = 1.0 if v else 0.0
    if "target" in m:
        lo, hi = m["target"]
        tol = float(m.get("tolerance") or max(abs(hi - lo), 1e-9))
        if lo <= v <= hi:
            return 1.0
        d = (lo - v) if v < lo else (v - hi)
        return max(0.0, 1.0 - d / tol)
    good, bad = float(m["good"]), float(m["bad"])
    t = (v - bad) / (good - bad)
    return max(0.0, min(1.0, t))


def score(metrics, rubric, human=None, findings=None, weights=None):
    """metrics: flat dict; human: {category_id or 'human.<id>': 0..4}; weights: {category_id: weight} overrides."""
    validate_rubric(rubric)
    human = human or {}
    vals = dict(metrics)
    for k, v in human.items():
        vals[k if k.startswith("human.") else "human." + k] = v
    crit = {}
    for f in findings or []:
        if f.get("severity") == "critical":
            crit[f["type"]] = crit.get(f["type"], 0) + 1
    cats, wsum, wcov, acc = [], 0.0, 0.0, 0.0
    for c in rubric["categories"]:
        w = float((weights or {}).get(c["id"], c["weight"]))
        wsum += w
        rows, got = [], []
        for m in c.get("metrics", []):
            v = vals.get(m["key"])
            if v is None:
                rows.append({"key": m["key"], "value": None, "score": None})
                continue
            s = metric_score(m, v)
            rows.append({"key": m["key"], "value": v, "score": round(s, 3),
                         "rule": {k: m[k] for k in ("good", "bad", "target", "tolerance") if k in m}})
            got.append(s * float(m.get("weight", 1.0)))
        wtot = sum(float(m.get("weight", 1.0)) for m, r in zip(c.get("metrics", []), rows) if r["score"] is not None)
        entry = {"id": c["id"], "label": c.get("label", c["id"]), "weight": w, "metrics": rows,
                 "evidence": "human review" if c.get("human") else "measured",
                 "evidence_fraction": round(len(got) / float(len(rows) or 1), 2)}
        if got:
            s100 = 100.0 * sum(got) / wtot
            capped = [t for t in c.get("critical_caps", []) if crit.get(t)]
            if capped:
                s100 = min(s100, float(c.get("cap_value", 40.0)))
                entry["capped_by_critical_findings"] = capped
            entry["score"] = round(s100, 1)
            acc += w * s100
            wcov += w
        else:
            entry["score"] = None
            entry["missing"] = "no evidence (needs %s)" % ("human review scores via --human" if c.get("human") else "the relevant analysis section")
        cats.append(entry)
    coverage = wcov / wsum if wsum else 0.0
    need = float(rubric.get("min_coverage", 0.7))
    out = {"schema": "rld.score/1", "rubric": rubric.get("genre") or rubric.get("name"), "categories": cats,
           "coverage": round(coverage, 3), "min_coverage": need, "disclaimer": DISCLAIMER,
           "unscored": [c["id"] for c in cats if c["score"] is None]}
    if coverage >= need and wcov > 0:
        out["overall"] = round(acc / wcov, 1)
        out["overall_basis"] = "weighted mean over the %.0f%% of rubric weight that has evidence" % (coverage * 100)
        # uncertainty: how far the result could move if the unscored weight came in at 0 or 100
        out["overall_range_if_unscored_extreme"] = [round(acc / wsum, 1), round((acc + (wsum - wcov) * 100.0) / wsum, 1)]
    else:
        out["overall"] = None
        out["overall_basis"] = "withheld: only %.0f%% of rubric weight has evidence (needs %.0f%%)" % (coverage * 100, need * 100)
    return out


def directions(rubric=None):
    """metric key -> +1 (higher is better), -1 (lower is better) or ('target', lo, hi).

    With a rubric: that rubric's rules. Without: only directions on which every shipped rubric agrees;
    target ranges differ per genre, so those metrics get no verdict unless a rubric is given."""
    def of(r):
        d = {}
        for c in r["categories"]:
            for m in c.get("metrics", []):
                if "target" in m:
                    d.setdefault(m["key"], ("target", m["target"][0], m["target"][1]))
                else:
                    d.setdefault(m["key"], 1 if m["good"] > m["bad"] else -1)
        return d
    if rubric:
        return of(rubric)
    merged, conflict = {}, set()
    for name in list_rubrics():
        try:
            d = of(load_rubric(name))
        except RubricError:
            continue
        for k, v in d.items():
            if isinstance(v, tuple) or (k in merged and merged[k] != v):
                conflict.add(k)
            merged[k] = v
    return {k: v for k, v in merged.items() if k not in conflict}
