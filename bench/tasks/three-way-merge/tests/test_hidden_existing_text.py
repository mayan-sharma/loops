from minivcs import ensure_newline, join_lines, split_lines
from minivcs.text import count_lines


def test_hidden_split_keeps_newlines():
    assert split_lines("a\nb\n") == ["a\n", "b\n"]


def test_hidden_split_last_line_without_newline():
    assert split_lines("a\nb") == ["a\n", "b"]


def test_hidden_split_empty_and_blank_lines():
    assert split_lines("") == []
    assert split_lines("\n") == ["\n"]
    assert split_lines("a\n\n\nb\n") == ["a\n", "\n", "\n", "b\n"]


def test_hidden_split_only_on_lf():
    assert split_lines("a\r\nb\r\n") == ["a\r\n", "b\r\n"]
    assert split_lines("a\rb") == ["a\rb"]


def test_hidden_join_is_inverse():
    for text in ["", "x", "x\n", "a\nb", "a\n\nb\n", "a\r\nb\r\n"]:
        assert join_lines(split_lines(text)) == text


def test_hidden_ensure_newline():
    assert ensure_newline("a") == "a\n"
    assert ensure_newline("a\n") == "a\n"
    assert ensure_newline("") == "\n"


def test_hidden_count_lines():
    assert count_lines("") == 0
    assert count_lines("a\nb") == 2
    assert count_lines("a\nb\n") == 2
