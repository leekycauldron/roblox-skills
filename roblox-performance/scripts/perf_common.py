"""Shared helpers for the PerfKit Python tools (no third-party dependencies)."""
from __future__ import annotations

import json
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_BUDGETS = SKILL_DIR / "assets" / "budgets" / "presets.json"
SCHEMA_DIR = SKILL_DIR / "schemas"

SEVERITIES = ["critical", "high", "medium", "low"]
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}
PROVENANCE_RANK = {"measured": 0, "config": 1, "static": 2, "estimate": 3, "assumption": 4, "unavailable": 5}

# Benchmark metric metadata: unit, direction ("lower"/"higher" is better), and
# the smallest change worth calling a change regardless of percentages.
METRICS: dict[str, dict] = {
    "fpsMean": {"label": "Average FPS", "unit": "fps", "better": "higher", "floor": 1.0},
    "frameMedianMs": {"label": "Median frame time", "unit": "ms", "better": "lower", "floor": 0.3},
    "frameP95Ms": {"label": "P95 frame time", "unit": "ms", "better": "lower", "floor": 0.5},
    "frameP99Ms": {"label": "P99 frame time", "unit": "ms", "better": "lower", "floor": 1.0},
    "frameMaxMs": {"label": "Worst frame", "unit": "ms", "better": "lower", "floor": 5.0},
    "overBudgetPct": {"label": "Frames over budget", "unit": "%", "better": "lower", "floor": 2.0},
    "spikesOver50ms": {"label": "Frames over 50 ms", "unit": "", "better": "lower", "floor": 1.0},
    "heartbeatTimeMs": {"label": "Heartbeat step time", "unit": "ms", "better": "lower", "floor": 0.1},
    "physicsStepMs": {"label": "Physics step time", "unit": "ms", "better": "lower", "floor": 0.1},
    "renderCpuMs": {"label": "Render CPU time", "unit": "ms", "better": "lower", "floor": 0.2},
    "renderGpuMs": {"label": "Render GPU time", "unit": "ms", "better": "lower", "floor": 0.2},
    "dataSendKbps": {"label": "Data sent", "unit": "kbps", "better": "lower", "floor": 1.0},
    "dataReceiveKbps": {"label": "Data received", "unit": "kbps", "better": "lower", "floor": 1.0},
    "physicsSendKbps": {"label": "Physics data sent", "unit": "kbps", "better": "lower", "floor": 1.0},
    "physicsReceiveKbps": {"label": "Physics data received", "unit": "kbps", "better": "lower", "floor": 1.0},
    "instanceCount": {"label": "Instances (peak)", "unit": "", "better": "lower", "floor": 50},
    "movingPrimitives": {"label": "Moving primitives (peak)", "unit": "", "better": "lower", "floor": 5},
    "contacts": {"label": "Contacts (peak)", "unit": "", "better": "lower", "floor": 20},
    "sceneDrawcalls": {"label": "Scene draw calls", "unit": "", "better": "lower", "floor": 10},
    "sceneTriangles": {"label": "Scene triangles", "unit": "", "better": "lower", "floor": 5000},
    "totalMemoryMb": {"label": "Total memory", "unit": "MB", "better": "lower", "floor": 5.0},
    "totalMemoryGrowthMb": {"label": "Memory growth during stage", "unit": "MB", "better": "lower", "floor": 2.0},
    "luaHeapKb": {"label": "Luau heap (peak)", "unit": "KB", "better": "lower", "floor": 256},
}
INFO_METRICS = {"frames", "spikesOverBudget", "profilerOverheadPct"}


def load_json(path: str | Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path: str | Path, data) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1), encoding="utf-8")


def unwrap(data):
    """Accept either a raw result or a host poll envelope {status, result}."""
    if isinstance(data, dict) and data.get("status") == "done" and "result" in data:
        return data["result"]
    return data


def fmt(value, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        if abs(value) >= 1000:
            return f"{value:,.0f}"
        if float(value).is_integer():
            return f"{int(value)}"
        return f"{value:.{digits}f}"
    return str(value)


def load_budget(path: str | Path | None, genre: str | None, tier: str | None) -> dict:
    """Resolve a flat budget: base, overridden by the genre preset, for one device tier."""
    data = load_json(path or DEFAULT_BUDGETS)
    base = data.get("base", {})
    preset = data.get("genres", {}).get(genre or "", {}) if genre else {}
    if genre and not preset:
        raise SystemExit(f"unknown genre '{genre}'. Available: {', '.join(sorted(data.get('genres', {})))}")

    def merged(*keys: str) -> dict:
        out: dict = {}
        for source in (base, preset):
            node = source
            for k in keys:
                node = node.get(k, {}) if isinstance(node, dict) else {}
            if isinstance(node, dict):
                out.update(node)
        return out

    tier = tier or "desktop"
    client = merged("client", "shared")
    client.update(merged("client", tier))
    return {
        "genre": genre or "base",
        "tier": tier,
        "client": client,
        "server": merged("server"),
        "regression": {**base.get("regression", {}), **preset.get("regression", {})},
        "subsystems": merged("subsystems"),
        "notes": preset.get("notes") or base.get("notes"),
        "source": str(path or DEFAULT_BUDGETS),
    }


def check_budget(metrics: dict, limits: dict) -> list[dict]:
    """Compare {metric: value} with {metric: {max|min: x}}."""
    results = []
    for name, limit in limits.items():
        if name not in metrics or metrics[name] is None or not isinstance(limit, dict):
            continue
        value = metrics[name]
        ok = True
        bound = ""
        if "max" in limit:
            ok = value <= limit["max"]
            bound = f"<= {fmt(limit['max'])}"
        if "min" in limit:
            ok = ok and value >= limit["min"]
            bound = f">= {fmt(limit['min'])}"
        results.append({"metric": name, "value": value, "limit": bound, "pass": ok})
    return results


# Minimal JSON-Schema subset validator (type, required, properties, items,
# enum, minimum, additionalProperties=false) so schemas can be checked without
# installing jsonschema.
_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
    "null": type(None),
}


def validate(instance, schema: dict, path: str = "$") -> list[str]:
    errors: list[str] = []
    types = schema.get("type")
    if types:
        allowed = types if isinstance(types, list) else [types]
        ok = False
        for t in allowed:
            py = _TYPES[t]
            if isinstance(instance, py) and not (t in ("number", "integer") and isinstance(instance, bool)):
                ok = True
        if not ok:
            return [f"{path}: expected {'/'.join(allowed)}, got {type(instance).__name__}"]
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in {schema['enum']}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool) and "minimum" in schema:
        if instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required '{key}'")
        props = schema.get("properties", {})
        for key, value in instance.items():
            if key in props:
                errors.extend(validate(value, props[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property '{key}'")
            elif isinstance(schema.get("additionalProperties"), dict):
                errors.extend(validate(value, schema["additionalProperties"], f"{path}.{key}"))
    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
    return errors


def validate_file(data, schema_name: str) -> list[str]:
    return validate(data, load_json(SCHEMA_DIR / schema_name))
