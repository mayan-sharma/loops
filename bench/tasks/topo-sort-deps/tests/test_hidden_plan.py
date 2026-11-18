import json
import random

import pytest

from taskrun import Spec, TaskError
from taskrun import cli

EXAMPLE = {
    "tasks": {
        "release": {"cmd": "make release", "deps": ["test", "lint"]},
        "test": {"cmd": "make test", "deps": ["build"]},
        "build": {"cmd": "make build", "deps": ["compile", "assets"]},
        "compile": {"cmd": "make compile", "deps": ["fetch"]},
        "assets": {"cmd": "make assets", "deps": ["fetch"]},
        "lint": {"cmd": "make lint", "deps": ["fetch"]},
        "fetch": {"cmd": "./fetch.sh"},
    }
}


def spec_of(deps):
    """deps: {name: [dep, ...]} -> Spec with cmd 'do <name>'."""
    return Spec.from_dict({"tasks": {n: {"cmd": f"do {n}", "deps": d} for n, d in deps.items()}})


def errors():
    import taskrun

    return taskrun.UnknownTask, taskrun.CycleError


def cycle_message(deps, targets):
    _, CycleError = errors()
    with pytest.raises(CycleError) as info:
        spec_of(deps).plan(targets)
    return str(info.value), info.value.cycle


class Recorder:
    def __init__(self, codes=None):
        self.cmds = []
        self.codes = codes or {}

    def __call__(self, cmd):
        self.cmds.append(cmd)
        return self.codes.get(cmd, 0)


def write(tmp_path, data):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


# ---------------------------------------------------------------- plan order


@pytest.mark.parametrize(
    "targets, expected",
    [
        (["release"], ["fetch", "assets", "compile", "build", "lint", "test", "release"]),
        (["build"], ["fetch", "assets", "compile", "build"]),
        (["lint", "assets"], ["fetch", "assets", "lint"]),
        (["fetch"], ["fetch"]),
        (["test"], ["fetch", "assets", "compile", "build", "test"]),
    ],
)
def test_hidden_plan_examples(targets, expected):
    assert Spec.from_dict(EXAMPLE).plan(targets) == expected


def test_hidden_plan_returns_list_of_str():
    plan = Spec.from_dict(EXAMPLE).plan(["build"])
    assert isinstance(plan, list) and all(isinstance(n, str) for n in plan)


def test_hidden_target_order_and_repeats_do_not_matter():
    spec = Spec.from_dict(EXAMPLE)
    expected = spec.plan(["release"])
    assert spec.plan(["lint", "release", "test"]) == expected
    assert spec.plan(["release", "release", "fetch"]) == expected
    assert spec.plan(["test", "lint", "release"]) == expected


def test_hidden_empty_plan():
    assert Spec.from_dict(EXAMPLE).plan([]) == []


def test_hidden_alphabetical_not_depth_first():
    spec = spec_of({"z": ["y", "b"], "y": ["a"], "b": [], "a": [], "c": []})
    assert spec.plan(["z"]) == ["a", "b", "y", "z"]
    assert spec.plan(["z", "c"]) == ["a", "b", "c", "y", "z"]


def test_hidden_ready_task_with_small_name_jumps_ahead():
    spec = spec_of({"deploy": ["package"], "package": ["build"], "build": [], "audit": ["build"]})
    assert spec.plan(["deploy", "audit"]) == ["build", "audit", "package", "deploy"]


def test_hidden_string_comparison_is_plain():
    spec = spec_of({"all": ["B", "a", "_x", "10", "9"], "B": [], "a": [], "_x": [], "10": [], "9": []})
    assert spec.plan(["all"]) == ["10", "9", "B", "_x", "a", "all"]


def test_hidden_diamond_each_task_once():
    spec = spec_of({"top": ["left", "right"], "left": ["base"], "right": ["base"], "base": []})
    assert spec.plan(["top"]) == ["base", "left", "right", "top"]


def test_hidden_unrelated_broken_tasks_are_ignored():
    spec = spec_of(
        {
            "app": ["lib"],
            "lib": [],
            "docs": ["missing"],
            "loop1": ["loop2"],
            "loop2": ["loop1"],
        }
    )
    assert spec.plan(["app"]) == ["lib", "app"]


