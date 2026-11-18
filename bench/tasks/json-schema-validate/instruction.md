# Validate configs against their JSON Schema

Every service ships a JSON Schema for its config (e.g. `examples/worker.schema.json`), but
nothing checks configs against it, so typos like `"concurency": 8` are silently ignored. We
don't want a third-party dependency, so please add a small validator for the subset of JSON
Schema we use, in a new module `cfgkit/schema.py`:

```python
from cfgkit.schema import validate, ValidationError

errors = validate(instance, schema)   # list[ValidationError], [] when valid
```

`ValidationError` is a frozen dataclass with exactly two fields, `path: str` (a JSON Pointer to
the offending value, `""` for the root; tokens escaped as `cfgkit.pointer.escape` does, array
indices in decimal: `/servers/0/a~1b`) and `message: str`. Export `validate` and
`ValidationError` from `cfgkit` as well.

Also add an optional `schema` argument to `load(path, schema=None)` and
`loads(text, source="<string>", schema=None)`: when a schema is given and `validate` returns
errors, raise `ConfigError` with an `errors` attribute holding that list; the message must
start with `f"{source}: "` (for `load`, the source is the path as `str`), like the other
`ConfigError`s.

## Instances and types

Instances are parsed JSON: `None`, `bool`, `int`, `float`, `str`, `list`, `dict`. The **JSON type
name** of an instance is `null`, `boolean`, `integer` (an `int`), `number` (a `float`), `string`,
`array` or `object`. `bool` is never a number or integer.

`"type"` is a type name or a list of names. A value matches:

- `"integer"`: an `int` that is not a `bool`, or a `float` with an integral value (`1.0`);
- `"number"`: any `int` or `float` that is not a `bool`;
- the other names: values of that JSON type.

## Keywords

A schema is a `dict`. Unknown keywords are ignored. Keywords that only apply to one kind of
value are ignored for other values (e.g. `minimum` on a string, `required` on a list).

When `type` is present and the value matches none of the types, the only error for that schema
is `expected {types}, got {name}`, where `{types}` is the schema's type names joined with
`" or "` in schema order and `{name}` is the value's JSON type name, e.g.
`expected integer, got string`, `expected integer or null, got number` (for `1.5`). No other
keyword of that schema is checked then. Otherwise every keyword below is checked, in this
order:

| Keyword | Applies to | Fails when | Message |
|---|---|---|---|
| `enum` (list) | any | value is not equal to any item | `must be one of {json.dumps(enum)}` |
| `const` | any | value is not equal to it | `must be {json.dumps(const)}` |
| `minimum` | numbers | `value < minimum` | `must be >= {json.dumps(minimum)}` |
| `exclusiveMinimum` | numbers | `value <= limit` | `must be > {json.dumps(limit)}` |
| `maximum` | numbers | `value > maximum` | `must be <= {json.dumps(maximum)}` |
| `exclusiveMaximum` | numbers | `value >= limit` | `must be < {json.dumps(limit)}` |
| `minLength` | strings | `len(value) < n` | `length must be >= {n}` |
| `maxLength` | strings | `len(value) > n` | `length must be <= {n}` |
| `pattern` | strings | `re.search(pattern, value)` finds nothing | `does not match pattern '{pattern}'` |
| `required` (list) | objects | for each listed name missing from the value, in list order | `missing required property '{name}'` |
| `properties` (dict) | objects | validates each listed property present in the value, in the order of the schema's `properties`, against its subschema, at path `{path}/{escaped name}` | (the subschema's errors) |
| `additionalProperties` | objects | applies to the value's keys not listed in `properties`, in the value's key order: `false` gives one error per key, `true` (the default) allows them, a schema validates each of their values at `{path}/{escaped key}` | `unexpected property '{key}'` |
| `items` (one schema) | arrays | validates every element, in index order, at path `{path}/{index}` | (the subschema's errors) |

"Numbers" are `int`/`float` values that are not `bool`. `json.dumps` is used with its default
arguments. Errors from `enum`, `const`, the numeric and string keywords, `required` and
`additionalProperties: false` are reported at the path of the value being checked (for
`required` and `additionalProperties`, the object itself). `minLength`/`maxLength` count
characters (`len`).

Equality for `enum` and `const` follows JSON, not Python: booleans only equal booleans (`1` is not
`true`, `0` is not `false`), numbers compare by value (`1` equals `1.0`), strings and `null`
compare as usual, arrays are equal when they have the same length and equal elements in order,
and objects when they have the same keys with equal values.

## Error order

`validate` returns errors in the order the procedure above produces them: depth first, each
schema's keywords in table order, nested errors in place. Example:

```python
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
validate({"name": "", "tags": ["a", 3], "debug": True}, schema) == [
    ValidationError("", "missing required property 'port'"),
    ValidationError("/name", "length must be >= 1"),
    ValidationError("/tags/1", "expected string, got integer"),
    ValidationError("", "unexpected property 'debug'"),
]
```

`examples/worker.json` is valid against `examples/worker.schema.json`. Existing behaviour of
`load`/`loads` without a schema and of `cfgkit.pointer` must not change.
