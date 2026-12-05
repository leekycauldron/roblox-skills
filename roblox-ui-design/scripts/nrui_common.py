"""Shared helpers for the Python tools: colour maths, a small JSON-Schema
validator (stdlib only) and JSON loading."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
HEX = re.compile(r"^#?([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})$")


def load_json(path: str | Path) -> Any:
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def parse_color(value: Any) -> tuple[float, float, float]:
    """'#RRGGBB' or [r, g, b] (0-255) -> (r, g, b) floats."""
    if isinstance(value, str):
        m = HEX.match(value.strip())
        if not m:
            raise ValueError(f"not a hex colour: {value!r}")
        return tuple(float(int(g, 16)) for g in m.groups())  # type: ignore[return-value]
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return (float(value[0]), float(value[1]), float(value[2]))
    raise ValueError(f"not a colour: {value!r}")


def to_hex(c) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in c[:3])


def _channel(v: float) -> float:
    v = v / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(c) -> float:
    """WCAG 2.x relative luminance of an sRGB colour (0-255 channels)."""
    return 0.2126 * _channel(c[0]) + 0.7152 * _channel(c[1]) + 0.0722 * _channel(c[2])


def contrast_ratio(a, b) -> float:
    la, lb = luminance(a), luminance(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def blend(top, bottom, alpha: float):
    return tuple(top[i] * alpha + bottom[i] * (1 - alpha) for i in range(3))


def required_ratio(size_px: float, bold: bool = False, normal: float = 4.5, large: float = 3.0) -> float:
    """WCAG 1.4.3: large text is >= 18pt (24px) or >= 14pt bold (~19px)."""
    return large if (size_px >= 24 or (bold and size_px >= 19)) else normal


def get_path(data: Any, path: str, default: Any = None) -> Any:
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


# --------------------------------------------------------------------------- schema

_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
}


def validate(instance: Any, schema: dict, root: dict | None = None, path: str = "$") -> list[str]:
    """Validate against the subset of JSON Schema the skill's schemas use:
    type, required, properties, additionalProperties, items, enum, pattern,
    minimum, maximum, minItems, maxItems, $ref (local)."""
    root = root or schema
    errors: list[str] = []
    if "$ref" in schema:
        ref = schema["$ref"]
        target: Any = root
        for part in ref.lstrip("#/").split("/"):
            target = target[part]
        return validate(instance, target, root, path)
    t = schema.get("type")
    if t:
        types = t if isinstance(t, list) else [t]
        ok = False
        for name in types:
            if name == "null" and instance is None:
                ok = True
            py = _TYPES.get(name)
            if py and isinstance(instance, py) and not (name in ("number", "integer") and isinstance(instance, bool)):
                ok = True
        if not ok:
            return [f"{path}: expected {t}, got {type(instance).__name__}"]
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} is not one of {schema['enum']}")
    if isinstance(instance, str) and "pattern" in schema and not re.search(schema["pattern"], instance):
        errors.append(f"{path}: {instance!r} does not match {schema['pattern']}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required '{key}'")
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for key, value in instance.items():
            if key in props:
                errors += validate(value, props[key], root, f"{path}.{key}")
            elif isinstance(extra, dict):
                errors += validate(value, extra, root, f"{path}.{key}")
            elif extra is False:
                errors.append(f"{path}: unexpected property '{key}'")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if isinstance(schema.get("items"), dict):
            for i, item in enumerate(instance):
                errors += validate(item, schema["items"], root, f"{path}[{i}]")
    return errors


def validate_file(instance_path: str | Path, schema_name: str) -> list[str]:
    schema = load_json(ROOT / "schemas" / schema_name)
    return validate(load_json(instance_path), schema)