def test_hidden_seeded_large_graph_follows_rules():
    rng = random.Random(4242)
    names = [f"t{i:03d}" for i in range(120)]
    rng.shuffle(names)
    deps = {}
    for i, name in enumerate(names):
        earlier = names[:i]
        deps[name] = rng.sample(earlier, k=min(len(earlier), rng.randrange(0, 4)))
    spec = spec_of(deps)
    targets = rng.sample(names, 5)
    plan = spec.plan(targets)
    # exactly the closure
    needed, stack = set(), list(targets)
    while stack:
        n = stack.pop()
        if n not in needed:
            needed.add(n)
            stack.extend(deps[n])
    assert sorted(plan) == sorted(needed)
    # each step picks the smallest ready task
    done = set()
    for name in plan:
        ready = [n for n in needed - done if all(d in done for d in deps[n])]
        assert name == min(ready)
        done.add(name)


# ---------------------------------------------------------------- unknown tasks


def test_hidden_unknown_target():
    UnknownTask, _ = errors()
    with pytest.raises(UnknownTask) as info:
        Spec.from_dict(EXAMPLE).plan(["build", "deploy"])
    assert info.value.name == "deploy"
    assert info.value.needed_by is None
    assert str(info.value) == "unknown task 'deploy'"


def test_hidden_unknown_dependency():
    UnknownTask, _ = errors()
    spec = spec_of({"app": ["build"], "build": ["lint"], "other": []})
    with pytest.raises(UnknownTask) as info:
        spec.plan(["app"])
    assert info.value.name == "lint"
    assert info.value.needed_by == "build"
    assert str(info.value) == "unknown task 'lint' (needed by 'build')"


def test_hidden_error_classes():
    import taskrun
    import taskrun.errors

    UnknownTask, CycleError = errors()
    assert issubclass(UnknownTask, TaskError)
    assert issubclass(CycleError, TaskError)
    assert taskrun.errors.UnknownTask is UnknownTask
    assert taskrun.errors.CycleError is CycleError
    assert str(UnknownTask("x")) == "unknown task 'x'"
    assert str(UnknownTask("x", "y")) == "unknown task 'x' (needed by 'y')"
    assert UnknownTask("x", needed_by="y").needed_by == "y"
    err = CycleError(["a", "b", "a"])
    assert err.cycle == ["a", "b", "a"]
    assert str(err) == "cycle: a -> b -> a"


def test_hidden_unknown_checked_before_cycles():
    UnknownTask, _ = errors()
    spec = spec_of({"a": ["b"], "b": ["a", "ghost"]})
    with pytest.raises(UnknownTask) as info:
        spec.plan(["a"])
    assert (info.value.name, info.value.needed_by) == ("ghost", "b")


# ---------------------------------------------------------------- cycles


def test_hidden_three_cycle_canonical():
    msg, cycle = cycle_message({"a": ["c"], "c": ["b"], "b": ["a"]}, ["b"])
    assert msg == "cycle: a -> c -> b -> a"
    assert cycle == ["a", "c", "b", "a"]


def test_hidden_self_dependency():
    msg, cycle = cycle_message({"a": ["a"], "app": ["a"]}, ["app"])
    assert msg == "cycle: a -> a"
    assert cycle == ["a", "a"]


def test_hidden_two_cycle_reached_from_target():
    msg, _ = cycle_message({"app": ["m"], "m": ["n"], "n": ["m"]}, ["app"])
    assert msg == "cycle: m -> n -> m"


def test_hidden_shortest_cycle_through_smallest():
    msg, _ = cycle_message({"x": ["y"], "y": ["x", "z"], "z": ["x"]}, ["z"])
    assert msg == "cycle: x -> y -> x"


def test_hidden_smallest_member_of_any_cycle():
    deps = {"top": ["q", "d"], "q": ["r"], "r": ["q"], "d": ["e"], "e": ["f"], "f": ["d"]}
    msg, _ = cycle_message(deps, ["top"])
    assert msg == "cycle: d -> e -> f -> d"


