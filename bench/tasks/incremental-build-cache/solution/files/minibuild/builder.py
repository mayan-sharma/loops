"""Incremental builds: run a rule's command only when its cache key changed."""

from .cache import BuildCache
from .errors import BuildError
from .graph import build_order
from .hashing import cache_key, check_sources


def plan(project, requested=None):
    """``[(target, key), ...]`` in build order, keys from the files as they are now.

    Checks that all source inputs exist, so a missing file is reported before any
    command has run. (``build`` recomputes each key once the target's dependencies are
    up to date.)
    """
    order = build_order(project, requested)
    check_sources(project, order)
    return [(name, cache_key(project, project.rules[name])) for name in order]


def _is_fresh(project, cache, name, key):
    return project.path(name).is_file() and cache.get(name) == key


def build(project, requested=None, log=print):
    """Bring ``requested`` (default: all targets) up to date.

    Logs ``build T`` before running a target's command and ``up-to-date T`` when it is
    skipped, then ``done: N built, M up-to-date``. Raises ``BuildError`` when a command
    fails; targets built before that keep their cache entries.
    """
    order = build_order(project, requested)
    check_sources(project, order)
    cache = BuildCache.load(project.cache_path)
    built = fresh = 0
    try:
        for name in order:
            rule = project.rules[name]
            # Dependencies are already up to date here, so their outputs are current.
            key = cache_key(project, rule)
            if _is_fresh(project, cache, name, key):
                log(f"up-to-date {name}")
                fresh += 1
                continue
            log(f"build {name}")
            cache.discard(name)
            _run(project, rule)
            cache.set(name, key)
            built += 1
    finally:
        cache.save()
    log(f"done: {built} built, {fresh} up-to-date")
    return built, fresh


def status(project, requested=None, log=print):
    """Log ``stale T`` or ``ok T`` per target (build order), then ``N stale, M ok``.

    A target is stale when its output is missing, its key differs from the cache, or
    any dependency target is stale.
    """
    cache = BuildCache.load(project.cache_path)
    stale_targets = set()
    ok = 0
    for name, key in plan(project, requested):
        deps_stale = any(dep in stale_targets for dep in project.rules[name].inputs)
        if not deps_stale and _is_fresh(project, cache, name, key):
            log(f"ok {name}")
            ok += 1
        else:
            log(f"stale {name}")
            stale_targets.add(name)
    log(f"{len(stale_targets)} stale, {ok} ok")
    return len(stale_targets), ok


def clean(project, log=print):
    """Delete every target's output file and the cache; logs ``removed T`` per file."""
    for name in project.rules:
        path = project.path(name)
        if path.is_file():
            path.unlink()
            log(f"removed {name}")
    if project.cache_path.exists():
        project.cache_path.unlink()


def _run(project, rule):
    output = project.path(rule.target)
    output.parent.mkdir(parents=True, exist_ok=True)
    command = project.commands[rule.command]
    try:
        command([project.path(name) for name in rule.inputs], output)
    except Exception as exc:  # noqa: BLE001 - report any failure of user code
        raise BuildError(f"{rule.target}: {type(exc).__name__}: {exc}") from None
    if not output.is_file():
        raise BuildError(f"{rule.target}: command {rule.command} did not write the target")
