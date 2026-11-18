"""Copied from tests/test_build.py in the repository."""

import json


def simple(project):
    project.write("src/a.txt", "alpha\n")
    project.write("src/b.txt", "beta\n")
    project.rules([
        {"target": "out/ab.txt", "inputs": ["src/a.txt", "src/b.txt"], "command": "concat"},
        {"target": "out/b-upper.txt", "inputs": ["src/b.txt"], "command": "upper"},
    ])


def test_hidden_first_build_runs_everything(project):
    simple(project)
    assert project.build() == ["build out/ab.txt", "build out/b-upper.txt", "done: 2 built, 0 up-to-date"]
    assert project.read("out/ab.txt") == "alpha\nbeta\n"
    assert project.read("out/b-upper.txt") == "BETA\n"


def test_hidden_second_build_is_up_to_date(project):
    simple(project)
    project.build()
    assert project.build() == ["up-to-date out/ab.txt", "up-to-date out/b-upper.txt",
                               "done: 0 built, 2 up-to-date"]


def test_hidden_source_edit_rebuilds_only_its_targets(project):
    simple(project)
    project.build()
    project.write("src/a.txt", "ALPHA!\n")
    assert project.build() == ["build out/ab.txt", "up-to-date out/b-upper.txt", "done: 1 built, 1 up-to-date"]
    assert project.read("out/ab.txt") == "ALPHA!\nbeta\n"


def test_hidden_same_content_rewrite_is_not_a_change(project):
    simple(project)
    project.build()
    project.write("src/a.txt", "alpha\n")
    assert project.build()[-1] == "done: 0 built, 2 up-to-date"


def test_hidden_dependencies_build_first(project):
    project.write("src/a.txt", "x\n")
    project.rules([
        {"target": "out/final.txt", "inputs": ["out/mid.txt"], "command": "upper"},
        {"target": "out/mid.txt", "inputs": ["src/a.txt", "src/a.txt"], "command": "concat"},
    ])
    assert project.build() == ["build out/mid.txt", "build out/final.txt", "done: 2 built, 0 up-to-date"]
    assert project.read("out/final.txt") == "X\nX\n"


def test_hidden_requested_targets_only(project):
    simple(project)
    assert project.build("out/b-upper.txt") == ["build out/b-upper.txt", "done: 1 built, 0 up-to-date"]


def test_hidden_cache_file(project):
    simple(project)
    project.build()
    data = json.loads(project.read(".buildcache.json"))
    assert data["version"] == 1
    assert sorted(data["keys"]) == ["out/ab.txt", "out/b-upper.txt"]


def test_hidden_status(project):
    simple(project)
    code, out, _ = project.run("status")
    assert code == 0
    assert out == ["stale out/ab.txt", "stale out/b-upper.txt", "2 stale, 0 ok"]
    project.build()
    project.write("src/b.txt", "BETA?\n")
    assert project.run("status")[1] == ["stale out/ab.txt", "stale out/b-upper.txt", "2 stale, 0 ok"]
    project.write("src/b.txt", "beta\n")
    assert project.run("status")[1] == ["ok out/ab.txt", "ok out/b-upper.txt", "0 stale, 2 ok"]


def test_hidden_clean(project):
    simple(project)
    project.build()
    code, out, _ = project.run("clean")
    assert code == 0
    assert out == ["removed out/ab.txt", "removed out/b-upper.txt"]
    assert not (project.root / ".buildcache.json").exists()
    assert project.build()[-1] == "done: 2 built, 0 up-to-date"


def test_hidden_missing_input(project):
    project.write("src/a.txt", "x\n")
    project.rules([
        {"target": "out/one.txt", "inputs": ["src/a.txt"], "command": "concat"},
        {"target": "out/two.txt", "inputs": ["src/missing.txt"], "command": "concat"},
    ])
    code, out, err = project.run("build")
    assert code == 1
    assert out == []
    assert err == "error: missing input src/missing.txt for out/two.txt\n"
    assert not (project.root / "out" / "one.txt").exists()


def test_hidden_failing_command_keeps_earlier_work(project):
    project.write("src/a.txt", "x\n")
    project.rules([
        {"target": "out/one.txt", "inputs": ["src/a.txt"], "command": "concat"},
        {"target": "out/two.txt", "inputs": ["src/a.txt"], "command": "explode"},
        {"target": "out/three.txt", "inputs": ["src/a.txt"], "command": "concat"},
    ])
    code, out, err = project.run("build")
    assert code == 1
    assert out == ["build out/one.txt", "build out/two.txt"]
    assert err == "error: out/two.txt: RuntimeError: boom\n"
    code, out, err = project.run("build", "out/one.txt")
    assert out == ["up-to-date out/one.txt", "done: 0 built, 1 up-to-date"]


def test_hidden_command_must_write_target(project):
    project.write("src/a.txt", "x\n")
    project.rules([{"target": "out/one.txt", "inputs": ["src/a.txt"], "command": "lazy"}])
    code, out, err = project.run("build")
    assert code == 1
    assert err == "error: out/one.txt: command lazy did not write the target\n"


def test_hidden_config_errors(project):
    project.write("src/a.txt", "x\n")
    project.rules([{"target": "out/x", "inputs": ["src/a.txt"], "command": "nope"}])
    assert project.run("build") == (2, [], "error: unknown command 'nope' for out/x\n")
    project.rules([{"target": "out/x", "inputs": ["out/y"], "command": "concat"},
                   {"target": "out/y", "inputs": ["out/x"], "command": "concat"}])
    assert project.run("build") == (2, [], "error: dependency cycle: out/x -> out/y -> out/x\n")
    assert project.run("build", "out/zzz")[2] == "error: unknown target out/zzz\n"
