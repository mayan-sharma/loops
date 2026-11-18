import json
from datetime import date

import pytest

from todo import cli


def item(id, title, done=False, created="2024-01-01", completed=None):
    return {"id": id, "title": title, "done": done, "created": created, "completed": completed}


SAMPLE = [
    item(1, "Buy milk"),
    item(2, "Pay rent", True, completed="2024-02-01"),
    item(3, "File taxes", True, completed="2024-03-01"),
    item(4, "Call mum", True, completed="2024-02-29"),
    item(5, "Fix bike"),
    item(6, "Renew passport", True, completed="2024-03-15"),
    item(7, "Book dentist", True, completed="2023-12-31"),
]


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(cli, "today", lambda: date(2024, 4, 1))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run_cli(argv):
    try:
        return cli.main(argv)
    except SystemExit as exc:
        return exc.code


def test_hidden_archives_items_completed_before_date(tmp_path, capsys):
    store = tmp_path / "todo.json"
    write_json(store, SAMPLE)
    rc = run_cli(["--store", str(store), "archive", "--before", "2024-03-01"])
    assert rc == 0
    assert capsys.readouterr().out == "Archived 3 item(s).\n"
    assert read_json(store) == [SAMPLE[0], SAMPLE[2], SAMPLE[4], SAMPLE[5]]
    assert read_json(tmp_path / "archive.json") == [SAMPLE[1], SAMPLE[3], SAMPLE[6]]


def test_hidden_single_item_message(tmp_path, capsys):
    store = tmp_path / "todo.json"
    write_json(store, SAMPLE)
    assert run_cli(["--store", str(store), "archive", "--before", "2024-01-01"]) == 0
    assert capsys.readouterr().out == "Archived 1 item(s).\n"
    assert read_json(tmp_path / "archive.json") == [SAMPLE[6]]


def test_hidden_boundary_date_is_not_archived(tmp_path, capsys):
    store = tmp_path / "todo.json"
    write_json(store, [item(1, "a", True, completed="2024-03-01")])
    assert run_cli(["--store", str(store), "archive", "--before", "2024-03-01"]) == 0
    assert capsys.readouterr().out == "Archived 0 item(s).\n"
    assert run_cli(["--store", str(store), "archive", "--before", "2024-03-02"]) == 0
    assert capsys.readouterr().out == "Archived 1 item(s).\n"
    assert read_json(store) == []


def test_hidden_pending_items_never_archived(tmp_path, capsys):
    store = tmp_path / "todo.json"
    write_json(store, [item(1, "a"), item(2, "b", created="2020-01-01")])
    assert run_cli(["--store", str(store), "archive", "--before", "2030-01-01"]) == 0
    assert capsys.readouterr().out == "Archived 0 item(s).\n"
    assert read_json(store) == [item(1, "a"), item(2, "b", created="2020-01-01")]


def test_hidden_nothing_to_archive_touches_nothing(tmp_path, capsys):
    store = tmp_path / "todo.json"
    write_json(store, SAMPLE)
    before = store.read_bytes()
    assert run_cli(["--store", str(store), "archive", "--before", "2023-01-01"]) == 0
    assert capsys.readouterr().out == "Archived 0 item(s).\n"
    assert store.read_bytes() == before
    assert not (tmp_path / "archive.json").exists()


def test_hidden_appends_to_existing_archive(tmp_path, capsys):
    store = tmp_path / "todo.json"
    old = [item(40, "Ancient", True, created="2022-01-01", completed="2022-02-02")]
    write_json(tmp_path / "archive.json", old)
    write_json(store, SAMPLE)
    assert run_cli(["--store", str(store), "archive", "--before", "2024-02-15"]) == 0
    assert capsys.readouterr().out == "Archived 2 item(s).\n"
    assert read_json(tmp_path / "archive.json") == old + [SAMPLE[1], SAMPLE[6]]
    assert run_cli(["--store", str(store), "archive", "--before", "2024-12-31"]) == 0
    assert capsys.readouterr().out == "Archived 3 item(s).\n"
    assert read_json(tmp_path / "archive.json") == old + [
        SAMPLE[1],
        SAMPLE[6],
        SAMPLE[2],
        SAMPLE[3],
        SAMPLE[5],
    ]
    assert read_json(store) == [SAMPLE[0], SAMPLE[4]]


def test_hidden_archive_next_to_store_in_subdir(tmp_path, capsys, monkeypatch):
    sub = tmp_path / "data" / "lists"
    sub.mkdir(parents=True)
    store = sub / "work.json"
    write_json(store, SAMPLE)
    monkeypatch.chdir(tmp_path)
    assert run_cli(["--store", str(store), "archive", "--before", "2024-03-01"]) == 0
    assert (sub / "archive.json").exists()
    assert not (tmp_path / "archive.json").exists()
    assert len(read_json(sub / "archive.json")) == 3


def test_hidden_relative_store_path(tmp_path, capsys, monkeypatch):
    (tmp_path / "lists").mkdir()
    write_json(tmp_path / "lists" / "todo.json", SAMPLE)
    monkeypatch.chdir(tmp_path)
    assert run_cli(["--store", "lists/todo.json", "archive", "--before", "2024-03-01"]) == 0
    assert capsys.readouterr().out == "Archived 3 item(s).\n"
    assert len(read_json(tmp_path / "lists" / "archive.json")) == 3


def test_hidden_list_after_archive(tmp_path, capsys):
    store = tmp_path / "todo.json"
    write_json(store, SAMPLE)
    run_cli(["--store", str(store), "archive", "--before", "2024-03-10"])
    capsys.readouterr()
    assert run_cli(["--store", str(store), "list"]) == 0
    assert capsys.readouterr().out == (
        "  1 [ ] Buy milk\n  5 [ ] Fix bike\n  6 [x] Renew passport (done 2024-03-15)\n"
    )


@pytest.mark.parametrize("bad", ["2024-13-01", "2024-02-30", "yesterday", "03/01/2024", ""])
def test_hidden_invalid_date(tmp_path, capsys, bad):
    store = tmp_path / "todo.json"
    write_json(store, SAMPLE)
    before = store.read_bytes()
    rc = run_cli(["--store", str(store), "archive", "--before", bad])
    assert rc == 2
    out, err = capsys.readouterr()
    assert err.strip()
    assert "Archived" not in out
    assert store.read_bytes() == before
    assert not (tmp_path / "archive.json").exists()


def test_hidden_archive_works_with_add_and_done(tmp_path, capsys, monkeypatch):
    store = str(tmp_path / "todo.json")
    monkeypatch.setattr(cli, "today", lambda: date(2024, 1, 10))
    assert run_cli(["--store", store, "add", "Old", "task"]) == 0
    assert run_cli(["--store", store, "done", "1"]) == 0
    monkeypatch.setattr(cli, "today", lambda: date(2024, 2, 10))
    assert run_cli(["--store", store, "add", "Newer"]) == 0
    assert run_cli(["--store", store, "done", "2"]) == 0
    assert run_cli(["--store", store, "add", "Open"]) == 0
    capsys.readouterr()
    assert run_cli(["--store", store, "archive", "--before", "2024-02-01"]) == 0
    assert capsys.readouterr().out == "Archived 1 item(s).\n"
    assert read_json(tmp_path / "archive.json") == [
        item(1, "Old task", True, created="2024-01-10", completed="2024-01-10")
    ]
    assert [d["id"] for d in read_json(tmp_path / "todo.json")] == [2, 3]
