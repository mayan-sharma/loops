# taskrun

A small task runner for our repos. Tasks live in a JSON file (`tasks.json` by default):

```json
{
  "tasks": {
    "fetch":   {"cmd": "./scripts/fetch-deps.sh", "description": "download dependencies"},
    "compile": {"cmd": "make compile", "deps": ["fetch"]},
    "test":    {"cmd": "make test", "deps": ["compile"]}
  }
}
```

```
$ python -m taskrun list
compile: make compile
fetch: ./scripts/fetch-deps.sh
test: make test
$ python -m taskrun run test --dry-run
would run test: make test
$ python -m taskrun -f ci/tasks.json run test
running test: make test
```

## Spec format

- The file is a JSON object with a `"tasks"` object mapping task names to task objects.
- Task names are non-empty and use only letters, digits, `_`, `-`, `.` and `:`.
- A task object has a required `"cmd"` string and optional `"deps"` (a list of task names,
  no duplicates) and `"description"` (a string). Other keys are rejected.
- Problems with the file raise `taskrun.SpecError`, a `taskrun.TaskError`.

## CLI

`python -m taskrun [-f FILE] list` prints `name: cmd` for every task, sorted by name.

`python -m taskrun [-f FILE] run TARGET... [--dry-run]` runs the given tasks, printing
`running NAME: CMD` before each one. `--dry-run` prints `would run NAME: CMD` instead and runs
nothing. If a command exits with a non-zero status, it prints
`error: task 'NAME' failed with exit code N` to stderr, runs nothing further and exits with
status 1. Errors in the spec or the arguments print `error: MESSAGE` to stderr and exit with
status 2.

`taskrun.cli.main(argv, execute=None)` runs the CLI and returns the exit status. `execute` is a
function that runs one command string and returns its exit status; the default runs it with
the shell.

## Development

Run the tests with `python -m pytest tests`.
