# minibuild

A tiny incremental build tool. A project directory holds `build.json` (rules: target,
inputs, command) and a plugin module (`rules.py` by default) whose functions are the
commands: `command(inputs: list[Path], output: Path)`. An input that is another rule's
target is a dependency and is built first. Results are cached in `.buildcache.json`, so
unchanged targets are skipped.

```
python -m minibuild --dir examples/site build [TARGET ...]
python -m minibuild --dir examples/site status [TARGET ...]
python -m minibuild --dir examples/site clean
```

Exit status: 0 ok, 1 build failed (missing input, failing command), 2 configuration error.

Tests: `python -m pytest`.
