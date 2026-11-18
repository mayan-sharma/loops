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


def check_sources(project, order):
    """Raise ``BuildError`` for the first missing source input (build order, input order)."""
    for name in order:
        rule = project.rules[name]
        for dep in rule.inputs:
            if not project.is_target(dep) and not project.path(dep).is_file():
                raise BuildError(f"missing input {dep} for {rule.target}")


def cache_key(project, rule):
    """The key under which ``rule``'s last successful build is remembered.

    Covers the command name and, in order, every input's path and current content --
    for inputs that are targets, the content of that target's output file as it is on
    disk right now (so compute it only after the dependency is up to date).
    """
    h = hashlib.sha256()
    h.update(f"command\0{rule.command}\n".encode("utf-8"))
    for name in rule.inputs:
        digest = file_digest(project.path(name))
        if digest is None and not project.is_target(name):
            raise BuildError(f"missing input {name} for {rule.target}")
        h.update(f"input\0{name}\0{digest or '-'}\n".encode("utf-8"))
    return h.hexdigest()
