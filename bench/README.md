# bench

Runs `loops` and `pi` on the same coding tasks with the same local LM Studio model and
compares how often each one solves them. The tasks are [Harbor](https://harborframework.com)
tasks (the Terminal-Bench 2.0 format), so any Harbor agent can run them too.

## What it measures, and why it can be trusted

- **Hidden tests.** The agent sees only `instruction.md` and the repo in `/app`. The tests
  are uploaded after the agent stops, so it cannot read them, edit them or overfit to them.
  The instruction alone must specify everything the tests check.
- **Validated tasks.** Every task is checked both ways: with the repo unchanged (Harbor's
  `nop` agent) at least one test fails, and with the reference solution (`oracle`) every
  test passes. A task that fails either check would measure nothing.
- **Container isolation.** Each attempt runs in a fresh Docker container built from the
  task's `Dockerfile`, so attempts cannot leak state into each other or the host.
- **F2P / P2P.** `tests/expected.json` lists the tests the fix must turn green
  (fail-to-pass) and the tests that were already green and must stay green (pass-to-pass).
  The report counts runs that fix the issue but break something else.
- **Confidence intervals.** pass@1 comes with a 95% interval from 10,000 bootstrap
  resamples of tasks; with 40 tasks a gap of several points is still noise. Two agents are
  compared per task (paired), which removes task difficulty from the comparison.
- **Held-out set.** Tasks with `held_out = true` are never run while tuning loops, so a
  final score on them is not the result of fitting the harness to the tasks.
- **Tiers.** `tier = "quick"` tasks (the Exercism smoke set) run after every section;
  `full` runs everything that is not held out, at milestones.

## Tasks

50 tasks: 10 Exercism smoke tasks (`tier = "quick"`) and 40 written for this bench, so no
model has seen them.

| category | tasks | what they look like |
|---|---|---|
| smoke | 10 | single-file exercises, hidden tests |
| swe | 20 | bug reports and feature requests on small multi-file repos |
| debug | 9 | broken test suites, leaks, order-dependent tests, crashes on deep input |
| terminal | 6 | logs, data files, archives and databases to process with a script |
| long-context | 5 | a change threaded through a 40-60 module codebase |

Difficulty: 14 easy, 21 medium, 15 hard. 10 tasks are held out (`held_out = true`).

## Setup

1. Docker Desktop, running.
2. Harbor: `uv tool install harbor`.
3. Python 3.12 for `bench.py`. `precheck` creates `bench/.venv` with pytest 8.4.1 (the
   version in the task containers) on first use.
4. The agents run inside Linux containers and install from prebuilt artifacts, so trials
   need no network: build the `loops` binary (`bash agents/build-loops-linux.sh`) and the
   pi bundle, Node plus pi (`bash agents/build-pi-bundle.sh`), as described in
   [`agents/README.md`](agents/README.md).

pi needs an `lmstudio` provider whose `contextWindow` matches the window the model is
loaded with, and that should be 16k or more: pi keeps a 4,096-token safety margin inside
it and sends `max_tokens: 1` once the conversation fills the rest.

## Commands

```
py -3.12 bench.py precheck [--tasks a,b] [--no-write]  # host only: static checks, null + oracle runs
py -3.12 bench.py validate [--tasks a,b]               # Docker: harbor oracle must score 1, nop 0
py -3.12 bench.py run --agent loops --model M [--tier quick|full|all] [--held-out include|only]
                      [--tasks a,b] [-k 3] [-n 1] [--base-url URL] [-- extra harbor args]
py -3.12 bench.py report jobs/<job> [jobs/<other-job> ...]
```

- `precheck` and `validate` write `tests/expected.json`; `run` refuses tasks without it.
- `run` takes the agent's Harbor arguments from `agents/presets.py`, writes the job to
  `jobs/<agent>-<model>-<time>/` and prints the report. Pass two job dirs to `report` to
  compare agents; the first two agents in the report get the paired comparison.
- The report (`<job>/report.md`) has passes per task, then per agent: pass@1 with its CI,
  pass^k (tasks where all k attempts passed), pass@1 by difficulty and category, median
  agent time, timeouts, errors, mean tokens (when the agent reports them) and P2P
  regressions.
- Plain `harbor run -p tasks -a <agent> ...` works too; `bench.py` only adds tiers,
  validation and reporting.

## Adding a task

1. Follow [`TASK_FORMAT.md`](TASK_FORMAT.md): the layout, the shared `Dockerfile`,
   `test.sh` and `task.toml`, and the rules (the instruction is the whole spec, standard
   library only, deterministic tests).
2. `py -3.12 bench.py precheck --tasks <id>` until it passes (needs no Docker).
3. `py -3.12 bench.py validate --tasks <id>` to confirm it in Harbor's containers.
4. `harbor lint tasks/<id>` flags Harbor-level problems. It warns about
   `shared-verifier` on every task: the tests deliberately run in the agent's container.

## Limitations

- 40 tasks per normal run, so intervals are still about ±15 points at a 50% pass rate.
  Compare agents with the paired number, not by eyeballing two pass rates.
- One local model at a time; results say how a harness does with that model, not in general.
- The Exercism exercises and their tests are public and likely in the model's training data.
- The verifier shares the agent's container, so a hostile agent could tamper with the
  Python environment the tests run in. Fine for comparing honest harnesses, not for
  untrusted agents.
- `precheck` runs tests on the host (Windows); `validate` is the real check in Linux. A few
  tests behave differently on Windows (e.g. CRLF from `write_text` in `encoding-mojibake`),
  so use `precheck --no-write` and let `validate` write `expected.json`.

`results/` holds the results of the old host-only runner, kept as history.
