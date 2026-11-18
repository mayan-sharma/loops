# knobs

Parsing helpers for the human-friendly values in our service config files, plus the
`Settings` object built from them.

```python
from knobs import Settings, format_size, parse_bool, parse_size

parse_bool("yes")        # True
parse_size("10M")        # 10485760
format_size(1536)        # '1.5K'

Settings.from_dict({"max_upload": "25M", "debug": "on", "request_timeout": 10})
```

## Values

- `parse_bool(text)`: `true/yes/on/1` and `false/no/off/0`, case-insensitive, surrounding
  whitespace ignored. Anything else raises `ValueError("invalid boolean: '...'")`.
- `parse_size(text)`: a whole number followed by an optional unit `B`, `K`, `M` or `G`
  (powers of 1024), e.g. `"512"`, `"64K"`, `"10M"`. Raises `ValueError` with the messages
  `empty size`, `negative sizes are not supported` or `invalid size: '...'`.
- `format_size(n)`: the inverse for display, using the largest unit that keeps the value at
  least 1, with at most one decimal (`1536 -> "1.5K"`, `512 -> "512B"`).

## Settings

`Settings.from_dict(data)` builds settings from a parsed config file. Unknown keys and invalid
values raise `ConfigError` with a message starting with the key name, e.g.
`max_upload: invalid size: '10Q'`.

| key | type | default |
|---|---|---|
| `request_timeout` | seconds, `int` | `30` |
| `retry_delay` | seconds, `int` | `5` |
| `max_upload` | bytes, `int` or size string | `10M` |
| `debug` | `bool` or boolean string | `False` |

## Development

Run the tests with `python -m pytest tests`.
