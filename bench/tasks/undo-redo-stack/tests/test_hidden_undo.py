import random

import pytest

from editbuf import TextBuffer


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def state(buf):
    return (buf.text, buf.cursor)


def type_chars(buf, text):
    for ch in text:
        buf.type(ch)


# -- 1. typing groups are undone as a whole ---------------------------------------------


def test_hidden_issue_typed_word_undone_at_once():
    buf = TextBuffer(clock=FakeClock())
    type_chars(buf, "hello")
    assert buf.undo() is True
    assert state(buf) == ("", 0)
    assert not buf.can_undo
    assert buf.undo() is False
    assert state(buf) == ("", 0)


def test_hidden_group_in_middle_of_text():
    buf = TextBuffer("ad", clock=FakeClock())
    buf.move_to(1)
    type_chars(buf, "bc")
    assert state(buf) == ("abcd", 3)
    buf.undo()
    assert state(buf) == ("ad", 1)
    buf.redo()
    assert state(buf) == ("abcd", 3)


def test_hidden_multi_char_type_calls_merge():
    buf = TextBuffer("x", clock=FakeClock())
    buf.type("hel")
    buf.type("lo")
    buf.type(" there")
    assert buf.text == "xhello there"
    buf.undo()
    assert state(buf) == ("x", 1)


def test_hidden_groups_split_by_timeout_measured_from_last_keystroke():
    clock = FakeClock()
    buf = TextBuffer(clock=clock, group_timeout=1.0)
    for i, ch in enumerate("abcd"):
        clock.now = i * 0.75  # each keystroke 0.75s after the previous one
        buf.type(ch)
    clock.now = 3.25  # exactly group_timeout after "d" (t=2.25)
    buf.type("e")
    clock.now = 3.75
    buf.type("f")
    assert buf.text == "abcdef"
    buf.undo()
    assert state(buf) == ("abcd", 4)
    buf.undo()
    assert state(buf) == ("", 0)
    assert not buf.can_undo


def test_hidden_commit_group_and_move_split_groups():
    buf = TextBuffer(clock=FakeClock())
    type_chars(buf, "one")
    buf.commit_group()
    type_chars(buf, " two")
    buf.move_to(0)
    type_chars(buf, ">")
    buf.move_to(len(buf.text))
    type_chars(buf, "!")
    assert buf.text == ">one two!"
    buf.undo()
    assert state(buf) == (">one two", 8)
    buf.undo()
    assert state(buf) == ("one two", 0)
    buf.undo()
    assert state(buf) == ("one", 3)
    buf.undo()
    assert state(buf) == ("", 0)
    assert not buf.undo()


def test_hidden_other_edits_close_group():
    buf = TextBuffer(clock=FakeClock())
    type_chars(buf, "ab")
    buf.backspace()
    type_chars(buf, "cd")
    buf.insert("!")
    type_chars(buf, "ef")
    assert buf.text == "acd!ef"
    expected = [("acd!", 4), ("acd", 3), ("a", 1), ("ab", 2), ("", 0)]
    for want in expected:
        assert buf.undo()
        assert state(buf) == want
    assert not buf.can_undo


def test_hidden_undo_closes_group():
    buf = TextBuffer(clock=FakeClock())
    type_chars(buf, "ab")
    buf.undo()
    type_chars(buf, "c")
    assert state(buf) == ("c", 1)
    buf.undo()
    assert state(buf) == ("", 0)
    assert not buf.can_undo
    buf.redo()
    assert state(buf) == ("c", 1)


def test_hidden_redo_closes_group():
    buf = TextBuffer(clock=FakeClock())
    type_chars(buf, "ab")
    buf.undo()
    buf.redo()
    type_chars(buf, "c")
    assert buf.text == "abc"
    buf.undo()
    assert state(buf) == ("ab", 2)
    buf.undo()
    assert state(buf) == ("", 0)


# -- 2. new edits clear the redo history -------------------------------------------------


def test_hidden_issue_redo_after_new_edit():
    buf = TextBuffer(clock=FakeClock())
    buf.insert("abc")
    buf.undo()
    buf.type("X")
    assert not buf.can_redo
    assert buf.redo() is False
    assert state(buf) == ("X", 1)
    buf.undo()
    assert state(buf) == ("", 0)
    assert not buf.can_undo


@pytest.mark.parametrize(
    "edit",
    [
        lambda b: b.type("z"),
        lambda b: b.insert("zz"),
        lambda b: b.backspace(),
        lambda b: b.delete(),
        lambda b: b.replace(0, 1, "Q"),
        lambda b: b.replace(1, 1, "Q"),
    ],
    ids=["type", "insert", "backspace", "delete", "replace", "replace-insert"],
)
def test_hidden_any_edit_clears_redo(edit):
    buf = TextBuffer("hello", clock=FakeClock())
    buf.move_to(2)
    buf.insert("--")
    buf.undo()
    assert buf.can_redo
    edit(buf)
    assert not buf.can_redo
    after = state(buf)
    assert buf.redo() is False
    assert state(buf) == after
    buf.undo()
    assert state(buf) == ("hello", 2)
    assert not buf.can_undo


def test_hidden_cursor_moves_and_ignored_calls_keep_redo():
    buf = TextBuffer("abc", clock=FakeClock())
    buf.insert("d")
    buf.undo()
    buf.move_to(0)
    buf.commit_group()
    buf.backspace()  # at position 0: ignored
    buf.type("")
    buf.replace(1, 1, "")
    buf.move_to(3)
    buf.delete()  # at the end: ignored
    assert buf.can_redo
    assert buf.redo()
    assert state(buf) == ("abcd", 4)


