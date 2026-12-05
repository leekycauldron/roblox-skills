"""Planted-defect fixtures.

Each builder takes a healthy control economy and introduces exactly one known
problem, so a test can assert that the matching analysis reports it and that the
unmodified control does not. Run this file to write the fixtures to
examples/defects/ for inspection:

    python tests/defects.py
"""
import copy
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
EX = os.path.join(ROOT, "examples")


def load(*parts):
    with open(os.path.join(EX, *parts), "r", encoding="utf-8") as f:
        return json.load(f)


def healthy_incremental():
    return load("healthy_incremental", "economy_profile.json")


def healthy_competitive():
    return load("healthy_competitive", "economy_profile.json"), load("healthy_competitive", "monetization_catalog.json")


def healthy_collection():
    return load("healthy_collection", "economy_profile.json")


def _named(p, name, what):
    p = copy.deepcopy(p)
    p["meta"]["name"] = name
    p["meta"]["description"] = "Planted defect: " + what
    return p


def expensive_upgrade():
    p = _named(healthy_incremental(), "Defect 01 - excessively expensive upgrade", "an upgrade priced thousands of times above its benefit.")
    p["upgrades"].append({"id": "platinum_drill", "name": "Platinum drill", "currency": "coins",
                          "cost": {"type": "exponential", "base": 5000000000000, "growth": 2}, "max_level": 10,
                          "effects": [{"stat": "income_mult", "target": "mining", "value": {"type": "linear", "base": 1, "step": 0.02}}]})
    return p


def overpowered_multiplier():
    p = _named(healthy_incremental(), "Defect 02 - overpowered income multiplier", "a cheap one-off upgrade that multiplies all income by 10.")
    p["upgrades"].append({"id": "mega_boost", "name": "Mega boost", "currency": "coins", "cost": 400, "max_level": 1,
                          "effects": [{"stat": "income_mult", "target": "coins", "value": 10}]})
    return p


def progression_cliff():
    p = _named(healthy_incremental(), "Defect 03 - progression cliff", "the second area costs 2,000 times more than intended.")
    for u in p["unlocks"]:
        if u["id"] == "area_core":
            u["cost"] = 40000000000
    return p


def dominant_strategy():
    """Small standalone economy: one uncapped upgrade whose benefit grows exactly as fast as its price."""
    return {
        "schema_version": "1.0",
        "meta": {"name": "Defect 04 - dominant purchase strategy", "genre": "incremental", "profile_version": "1.0.0",
                 "description": "Planted defect: an uncapped upgrade whose benefit grows as fast as its price, so it is always the best buy.",
                 "discovered_from": ["hand-written example"]},
        "currencies": [{"id": "coins", "name": "Coins", "kind": "soft"}],
        "sources": [{"id": "tapping", "name": "Tapping", "currency": "coins", "kind": "active", "rate": 60},
                    {"id": "helpers", "name": "Helpers", "currency": "coins", "kind": "passive", "rate": 0}],
        "upgrades": [
            {"id": "overclock", "name": "Overclock", "currency": "coins", "cost": {"type": "exponential", "base": 50, "growth": 1.5},
             "effects": [{"stat": "income_mult", "target": "coins", "value": {"type": "exponential", "base": 1, "growth": 1.5}}]},
            {"id": "helper", "name": "Helper", "currency": "coins", "cost": {"type": "exponential", "base": 40, "growth": 1.6}, "max_level": 60,
             "effects": [{"stat": "income_add", "target": "helpers", "value": {"type": "linear", "base": 0, "step": 6}}]},
            {"id": "gloves", "name": "Gloves", "currency": "coins", "cost": {"type": "exponential", "base": 30, "growth": 1.7}, "max_level": 60,
             "effects": [{"stat": "income_mult", "target": "tapping", "value": {"type": "linear", "base": 1, "step": 0.1}}]}],
    }


def insufficient_sink():
    p = _named(healthy_incremental(), "Defect 06 - insufficient currency sink", "content ends early and nothing absorbs later income.")
    p.pop("prestige")
    p["currencies"] = [c for c in p["currencies"] if c["id"] != "tokens"]
    p["upgrades"] = [u for u in p["upgrades"] if u["id"] not in ("token_forge", "reactor_rod", "reactor_coolant", "refinery_line", "refinery_tuning")]
    p["unlocks"] = [u for u in p["unlocks"] if u["id"] not in ("area_core", "area_void")]
    p["sources"] = [s for s in p["sources"] if s["id"] not in ("reactor", "refinery")]
    for u in p["upgrades"]:
        if u["id"] in ("pickaxe", "drone_bay"):
            u["max_level"] = 15
        if u["id"] == "drone_ai":
            u["max_level"] = 3
    return p


def excessive_offline():
    p = _named(healthy_incremental(), "Defect 07 - excessive offline income", "offline pays the full online rate for up to three days.")
    p["offline"] = {"enabled": True, "efficiency": 1.0, "cap_minutes": 4320, "sources": "all", "time_source": "server"}
    return p


