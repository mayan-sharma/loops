"""Loads the project's plugin module, which defines the build commands.

A command is a plain function ``command(inputs, output)``: ``inputs`` is a list of
``pathlib.Path`` (in the order the rule lists them) and ``output`` the ``Path`` it must
write. The module is read fresh on every run (no bytecode caching), so edits to it are
always picked up.
"""

import types
from pathlib import Path

from .errors import ConfigError


def load_plugin(path):
    """Return ``{name: function}`` for the public callables defined in ``path``."""
    path = Path(path)
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        raise ConfigError(f"cannot read plugin {path.name}") from None
    module = types.ModuleType(f"minibuild_plugin_{path.stem}")
    module.__file__ = str(path)
    try:
        exec(compile(source, str(path), "exec"), module.__dict__)
    except Exception as exc:  # noqa: BLE001 - any error in user code is a config error
        raise ConfigError(f"plugin {path.name} failed to load: {exc}") from None
    return {
        name: value
        for name, value in vars(module).items()
        if callable(value) and not name.startswith("_") and getattr(value, "__module__", None) == module.__name__
    }