def test_hidden_branching_history():
    buf = TextBuffer(clock=FakeClock())
    buf.insert("one ")
    buf.insert("two ")
    buf.insert("three")
    buf.undo()
    buf.undo()
    buf.insert("2")
    assert buf.text == "one 2"
    assert not buf.redo()
    buf.undo()
    buf.undo()
    assert state(buf) == ("", 0)
    assert buf.redo() and buf.redo()
    assert state(buf) == ("one 2", 5)
    assert not buf.redo()


# -- 3. the cursor goes back to where it was ---------------------------------------------


def test_hidden_issue_backspace_cursor():
    buf = TextBuffer("hello world", clock=FakeClock())
    buf.backspace(3)
    assert state(buf) == ("hello wo", 8)
    buf.undo()
    assert state(buf) == ("hello world", 11)
    buf.redo()
    assert state(buf) == ("hello wo", 8)


def test_hidden_backspace_clamped_at_start_restores_cursor():
    buf = TextBuffer("abcdef", clock=FakeClock())
    buf.move_to(2)
    buf.backspace(5)
    assert state(buf) == ("cdef", 0)
    buf.undo()
    assert state(buf) == ("abcdef", 2)


def test_hidden_replace_restores_cursor_from_elsewhere():
    buf = TextBuffer("The quick fox", clock=FakeClock())
    buf.move_to(1)
    buf.replace(4, 9, "slow")
    assert state(buf) == ("The slow fox", 8)
    buf.undo()
    assert state(buf) == ("The quick fox", 1)
    buf.redo()
    assert state(buf) == ("The slow fox", 8)


def test_hidden_replace_before_cursor_restores_cursor():
    buf = TextBuffer("aaaa bbbb", clock=FakeClock())
    buf.replace(0, 4, "c")
    assert state(buf) == ("c bbbb", 1)
    buf.undo()
    assert state(buf) == ("aaaa bbbb", 9)


def test_hidden_delete_then_backspace_sequence():
    buf = TextBuffer("0123456789", clock=FakeClock())
    buf.move_to(5)
    buf.delete(2)
    buf.backspace(2)
    assert state(buf) == ("012789", 3)
    buf.undo()
    assert state(buf) == ("01234789", 5)
    buf.undo()
    assert state(buf) == ("0123456789", 5)
    buf.redo()
    buf.redo()
    assert state(buf) == ("012789", 3)


def test_hidden_typing_then_backspace_cursor():
    buf = TextBuffer("start", clock=FakeClock())
    buf.move_to(0)
    type_chars(buf, "ab")
    buf.move_to(7)
    buf.backspace(2)
    assert state(buf) == ("absta", 5)
    buf.undo()
    assert state(buf) == ("abstart", 7)
    buf.undo()
    assert state(buf) == ("start", 0)


# -- whole-history round trips -----------------------------------------------------------


def random_edit(buf, rng):
    """Perform one edit at the current cursor that is never an ignored call."""
    n = len(buf.text)
    while True:
        kind = rng.choice(["insert", "backspace", "delete", "replace"])
        if kind == "insert":
            buf.insert(rng.choice(["x", "yz", "Hello", "\n", "  "]))
            return
        if kind == "backspace" and buf.cursor > 0:
            buf.backspace(rng.randint(1, 3))
            return
        if kind == "delete" and buf.cursor < n:
            buf.delete(rng.randint(1, 3))
            return
        if kind == "replace":
            start = rng.randint(0, n)
            end = rng.randint(start, n)
            text = rng.choice(["", "R", "new text"])
            if start == end and not text:
                continue
            buf.replace(start, end, text)
            return


@pytest.mark.parametrize("seed", range(8))
def test_hidden_undo_redo_round_trip(seed):
    rng = random.Random(seed)
    buf = TextBuffer("The cat sat on the mat.", clock=FakeClock())
    before, after = [], []
    for _ in range(25):
        if rng.random() < 0.5:
            buf.move_to(rng.randint(0, len(buf.text)))
        before.append(state(buf))
        random_edit(buf, rng)
        after.append(state(buf))
    for i in reversed(range(25)):
        assert buf.undo()
        assert state(buf) == before[i]
    assert not buf.can_undo
    for i in range(25):
        assert buf.redo()
        assert state(buf) == after[i]
    assert not buf.can_redo


def test_hidden_round_trip_with_typing_groups():
    clock = FakeClock()
    buf = TextBuffer("# Notes\n", clock=clock, group_timeout=1.0)
    snapshots = [state(buf)]
    type_chars(buf, "buy milk")
    snapshots.append(state(buf))
    clock.now = 10
    type_chars(buf, " and eggs")
    snapshots.append(state(buf))
    buf.move_to(2)
    type_chars(buf, "My ")
    snapshots.append(state(buf))
    buf.backspace(3)
    snapshots.append(state(buf))
    buf.move_to(len(buf.text))
    type_chars(buf, "\n- bread")
    snapshots.append(state(buf))
    starts = [None, ("# Notes\n", 8), ("# Notes\nbuy milk", 16), ("# Notes\nbuy milk and eggs", 2),
              ("# My Notes\nbuy milk and eggs", 5), ("# Notes\nbuy milk and eggs", 25)]
    for i in range(len(snapshots) - 1, 0, -1):
        assert buf.undo()
        assert state(buf) == starts[i]
        assert buf.text == snapshots[i - 1][0]
    assert not buf.undo()
    for i in range(1, len(snapshots)):
        assert buf.redo()
        assert state(buf) == snapshots[i]
    assert not buf.redo()
