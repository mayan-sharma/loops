from minivcs import Hunk, diff_hunks, diff_stats, unified_diff


def test_hidden_no_changes():
    assert diff_hunks("a\nb\n", "a\nb\n") == []
    assert diff_stats("a\nb\n", "a\nb\n") == (0, 0)
    assert unified_diff("a\nb\n", "a\nb\n") == ""


def test_hidden_replace_hunk():
    assert diff_hunks("a\nb\nc\n", "a\nB\nc\n") == [Hunk("replace", 1, 2, 1, 2)]


def test_hidden_insert_and_delete_hunks():
    assert diff_hunks("a\nc\n", "a\nb\nc\n") == [Hunk("insert", 1, 1, 1, 2)]
    assert diff_hunks("a\nb\nc\n", "a\nc\n") == [Hunk("delete", 1, 2, 1, 1)]


def test_hidden_stats():
    assert diff_stats("a\nb\nc\n", "a\nB\nc\nd\n") == (2, 1)
    assert diff_stats("", "x\ny\n") == (2, 0)


def test_hidden_unified_diff():
    out = unified_diff("a\nb\nc\n", "a\nB\nc\n", path="notes.md")
    assert out == (
        "--- a/notes.md\n"
        "+++ b/notes.md\n"
        "@@ -1,3 +1,3 @@\n"
        " a\n"
        "-b\n"
        "+B\n"
        " c\n"
    )


def test_hidden_unified_diff_missing_final_newline():
    out = unified_diff("a\n", "a\nb", path="f")
    assert out.endswith("+b\n\\ No newline at end of file\n")


def test_hidden_large_file_with_many_blank_lines_diffs_minimally():
    old = "".join(f"line {i}\n\n" for i in range(150))
    new = old.replace("line 70\n", "line seventy\n")
    assert diff_stats(old, new) == (1, 1)
