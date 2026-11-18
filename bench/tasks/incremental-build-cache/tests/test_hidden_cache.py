"""Cache-key rules: dependency outputs, deleted outputs and command changes."""

import json

import pytest

CHAIN = [
    {"target": "out/mid.txt", "inputs": ["src/a.txt"], "command": "upper"},
    {"target": "out/final.txt", "inputs": ["out/mid.txt", "src/b.txt"], "command": "concat"},
]


def chain(project, rules=CHAIN):
    project.write("src/a.txt", "alpha\n")
    project.write("src/b.txt", "beta\n")
    project.rules(rules)
    assert project.build()[-1].endswith("0 up-to-date")


def three_levels(project):
    project.write("src/a.txt", "one\ntwo\n")
    project.rules([
        {"target": "gen/1.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "gen/2.txt", "inputs": ["gen/1.txt"], "command": "concat"},
        {"target": "gen/3.txt", "inputs": ["gen/2.txt", "gen/2.txt"], "command": "concat"},
    ])
    project.build()


# --- dependency outputs are part of the key ----------------------------------------------

def test_hidden_source_change_rebuilds_dependents(project):
    chain(project)
    project.write("src/a.txt", "gamma\n")
    assert project.build() == ["build out/mid.txt", "build out/final.txt", "done: 2 built, 0 up-to-date"]
    assert project.read("out/final.txt") == "GAMMA\nbeta\n"
    assert project.build() == ["up-to-date out/mid.txt", "up-to-date out/final.txt",
                               "done: 0 built, 2 up-to-date"]


def test_hidden_change_propagates_through_three_levels_in_one_run(project):
    three_levels(project)
    project.write("src/a.txt", "three\n")
    assert project.build() == ["build gen/1.txt", "build gen/2.txt", "build gen/3.txt",
                               "done: 3 built, 0 up-to-date"]
    assert project.read("gen/3.txt") == "THREE\nTHREE\n"


def test_hidden_requested_target_builds_changed_dependencies(project):
    three_levels(project)
    project.write("src/a.txt", "x\n")
    assert project.build("gen/3.txt") == ["build gen/1.txt", "build gen/2.txt", "build gen/3.txt",
                                          "done: 3 built, 0 up-to-date"]
    assert project.read("gen/3.txt") == "X\nX\n"


def test_hidden_identical_dependency_output_does_not_rebuild(project):
    project.write("src/a.txt", "1\n2\n")
    project.rules([
        {"target": "out/count.txt", "inputs": ["src/a.txt"], "command": "lines"},
        {"target": "out/report.txt", "inputs": ["out/count.txt"], "command": "upper"},
    ])
    project.build()
    project.write("src/a.txt", "3\n4\n")  # same number of lines -> same count.txt
    assert project.build() == ["build out/count.txt", "up-to-date out/report.txt",
                               "done: 1 built, 1 up-to-date"]
    project.write("src/a.txt", "3\n4\n5\n")
    assert project.build() == ["build out/count.txt", "build out/report.txt",
                               "done: 2 built, 0 up-to-date"]
    assert project.read("out/report.txt") == "A.TXT:3\n"


def test_hidden_diamond(project):
    project.write("src/a.txt", "a\n")
    project.rules([
        {"target": "out/d.txt", "inputs": ["out/b.txt", "out/c.txt"], "command": "concat"},
        {"target": "out/b.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "out/c.txt", "inputs": ["src/a.txt", "src/a.txt"], "command": "concat"},
    ])
    assert project.build() == ["build out/b.txt", "build out/c.txt", "build out/d.txt",
                               "done: 3 built, 0 up-to-date"]
    project.write("src/a.txt", "z\n")
    assert project.build() == ["build out/b.txt", "build out/c.txt", "build out/d.txt",
                               "done: 3 built, 0 up-to-date"]
    assert project.read("out/d.txt") == "Z\nz\nz\n"


def test_hidden_hand_edited_intermediate_output(project):
    chain(project)
    project.write("out/mid.txt", "EDITED BY HAND\n")
    # mid.txt's own key (command + src/a.txt) is unchanged; final.txt's input changed.
    assert project.build() == ["up-to-date out/mid.txt", "build out/final.txt",
                               "done: 1 built, 1 up-to-date"]
    assert project.read("out/final.txt") == "EDITED BY HAND\nbeta\n"


def test_hidden_adding_a_target_input(project):
    project.write("src/a.txt", "a\n")
    project.rules([
        {"target": "out/x.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "out/y.txt", "inputs": ["src/a.txt"], "command": "concat"},
        {"target": "out/z.txt", "inputs": ["out/x.txt"], "command": "concat"},
    ])
    project.build()
    project.rules([
        {"target": "out/x.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "out/y.txt", "inputs": ["src/a.txt"], "command": "concat"},
        {"target": "out/z.txt", "inputs": ["out/x.txt", "out/y.txt"], "command": "concat"},
    ])
    assert project.build() == ["up-to-date out/x.txt", "up-to-date out/y.txt", "build out/z.txt",
                               "done: 1 built, 2 up-to-date"]
    assert project.read("out/z.txt") == "A\na\n"


def test_hidden_swapping_target_inputs(project):
    project.write("src/a.txt", "a\n")
    project.write("src/b.txt", "b\n")
    rules = [
        {"target": "out/x.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "out/y.txt", "inputs": ["src/b.txt"], "command": "upper"},
        {"target": "out/z.txt", "inputs": ["out/x.txt", "out/y.txt"], "command": "concat"},
    ]
    project.rules(rules)
    project.build()
    rules[2] = {"target": "out/z.txt", "inputs": ["out/y.txt", "out/x.txt"], "command": "concat"}
    project.rules(rules)
    assert project.build() == ["up-to-date out/x.txt", "up-to-date out/y.txt", "build out/z.txt",
                               "done: 1 built, 2 up-to-date"]
    assert project.read("out/z.txt") == "B\nA\n"


# --- deleted outputs ---------------------------------------------------------------------

def test_hidden_deleted_output_is_rebuilt(project):
    chain(project)
    (project.root / "out" / "final.txt").unlink()
    assert project.build() == ["up-to-date out/mid.txt", "build out/final.txt",
                               "done: 1 built, 1 up-to-date"]
    assert project.read("out/final.txt") == "ALPHA\nbeta\n"


def test_hidden_deleted_intermediate_output(project):
    chain(project)
    (project.root / "out" / "mid.txt").unlink()
    # mid.txt comes back byte-identical, so final.txt stays up to date.
    assert project.build() == ["build out/mid.txt", "up-to-date out/final.txt",
                               "done: 1 built, 1 up-to-date"]
    assert project.read("out/mid.txt") == "ALPHA\n"


def test_hidden_deleted_output_of_requested_target(project):
    chain(project)
    (project.root / "out" / "mid.txt").unlink()
    assert project.build("out/mid.txt") == ["build out/mid.txt", "done: 1 built, 0 up-to-date"]


def test_hidden_deleted_output_and_cache_entry_both_handled(project):
    chain(project)
    (project.root / "out" / "final.txt").unlink()
    (project.root / ".buildcache.json").unlink()
    assert project.build() == ["build out/mid.txt", "build out/final.txt", "done: 2 built, 0 up-to-date"]


# --- command changes ---------------------------------------------------------------------

def test_hidden_changed_command_rebuilds(project):
    chain(project)
    rules = [dict(r) for r in CHAIN]
    rules[0]["command"] = "concat"
    project.rules(rules)
    assert project.build() == ["build out/mid.txt", "build out/final.txt", "done: 2 built, 0 up-to-date"]
    assert project.read("out/final.txt") == "alpha\nbeta\n"


def test_hidden_changed_command_on_last_target(project):
    chain(project)
    rules = [dict(r) for r in CHAIN]
    rules[1]["command"] = "upper"
    project.rules(rules)
    assert project.build() == ["up-to-date out/mid.txt", "build out/final.txt",
                               "done: 1 built, 1 up-to-date"]
    assert project.read("out/final.txt") == "ALPHA\nBETA\n"


def test_hidden_changing_command_back_rebuilds_again(project):
    chain(project)
    rules = [dict(r) for r in CHAIN]
    rules[1]["command"] = "upper"
    project.rules(rules)
    project.build()
    project.rules(CHAIN)
    assert project.build() == ["up-to-date out/mid.txt", "build out/final.txt",
                               "done: 1 built, 1 up-to-date"]
    assert project.read("out/final.txt") == "ALPHA\nbeta\n"


def test_hidden_command_with_same_output_still_rebuilds_but_dependents_do_not(project):
    project.write("src/a.txt", "ABC\n")
    project.rules([
        {"target": "out/m.txt", "inputs": ["src/a.txt"], "command": "concat"},
        {"target": "out/n.txt", "inputs": ["out/m.txt"], "command": "concat"},
    ])
    project.build()
    project.rules([
        {"target": "out/m.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "out/n.txt", "inputs": ["out/m.txt"], "command": "concat"},
    ])
    assert project.build() == ["build out/m.txt", "up-to-date out/n.txt", "done: 1 built, 1 up-to-date"]


def test_hidden_plugin_code_change_alone_does_not_rebuild(project):
    chain(project)
    project.write("rules.py", project.read("rules.py").replace(".upper()", ".upper() + 'more'"))
    assert project.build()[-1] == "done: 0 built, 2 up-to-date"


# --- a longer edit session -----------------------------------------------------------------

def test_hidden_edit_session(project):
    project.write("src/header.txt", "H\n")
    project.write("src/one.txt", "one\n")
    project.write("src/two.txt", "two\n")
    project.rules([
        {"target": "site/one.html", "inputs": ["src/header.txt", "src/one.txt"], "command": "concat"},
        {"target": "site/two.html", "inputs": ["src/header.txt", "src/two.txt"], "command": "concat"},
        {"target": "site/index.txt", "inputs": ["site/one.html", "site/two.html"], "command": "lines"},
        {"target": "site/summary.txt", "inputs": ["site/index.txt"], "command": "upper"},
    ])
    steps = [
        (None, ["build site/one.html", "build site/two.html", "build site/index.txt",
                "build site/summary.txt", "done: 4 built, 0 up-to-date"]),
        (lambda: project.write("src/two.txt", "two\nmore\n"),
         ["up-to-date site/one.html", "build site/two.html", "build site/index.txt",
          "build site/summary.txt", "done: 3 built, 1 up-to-date"]),
        (lambda: project.write("src/header.txt", "Header\n"),
         ["build site/one.html", "build site/two.html", "build site/index.txt",
          "up-to-date site/summary.txt", "done: 3 built, 1 up-to-date"]),
        (lambda: (project.root / "site" / "summary.txt").unlink(),
         ["up-to-date site/one.html", "up-to-date site/two.html", "up-to-date site/index.txt",
          "build site/summary.txt", "done: 1 built, 3 up-to-date"]),
        (lambda: project.write("src/one.txt", "1\n2\n3\n"),
         ["build site/one.html", "up-to-date site/two.html", "build site/index.txt",
          "build site/summary.txt", "done: 3 built, 1 up-to-date"]),
        (None, ["up-to-date site/one.html", "up-to-date site/two.html", "up-to-date site/index.txt",
                "up-to-date site/summary.txt", "done: 0 built, 4 up-to-date"]),
    ]
    for edit, expected in steps:
        if edit:
            edit()
        assert project.build() == expected
    assert project.read("site/summary.txt") == "ONE.HTML:4\nTWO.HTML:3\n"


# --- status ------------------------------------------------------------------------------

def test_hidden_status_is_transitive(project):
    three_levels(project)
    project.write("src/a.txt", "changed\n")
    code, out, _ = project.run("status")
    assert code == 0
    assert out == ["stale gen/1.txt", "stale gen/2.txt", "stale gen/3.txt", "3 stale, 0 ok"]
    # status runs nothing and does not touch the cache
    assert project.read("gen/1.txt") == "ONE\nTWO\n"
    assert project.build()[-1] == "done: 3 built, 0 up-to-date"
    assert project.run("status")[1] == ["ok gen/1.txt", "ok gen/2.txt", "ok gen/3.txt", "0 stale, 3 ok"]


def test_hidden_status_missing_output(project):
    chain(project)
    (project.root / "out" / "final.txt").unlink()
    assert project.run("status")[1] == ["ok out/mid.txt", "stale out/final.txt", "1 stale, 1 ok"]
    (project.root / "out" / "mid.txt").unlink()
    assert project.run("status")[1] == ["stale out/mid.txt", "stale out/final.txt", "2 stale, 0 ok"]


def test_hidden_status_changed_command(project):
    chain(project)
    rules = [dict(r) for r in CHAIN]
    rules[0]["command"] = "concat"
    project.rules(rules)
    assert project.run("status")[1] == ["stale out/mid.txt", "stale out/final.txt", "2 stale, 0 ok"]


def test_hidden_status_hand_edited_intermediate(project):
    chain(project)
    project.write("out/mid.txt", "EDITED\n")
    assert project.run("status")[1] == ["ok out/mid.txt", "stale out/final.txt", "1 stale, 1 ok"]


def test_hidden_status_requested_target(project):
    three_levels(project)
    project.write("src/a.txt", "changed\n")
    assert project.run("status", "gen/2.txt")[1] == ["stale gen/1.txt", "stale gen/2.txt", "2 stale, 0 ok"]


# --- unchanged behaviour ----------------------------------------------------------------

def test_hidden_missing_source_reported_before_building(project):
    project.write("src/a.txt", "a\n")
    project.rules([
        {"target": "out/x.txt", "inputs": ["src/a.txt"], "command": "upper"},
        {"target": "out/y.txt", "inputs": ["out/x.txt", "src/nope.txt"], "command": "concat"},
    ])
    assert project.run("build") == (1, [], "error: missing input src/nope.txt for out/y.txt\n")
    assert not (project.root / "out" / "x.txt").exists()
    assert project.run("status") == (1, [], "error: missing input src/nope.txt for out/y.txt\n")


def test_hidden_failure_in_chain(project):
    chain(project)
    rules = [dict(r) for r in CHAIN]
    rules[0]["command"] = "explode"
    project.rules(rules)
    code, out, err = project.run("build")
    assert (code, out, err) == (1, ["build out/mid.txt"], "error: out/mid.txt: RuntimeError: boom\n")
    project.rules(CHAIN)
    assert project.build() == ["build out/mid.txt", "up-to-date out/final.txt",
                               "done: 1 built, 1 up-to-date"]


def test_hidden_cache_file_format(project):
    chain(project)
    data = json.loads(project.read(".buildcache.json"))
    assert data["version"] == 1
    assert sorted(data["keys"]) == ["out/final.txt", "out/mid.txt"]
    assert all(isinstance(v, str) and v for v in data["keys"].values())


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"version": 99, "keys": {}}'])
def test_hidden_bad_cache_file_means_rebuild(project, content):
    chain(project)
    project.write(".buildcache.json", content)
    assert project.build() == ["build out/mid.txt", "build out/final.txt", "done: 2 built, 0 up-to-date"]
