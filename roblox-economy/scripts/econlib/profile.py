"""Loading and validating economy profiles, catalogs and player archetypes."""
from __future__ import annotations

import hashlib
import json
import os

from . import num
from .curves import Curve, CurveError
from .jsonschema_lite import validate as schema_validate

SKILL_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCHEMA_DIR = os.path.join(SKILL_ROOT, "schemas")
TEMPLATE_DIR = os.path.join(SKILL_ROOT, "templates")


class ProfileError(Exception):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("invalid input:\n  - " + "\n  - ".join(self.errors))


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        raise ProfileError(["file not found: %s" % path])
    except json.JSONDecodeError as e:
        raise ProfileError(["%s is not valid JSON: %s" % (path, e)])


def write_json(path, data):
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=_json_default)
        f.write("\n")


def _json_default(o):
    v = num.out(o)
    if v is o:
        return str(o)
    return v


def load_schema(name):
    return read_json(os.path.join(SCHEMA_DIR, name))


def load_template(name):
    return read_json(os.path.join(TEMPLATE_DIR, name))


def profile_hash(profile) -> str:
    return hashlib.sha256(json.dumps(profile, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:12]


def parse_req(tok):
    if ":" in tok:
        a, b = tok.rsplit(":", 1)
        return a, int(b)
    return tok, 1


# ----------------------------------------------------------------------------
def _iter_curves(profile):
    """Yield (path, spec, max_n) for every curve in a profile."""
    for s in profile.get("sources", []):
        for k in ("rate", "amount"):
            if k in s:
                yield "sources.%s.%s" % (s["id"], k), s[k], 200
    for s in profile.get("sinks", []):
        if "cost" in s:
            yield "sinks.%s.cost" % s["id"], s["cost"], s.get("max_level") or 200
    for u in profile.get("upgrades", []):
        ml = u.get("max_level") or 500
        yield "upgrades.%s.cost" % u["id"], u["cost"], ml
        for i, e in enumerate(u.get("effects", [])):
            yield "upgrades.%s.effects[%d].value" % (u["id"], i), e["value"], ml
    for u in profile.get("unlocks", []):
        for i, e in enumerate(u.get("effects", [])):
            yield "unlocks.%s.effects[%d].value" % (u["id"], i), e["value"], 1
    for p in profile.get("prestige", []):
        mc = p.get("max_count") or 100
        yield "prestige.%s.cost" % p["id"], p["cost"], mc
        for i, e in enumerate(p.get("effects", [])):
            yield "prestige.%s.effects[%d].value" % (p["id"], i), e["value"], mc
        for i, g in enumerate(p.get("grants", [])):
            if "amount" in g:
                yield "prestige.%s.grants[%d].amount" % (p["id"], i), g["amount"], mc
    lv = profile.get("levels")
    if lv:
        yield "levels.requirement", lv["requirement"], lv.get("max_level") or 500
        for i, g in enumerate(lv.get("rewards", [])):
            if "amount" in g:
                yield "levels.rewards[%d].amount" % i, g["amount"], lv.get("max_level") or 500
    for ev in profile.get("events", []):
        for i, e in enumerate(ev.get("effects", [])):
            yield "events.%s.effects[%d].value" % (ev["id"], i), e["value"], 1
    for p in profile.get("products", []):
        for i, e in enumerate(p.get("effects", []) or []):
            if "value" in e:
                yield "products.%s.effects[%d].value" % (p["id"], i), e["value"], 1


def detect_number_mode(profile) -> str:
    """'decimal' when any curve can exceed ~1e250 inside its level range."""
    want = (profile.get("meta") or {}).get("number_mode", "auto")
    if want in ("float", "decimal"):
        return want
    prev = num.mode()
    num.set_mode("decimal")
    try:
        worst = 0.0
        for _path, spec, max_n in _iter_curves(profile):
            try:
                c = Curve(spec)
                for n in (0, max_n // 2, max_n):
                    worst = max(worst, num.log10(abs(c.at(n))))
            except Exception:
                continue
        for cur in profile.get("currencies", []):
            for k in ("start", "cap"):
                if cur.get(k) is not None:
                    try:
                        worst = max(worst, num.log10(abs(num.parse(cur[k]))))
                    except Exception:
                        pass
        return "decimal" if worst > 250 else "float"
    finally:
        num.set_mode(prev)


def validate_profile(profile, catalog=None):
    """Return (errors, warnings). Errors make the profile unusable."""
    errors = list(schema_validate(profile, load_schema("economy_profile.json")))
    warnings = []
    if errors:
        return errors, warnings

    cur_ids = [c["id"] for c in profile["currencies"]]
    ids = {}

    def reg(kind, i):
        if i in ids:
            errors.append("duplicate id '%s' (%s and %s) - ids share one namespace across the profile and catalog; rename one (e.g. '%s_product')" % (i, ids[i], kind, i))
        elif i == "level":
            errors.append("'level' is reserved and cannot be used as an id (%s)" % kind)
        ids[i] = kind

    for c in cur_ids:
        reg("currency", c)
    for sec, kind in (("sources", "source"), ("sinks", "sink"), ("upgrades", "upgrade"), ("unlocks", "unlock"),
                      ("prestige", "prestige"), ("events", "event")):
        for x in profile.get(sec, []):
            reg(kind, x["id"])
    col = profile.get("collectibles") or {}
    for it in col.get("items", []):
        reg("item", it["id"])
    for g in col.get("gachas", []):
        reg("gacha", g["id"])
    products = list(profile.get("products", [])) + list((catalog or {}).get("products", []))
    for p in products:
        if "id" in p:
            reg("product", p["id"])

    def need_cur(c, where):
        if c is not None and c not in cur_ids:
            errors.append("%s: unknown currency '%s'" % (where, c))

    def check_req(reqs, where):
        for tok in reqs or []:
            rid, _n = parse_req(tok)
            if rid != "level" and rid not in ids:
                errors.append("%s: requires unknown id '%s'" % (where, rid))
            if rid == "level" and not profile.get("levels"):
                errors.append("%s: requires a player level but the profile has no 'levels' block" % where)

    source_ids = {s["id"] for s in profile.get("sources", [])}

    def check_effects(effs, where):
        for i, e in enumerate(effs or []):
            t = e.get("target", "*")
            st = e.get("stat")
            if st == "income_add" and t not in source_ids:
                errors.append("%s.effects[%d]: income_add needs a source id as target, got '%s'" % (where, i, t))
            elif st in ("income_mult", "offline_mult") and t != "*" and t not in cur_ids and t not in source_ids:
                errors.append("%s.effects[%d]: target '%s' is not '*', a currency or a source" % (where, i, t))
            elif t != "*" and t not in ids and t not in ("upgrade", "unlock", "gacha", "prestige", "sink"):
                errors.append("%s.effects[%d]: unknown target '%s'" % (where, i, t))

    for s in profile.get("sources", []):
        w = "sources.%s" % s["id"]
        need_cur(s["currency"], w)
        check_req(s.get("requires"), w)
        if s["kind"] in ("active", "passive") and "rate" not in s:
            errors.append("%s: %s source needs 'rate'" % (w, s["kind"]))
        if s["kind"] in ("daily", "per_session", "once") and "amount" not in s:
            errors.append("%s: %s source needs 'amount'" % (w, s["kind"]))
    for s in profile.get("sinks", []):
        w = "sinks.%s" % s["id"]
        need_cur(s["currency"], w)
        check_req(s.get("requires"), w)
        if s["kind"] == "recurring" and "cost_per_minute" not in s:
            errors.append("%s: recurring sink needs 'cost_per_minute'" % w)
        if s["kind"] == "optional" and "cost" not in s:
            errors.append("%s: optional sink needs 'cost'" % w)
    for u in profile.get("upgrades", []):
        w = "upgrades.%s" % u["id"]
        need_cur(u["currency"], w)
        check_req(u.get("requires"), w)
        check_effects(u.get("effects"), w)
    for u in profile.get("unlocks", []):
        w = "unlocks.%s" % u["id"]
        if "cost" in u and "currency" not in u:
            errors.append("%s: has a cost but no currency" % w)
        need_cur(u.get("currency"), w)
        check_req(u.get("requires"), w)
        check_effects(u.get("effects"), w)
    for p in profile.get("prestige", []):
        w = "prestige.%s" % p["id"]
        need_cur(p["currency"], w)
        check_req(p.get("requires"), w)
        check_effects(p.get("effects"), w)
        for c in (p.get("resets") or {}).get("currencies", []):
            need_cur(c, w + ".resets")
        for g in p.get("grants", []):
            need_cur(g["currency"], w + ".grants")
    lv = profile.get("levels")
    if lv:
        need_cur(lv["currency"], "levels")
        for g in lv.get("rewards", []):
            need_cur(g["currency"], "levels.rewards")
    for ev in profile.get("events", []):
        check_effects(ev.get("effects"), "events.%s" % ev["id"])
        for g in ev.get("grants", []):
            need_cur(g["currency"], "events.%s.grants" % ev["id"])
    for cv in profile.get("conversions", []):
        need_cur(cv["from"], "conversions")
        need_cur(cv["to"], "conversions")

    item_ids = {it["id"] for it in col.get("items", [])}
    rarities = col.get("rarities")
    for it in col.get("items", []):
        if rarities and it["rarity"] not in rarities:
            errors.append("collectibles.items.%s: rarity '%s' is not in collectibles.rarities" % (it["id"], it["rarity"]))
    for g in col.get("gachas", []):
        w = "collectibles.gachas.%s" % g["id"]
        if "cost" in g and "currency" not in g and not g.get("robux_priced"):
            errors.append("%s: has a cost but no currency" % w)
        need_cur(g.get("currency"), w)
        check_req(g.get("requires"), w)
        for e in g["pool"]:
            if e["item"] not in item_ids:
                errors.append("%s: pool references unknown item '%s'" % (w, e["item"]))
            if ("weight" in e) == ("probability" in e):
                errors.append("%s: pool entry '%s' needs exactly one of weight / probability" % (w, e["item"]))
    dup = col.get("duplicates") or {}
    if dup.get("mode") == "convert":
        need_cur(dup.get("convert_currency"), "collectibles.duplicates")
        if dup.get("convert_currency") is None:
            errors.append("collectibles.duplicates: convert mode needs convert_currency")

    if catalog is not None:
        errors.extend("catalog: " + e for e in schema_validate(catalog, load_schema("monetization_catalog.json")))
    for p in products:
        w = "products.%s" % p.get("id")
        check_effects(p.get("effects"), w)
        check_req(p.get("requires"), w)
        for g in p.get("grants", []) or []:
            need_cur(g.get("currency"), w + ".grants")
        for u in p.get("unlocks", []) or []:
            if ids.get(u) not in ("unlock", "upgrade"):
                errors.append("%s: unlocks unknown unlock id '%s'" % (w, u))
        if p.get("gacha") is not None and ids.get(p["gacha"]) != "gacha":
            errors.append("%s: 'gacha' refers to '%s', which is not a gacha in the profile" % (w, p["gacha"]))

    # curves must parse; costs must be positive
    prev = num.mode()
    num.set_mode("decimal")
    try:
        for path, spec, max_n in _iter_curves(profile):
            try:
                c = Curve(spec)
                v0 = c.at(0)
                c.at(max_n)
            except (CurveError, ValueError, ArithmeticError) as e:
                errors.append("%s: %s" % (path, e))
                continue
            if path.endswith(".cost") and v0 <= 0 and not path.startswith("sinks."):
                warnings.append("%s: cost at level 0 is %s (free or negative purchases can loop forever)" % (path, num.fmt(v0)))
    finally:
        num.set_mode(prev)

    # requirement cycles
    graph = {}
    for sec in ("sources", "sinks", "upgrades", "unlocks", "prestige"):
        for x in profile.get(sec, []):
            graph[x["id"]] = [parse_req(t)[0] for t in x.get("requires", [])]
    for g in col.get("gachas", []):
        graph[g["id"]] = [parse_req(t)[0] for t in g.get("requires", [])]
    state = {}

    def visit(node, stack):
        if state.get(node) == 2:
            return
        if state.get(node) == 1:
            cyc = stack[stack.index(node):] + [node]
            errors.append("requirement cycle: " + " -> ".join(cyc))
            return
        state[node] = 1
        for nxt in graph.get(node, []):
            if nxt in graph:
                visit(nxt, stack + [node])
        state[node] = 2

    for node in list(graph):
        visit(node, [])
    return errors, warnings


def load_profile(path, catalog_path=None, strict=True):
    """Load + validate. Returns (profile, catalog, warnings); raises ProfileError."""
    profile = read_json(path)
    catalog = read_json(catalog_path) if catalog_path else None
    errors, warnings = validate_profile(profile, catalog)
    if errors and strict:
        raise ProfileError(errors)
    return profile, catalog, warnings + (errors if not strict else [])


def load_players(path=None):
    data = read_json(path) if path else load_template("default_player_profiles.json")
    errors = schema_validate(data, load_schema("player_profile.json"))
    for a in data.get("archetypes", []) if not errors else []:
        sp = a.get("spending") or {}
        if sp.get("rules") and not sp.get("assumption"):
            errors.append("archetype '%s': spending rules need a plain-language 'assumption'" % a["id"])
    if errors:
        raise ProfileError(errors)
    return data


def targets_for(profile, overrides=None):
    """Merge design targets: template default < genre preset < profile.targets < overrides."""
    tpl = load_template("targets.json")
    out = dict(tpl.get("default", {}))
    out.update(tpl.get("genres", {}).get(profile["meta"].get("genre", "other"), {}))
    out.update(profile.get("targets", {}) or {})
    out.update(overrides or {})
    return out
