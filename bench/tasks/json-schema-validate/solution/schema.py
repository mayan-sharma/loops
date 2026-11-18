"""Validation of config data against a subset of JSON Schema."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .pointer import escape


@dataclass(frozen=True)
class ValidationError:
    path: str
    message: str


def json_type(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    raise TypeError(f"not JSON data: {value!r}")


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _has_type(value, name: str) -> bool:
    if name == "integer":
        return (isinstance(value, int) and not isinstance(value, bool)) or (
            isinstance(value, float) and value.is_integer())
    if name == "number":
        return _is_number(value)
    return json_type(value) == name


def json_equal(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if _is_number(a) and _is_number(b):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(json_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(json_equal(a[k], b[k]) for k in a)
    if type(a) is not type(b):
        return False
    return a == b


def validate(instance, schema) -> list[ValidationError]:
    errors: list[ValidationError] = []
    _validate(instance, schema, "", errors)
    return errors


def _validate(value, schema: dict, path: str, errors: list[ValidationError]) -> None:
    def error(message: str, at: str = path) -> None:
        errors.append(ValidationError(at, message))

    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_has_type(value, t) for t in types):
            error(f"expected {' or '.join(types)}, got {json_type(value)}")
            return

    if "enum" in schema and not any(json_equal(value, v) for v in schema["enum"]):
        error(f"must be one of {json.dumps(schema['enum'])}")
    if "const" in schema and not json_equal(value, schema["const"]):
        error(f"must be {json.dumps(schema['const'])}")

    if _is_number(value):
        if "minimum" in schema and not value >= schema["minimum"]:
            error(f"must be >= {json.dumps(schema['minimum'])}")
        if "exclusiveMinimum" in schema and not value > schema["exclusiveMinimum"]:
            error(f"must be > {json.dumps(schema['exclusiveMinimum'])}")
        if "maximum" in schema and not value <= schema["maximum"]:
            error(f"must be <= {json.dumps(schema['maximum'])}")
        if "exclusiveMaximum" in schema and not value < schema["exclusiveMaximum"]:
            error(f"must be < {json.dumps(schema['exclusiveMaximum'])}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            error(f"length must be >= {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            error(f"length must be <= {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            error(f"does not match pattern '{schema['pattern']}'")

    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                error(f"missing required property '{name}'")
        properties = schema.get("properties", {})
        for name, subschema in properties.items():
            if name in value:
                _validate(value[name], subschema, f"{path}/{escape(name)}", errors)
        additional = schema.get("additionalProperties", True)
        if additional is not True:
            for name, item in value.items():
                if name in properties:
                    continue
                if additional is False:
                    error(f"unexpected property '{name}'")
                else:
                    _validate(item, additional, f"{path}/{escape(name)}", errors)

    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            _validate(item, schema["items"], f"{path}/{index}", errors)
