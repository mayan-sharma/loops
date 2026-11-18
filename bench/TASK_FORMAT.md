# Task format

Tasks are [Harbor](https://harborframework.com) tasks (the Terminal-Bench 2.0 format), so
anyone with Docker and Harbor can run them: `harbor run -p bench/tasks -a <agent>`.
`bench/bench.py` is a thin wrapper that adds tiers, validation and reporting.

```
tasks/<id>/
  instruction.md        the prompt, given verbatim to the agent
  task.toml             Harbor config + our metadata
  environment/
    Dockerfile          the agent's container; the repo lives in /app
    app/                files copied to /app (the "repository" the agent works on)
  solution/
    solve.sh            reference (oracle) solution, run in /app
    ...                 files solve.sh copies or applies (Harbor uploads solution/ to /solution)
  tests/                hidden; Harbor uploads it to /tests only after the agent finishes
    test.sh             runs pytest, writes /logs/verifier/reward.txt
    test_hidden_*.py
    expected.json       written by `bench.py validate`: fail_to_pass / pass_to_pass ids
```

## Shared pieces (copy exactly)

`environment/Dockerfile`:

```dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pytest==8.4.1
WORKDIR /app
COPY app/ /app/
```

A task may add stdlib-free system packages (e.g. `jq`) when the task needs them; Python
packages other than pytest are not allowed.

`tests/test.sh`:

```bash
#!/bin/bash
cd /app
if PYTHONPATH=/app python -m pytest /tests -p no:cacheprovider --import-mode=importlib \
     -rA --junitxml=/logs/verifier/junit.xml; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
```

`task.toml`:

```toml
schema_version = "1.4"

[metadata]
category = "swe"          # smoke | swe | terminal | debug | long-context
difficulty = "medium"     # easy | medium | hard
tier = "full"             # quick (after every section) | full (milestones)
held_out = false          # true: excluded from normal runs, never used while tuning
source = "authored"       # authored | "exercism/python (MIT)"

[verifier]
timeout_sec = 300.0
environment_mode = "shared"

[agent]
timeout_sec = 600.0

[environment]
build_timeout_sec = 600.0
os = "linux"
```

## Rules for task authors

- **Python 3.12 standard library only**; pytest is the only third-party package.
- **The instruction is the whole spec.** Write it like an issue or ticket. Every name,
  path, signature, output format and error message the hidden tests check must be stated
  or clearly implied by the instruction or the code in `/app`. Never test details the agent
  could not know (the main reason SWE-bench needed a Verified subset).
- **Never mention the hidden tests** or how grading works in the instruction.
- **Deterministic tests.** No network, unseeded randomness, or wall-clock checks, except a
  performance task, which needs at least a 10x margin between oracle and naive.
- **Validity:** with `/app` unchanged (Harbor's `nop` agent) at least one hidden test fails;
  with `solve.sh` applied (Harbor's `oracle` agent) every hidden test passes.
  `bench.py validate` checks both and writes `expected.json`.
- Tests import the agent's code from `/app` (`PYTHONPATH=/app`, `cwd=/app`) and may read
  files the agent produced there (terminal tasks).
- Hidden test files are named `test_hidden_*.py`. Visible tests in `app/` are welcome
  where a real repo would have them; copy the ones that must keep passing into `tests/`.
- `solve.sh` and `test.sh` must be LF-only and start with `#!/bin/bash`. `solve.sh` starts
  with `set -euo pipefail; cd "${APP_DIR:-/app}"` and reads its files from
  `"${SOLUTION_DIR:-/solution}"`. Tests find the repo through `Path.cwd()`, never a
  hard-coded `/app`. Both rules let `bench.py precheck` run a task on the host without Docker.
- No `__pycache__`, `.pytest_cache` or other build output in a task.
