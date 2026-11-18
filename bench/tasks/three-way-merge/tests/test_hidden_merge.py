import dataclasses


def merge(base, ours, theirs):
    from minivcs.merge import merge3

    return merge3(base, ours, theirs)


def conflict(start, base, ours, theirs):
    from minivcs.merge import Conflict

    return Conflict(start, base, ours, theirs)


def block(ours, base, theirs):
    return ("<<<<<<< ours\n" + ours + "||||||| base\n" + base + "=======\n" + theirs
            + ">>>>>>> theirs\n")


def test_hidden_exports():
    import minivcs
    from minivcs import merge as merge_module

    assert minivcs.merge3 is merge_module.merge3
    assert minivcs.MergeResult is merge_module.MergeResult
    assert minivcs.Conflict is merge_module.Conflict


def test_hidden_dataclass_fields():
    from minivcs.merge import Conflict, MergeResult

    assert [f.name for f in dataclasses.fields(MergeResult)] == ["text", "conflicts"]
    assert [f.name for f in dataclasses.fields(Conflict)] == ["start", "base", "ours", "theirs"]


def test_hidden_nothing_changed():
    r = merge("a\nb\nc\n", "a\nb\nc\n", "a\nb\nc\n")
    assert r.text == "a\nb\nc\n"
    assert r.conflicts == []
    assert r.clean is True


def test_hidden_all_empty():
    r = merge("", "", "")
    assert r.text == ""
    assert r.clean


def test_hidden_only_ours_changed():
    r = merge("a\nb\nc\n", "a\nB\nc\nd\n", "a\nb\nc\n")
    assert r.text == "a\nB\nc\nd\n"
    assert r.clean


def test_hidden_only_theirs_changed():
    r = merge("a\nb\nc\n", "a\nb\nc\n", "x\na\nc\n")
    assert r.text == "x\na\nc\n"
    assert r.clean


def test_hidden_non_overlapping_changes():
    r = merge("a\nb\nc\nd\ne\n", "a\nB\nc\nd\ne\n", "a\nb\nc\nD\ne\n")
    assert r.text == "a\nB\nc\nD\ne\n"
    assert r.conflicts == []


def test_hidden_additions_at_both_ends():
    r = merge("a\nb\nc\nd\n", "a\nb\nc\nd\nours end\n", "theirs start\na\nb\nc\nd\n")
    assert r.text == "theirs start\na\nb\nc\nd\nours end\n"
    assert r.clean


def test_hidden_identical_change_on_both_sides():
    r = merge("a\nb\nc\n", "a\nB\nc\n", "a\nB\nc\n")
    assert r.text == "a\nB\nc\n"
    assert r.clean


def test_hidden_identical_deletion_on_both_sides():
    r = merge("a\nb\nc\n", "a\nc\n", "a\nc\n")
    assert r.text == "a\nc\n"
    assert r.clean


def test_hidden_both_delete_everything():
    r = merge("a\nb\n", "", "")
    assert r.text == ""
    assert r.clean


def test_hidden_deletion_and_distant_edit():
    r = merge("h\n1\n2\n3\nm\nq\n", "h\nm\nq\n", "h\n1\n2\n3\nm\nQ\n")
    assert r.text == "h\nm\nQ\n"
    assert r.clean


def test_hidden_same_insertion_then_more_on_one_side():
    r = merge("a\nb\nc\n", "a\nb\nX\nc\n", "a\nb\nX\nc\nY\n")
    assert r.text == "a\nb\nX\nc\nY\n"
    assert r.clean


def test_hidden_conflicting_edit():
    r = merge("a\nb\nc\n", "a\nours\nc\n", "a\ntheirs\nc\n")
    assert r.text == "a\n" + block("ours\n", "b\n", "theirs\n") + "c\n"
    assert r.conflicts == [conflict(1, ["b\n"], ["ours\n"], ["theirs\n"])]
    assert r.clean is False


def test_hidden_adjacent_edits_conflict():
    r = merge("a\nb\nc\nd\n", "a\nX\nc\nd\n", "a\nb\nY\nd\n")
    assert r.text == "a\n" + block("X\nc\n", "b\nc\n", "b\nY\n") + "d\n"
    assert r.conflicts == [conflict(1, ["b\n", "c\n"], ["X\n", "c\n"], ["b\n", "Y\n"])]


def test_hidden_insertion_next_to_edit_conflicts():
    r = merge("a\nb\nc\n", "a\nN\nb\nc\n", "a\nB\nc\n")
    assert r.text == "a\n" + block("N\nb\n", "b\n", "B\n") + "c\n"
    assert r.conflicts == [conflict(1, ["b\n"], ["N\n", "b\n"], ["B\n"])]


