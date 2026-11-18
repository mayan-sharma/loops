import dataclasses
import json
from pathlib import Path

import pytest


def errs(instance, schema):
    from cfgkit.schema import validate

    return [(e.path, e.message) for e in validate(instance, schema)]


def test_hidden_exports_and_dataclass():
    import cfgkit
    from cfgkit import schema

    assert cfgkit.validate is schema.validate
    assert cfgkit.ValidationError is schema.ValidationError
    assert [f.name for f in dataclasses.fields(schema.ValidationError)] == ["path", "message"]
    err = schema.ValidationError("/a", "boom")
    assert err == schema.ValidationError(path="/a", message="boom")
    with pytest.raises(dataclasses.FrozenInstanceError):
        err.path = "/b"


def test_hidden_issue_example():
    from cfgkit.schema import ValidationError, validate

    schema = {
        "type": "object",
        "required": ["name", "port"],
        "properties": {
            "name": {"type": "string", "minLength": 1},
            "port": {"type": "integer", "minimum": 1, "maximum": 65535},
            "tags": {"type": "array", "items": {"type": "string"}},
        },
        "additionalProperties": False,
    }
    assert validate({"name": "", "tags": ["a", 3], "debug": True}, schema) == [
        ValidationError("", "missing required property 'port'"),
        ValidationError("/name", "length must be >= 1"),
        ValidationError("/tags/1", "expected string, got integer"),
        ValidationError("", "unexpected property 'debug'"),
    ]


def test_hidden_valid_returns_empty_list():
    from cfgkit.schema import validate

    assert validate({"a": 1}, {"type": "object"}) == []
    assert validate("anything", {}) == []


# --- type

@pytest.mark.parametrize("value, name", [
    (None, "null"), (True, "boolean"), (False, "boolean"), (0, "integer"), (5, "integer"),
    (1.0, "integer"), (-3.0, "integer"), (1.5, "number"), (2, "number"), (2.5, "number"),
    ("x", "string"), ([], "array"), ({}, "object"),
])
def test_hidden_type_matches(value, name):
    assert errs(value, {"type": name}) == []


@pytest.mark.parametrize("value, name, actual", [
    (True, "integer", "boolean"), (False, "number", "boolean"), (1.5, "integer", "number"),
    ("1", "integer", "string"), (None, "string", "null"), (0, "boolean", "integer"),
    ([1], "object", "array"), ({}, "array", "object"), (1.0, "string", "number"),
    (1, "null", "integer"),
])
def test_hidden_type_mismatch(value, name, actual):
    assert errs(value, {"type": name}) == [("", f"expected {name}, got {actual}")]


def test_hidden_type_list():
    schema = {"type": ["integer", "null"]}
    assert errs(None, schema) == []
    assert errs(3, schema) == []
    assert errs(1.5, schema) == [("", "expected integer or null, got number")]
    assert errs("x", {"type": ["string", "array", "object"]}) == []
    assert errs(True, {"type": ["string", "array", "object"]}) == [
        ("", "expected string or array or object, got boolean")]


def test_hidden_type_failure_stops_other_keywords():
    schema = {"type": "string", "enum": ["a"], "minimum": 3, "required": ["x"]}
    assert errs(5, schema) == [("", "expected string, got integer")]


# --- enum / const

def test_hidden_enum():
    schema = {"enum": ["default", "high", "low"]}
    assert errs("high", schema) == []
    assert errs("urgent", schema) == [("", 'must be one of ["default", "high", "low"]')]


def test_hidden_enum_mixed_values_formatting():
    schema = {"enum": [1, "a", None, True, [1, 2], {"k": 2.5}]}
    assert errs(2, schema) == [
        ("", 'must be one of [1, "a", null, true, [1, 2], {"k": 2.5}]')]


@pytest.mark.parametrize("value, options, ok", [
    (1, [True], False), (True, [1], False), (0, [False], False), (False, [0], False),
    (1.0, [1], True), (1, [1.0], True), (True, [True], True), (None, [None], True),
    (None, [0, "", False], False), ([1, 2], [[1, 2]], True), ([1], [[True]], False),
    ([1, 2], [[2, 1]], False), ({"a": 1, "b": [1.0]}, [{"b": [1], "a": 1}], True),
    ({"a": 1}, [{"a": 1, "b": 2}], False), ({"a": True}, [{"a": 1}], False),
    ("1", [1], False),
])
def test_hidden_enum_json_equality(value, options, ok):
    result = errs(value, {"enum": options})
    assert (result == []) is ok


def test_hidden_const():
    assert errs("v1", {"const": "v1"}) == []
    assert errs("v2", {"const": "v1"}) == [("", 'must be "v1"')]
    assert errs(1, {"const": True}) == [("", "must be true")]
    assert errs(True, {"const": 1}) == [("", "must be 1")]
    assert errs(2.0, {"const": 2}) == []
    assert errs({"a": 1}, {"const": {"a": 2}}) == [("", 'must be {"a": 2}')]


