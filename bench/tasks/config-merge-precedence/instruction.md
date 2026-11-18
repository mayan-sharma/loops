# Config loading: nested file keys wipe defaults, and `APP_DEBUG=false` enables debug

We hit two problems with `appconfig.load_config` while rolling out the new worker deployment.

**1. Setting one nested key drops the rest of that section.**

`config.json`:

```json
{"database": {"url": "postgresql://db/prod"}}
```

```python
>>> cfg = load_config("config.json", env={})
>>> cfg["database"]
{'url': 'postgresql://db/prod'}
```

`database.echo` and the whole `database.pool` section are gone, so later code fails with `KeyError`.
Expected: `{'url': 'postgresql://db/prod', 'echo': False, 'pool': {'size': 5, 'timeout': 10.0, 'recycle': True}}`.
The same happens with environment variables: `APP_SERVER__PORT=9000` leaves `server` with only
`port`. Nested sections must be merged key by key, at any depth, through all three layers
(defaults < file < environment), so a layer only replaces the keys it actually sets. Loading must
not modify `appconfig.DEFAULTS` (loading twice with different inputs must not leak values between
calls).

**2. Boolean environment variables are always true.**

`APP_DEBUG=false` (or `0`, or `no`) turns debug **on**. Environment values are supposed to be
converted to the type of the default for that key, and for booleans that conversion is wrong.
Booleans should accept, case-insensitively and ignoring surrounding whitespace, `1`, `true`, `yes`,
`on` for `True` and `0`, `false`, `no`, `off` for `False`. Anything else (e.g. `APP_DEBUG=maybe`)
must raise `ConfigError` with the variable name in the message, as already happens for a bad integer.
The other conversions (int, float, string, keys without a default staying strings) are fine and
should keep working as documented in the README.
