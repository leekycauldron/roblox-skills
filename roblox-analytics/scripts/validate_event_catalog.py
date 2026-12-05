#!/usr/bin/env python3
"""Validate an analytics event catalog (JSON) and emit the Luau catalog for the Analytics module.

Checks the catalog against schemas/event_schema.json, Roblox's AnalyticsService limits
(currencies, funnels, steps, custom event names, custom-field cardinality), this skill's naming
convention, privacy rules and rate budget. It mirrors scripts/event_validator.luau so a catalog
can be reviewed without opening Studio. With --audit-events it also compares the catalog with an
events table to find events that are logged but undeclared, or declared but never seen.

Examples:
  python validate_event_catalog.py --catalog analytics_catalog.json
  python validate_event_catalog.py --catalog analytics_catalog.json --emit-luau src/server/AnalyticsCatalog.luau
  python validate_event_catalog.py --catalog analytics_catalog.json --audit-events data/events.csv
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ralib.io import DataError, load_json, read_table  # noqa: E402
from ralib.schema import SCHEMA_DIR, validate as schema_validate  # noqa: E402

# From create.roblox.com/docs/production/analytics/event-types ("Event tracking limitations").
LIMITS = {"currencies": 10, "funnels": 10, "steps_per_funnel": 100, "custom_event_names": 100, "custom_fields_per_event": 3,
          "field_value_combinations": 8000, "transaction_types_shown": 20, "item_skus_shown": 100, "per_player_per_minute": 20}
FIELD_KEYS = ("CustomField01", "CustomField02", "CustomField03")
PASCAL = re.compile(r"^[A-Z][A-Za-z0-9]{2,49}$")
PII = re.compile(r"username|displayname|email|chat|message|ipaddress|phone|birthday|realname|address|voice", re.I)
# Events Roblox's dashboards already provide: logging them wastes event names and rate budget.
BUILT_IN = re.compile(r"^(PlayerJoined|SessionStart(ed)?|SessionEnd(ed)?|SessionDuration|Retention.*|ReturningPlayer|RobuxSpent|RobuxEarned|"
                      r"PurchaseRevenue|PayingUser|GamePassPurchased|DevProductSold|JoinSource|AcquisitionSource|Crash|LowFPS|ErrorThrown|LuaError)$")


def _steps(label, steps, errors, warnings):
    if not steps:
        errors.append(f"{label}: no steps defined")
        return
    if len(steps) > LIMITS["steps_per_funnel"]:
        errors.append(f"{label}: {len(steps)} steps exceeds the limit of {LIMITS['steps_per_funnel']}")
    keys, nums = set(), set()
    for i, s in enumerate(steps, 1):
        if s.get("key") in keys or not s.get("key"):
            errors.append(f"{label}: step {i} has a missing or duplicate key")
        keys.add(s.get("key"))
        n = s.get("step")
        if not isinstance(n, int) or not 1 <= n <= 100 or n in nums:
            errors.append(f"{label}: step '{s.get('key')}' needs a unique integer step number between 1 and 100")
        nums.add(n)
        if n != i:
            warnings.append(f"{label}: step '{s.get('key')}' is numbered {n} but is in position {i}; skipped numbers are auto-completed by Roblox")


def _fields(label, fields, errors, warnings) -> int:
    combos = 1
    for key, d in (fields or {}).items():
        if key not in FIELD_KEYS:
            errors.append(f"{label}: field key '{key}' must be one of {FIELD_KEYS}")
        if PII.search(str(d.get("name", ""))):
            errors.append(f"{label}: field '{d.get('name')}' looks like personal data, which must not be collected")
        if isinstance(d.get("values"), list):
            combos *= max(1, len(d["values"]) + (1 if d.get("other") else 0))
            if any(not isinstance(v, str) or len(v) > 50 for v in d["values"]):
                errors.append(f"{label}: field '{d.get('name')}' has a non-string or over-long allowed value")
        elif isinstance(d.get("maxCardinality"), int):
            combos *= d["maxCardinality"]
            warnings.append(f"{label}: field '{d.get('name')}' is open-ended (maxCardinality {d['maxCardinality']}); prefer an explicit value list")
        else:
            errors.append(f"{label}: field '{d.get('name')}' needs `values` (list) or `maxCardinality` (number)")
            combos *= 100
    if len(fields or {}) > LIMITS["custom_fields_per_event"]:
        errors.append(f"{label}: more than 3 custom fields; Roblox reads only 3")
    return combos


def validate(catalog: dict) -> dict:
    errors = [f"schema: {p}" for p in schema_validate(catalog, load_json(SCHEMA_DIR / "event_schema.json"))]
    warnings: list[str] = []
    combos = 0
    cur = catalog.get("currencies") or []
    if len(catalog.get("transactionTypes") or []) > LIMITS["transaction_types_shown"]:
        warnings.append("more than 20 transaction types; the rest are grouped as 'Other'")
    if len(catalog.get("itemSkus") or []) > LIMITS["item_skus_shown"]:
        warnings.append("more than 100 item SKUs; the rest are grouped as 'Other'")
    if cur and not catalog.get("transactionTypes"):
        warnings.append("no transactionTypes list: any string will be accepted, which invites typos and cardinality growth")
    funnels = 0
    if catalog.get("onboarding"):
        funnels += 1
        _steps("onboarding", catalog["onboarding"].get("steps"), errors, warnings)
        combos += _fields("onboarding", catalog["onboarding"].get("fields"), errors, warnings)
        ms = {s.get("milestone") for s in catalog["onboarding"].get("steps", [])}
        for needed in ("first_meaningful_action", "first_reward"):
            if needed not in ms:
                warnings.append(f"onboarding has no step tagged milestone '{needed}': time-to-{needed.replace('_', '-')} cannot be measured")
    else:
        warnings.append("no onboarding funnel: first-session drop-off cannot be located")
    for name, f in (catalog.get("funnels") or {}).items():
        funnels += 1
        if not PASCAL.match(name):
            errors.append(f"funnel '{name}' must be PascalCase")
        _steps(f"funnel {name}", f.get("steps"), errors, warnings)
        combos += _fields(f"funnel {name}", f.get("fields"), errors, warnings)
    if funnels > LIMITS["funnels"]:
        errors.append(f"{funnels} funnels exceeds the limit of {LIMITS['funnels']}")
    events = catalog.get("customEvents") or {}
    rate = 0
    for name, d in events.items():
        label = f"event {name}"
        if not PASCAL.match(name):
            errors.append(f"{label}: name must be PascalCase ObjectAction, e.g. RoundCompleted")
        if PII.search(name):
            errors.append(f"{label}: looks like it records personal data")
        if BUILT_IN.match(name):
            warnings.append(f"{label}: Roblox's built-in dashboards already track this; drop it unless it answers a different question")
        if d.get("kind") not in ("counter", "value"):
            errors.append(f"{label}: kind must be 'counter' or 'value'")
        if d.get("kind") == "value" and d.get("batch"):
            errors.append(f"{label}: value events cannot be batched (sums would destroy the distribution)")
        if not d.get("batch") and not isinstance(d.get("maxPerMinute"), (int, float)):
            warnings.append(f"{label}: no maxPerMinute and not batched; a hot code path could exhaust the rate limit")
        if len(str(d.get("description", ""))) < 8:
            warnings.append(f"{label}: add a description saying which decision this event informs")
        if d.get("clientReported") and re.search(r"Purchas|Reward|Currency|Granted|Bought|Earned|Spent", name):
            errors.append(f"{label}: economically meaningful events must be server-authoritative, not clientReported")
        rate += 2 if d.get("batch") else d.get("maxPerMinute", 10)
        combos += _fields(label, d.get("fields"), errors, warnings)
    if len(events) > LIMITS["custom_event_names"]:
        errors.append(f"{len(events)} custom event names exceeds the limit of {LIMITS['custom_event_names']}")
    elif len(events) > 0.8 * LIMITS["custom_event_names"]:
        warnings.append(f"{len(events)} custom event names is close to the limit of {LIMITS['custom_event_names']}")
    if combos > LIMITS["field_value_combinations"]:
        errors.append(f"up to {combos} custom-field value combinations exceeds {LIMITS['field_value_combinations']}")
    if rate > LIMITS["per_player_per_minute"]:
        warnings.append(f"worst-case custom events per player per minute is {rate:g}; Roblox's limit grows by only "
                        f"{LIMITS['per_player_per_minute']} per player. Batch or lower maxPerMinute.")
    ob_keys = {s.get("key") for s in (catalog.get("onboarding") or {}).get("steps", [])}
    for key, d in (catalog.get("milestones") or {}).items():
        if d.get("onboardingStep") and d["onboardingStep"] not in ob_keys:
            errors.append(f"milestone '{key}' maps to unknown onboarding step '{d['onboardingStep']}'")
        if d.get("timingEvent") and d["timingEvent"] not in events:
            errors.append(f"milestone '{key}' uses unknown timing event '{d['timingEvent']}'")
    if catalog.get("errorCodes") and "ErrorOccurred" not in events:
        errors.append("errorCodes are listed but the custom event 'ErrorOccurred' is not defined")
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "usage": {"currencies": f"{len(cur)}/{LIMITS['currencies']}", "funnels": f"{funnels}/{LIMITS['funnels']}",
                      "custom_event_names": f"{len(events)}/{LIMITS['custom_event_names']}",
                      "field_value_combinations": f"{combos}/{LIMITS['field_value_combinations']}",
                      "worst_case_per_player_per_minute": rate}}


def audit_events(catalog: dict, rows: list[dict]) -> dict:
    """Compare declared events with an events table (canonical columns)."""
    standard = {"session_start", "session_end", "funnel_step", "purchase", "shop_impression", "economy", "round_start", "round_complete", "error"}
    seen = Counter(str(r.get("event")) for r in rows)
    declared = set(catalog.get("customEvents") or {})
    undeclared = sorted(e for e in seen if e not in declared and e not in standard)
    never = sorted(e for e in declared if e not in seen)
    currencies = {str(r.get("currency")) for r in rows if r.get("event") == "economy" and r.get("currency")}
    unknown_cur = sorted(currencies - set(catalog.get("currencies") or []))
    bad_amount = sum(1 for r in rows if r.get("event") == "economy" and str(r.get("amount", "")).startswith("-"))
    return {"events_seen": dict(seen.most_common()), "logged_but_not_in_catalog": undeclared, "in_catalog_but_never_logged": never,
            "currencies_not_in_catalog": unknown_cur, "economy_rows_with_negative_amount": bad_amount}


def _lua(value, indent=1) -> str:
    pad, pad_in = "\t" * (indent - 1), "\t" * indent
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "nil"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        if all(not isinstance(v, (dict, list)) for v in value):
            return "{ " + ", ".join(_lua(v) for v in value) + " }" if value else "{}"
        return "{\n" + "".join(f"{pad_in}{_lua(v, indent + 1)},\n" for v in value) + pad + "}"
    if isinstance(value, dict):
        if not value:
            return "{}"
        items = []
        for k, v in value.items():
            key = k if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) else f"[{json.dumps(k)}]"
            items.append(f"{pad_in}{key} = {_lua(v, indent + 1)},\n")
        return "{\n" + "".join(items) + pad + "}"
    raise DataError(f"cannot convert {type(value).__name__} to Luau")


def emit_luau(catalog: dict) -> str:
    keep = {k: v for k, v in catalog.items() if k in ("currencies", "transactionTypes", "itemSkus", "economyFields", "onboarding", "funnels",
                                                      "customEvents", "milestones", "progressionPaths", "progressionFields", "errorCodes")}
    return ("-- AnalyticsCatalog: GENERATED by validate_event_catalog.py from the JSON catalog. Edit the JSON, not this file.\n"
            f"-- Experience: {catalog.get('experience')}  |  catalog version: {catalog.get('version', 'unversioned')}\n"
            "return " + _lua(keep) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--emit-luau", metavar="FILE", help="write the Luau catalog module (only if validation passes)")
    ap.add_argument("--audit-events", metavar="EVENTS_CSV")
    a = ap.parse_args(argv)
    try:
        catalog = load_json(a.catalog)
        rep = validate(catalog)
        print("Catalog OK" if rep["ok"] else "Catalog has ERRORS")
        print("usage: " + ", ".join(f"{k} {v}" for k, v in rep["usage"].items()))
        for e in rep["errors"]:
            print("ERROR  " + e)
        for w in rep["warnings"]:
            print("warn   " + w)
        if a.audit_events:
            au = audit_events(catalog, read_table(a.audit_events))
            print("\nAudit against events table:")
            for k in ("logged_but_not_in_catalog", "in_catalog_but_never_logged", "currencies_not_in_catalog"):
                print(f"  {k}: {au[k] or 'none'}")
            print(f"  economy rows with negative amount: {au['economy_rows_with_negative_amount']}")
        if a.emit_luau:
            if not rep["ok"]:
                print("Not emitting Luau: fix the errors first.", file=sys.stderr)
                return 2
            Path(a.emit_luau).parent.mkdir(parents=True, exist_ok=True)
            Path(a.emit_luau).write_text(emit_luau(catalog), encoding="utf-8")
            print(f"Wrote {a.emit_luau}")
        return 0 if rep["ok"] else 2
    except DataError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