def test_hidden_enum_and_const_both_reported():
    assert errs(3, {"enum": [1, 2], "const": 1}) == [
        ("", "must be one of [1, 2]"), ("", "must be 1")]


# --- numbers

def test_hidden_minimum_maximum():
    schema = {"minimum": 1, "maximum": 10}
    assert errs(1, schema) == []
    assert errs(10, schema) == []
    assert errs(0, schema) == [("", "must be >= 1")]
    assert errs(10.5, schema) == [("", "must be <= 10")]


def test_hidden_exclusive_limits():
    schema = {"exclusiveMinimum": 0, "exclusiveMaximum": 2.5}
    assert errs(1, schema) == []
    assert errs(0, schema) == [("", "must be > 0")]
    assert errs(2.5, schema) == [("", "must be < 2.5")]
    assert errs(-1, schema) == [("", "must be > 0")]


def test_hidden_all_numeric_errors_in_order():
    schema = {"maximum": -5, "exclusiveMaximum": -5, "minimum": 10, "exclusiveMinimum": 10}
    assert errs(0, schema) == [
        ("", "must be >= 10"), ("", "must be > 10"), ("", "must be <= -5"), ("", "must be < -5")]


def test_hidden_float_limits_formatting():
    assert errs(0.1, {"minimum": 0.25}) == [("", "must be >= 0.25")]


def test_hidden_numeric_keywords_ignore_non_numbers():
    schema = {"minimum": 5, "maximum": 1, "exclusiveMinimum": 5}
    for value in [True, False, "3", None, [0], {"a": 0}]:
        assert errs(value, schema) == []


# --- strings

def test_hidden_lengths():
    schema = {"minLength": 2, "maxLength": 4}
    assert errs("ab", schema) == []
    assert errs("abcd", schema) == []
    assert errs("a", schema) == [("", "length must be >= 2")]
    assert errs("abcde", schema) == [("", "length must be <= 4")]
    assert errs("crème", {"maxLength": 5}) == []


def test_hidden_pattern_uses_search():
    assert errs("abc123", {"pattern": "[0-9]+"}) == []
    assert errs("abc", {"pattern": "[0-9]+"}) == [("", "does not match pattern '[0-9]+'")]
    assert errs("Thumb nailer", {"pattern": "^[a-z][a-z0-9-]*$"}) == [
        ("", "does not match pattern '^[a-z][a-z0-9-]*$'")]
    assert errs("v12", {"pattern": "\\d"}) == []
    assert errs("vx", {"pattern": "\\d"}) == [("", "does not match pattern '\\d'")]


def test_hidden_string_errors_in_order():
    schema = {"pattern": "^x", "maxLength": 1, "minLength": 5}
    assert errs("abc", schema) == [
        ("", "length must be >= 5"), ("", "length must be <= 1"),
        ("", "does not match pattern '^x'")]


def test_hidden_string_keywords_ignore_non_strings():
    schema = {"minLength": 3, "pattern": "^a$"}
    for value in [1, None, ["a"], {"a": 1}, True]:
        assert errs(value, schema) == []


# --- objects

def test_hidden_required_in_list_order():
    schema = {"required": ["b", "a", "c"]}
    assert errs({"a": 1}, schema) == [
        ("", "missing required property 'b'"), ("", "missing required property 'c'")]
    assert errs({"a": None, "b": None, "c": None}, schema) == []


def test_hidden_properties_in_schema_order():
    schema = {"properties": {"z": {"type": "string"}, "a": {"type": "string"}}}
    assert errs({"a": 1, "z": 2}, schema) == [
        ("/z", "expected string, got integer"), ("/a", "expected string, got integer")]
    assert errs({}, schema) == []


def test_hidden_additional_properties_false_in_instance_order():
    schema = {"properties": {"a": {}}, "additionalProperties": False}
    assert errs({"y": 1, "a": 1, "x": 2}, schema) == [
        ("", "unexpected property 'y'"), ("", "unexpected property 'x'")]


def test_hidden_additional_properties_true_and_default():
    assert errs({"x": 1}, {"properties": {}, "additionalProperties": True}) == []
    assert errs({"x": 1}, {"properties": {"a": {"type": "string"}}}) == []


def test_hidden_additional_properties_schema():
    schema = {"properties": {"name": {"type": "string"}},
              "additionalProperties": {"type": "integer", "minimum": 0}}
    assert errs({"name": "x", "a": 1, "b": -1, "c": "no"}, schema) == [
        ("/b", "must be >= 0"), ("/c", "expected integer, got string")]


def test_hidden_object_keyword_order():
    schema = {
        "additionalProperties": False,
        "properties": {"a": {"type": "integer"}},
        "required": ["b"],
    }
    assert errs({"x": 1, "a": "s"}, schema) == [
        ("", "missing required property 'b'"),
        ("/a", "expected integer, got string"),
        ("", "unexpected property 'x'"),
    ]


def test_hidden_object_keywords_ignore_non_objects():
    schema = {"required": ["a"], "properties": {"a": {"type": "string"}},
              "additionalProperties": False}
    for value in [[1], "a", 1, None]:
        assert errs(value, schema) == []