def test_hidden_task_before_cycle_is_not_the_start():
    # "a" leads into the cycle but is not on it
    msg, _ = cycle_message({"a": ["b"], "b": ["c"], "c": ["d"], "d": ["b"]}, ["a"])
    assert msg == "cycle: b -> c -> d -> b"


def test_hidden_tie_between_equally_short_cycles():
    deps = {"s": ["v", "u"], "u": ["s"], "v": ["s"]}
    msg, _ = cycle_message(deps, ["s"])
    assert msg == "cycle: s -> u -> s"
    deps = {"a": ["m", "k"], "m": ["z"], "k": ["z", "y"], "z": ["a"], "y": ["a"]}
    msg, _ = cycle_message(deps, ["a"])
    assert msg == "cycle: a -> k -> y -> a"


def test_hidden_shorter_beats_smaller_names():
    deps = {"a": ["b", "z"], "b": ["c"], "c": ["a"], "z": ["a"]}
    msg, _ = cycle_message(deps, ["a"])
    assert msg == "cycle: a -> z -> a"


def test_hidden_cycle_only_among_needed_tasks():
    deps = {"a": ["b"], "b": ["a"], "c": ["d"], "d": ["e"], "e": ["c"], "app": ["c"]}
    msg, _ = cycle_message(deps, ["app"])
    assert msg == "cycle: c -> d -> e -> c"


# ---------------------------------------------------------------- CLI


def test_hidden_cli_dry_run_prints_plan(tmp_path, capsys):
    rec = Recorder()
    assert cli.main(["-f", write(tmp_path, EXAMPLE), "run", "build", "--dry-run"], execute=rec) == 0
    assert rec.cmds == []
    assert capsys.readouterr().out == (
        "would run fetch: ./fetch.sh\n"
        "would run assets: make assets\n"
        "would run compile: make compile\n"
        "would run build: make build\n"
    )


def test_hidden_cli_runs_plan_in_order(tmp_path, capsys):
    rec = Recorder()
    assert cli.main(["-f", write(tmp_path, EXAMPLE), "run", "lint", "test"], execute=rec) == 0
    assert rec.cmds == ["./fetch.sh", "make assets", "make compile", "make build", "make lint", "make test"]
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "running fetch: ./fetch.sh",
        "running assets: make assets",
        "running compile: make compile",
        "running build: make build",
        "running lint: make lint",
        "running test: make test",
    ]


def test_hidden_cli_stops_at_failing_dependency(tmp_path, capsys):
    rec = Recorder({"make compile": 4})
    assert cli.main(["-f", write(tmp_path, EXAMPLE), "run", "release"], execute=rec) == 1
    assert rec.cmds == ["./fetch.sh", "make assets", "make compile"]
    captured = capsys.readouterr()
    assert captured.err == "error: task 'compile' failed with exit code 4\n"
    assert captured.out.splitlines()[-1] == "running compile: make compile"


def test_hidden_cli_cycle_error(tmp_path, capsys):
    data = {"tasks": {"a": {"cmd": "A", "deps": ["c"]}, "b": {"cmd": "B", "deps": ["a"]},
                      "c": {"cmd": "C", "deps": ["b"]}, "d": {"cmd": "D"}}}
    rec = Recorder()
    for extra in ([], ["--dry-run"]):
        assert cli.main(["-f", write(tmp_path, data), "run", "d", "b", *extra], execute=rec) == 2
        captured = capsys.readouterr()
        assert captured.err == "error: cycle: a -> c -> b -> a\n"
        assert captured.out == ""
    assert rec.cmds == []


def test_hidden_cli_unknown_dependency(tmp_path, capsys):
    data = {"tasks": {"build": {"cmd": "make", "deps": ["lint"]}, "fetch": {"cmd": "f"}}}
    rec = Recorder()
    assert cli.main(["-f", write(tmp_path, data), "run", "fetch", "build"], execute=rec) == 2
    captured = capsys.readouterr()
    assert captured.err == "error: unknown task 'lint' (needed by 'build')\n"
    assert captured.out == ""
    assert rec.cmds == []
