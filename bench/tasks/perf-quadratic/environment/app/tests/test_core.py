import pytest

from intervaltools import find_overlaps, merge_intervals, overlaps, total_covered


def test_overlaps_is_closed():
    assert overlaps((1, 3), (3, 5))
    assert not overlaps((1, 2), (3, 4))
    assert overlaps((2, 2), (1, 5))


def test_merge_basic():
    assert merge_intervals([(5, 8), (1, 3), (2, 4), (8, 9)]) == [(1, 4), (5, 9)]


def test_merge_empty():
    assert merge_intervals([]) == []


def test_merge_rejects_reversed():
    with pytest.raises(ValueError):
        merge_intervals([(1, 2), (4, 3)])


def test_find_overlaps_basic():
    assert find_overlaps([(0, 2), (10, 12)], [(2, 3), (4, 5), (11, 11)]) == [(0, 0), (1, 2)]


def test_find_overlaps_empty():
    assert find_overlaps([], [(1, 2)]) == []
    assert find_overlaps([(1, 2)], []) == []


def test_total_covered():
    assert total_covered([(0, 10), (5, 15), (20, 21)]) == 16
