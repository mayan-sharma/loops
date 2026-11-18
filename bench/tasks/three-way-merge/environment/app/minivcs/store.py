"""A content-addressed blob store on disk (objects/ab/cdef..., like git)."""

from __future__ import annotations

import hashlib
from pathlib import Path


def blob_id(text: str) -> str:
    """The id a text is stored under: the SHA-1 of its UTF-8 bytes, in hex."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


class BlobStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def _path(self, oid: str) -> Path:
        if len(oid) != 40 or any(c not in "0123456789abcdef" for c in oid):
            raise ValueError(f"not a blob id: {oid!r}")
        return self.root / "objects" / oid[:2] / oid[2:]

    def put(self, text: str) -> str:
        oid = blob_id(text)
        path = self._path(oid)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
        return oid

    def get(self, oid: str) -> str:
        path = self._path(oid)
        try:
            return path.read_bytes().decode("utf-8")
        except FileNotFoundError:
            raise KeyError(oid) from None

    def __contains__(self, oid: str) -> bool:
        try:
            return self._path(oid).exists()
        except ValueError:
            return False

    def ids(self) -> list[str]:
        """Every stored id, sorted."""
        objects = self.root / "objects"
        if not objects.is_dir():
            return []
        return sorted(p.parent.name + p.name for p in objects.glob("??/*") if p.is_file())
