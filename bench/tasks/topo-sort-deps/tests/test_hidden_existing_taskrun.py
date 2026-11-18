import json

import pytest

from taskrun import Spec, SpecError, Task, TaskError
from taskrun import cli

TASKS = {
    "tasks": {
        "fetch": {"cmd": "./fetch.sh", "description": "download dependencies"},
        "compile": {"cmd": "make compile", "deps": ["fetch"]},
        "test": {"cmd": "make test", "deps": ["compile"]},
    }
}


@pytest.fixture
def tasks_file(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps(TASKS), encoding="utf-8")
    return str(path)


class Recorder:
    def __init__(self, codes=None):
        self.cmds = []
        self.codes = codes or {}

    def __call__(self, cmd):
        self.cmds.append(cmd)
        return self.codes.get(cmd, 0)


def test_hidden_load_spec(tasks_file):
    spec = Spec.from_file(tasks_file)
    assert spec.names() == ["compile", "fetch", "test"]
    assert spec["compile"] == Task("compile", "make compile", ("fetch",), "")
    assert spec["fetch"].description == "download dependencies"
    assert "test" in spec and "deploy" not in spec


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"tasks": []},
        {"tasks": {"a": {}}},
        {"tasks": {"a": {"cmd": ""}}},
        {"tasks": {"a": {"cmd": "x", "deps": "b"}}},
        {"tasks": {"a": {"cmd": "x", "deps": ["b", "b"]}}},
        {"tasks": {"a": {"cmd": "x", "after": ["b"]}}},
        {"tasks": {"bad name": {"cmd": "x"}}},
    ],
)
def test_hidden_invalid_specs(data):
    with pytest.raises(SpecError):
        Spec.from_dict(data)


def test_hidden_spec_error_is_task_error():
    assert issubclass(SpecError, TaskError)


def test_hidden_list(tasks_file, capsys):
    assert cli.main(["-f", tasks_file, "list"]) == 0
    assert capsys.readouterr().out == "compile: make compile\nfetch: ./fetch.sh\ntest: make test\n"


def test_hidden_run_task_without_deps(tasks_file, capsys):
    rec = Recorder()
    assert cli.main(["-f", tasks_file, "run", "fetch"], execute=rec) == 0
    assert rec.cmds == ["./fetch.sh"]
    assert capsys.readouterr().out == "running fetch: ./fetch.sh\n"


def test_hidden_dry_run_runs_nothing(tasks_file, capsys):
    rec = Recorder()
    assert cli.main(["-f", tasks_file, "run", "fetch", "--dry-run"], execute=rec) == 0
    assert rec.cmds == []
    assert capsys.readouterr().out == "would run fetch: ./fetch.sh\n"


def test_hidden_failure_exit_code(tasks_file, capsys):
    rec = Recorder({"./fetch.sh": 3})
    assert cli.main(["-f", tasks_file, "run", "fetch"], execute=rec) == 1
    assert capsys.readouterr().err == "error: task 'fetch' failed with exit code 3\n"


def test_hidden_unknown_target(tasks_file, capsys):
    rec = Recorder()
    assert cli.main(["-f", tasks_file, "run", "deploy"], execute=rec) == 2
    assert rec.cmds == []
    assert capsys.readouterr().err == "error: unknown task 'deploy'\n"


def test_hidden_missing_file(tmp_path, capsys):
    assert cli.main(["-f", str(tmp_path / "nope.json"), "list"]) == 2
    assert capsys.readouterr().err.startswith("error: cannot read")
