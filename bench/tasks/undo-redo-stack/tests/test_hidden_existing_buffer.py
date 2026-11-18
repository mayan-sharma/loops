import pytest

from editbuf import TextBuffer


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


def test_hidden_new_buffer_cursor_at_end():
    buf = TextBuffer("abc")
    assert buf.text == "abc"
    assert buf.cursor == 3
    assert not buf.can_undo and not buf.can_redo


def test_hidden_editing_moves_cursor():
    buf = TextBuffer("hello world", clock=FakeClock())
    buf.move_to(5)
    buf.insert(",")
    assert (buf.text, buf.cursor) == ("hello, world", 6)
    buf.backspace(3)
    assert (buf.text, buf.cursor) == ("hel world", 3)
    buf.delete(2)
    assert (buf.text, buf.cursor) == ("helorld", 3)
    buf.replace(0, 3, "W")
    assert (buf.text, buf.cursor) == ("World", 1)


def test_hidden_backspace_and_delete_stop_at_edges():
    buf = TextBuffer("ab", clock=FakeClock())
    buf.backspace(5)
    assert (buf.text, buf.cursor) == ("", 0)
    buf = TextBuffer("ab", clock=FakeClock())
    buf.move_to(1)
    buf.delete(9)
    assert (buf.text, buf.cursor) == ("a", 1)


def test_hidden_out_of_range():
    buf = TextBuffer("abc")
    with pytest.raises(ValueError):
        buf.move_to(4)
    with pytest.raises(ValueError):
        buf.replace(2, 1, "x")


def test_hidden_undo_redo_paste():
    buf = TextBuffer("ab", clock=FakeClock())
    buf.move_to(1)
    buf.insert("XYZ")
    assert buf.undo()
    assert (buf.text, buf.cursor) == ("ab", 1)
    assert buf.can_redo
    assert buf.redo()
    assert (buf.text, buf.cursor) == ("aXYZb", 4)
    assert not buf.redo()


def test_hidden_undo_forward_delete():
    buf = TextBuffer("abcdef", clock=FakeClock())
    buf.move_to(2)
    buf.delete(2)
    assert buf.undo()
    assert (buf.text, buf.cursor) == ("abcdef", 2)


def test_hidden_nothing_to_undo():
    buf = TextBuffer("x")
    assert not buf.undo()
    assert buf.text == "x"


def test_hidden_typing_after_pause_is_separate_step():
    clock = FakeClock()
    buf = TextBuffer(clock=clock, group_timeout=1.0)
    buf.type("a")
    clock.now = 5
    buf.type("b")
    assert buf.text == "ab"
    buf.undo()
    assert (buf.text, buf.cursor) == ("a", 1)
