# cfgkit

Loading and checking the JSON config files of our services.

```python
from cfgkit import load, resolve

cfg = load("examples/worker.json")
resolve(cfg, "/retry/attempts")     # 3
```

- `load(path)` / `loads(text)` parse JSON strictly: duplicate keys and `NaN`/`Infinity` are
  errors. Every problem is raised as `cfgkit.ConfigError`.
- `cfgkit.pointer`: JSON Pointer helpers (`escape`, `to_pointer`, `parse_pointer`,
  `resolve`). We use pointers (`/retry/attempts`, `/tags/0`) to say where in a config a
  problem is.

Each service ships a JSON Schema for its config (see `examples/worker.schema.json`), but
nothing checks configs against it yet.

Run the tests with `python -m pytest tests`.
