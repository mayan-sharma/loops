class ConfigError(Exception):
    """A config file could not be read or is not valid."""

    def __init__(self, message: str, errors=None):
        super().__init__(message)
        self.errors = list(errors or [])
