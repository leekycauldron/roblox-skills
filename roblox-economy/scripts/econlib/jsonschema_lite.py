"""A small JSON Schema validator (subset of draft 2020-12), standard library only.

Supported keywords: type, enum, const, required, properties, additionalProperties
(boolean or schema), items, minItems, maxItems, minimum, maximum, exclusiveMinimum,
minLength, pattern, anyOf, oneOf, $ref (local '#/$defs/...'), description/title
(ignored). The bundled schemas only use these, so a full validator agrees with it.
"""
from __future__ import annotations

import re

_TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool, "null": type(None),
}


def _is_type(value, t):
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "integer":
        return (isinstance(value, int) and not isinstance(value, bool)) or (isinstance(value, float) and value.is_integer())
    return isinstance(value, _TYPES[t])


def _resolve(schema, root):
    seen = 0
    while isinstance(schema, dict) and "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/"):
            raise ValueError("only local $ref supported, got %r" % ref)
        node = root
        for part in ref[2:].split("/"):
            node = node[part]
        schema = node
        seen += 1
        if seen > 50:
            raise ValueError("circular $ref")
    return schema


def validate(instance, schema, root=None, path="$"):
    """Return a list of error strings (empty when valid)."""
    root = schema if root is None else root
    schema = _resolve(schema, root)
    errors = []
    if schema is True or schema == {}:
        return errors
    if schema is False:
        return ["%s: not allowed" % path]

    t = schema.get("type")
    if t is not None:
        types = t if isinstance(t, list) else [t]
        if not any(_is_type(instance, x) for x in types):
            errors.append("%s: expected %s, got %s" % (path, " or ".join(types), type(instance).__name__))
            return errors
    if "const" in schema and instance != schema["const"]:
        errors.append("%s: must equal %r" % (path, schema["const"]))
    if "enum" in schema and instance not in schema["enum"]:
        errors.append("%s: %r is not one of %s" % (path, instance, ", ".join(map(repr, schema["enum"]))))

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append("%s: %r is below the minimum %r" % (path, instance, schema["minimum"]))
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append("%s: %r is above the maximum %r" % (path, instance, schema["maximum"]))
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            errors.append("%s: %r must be greater than %r" % (path, instance, schema["exclusiveMinimum"]))

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append("%s: string is shorter than %d" % (path, schema["minLength"]))
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append("%s: %r does not match pattern %s" % (path, instance, schema["pattern"]))

    if isinstance(instance, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in instance:
                errors.append("%s: missing required property '%s'" % (path, key))
        addl = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if key in props:
                errors.extend(validate(val, props[key], root, "%s.%s" % (path, key)))
            elif addl is False:
                errors.append("%s: unknown property '%s'" % (path, key))
            elif isinstance(addl, dict):
                errors.extend(validate(val, addl, root, "%s.%s" % (path, key)))

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append("%s: needs at least %d items" % (path, schema["minItems"]))
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append("%s: allows at most %d items" % (path, schema["maxItems"]))
        if "items" in schema:
            for i, val in enumerate(instance):
                errors.extend(validate(val, schema["items"], root, "%s[%d]" % (path, i)))

    for key in ("anyOf", "oneOf"):
        if key in schema:
            results = [validate(instance, sub, root, path) for sub in schema[key]]
            ok = sum(1 for r in results if not r)
            if ok == 0:
                best = min(results, key=len)
                errors.append("%s: matches none of the allowed forms (closest: %s)" % (path, "; ".join(best[:3])))
            elif key == "oneOf" and ok > 1:
                errors.append("%s: matches more than one of the exclusive forms" % path)
    return errors