def unreachable_unlock():
    p = _named(healthy_incremental(), "Defect 08 - unreachable unlock", "an area priced in a currency that nothing grants.")
    p["currencies"].append({"id": "relics", "name": "Relics", "kind": "token"})
    p["unlocks"].append({"id": "secret_lab", "name": "Secret Lab", "kind": "area", "currency": "relics", "cost": 25, "order": 4})
    return p


def paid_competitive_advantage():
    p, c = healthy_competitive()
    p = _named(p, "Defect 09 - unfair paid competitive advantage", "a paid damage boost and a paid-only character stronger than any free one.")
    c = copy.deepcopy(c)
    p["unlocks"].append({"id": "char_titan", "name": "Titan", "kind": "character", "paid_only": True, "competitive_power": 1.4})
    c["products"].append({"id": "damage_boost", "name": "+25% damage", "type": "gamepass", "category": "multiplier", "price_robux": 799,
                          "description": "Permanent +25% weapon damage.", "target_segment": "competitive players",
                          "effects": [{"stat": "power_mult", "value": 1.25}], "competitive_impact": "direct"})
    c["products"].append({"id": "titan_unlock", "name": "Unlock Titan", "type": "gamepass", "category": "character_unlock", "price_robux": 999,
                          "description": "Exclusive character.", "target_segment": "competitive players",
                          "unlocks": ["char_titan"], "competitive_impact": "direct"})
    return p, c


def invalid_rarity():
    p = _named(healthy_collection(), "Defect 10 - invalid rarity distribution", "listed odds total 125% and a legendary is likelier than an epic.")
    for g in p["collectibles"]["gachas"]:
        if g["id"] == "basic_egg":
            for e in g["pool"]:
                if e["item"] == "phoenix":
                    e["probability"] = 0.26
    return p


def unprofitable_ads():
    return load("broken_incremental", "ads_inputs.json")


def destructive_update():
    return healthy_incremental(), load("healthy_incremental", "update_destructive.json")


BUILDERS = {
    "01_expensive_upgrade": expensive_upgrade,
    "02_overpowered_multiplier": overpowered_multiplier,
    "03_progression_cliff": progression_cliff,
    "04_dominant_strategy": dominant_strategy,
    "06_insufficient_sink": insufficient_sink,
    "07_excessive_offline": excessive_offline,
    "08_unreachable_unlock": unreachable_unlock,
    "10_invalid_rarity": invalid_rarity,
}

README = """# Planted-defect fixtures

Generated by `python tests/defects.py` from the healthy control economies. Each
file introduces one known problem; `tests/test_detection.py` asserts that the
matching analysis reports it and that the unmodified control does not.

| Fixture | Planted problem | Expected finding |
|---|---|---|
| 01_expensive_upgrade.json | Upgrade priced far above its benefit | UPGRADE_NEVER_OPTIMAL |
| 02_overpowered_multiplier.json | Cheap x10 income multiplier | UPGRADE_OVERPOWERED |
| 03_progression_cliff.json | Area priced 2,000x too high | PROGRESSION_CLIFF |
| 04_dominant_strategy.json | Uncapped upgrade, benefit grows with price | DOMINANT_STRATEGY, UNBOUNDED_COMPOUNDING |
| (05) ../luau_vulnerable/ | Client-controlled reward amount (duplication) | CLIENT_CONTROLLED_AMOUNT |
| 06_insufficient_sink.json | Content ends early, income continues | INSUFFICIENT_SINKS / LATE_GAME_SATURATION |
| 07_excessive_offline.json | Offline pays full rate for three days | OFFLINE_EXCESSIVE |
| 08_unreachable_unlock.json | Price in a currency with no source | UNREACHABLE_NO_INCOME, CURRENCY_NO_SOURCE |
| 09_paid_advantage_*.json | Paid damage boost and stronger paid-only character | PAY_TO_WIN_DIRECT, PAID_EXCLUSIVE_STRONGEST |
| 10_invalid_rarity.json | Odds total 125%, rarity order inverted | RARITY_ODDS_DO_NOT_SUM |
| (11) ../broken_incremental/ads_inputs.json | Campaign that returns 7 cents per dollar | AD_UNPROFITABLE |
| (12) ../healthy_incremental/update_destructive.json | Removes a currency, lowers a cap | DESTRUCTIVE_MIGRATION, LEVEL_CAP_LOWERED |
"""


def write_all():
    out = os.path.join(EX, "defects")
    os.makedirs(out, exist_ok=True)
    for name, fn in BUILDERS.items():
        with open(os.path.join(out, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(fn(), f, indent=2)
            f.write("\n")
    p, c = paid_competitive_advantage()
    for suffix, data in (("profile", p), ("catalog", c)):
        with open(os.path.join(out, "09_paid_advantage_%s.json" % suffix), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    with open(os.path.join(out, "README.md"), "w", encoding="utf-8") as f:
        f.write(README)
    return out


if __name__ == "__main__":
    print("fixtures written to", write_all())
