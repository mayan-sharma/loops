import json
from datetime import date

import pytest

from todo import cli


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2024, 3, 1))
    return str(tmp_path / "todo.json")


def run(store, *args):
    return cli.main(["--store", store, *args])


def test_hidden_add_and_list(store, capsys):
    assert run(store, "add", "Buy", "milk") == 0
    assert run(store, "add", "Pay rent") == 0
    assert capsys.readouterr().out == "Added 1: Buy milk\nAdded 2: Pay rent\n"
    assert run(store, "list") == 0
    assert capsys.readouterr().out == "  1 [ ] Buy milk\n  2 [ ] Pay rent\n"


def test_hidden_done_marks_completed(store, capsys):
    run(store, "add", "Pay rent")
    capsys.readouterr()
    assert run(store, "done", "1") == 0
    assert capsys.readouterr().out == "Completed 1: Pay rent\n"
    data = json.loads(open(store, encoding="utf-8").read())
    assert data == [
        {"id": 1, "title": "Pay rent", "done": True, "created": "2024-03-01", "completed": "2024-03-01"}
    ]
    run(store, "list")
    assert capsys.readouterr().out == "  1 [x] Pay rent (done 2024-03-01)\n"


def test_hidden_done_unknown_id(store, capsys):
    assert run(store, "done", "9") == 1
    assert "no item with id 9" in capsys.readouterr().err


def test_hidden_list_pending(store, capsys):
    run(store, "add", "a")
    run(store, "add", "b")
    run(store, "done", "1")
    capsys.readouterr()
    run(store, "list", "--pending")
    assert capsys.readouterr().out == "  2 [ ] b\n"


def test_hidden_empty_list(store, capsys):
    assert run(store, "list") == 0
    assert capsys.readouterr().out == "No items.\n"


def test_hidden_ids_keep_increasing(store, capsys):
    for title in ["a", "b", "c"]:
        run(store, "add", title)
    data = json.loads(open(store, encoding="utf-8").read())
    assert [d["id"] for d in data] == [1, 2, 3]
