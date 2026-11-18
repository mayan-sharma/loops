# `run` ignores `deps`: run dependencies first, in a deterministic order

Tasks in `tasks.json` can list `deps`, but `taskrun run` ignores them: `run test` runs only
`make test`, so on a fresh checkout it fails because nothing was compiled. `run` should run
everything the targets need, each task after its dependencies. Since CI logs get diffed between
runs, the order must be fully deterministic.

## `Spec.plan(targets) -> list[str]`

Add a method to `taskrun.Spec` that returns the execution plan: a list of task names.

- The plan contains every target and everything they depend on, directly or transitively, each
  exactly once, and no other tasks.
- Every task comes after all of its `deps`.
- Order: repeatedly pick, among the needed tasks not yet in the plan whose deps are all already
  in the plan, the one whose name is smallest (plain Python string comparison). So the order the
  targets are given in does not matter, repeated targets are fine, and `plan([])` is `[]`.
- Only the targets and what they need are looked at; a broken task elsewhere in the file (one
  that has an unknown dependency or is part of a cycle) does not affect the plan.

With this spec:

```json
{"tasks": {
  "release": {"cmd": "make release", "deps": ["test", "lint"]},
  "test":    {"cmd": "make test",    "deps": ["build"]},
  "build":   {"cmd": "make build",   "deps": ["compile", "assets"]},
  "compile": {"cmd": "make compile", "deps": ["fetch"]},
  "assets":  {"cmd": "make assets",  "deps": ["fetch"]},
  "lint":    {"cmd": "make lint",    "deps": ["fetch"]},
  "fetch":   {"cmd": "./fetch.sh"}
}}
```

```python
spec.plan(["release"])        == ["fetch", "assets", "compile", "build", "lint", "test", "release"]
spec.plan(["build"])          == ["fetch", "assets", "compile", "build"]
spec.plan(["lint", "assets"]) == ["fetch", "assets", "lint"]
```

## Errors

Two new exceptions, both subclasses of `taskrun.TaskError` and importable from `taskrun` (and
from `taskrun.errors`):

- `UnknownTask(name, needed_by=None)`, with attributes `name` and `needed_by`. Raised when a
  target is not defined (`needed_by` is `None`, message `unknown task 'deploy'`) or when a
  needed task lists a dependency that is not defined (`needed_by` is the task that lists it,
  message `unknown task 'lint' (needed by 'build')`). The message is `str(exc)`. When more than
  one name is missing, which one is reported is up to you.
- `CycleError(cycle)`, with attribute `cycle`: a list of names that starts and ends with the
  same task, where each name depends directly on the next one. `str(exc)` is `"cycle: "`
  followed by the names joined with `" -> "`, e.g. `cycle: a -> c -> b -> a` when `a` depends
  on `c`, `c` on `b` and `b` on `a`. A task that depends on itself gives `cycle: a -> a`.

Unknown names are checked first: `plan` raises `UnknownTask` if any needed task or dependency
is missing, and only otherwise looks for cycles. The reported cycle is chosen like this, so the
same spec always gives the same message:

1. Among the needed tasks, take the one with the smallest name that is on a cycle (it can reach
   itself by following deps). Call it `s`. The reported cycle starts and ends at `s`.
2. Report the shortest way from `s` back to itself along deps. If there are several equally
   short ones, report the one whose list of names is smallest (compare the lists element by
   element).

For example, if `x` depends on `y`, `y` on `x` and `z`, and `z` on `x`, the message is
`cycle: x -> y -> x`.

## CLI

`python -m taskrun run TARGET... [--dry-run]` runs (or, with `--dry-run`, prints) the whole plan
instead of just the targets, using the existing line formats, one line per planned task:

```
$ python -m taskrun run build --dry-run
would run fetch: ./fetch.sh
would run assets: make assets
would run compile: make compile
would run build: make build
```

Without `--dry-run` it prints `running NAME: CMD` before running each task, and stops at the
first failing one as it does today (`error: task 'NAME' failed with exit code N` on stderr, exit
status 1). If planning fails, nothing is run or printed to stdout: it prints `error: ` followed
by the exception message to stderr (for example `error: cycle: a -> c -> b -> a` or
`error: unknown task 'lint' (needed by 'build')`) and exits with status 2, as for other errors.
`taskrun.cli.main(argv, execute=None)` keeps its signature, and `list` and the spec format stay
as they are.
