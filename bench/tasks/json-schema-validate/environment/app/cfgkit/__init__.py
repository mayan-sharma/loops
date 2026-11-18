"""cfgkit: loading and checking the JSON config files of our services."""

from .errors import ConfigError
from .loader import load, loads
from .pointer import escape, parse_pointer, resolve, to_pointer

__all__ = ["ConfigError", "escape", "load", "loads", "parse_pointer", "resolve", "to_pointer"]