def test_hidden_pointer_escaping():
    schema = {"properties": {"a/b": {"type": "string"}, "m~n": {"type": "string"},
                             "": {"type": "string"}},
              "additionalProperties": {"type": "string"}}
    assert errs({"a/b": 1, "m~n": 2, "": 3, "x/~y": 4}, schema) == [
        ("/a~1b", "expected string, got integer"),
        ("/m~0n", "expected string, got integer"),
        ("/", "expected string, got integer"),
        ("/x~1~0y", "expected string, got integer"),
    ]


def test_hidden_additional_false_message_uses_raw_key():
    assert errs({"a/b": 1}, {"additionalProperties": False}) == [
        ("", "unexpected property 'a/b'")]


# --- arrays

def test_hidden_items():
    schema = {"items": {"type": "integer", "maximum": 3}}
    assert errs([1, 2, 3], schema) == []
    assert errs([], schema) == []
    assert errs([1, "x", 9, 2.0, 4.0], schema) == [
        ("/1", "expected integer, got string"), ("/2", "must be <= 3"), ("/4", "must be <= 3")]


def test_hidden_items_ignore_non_arrays():
    assert errs({"0": "x"}, {"items": {"type": "integer"}}) == []
    assert errs("abc", {"items": {"type": "integer"}}) == []


def test_hidden_nested_paths_depth_first():
    schema = {
        "type": "object",
        "properties": {
            "servers": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["host"],
                    "properties": {
                        "host": {"type": "string", "minLength": 1},
                        "ports": {"type": "array", "items": {"type": "integer"}},
                    },
                    "additionalProperties": False,
                },
            },
            "mode": {"enum": ["a", "b"]},
        },
    }
    instance = {
        "mode": "c",
        "servers": [
            {"host": "", "ports": [80, "443"]},
            {"ports": [1.5], "tls": True},
            "nope",
        ],
    }
    assert errs(instance, schema) == [
        ("/servers/0/host", "length must be >= 1"),
        ("/servers/0/ports/1", "expected integer, got string"),
        ("/servers/1", "missing required property 'host'"),
        ("/servers/1/ports/0", "expected integer, got number"),
        ("/servers/1", "unexpected property 'tls'"),
        ("/servers/2", "expected object, got string"),
        ("/mode", 'must be one of ["a", "b"]'),
    ]


# --- example files and load/loads integration

def example(name):
    return Path.cwd() / "examples" / name


def test_hidden_example_config_is_valid():
    from cfgkit import load
    from cfgkit.schema import validate

    schema = json.loads(example("worker.schema.json").read_text(encoding="utf-8"))
    assert validate(load(example("worker.json")), schema) == []


def test_hidden_example_schema_bad_config():
    schema = json.loads(example("worker.schema.json").read_text(encoding="utf-8"))
    bad = {"name": "Thumb nailer", "queue": "urgent", "concurrency": 0, "timeout": 0,
           "retry": {"attempts": -1, "delay": 5}, "tags": ["", 7], "owner": "x"}
    assert errs(bad, schema) == [
        ("/name", "does not match pattern '^[a-z][a-z0-9-]*$'"),
        ("/queue", 'must be one of ["default", "high", "low"]'),
        ("/concurrency", "must be >= 1"),
        ("/timeout", "must be > 0"),
        ("/retry/attempts", "must be >= 0"),
        ("/retry", "unexpected property 'delay'"),
        ("/tags/0", "length must be >= 1"),
        ("/tags/1", "expected string, got integer"),
        ("", "unexpected property 'owner'"),
    ]


SCHEMA = {"type": "object", "required": ["name"],
          "properties": {"port": {"type": "integer"}}}


def test_hidden_loads_with_schema_ok():
    from cfgkit import loads

    assert loads('{"name": "x", "port": 80}', schema=SCHEMA) == {"name": "x", "port": 80}


def test_hidden_loads_with_schema_errors():
    from cfgkit import ConfigError, loads
    from cfgkit.schema import ValidationError

    with pytest.raises(ConfigError) as info:
        loads('{"port": "80"}', source="app.json", schema=SCHEMA)
    assert str(info.value).startswith("app.json: ")
    assert info.value.errors == [
        ValidationError("", "missing required property 'name'"),
        ValidationError("/port", "expected integer, got string"),
    ]


def test_hidden_load_with_schema(tmp_path):
    from cfgkit import ConfigError, load
    from cfgkit.schema import ValidationError

    path = tmp_path / "svc.json"
    path.write_text('{"name": "svc", "port": 1.5}', encoding="utf-8")
    with pytest.raises(ConfigError) as info:
        load(path, schema=SCHEMA)
    assert str(info.value).startswith(f"{path}: ")
    assert info.value.errors == [ValidationError("/port", "expected integer, got number")]
    path.write_text('{"name": "svc", "port": 8080}', encoding="utf-8")
    assert load(path, schema=SCHEMA)["port"] == 8080
    assert load(path) == {"name": "svc", "port": 8080}