def test_hidden_different_insertions_at_same_place():
    r = merge("a\nb\n", "a\nx\nb\n", "a\ny\nb\n")
    assert r.text == "a\n" + block("x\n", "", "y\n") + "b\n"
    assert r.conflicts == [conflict(1, [], ["x\n"], ["y\n"])]


def test_hidden_delete_versus_edit():
    r = merge("a\nb\nc\n", "a\nc\n", "a\nB\nc\n")
    assert r.text == "a\n" + block("", "b\n", "B\n") + "c\n"
    assert r.conflicts == [conflict(1, ["b\n"], [], ["B\n"])]


def test_hidden_edit_versus_delete():
    r = merge("a\nb\nc\n", "a\nB\nc\n", "a\nc\n")
    assert r.text == "a\n" + block("B\n", "b\n", "") + "c\n"
    assert r.conflicts == [conflict(1, ["b\n"], ["B\n"], [])]


def test_hidden_empty_base_different_additions():
    r = merge("", "x\n", "y\n")
    assert r.text == block("x\n", "", "y\n")
    assert r.conflicts == [conflict(0, [], ["x\n"], ["y\n"])]


def test_hidden_empty_base_same_addition():
    r = merge("", "x\ny\n", "x\ny\n")
    assert r.text == "x\ny\n"
    assert r.clean


def test_hidden_whole_file_conflict():
    r = merge("a\nb\n", "", "a\nb\nc\n")
    assert r.text == block("", "a\nb\n", "a\nb\nc\n")
    assert r.conflicts == [conflict(0, ["a\n", "b\n"], [], ["a\n", "b\n", "c\n"])]


def test_hidden_two_conflicts_in_order():
    r = merge("1\n2\n3\n4\n5\n6\n7\n", "1\nA\n3\n4\n5\nC\n7\n", "1\nB\n3\n4\n5\nD\n7\n")
    assert r.text == ("1\n" + block("A\n", "2\n", "B\n") + "3\n4\n5\n"
                      + block("C\n", "6\n", "D\n") + "7\n")
    assert r.conflicts == [
        conflict(1, ["2\n"], ["A\n"], ["B\n"]),
        conflict(5, ["6\n"], ["C\n"], ["D\n"]),
    ]


def test_hidden_conflict_and_clean_change_together():
    base = "title\nintro\nbody\nmore\nend\n"
    ours = "Title\nintro\nbody (ours)\nmore\nend\n"
    theirs = "title\nintro\nbody (theirs)\nmore\nend\nappendix\n"
    r = merge(base, ours, theirs)
    assert r.text == ("Title\nintro\n" + block("body (ours)\n", "body\n", "body (theirs)\n")
                      + "more\nend\nappendix\n")
    assert r.conflicts == [conflict(2, ["body\n"], ["body (ours)\n"], ["body (theirs)\n"])]


def test_hidden_missing_final_newline_in_conflict():
    r = merge("a\nb", "a\nB", "a\nC")
    assert r.text == "a\n" + block("B\n", "b\n", "C\n")
    assert r.conflicts == [conflict(1, ["b"], ["B"], ["C"])]


def test_hidden_missing_final_newline_kept_in_clean_merge():
    r = merge("a\nb", "A\nb", "a\nb")
    assert r.text == "A\nb"
    assert r.clean
    r = merge("a\nb\nc", "A\nb\nc", "a\nb\nC")
    assert r.text == "A\nb\nC"
    assert r.clean


def test_hidden_repeated_lines_code():
    base = ("def f():\n    x = 1\n}\n\ndef g():\n    y = 2\n}\n\n"
            "def h():\n    z = 3\n}\n")
    ours = base.replace("    x = 1\n", "    x = 10\n")
    theirs = base.replace("    z = 3\n", "    z = 30\n")
    r = merge(base, ours, theirs)
    assert r.text == base.replace("    x = 1\n", "    x = 10\n").replace("    z = 3\n",
                                                                         "    z = 30\n")
    assert r.clean


def test_hidden_large_file_with_many_blank_lines():
    base = "".join(f"item {i}\n\n" for i in range(150))
    ours = base.replace("item 10\n", "item ten\n")
    theirs = base.replace("item 140\n", "item one-forty\n")
    r = merge(base, ours, theirs)
    assert r.clean
    assert r.text == ours.replace("item 140\n", "item one-forty\n")


def test_hidden_crlf_lines_are_kept():
    r = merge("a\r\nb\r\nc\r\n", "a\r\nB\r\nc\r\n", "a\r\nb\r\nC\r\n")
    assert r.text == "a\r\n" + block("B\r\nc\r\n", "b\r\nc\r\n", "b\r\nC\r\n")
    r = merge("a\r\nb\r\nc\r\nd\r\n", "A\r\nb\r\nc\r\nd\r\n", "a\r\nb\r\nc\r\nD\r\n")
    assert r.text == "A\r\nb\r\nc\r\nD\r\n"
