# appconfig

Configuration loading for the worker service.

```python
from appconfig import load_config, get

config = load_config("config.json")       # env defaults to os.environ
get(config, "database.pool.size")          # -> 5
```

## Precedence

Lowest to highest:

1. `appconfig.defaults.DEFAULTS`
2. the JSON config file passed to `load_config` (optional)
3. environment variables

## Environment variables

Variables start with `APP_`. The rest of the name is lower-cased and split on `__` (double
underscore) to address nested keys:

| variable                   | key                  |
|----------------------------|----------------------|
| `APP_DEBUG`                | `debug`              |
| `APP_SERVER__PORT`         | `server.port`        |
| `APP_DATABASE__POOL__SIZE` | `database.pool.size` |

Values from the environment are converted to the type of the default for that key. Keys that
have no default are kept as strings. A value that cannot be converted raises `ConfigError`.

Run the tests with `python -m pytest tests`.
