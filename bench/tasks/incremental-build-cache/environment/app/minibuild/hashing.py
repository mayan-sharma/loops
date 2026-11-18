"""Content hashes and cache keys."""

import hashlib

from .errors import BuildError


def file_digest(path):
    """sha256 hex digest of a file's bytes, or None if it does not exist."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
    except FileNotFoundError:
        return None
    return h.hexdigest()


def cache_key(project, rule):
    """The key under which ``rule``'s last successful build is remembered."""
    h = hashlib.sha256()
    for name in rule.inputs:
        if project.is_target(name):
            # Generated inputs are covered by their own rule's key.
            continue
        digest = file_digest(project.path(name))
        if digest is None:
            raise BuildError(f"missing input {name} for {rule.target}")
        h.update(f"{name}\0{digest}\n".encode("utf-8"))
    return h.hexdigest()
