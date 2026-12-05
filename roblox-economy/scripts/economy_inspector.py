#!/usr/bin/env python3
"""Discover a game's economy from source: a Rojo project / folder of Luau files, or a
script dump produced in Studio by economy_inspector.luau (mode "sources").

  python economy_inspector.py --code path/to/project --out discovery.json [--draft-profile draft_profile.json]

Read-only. It reports evidence with file:line so each value can be traced to the
code that actually charges or grants: currencies, config tables with prices /
rewards / multipliers / chances, cost formulas, MarketplaceService usage and
product ids, remotes, DataStores, data templates and which systems exist
(rebirth, offline income, trading, daily rewards, eggs, quests, events).

The draft profile is a starting skeleton, not a finished profile: it contains the
detected currencies and a list of unknowns. Complete it by reading the cited code,
giving every entry a source_ref, then run validate_profile.py.
A price shown in a client UI script is not authoritative; prefer server modules.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from econlib import cli, profile as P  # noqa: E402
from econlib.exploits import load_sources, strip_luau  # noqa: E402

ECON_KEY = re.compile(r"(?i)^(price|cost|basecost|baseprice|reward|payout|amount|multiplier|mult|boost|chance|weight|rarity|odds|"
                      r"rate|income|perclick|persecond|cooldown|duration|maxlevel|max|cap|limit|growth|scaling|exponent|requirement|"
                      r"required|unlock\w*|rebirth\w*|xp|exp|level|value|power|damage|luck|capacity|slots|robux|productid|gamepassid|passid|id|name|currency)$")
STRONG_KEY = re.compile(r"(?i)(price|cost|reward|multiplier|chance|weight|rarity|income|rebirth|productid|gamepassid|robux)")
CURRENCY_NAME = re.compile(r"(?i)^(coins?|cash|money|gold|gems?|diamonds?|tokens?|bucks|credits?|points?|rebirths?|prestige|xp|exp|experience|"
                           r"crystals?|shards?|stars?|tickets?|keys?|souls?|essence|energy|clicks?|strength|power|trophies|wins|kills|level)$")
SYSTEMS = {
    "rebirth_prestige": r"(?i)\b(rebirth|prestige|ascend|reincarnat)",
    "offline_income": r"(?i)(offline\w*(earn|income|reward|gain|time)|lastonline|last_?seen|timeaway|afk\w*reward)",
    "trading": r"(?i)\btrad(e|ing)\b",
    "daily_rewards": r"(?i)(daily\w*(reward|login|bonus|streak)|loginstreak|streak)",
    "eggs_gacha": r"(?i)\b(egg|hatch|gacha|crate|lootbox|spin|roll|case)\w*",
    "quests": r"(?i)\b(quest|mission|achievement|objective)s?\b",
    "events_multipliers": r"(?i)(event\w*(mult|boost|bonus)|doublexp|globalboost|serverboost|luckboost|weekend\w*(mult|boost|bonus))",
    "codes": r"(?i)\b(redeem|promo)\w*code|codes\s*=",
    "pets_collectibles": r"(?i)\b(pet|pets|inventory|equip|collection|rarity)\b",
    "premium_benefits": r"(?i)(MembershipType|HasRobloxSubscription|Premium)",
    "analytics_economy_events": r"LogEconomyEvent",
    "policy_checks": r"(GetPolicyInfoForPlayerAsync|ArePaidRandomItemsRestricted|IsPaidItemTradingAllowed)",
    "big_numbers": r"(?i)(infinitemath|eternitynum|bignum|gigantix|alyanum|abbreviat|suffixes)",
}
NUM = r"-?(?:0x[0-9a-fA-F]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)"


def parse_number(text):
    t = text.replace("_", "")
    try:
        return int(t, 16) if t.lower().startswith(("0x", "-0x")) else (int(t) if re.fullmatch(r"-?\d+", t) else float(t))
    except ValueError:
        return None


def line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def find_tables(raw, path, side):
    """Innermost table constructors that carry economy-looking keys."""
    out = []
    for m in re.finditer(r"\{[^{}]*\}", raw):
        body = m.group(0)[1:-1]
        fields = {}
        for km in re.finditer(r"(?:\[\s*[\"']([\w ]+)[\"']\s*\]|\b([A-Za-z_]\w*))\s*=\s*(\"[^\"\n]*\"|'[^'\n]*'|%s|true|false)" % NUM, body):
            key = km.group(1) or km.group(2)
            val = km.group(3)
            if val[:1] in "\"'":
                fields[key] = val[1:-1]
            elif val in ("true", "false"):
                fields[key] = val == "true"
            else:
                n = parse_number(val)
                if n is not None:
                    fields[key] = n
        if not fields or not any(STRONG_KEY.search(k) for k in fields):
            continue
        if sum(1 for k in fields if ECON_KEY.match(k)) < 1:
            continue
        head = raw[max(0, m.start() - 120):m.start()]
        name = None
        hm = re.search(r"(?:\[\s*[\"']([^\"']+)[\"']\s*\]|\b([A-Za-z_]\w*))\s*=\s*$", head)
        if hm:
            name = hm.group(1) or hm.group(2)
        out.append({"file": path, "line": line_of(raw, m.start()), "side": side, "name": name or fields.get("Name") or fields.get("name"),
                    "fields": fields})
    return out


def inspect(scripts, root=None):
    d = {"schema_version": "1.0", "kind": "discovery", "root": root, "files_scanned": len(scripts),
         "currencies": {}, "config_tables": [], "scalar_configs": [], "formulas": [], "marketplace": [],
         "product_ids": {"developer_products": [], "gamepasses": [], "subscriptions": []},
         "remotes": [], "datastores": [], "data_templates": [], "systems": {}, "receipt_handlers": [], "todo": []}
    cur = d["currencies"]

    def add_currency(name, path, line, how, text):
        e = cur.setdefault(name, {"name": name, "evidence": []})
        if len(e["evidence"]) < 6:
            e["evidence"].append({"file": path, "line": line, "how": how, "text": text.strip()[:160]})

    for s in scripts:
        path, side, src = s["path"], s["side"], s["source"]
        raw = strip_luau(src, keep_strings=True)
        lines = raw.split("\n")
        # leaderstats-style values
        for m in re.finditer(r"Instance\.new\(\s*[\"'](IntValue|NumberValue|StringValue)[\"']", raw):
            window = raw[m.start():m.start() + 400]
            nm = re.search(r"\.Name\s*=\s*[\"']([\w ]+)[\"']", window)
            if nm and ("leaderstats" in raw[max(0, m.start() - 1500):m.start() + 600] or CURRENCY_NAME.match(nm.group(1))):
                add_currency(nm.group(1), path, line_of(raw, m.start()), "value object (%s)" % m.group(1), lines[line_of(raw, m.start()) - 1])
        for m in re.finditer(r"LogEconomyEvent\s*\([^,\n]+,[^,\n]+,\s*[\"']([\w ]+)[\"']", raw):
            add_currency(m.group(1), path, line_of(raw, m.start()), "AnalyticsService economy event", lines[line_of(raw, m.start()) - 1])
        # data templates
        for m in re.finditer(r"(?i)\b(\w*(?:default|template|starter|initial|blank|new)\w*(?:data|profile|stats|save)?\w*)\s*=\s*\{", raw):
            end = raw.find("\n}", m.end())
            block = raw[m.end(): end if end > 0 else m.end() + 1500]
            keys = re.findall(r"^\s*(?:\[\s*[\"']([\w ]+)[\"']\s*\]|([A-Za-z_]\w*))\s*=\s*(%s)\s*,?" % NUM, block, flags=re.M)
            ks = {(a or b): parse_number(v) for a, b, v in keys}
            if len(ks) >= 2:
                d["data_templates"].append({"file": path, "line": line_of(raw, m.start()), "name": m.group(1), "numeric_fields": ks})
                for k in ks:
                    if CURRENCY_NAME.match(k):
                        add_currency(k, path, line_of(raw, m.start()), "player data template '%s'" % m.group(1), "%s = %s" % (k, ks[k]))
        d["config_tables"] += find_tables(raw, path, side)
        # scalar constants
        for m in re.finditer(r"^\s*(?:local\s+)?(?:\w+\.)*([A-Z][A-Z0-9_]{2,}|\w*(?:Price|Cost|Reward|Multiplier|Rate|Chance|Cooldown|Cap|Limit)\w*)\s*=\s*(%s)\s*(?:--.*)?$" % NUM, raw, flags=re.M):
            v = parse_number(m.group(2))
            if v is not None and (STRONG_KEY.search(m.group(1)) or re.search(r"(?i)(rate|cooldown|cap|limit|offline|max)", m.group(1))):
                d["scalar_configs"].append({"file": path, "line": line_of(raw, m.start()), "side": side, "name": m.group(1), "value": v})
        # formulas
        for i, ln in enumerate(lines, 1):
            if re.search(r"(?i)(price|cost|reward|required|requirement|income|payout|xp|exp|rebirth)\w*\s*=.*(\^|math\.pow|math\.floor|math\.ceil|math\.log|math\.exp|\*\s*\w+\s*\*)", ln) \
                    or re.search(r"(?i)return\s+.*(\^|math\.pow).*", ln) and re.search(r"(?i)(price|cost|reward|xp|level|rebirth)", "\n".join(lines[max(0, i - 6):i])):
                if len(d["formulas"]) < 300:
                    d["formulas"].append({"file": path, "line": i, "side": side, "text": ln.strip()[:220]})
        # marketplace
        for m in re.finditer(r"(ProcessReceipt|BindReceiptHandler|PromptProductPurchase\w*|PromptGamePassPurchase\w*|PromptBulkPurchase\w*|"
                             r"PromptSubscriptionPurchase\w*|UserOwnsGamePassAsync|GetPassOwnershipAsync|GetUserSubscriptionStatusAsync|"
                             r"GetProductInfo\w*|GetDeveloperProductsAsync|PromptPremiumPurchase|PromptRobloxSubscriptionPurchase|PromptRobuxTransferAsync)", raw):
            ln = line_of(raw, m.start())
            d["marketplace"].append({"file": path, "line": ln, "side": side, "call": m.group(1), "text": lines[ln - 1].strip()[:180]})
            if m.group(1) in ("ProcessReceipt", "BindReceiptHandler") and re.search(r"%s\s*(=|\()" % m.group(1), raw[m.start():m.start() + 40]):
                d["receipt_handlers"].append({"file": path, "line": ln})
        if re.search(r"ProcessReceipt|PromptProductPurchase|DeveloperProduct|ProductId", raw):
            for m in re.finditer(r"(?<![\w.])(\d{7,})(?![\w.])", raw):
                ln = line_of(raw, m.start())
                ctx = lines[ln - 1]
                kind = "gamepasses" if re.search(r"(?i)pass", ctx) else "subscriptions" if re.search(r"(?i)subscription|EXP-", ctx) else "developer_products"
                d["product_ids"][kind].append({"id": int(m.group(1)), "file": path, "line": ln, "text": ctx.strip()[:160]})
        elif re.search(r"GamePass", raw):
            for m in re.finditer(r"(?<![\w.])(\d{7,})(?![\w.])", raw):
                ln = line_of(raw, m.start())
                d["product_ids"]["gamepasses"].append({"id": int(m.group(1)), "file": path, "line": ln, "text": lines[ln - 1].strip()[:160]})
        for m in re.finditer(r"EXP-\d+", raw):
            ln = line_of(raw, m.start())
            d["product_ids"]["subscriptions"].append({"id": m.group(0), "file": path, "line": ln, "text": lines[ln - 1].strip()[:160]})
        # remotes and datastores
        for m in re.finditer(r"(?:WaitForChild|FindFirstChild)\(\s*[\"']([\w ]+)[\"']\s*\)\s*\.?\s*(?:OnServerEvent|OnServerInvoke)|"
                             r"([\w\.]+)\.(OnServerEvent|OnServerInvoke)", raw):
            ln = line_of(raw, m.start())
            d["remotes"].append({"name": m.group(1) or m.group(2).split(".")[-1], "file": path, "line": ln, "kind": m.group(3) or "OnServerEvent"})
        for m in re.finditer(r"Get(Ordered)?DataStore\(\s*[\"']([^\"']+)[\"']", raw):
            d["datastores"].append({"name": m.group(2), "ordered": bool(m.group(1)), "file": path, "line": line_of(raw, m.start())})
        for key, pat in SYSTEMS.items():
            hits = [line_of(raw, m.start()) for m in re.finditer(pat, raw)]
            if hits:
                d["systems"].setdefault(key, []).append({"file": path, "side": side, "hits": len(hits), "first_line": hits[0]})

    # config members that no other script uses: defined, but nothing charges or grants with them
    stripped = {s["path"]: strip_luau(s["source"], keep_strings=True) for s in scripts}
    unref = []
    for s in scripts:
        raw = stripped[s["path"]]
        for m in re.finditer(r"^(?:function\s+)?([A-Za-z_]\w*)[.:]([A-Za-z_]\w*)\s*(?:=|\()", raw, flags=re.M):
            mod, member = m.group(1), m.group(2)
            if mod in ("game", "script", "self", "workspace", "player", "math", "table", "string") or mod.endswith("Service") or len(member) < 3:
                continue
            pat = re.compile(r"[.:\[\"']%s\b" % re.escape(member))
            elsewhere = sum(len(pat.findall(t)) for p2, t in stripped.items() if p2 != s["path"])
            here = len(pat.findall(raw))
            if elsewhere == 0 and here <= 1:
                unref.append({"name": "%s.%s" % (mod, member), "file": s["path"], "line": line_of(raw, m.start())})
    d["unreferenced_config"] = unref[:60]

    for k in d["systems"]:
        d["systems"][k].sort(key=lambda x: x["hits"], reverse=True)
        d["systems"][k] = d["systems"][k][:8]
    for kind in d["product_ids"]:
        seen, uniq = set(), []
        for x in d["product_ids"][kind]:
            if x["id"] not in seen:
                seen.add(x["id"])
                uniq.append(x)
        d["product_ids"][kind] = uniq
    d["currencies"] = sorted(cur.values(), key=lambda c: len(c["evidence"]), reverse=True)

    todo = d["todo"]
    if not d["currencies"]:
        todo.append("No currency was detected automatically; find where player data is created and saved.")
    if d["unreferenced_config"]:
        todo.append("%d config members are defined but never used by any other script (%s). They are configured, not implemented: "
                    "build the profile from what the server code actually does and list these as unknowns or as a separate 'as configured' profile."
                    % (len(d["unreferenced_config"]), ", ".join(u["name"] for u in d["unreferenced_config"][:6])))
    client_tables = [t for t in d["config_tables"] if t["side"] == "client"]
    if client_tables:
        todo.append("%d price/reward tables live in client scripts: confirm the server reads the same values (a UI price is not authoritative)." % len(client_tables))
    if d["marketplace"] and not d["receipt_handlers"]:
        todo.append("Marketplace calls exist but no ProcessReceipt/BindReceiptHandler assignment was found in the scanned files.")
    if len(d["receipt_handlers"]) > 1:
        todo.append("More than one receipt handler assignment found; only one can be active.")
    for key, label in (("rebirth_prestige", "prestige"), ("offline_income", "offline"), ("eggs_gacha", "collectibles.gachas"),
                       ("daily_rewards", "a daily source"), ("trading", "trading"), ("events_multipliers", "events")):
        if key in d["systems"]:
            f = d["systems"][key][0]
            todo.append("Model %s in the profile: start at %s:%d." % (label, f["file"], f["first_line"]))
    if d["formulas"]:
        todo.append("%d cost/reward formulas found: translate each into a curve (use {\"type\":\"expr\",\"expr\":\"...\"} for unusual ones)." % len(d["formulas"]))
    if "policy_checks" not in d["systems"] and "eggs_gacha" in d["systems"] and d["marketplace"]:
        todo.append("Random items and Robux purchases both exist but no PolicyService check was found: verify paid-random-item compliance.")
    todo.append("Trace every price and reward to the server function that applies it and record it as source_ref (file:line).")
    return d


def draft_profile(d, name):
    kinds = {"gem": "premium", "diamond": "premium", "rebirth": "prestige", "prestige": "prestige", "token": "token", "xp": "xp", "exp": "xp", "experience": "xp"}
    curs = []
    for c in d["currencies"][:8]:
        cid = re.sub(r"[^A-Za-z0-9_]", "_", c["name"]).lower()
        kind = next((v for k, v in kinds.items() if k in cid), "soft")
        ev = c["evidence"][0]
        curs.append({"id": cid, "name": c["name"], "kind": kind, "source_ref": "%s:%d" % (ev["file"], ev["line"])})
    if not curs:
        curs = [{"id": "currency", "name": "UNKNOWN - replace", "kind": "soft"}]
    unknowns = list(d["todo"])
    unknowns += ["Config table '%s' at %s:%d not yet modelled (%s)" % (t["name"] or "?", t["file"], t["line"], ", ".join(list(t["fields"])[:5]))
                 for t in d["config_tables"][:40]]
    return {"schema_version": "1.0",
            "meta": {"name": name, "genre": "other", "profile_version": "0.0.1-draft",
                     "description": "DRAFT generated by economy_inspector.py. Incomplete: sources, sinks, upgrades and unlocks must be filled in from the cited code.",
                     "discovered_from": ["economy_inspector.py scan of %s (%d files)" % (d.get("root"), d["files_scanned"])],
                     "unknowns": unknowns[:60]},
            "currencies": curs, "sources": [], "upgrades": [], "unlocks": []}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--code", required=True, help="project folder, Luau file, or JSON script dump from economy_inspector.luau")
    ap.add_argument("--out", help="write discovery JSON here")
    ap.add_argument("--draft-profile", help="write a skeleton economy profile here")
    ap.add_argument("--name", default=None, help="game name for the draft profile")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    scripts = load_sources(args.code)
    if not scripts:
        raise ValueError("no .lua/.luau source found in %s" % args.code)
    d = inspect(scripts, os.path.abspath(args.code))
    if os.path.isdir(args.code):
        rojo = [f for f in os.listdir(args.code) if f.endswith(".project.json")]
        d["rojo_projects"] = rojo
        for f in rojo[:1]:
            try:
                with open(os.path.join(args.code, f), encoding="utf-8") as fh:
                    tree = json.load(fh).get("tree", {})
                d["rojo_tree"] = {k: (v.get("$path") if isinstance(v, dict) else None) for k, v in tree.items() if not k.startswith("$")}
            except (OSError, ValueError):
                pass
    if args.out:
        P.write_json(args.out, d)
    if args.draft_profile:
        P.write_json(args.draft_profile, draft_profile(d, args.name or os.path.basename(os.path.abspath(args.code))))
    if not args.quiet:
        print("Scanned %d files in %s" % (d["files_scanned"], d["root"]))
        print("Currencies: " + (", ".join("%s (%s:%d)" % (c["name"], c["evidence"][0]["file"], c["evidence"][0]["line"]) for c in d["currencies"]) or "none detected"))
        print("Config tables with economy keys: %d | scalar constants: %d | formulas: %d" % (len(d["config_tables"]), len(d["scalar_configs"]), len(d["formulas"])))
        for t in d["config_tables"][:12]:
            print("  %-22s %s:%d [%s] %s" % (str(t["name"])[:22], t["file"], t["line"], t["side"], json.dumps(t["fields"])[:110]))
        print("Marketplace calls: %d | receipt handlers: %d | product ids: %d dev products, %d passes" % (
            len(d["marketplace"]), len(d["receipt_handlers"]), len(d["product_ids"]["developer_products"]), len(d["product_ids"]["gamepasses"])))
        print("Remotes: %s" % (", ".join(sorted({r["name"] for r in d["remotes"]})[:20]) or "none"))
        print("DataStores: %s" % (", ".join(sorted({x["name"] for x in d["datastores"]})) or "none"))
        print("Systems: %s" % (", ".join(sorted(d["systems"])) or "none"))
        if d["unreferenced_config"]:
            print("Defined but unused by other scripts: %s" % ", ".join("%s (%s:%d)" % (u["name"], u["file"], u["line"]) for u in d["unreferenced_config"][:10]))
        print("To do:")
        for t in d["todo"]:
            print("  - " + t)
        if args.out:
            print("Discovery: %s" % os.path.abspath(args.out))
        if args.draft_profile:
            print("Draft profile (incomplete by design): %s" % os.path.abspath(args.draft_profile))
    return 0


if __name__ == "__main__":
    cli.run(main)
