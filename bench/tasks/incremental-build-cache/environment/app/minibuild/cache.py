"""The build cache, ``.buildcache.json`` in the project directory:

    {"version": 1, "keys": {"out/all.txt": "<hex key>", ...}}

A missing, unreadable or unrecognised cache file is treated as empty (everything builds).
"""

import json
import os

VERSION = 1


class BuildCache:
    def __init__(self, path, keys=None):
        self.path = path
        self.keys = dict(keys or {})

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls(path)
        if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("keys"), dict):
            return cls(path)
        return cls(path, data["keys"])

    def get(self, target):
        return self.keys.get(target)

    def set(self, target, key):
        self.keys[target] = key

    def discard(self, target):
        self.keys.pop(target, None)

    def save(self):
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({"version": VERSION, "keys": self.keys}, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, self.path)
