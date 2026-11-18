"""Service settings built from a parsed config file."""

from dataclasses import dataclass

from .duration import parse_duration
from .values import parse_bool, parse_size


class ConfigError(ValueError):
    """An invalid config file; the message starts with the offending key."""


def _seconds(key: str, value) -> int:
    if isinstance(value, str):
        try:
            return parse_duration(value)
        except ValueError as exc:
            raise ConfigError(f"{key}: {exc}") from None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{key}: expected a number of seconds")
    if value < 0:
        raise ConfigError(f"{key}: must not be negative")
    return value


def _bytes(key: str, value) -> int:
    if isinstance(value, str):
        try:
            return parse_size(value)
        except ValueError as exc:
            raise ConfigError(f"{key}: {exc}") from None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"{key}: expected a size")
    return value


def _flag(key: str, value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        try:
            return parse_bool(value)
        except ValueError as exc:
            raise ConfigError(f"{key}: {exc}") from None
    raise ConfigError(f"{key}: expected a boolean")


_FIELDS = {
    "request_timeout": _seconds,
    "retry_delay": _seconds,
    "max_upload": _bytes,
    "debug": _flag,
}


@dataclass(frozen=True)
class Settings:
    request_timeout: int = 30
    retry_delay: int = 5
    max_upload: int = 10 * 1024**2
    debug: bool = False

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        values = {}
        for key, value in data.items():
            if key not in _FIELDS:
                raise ConfigError(f"{key}: unknown setting")
            values[key] = _FIELDS[key](key, value)
        return cls(**values)
