"""Read-only access to the JSON files in the data directory."""

import json

from ..errors import DataError


class JsonStore:
    def __init__(self, data_dir):
        self.data_dir = data_dir

    def load(self, name, default=None):
        """Parsed contents of ``<data_dir>/<name>``; ``default`` if the file is missing
        (or DataError when no default is given)."""
        path = self.data_dir / name
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            if default is not None:
                return default
            raise DataError(f"missing data file {path}") from None
        try:
            return json.loads(text)
        except ValueError as exc:
            raise DataError(f"cannot parse {path}: {exc}") from None

    def load_list(self, name, key=None):
        data = self.load(name, default=[])
        if isinstance(data, dict) and key:
            data = data.get(key, [])
        if not isinstance(data, list):
            raise DataError(f"{name} must contain a list")
        return data
