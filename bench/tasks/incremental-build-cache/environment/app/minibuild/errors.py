"""Errors. The CLI maps ``ConfigError`` to exit status 2 and ``BuildError`` to 1."""


class MinibuildError(Exception):
    pass


class ConfigError(MinibuildError):
    """build.json or the plugin module is invalid, or the request names an unknown target."""


class BuildError(MinibuildError):
    """A build could not finish (missing input, failing command)."""
