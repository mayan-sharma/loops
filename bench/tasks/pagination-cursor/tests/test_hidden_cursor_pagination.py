import base64
import random

import pytest

from auditlog import Event, EventStore


def b64(text):
    return base64.urlsafe_b64encode(text.encode("ascii")).rstrip(b"=").decode("ascii")


def ev(id, ts):
    return Event(id=id, actor=f"user{id % 3}", action="update", created_at=ts)


def store_of(pairs):
    """pairs: (id, created_at), added in the given order."""
    store = EventStore()
    for id, ts in pairs:
        store.add(ev(id, ts))
    return store


def ids(page):
    return [e.id for e in page.items]


def expected_order(pairs):
    return [id for id, ts in sorted(pairs, key=lambda p: (p[1], p[0]))]


def walk_forward(store, limit):
    pages = [store.list_page(limit=limit)]
    while pages[-1].next_cursor is not None:
        pages.append(store.list_page(limit=limit, after=pages[-1].next_cursor))
        assert len(pages) < 1000
    return pages


def bursty_pairs(seed=7, n=60):
    rng = random.Random(seed)
    pairs = []
    ts = 1_700_000_000
    for id in range(1, n + 1):
        if rng.random() < 0.3:
            ts += rng.randrange(1, 4)
        pairs.append((id, ts))
    rng.shuffle(pairs)
    return pairs


def test_hidden_issue_repro_same_second():
    store = store_of([(i, 1_700_000_000) for i in range(1, 6)])
    page = store.list_page(limit=2)
    assert ids(page) == [1, 2]
    page = store.list_page(limit=2, after=page.next_cursor)
    assert ids(page) == [3, 4]
    page = store.list_page(limit=2, after=page.next_cursor)
    assert ids(page) == [5]
    assert page.next_cursor is None
    assert [e.id for e in store.iter_all(page_size=2)] == [1, 2, 3, 4, 5]


def test_hidden_ties_ordered_by_id_not_insertion():
    pairs = [(9, 100), (3, 100), (7, 50), (1, 100), (4, 50), (2, 200)]
    store = store_of(pairs)
    assert ids(store.list_page(limit=100)) == [4, 7, 1, 3, 9, 2]


@pytest.mark.parametrize("limit", [1, 2, 3, 7, 10, 60, 100])
def test_hidden_forward_walk_visits_every_event_once(limit):
    pairs = bursty_pairs()
    store = store_of(pairs)
    pages = walk_forward(store, limit)
    seen = [id for page in pages for id in ids(page)]
    assert seen == expected_order(pairs)
    assert all(len(p.items) == limit for p in pages[:-1])
    assert pages[0].prev_cursor is None
    assert all(p.prev_cursor is not None for p in pages[1:])


@pytest.mark.parametrize("page_size", [1, 4, 9, 50])
def test_hidden_iter_all_with_bursts(page_size):
    pairs = bursty_pairs(seed=11, n=45)
    store = store_of(pairs)
    assert [e.id for e in store.iter_all(page_size=page_size)] == expected_order(pairs)


def test_hidden_cursor_format():
    from auditlog import decode_cursor, encode_cursor

    event = Event(id=42, actor="ana", action="login", created_at=1700000000)
    assert encode_cursor(event) == "MTcwMDAwMDAwMHw0Mg"
    assert decode_cursor("MTcwMDAwMDAwMHw0Mg") == (1700000000, 42)
    assert encode_cursor(ev(1, 0)) == b64("0|1")
    assert "=" not in encode_cursor(ev(1, 0))
    assert decode_cursor(b64("0|1")) == (0, 1)


def test_hidden_cursor_helpers_in_cursor_module():
    from auditlog.cursor import InvalidCursor, decode_cursor, encode_cursor

    assert decode_cursor(encode_cursor(ev(123, 456))) == (456, 123)
    with pytest.raises(InvalidCursor):
        decode_cursor("")


def test_hidden_page_cursors_use_format():
    store = store_of([(1, 10), (2, 10), (3, 10), (4, 20)])
    page = store.list_page(limit=2)
    assert page.next_cursor == b64("10|2")
    assert page.prev_cursor is None
    page = store.list_page(limit=2, after=page.next_cursor)
    assert ids(page) == [3, 4]
    assert page.prev_cursor == b64("10|3")
    assert page.next_cursor is None


INVALID = [
    "",
    "!!!",
    "not a cursor",
    "MTcwMDAwMDAwMHw0Mg==",
    "MTcw%3D",
    b64("1700000000"),
    b64("abc|1"),
    b64("5|"),
    b64("|5"),
    b64("1|2|3"),
    b64("1.5|2"),
    b64("-1|2"),
    base64.urlsafe_b64encode(b"\xff\xfe|1").rstrip(b"=").decode("ascii"),
]


@pytest.mark.parametrize("token", INVALID)
def test_hidden_decode_rejects_invalid(token):
    from auditlog import InvalidCursor, decode_cursor

    with pytest.raises(InvalidCursor):
        decode_cursor(token)


@pytest.mark.parametrize("token", ["!!!", b64("1700000000"), b64("1|2|3")])
def test_hidden_list_page_rejects_invalid(token):
    from auditlog import InvalidCursor

    store = store_of([(1, 10), (2, 20)])
    with pytest.raises(InvalidCursor):
        store.list_page(after=token)
    with pytest.raises(InvalidCursor):
        store.list_page(before=token)


def test_hidden_invalid_cursor_is_value_error():
    from auditlog import InvalidCursor

    assert issubclass(InvalidCursor, ValueError)


def test_hidden_before_returns_events_right_before_cursor():
    store = store_of([(i, i * 10) for i in range(1, 11)])
    page = store.list_page(limit=3, before=b64("80|8"))
    assert ids(page) == [5, 6, 7]
    assert page.prev_cursor == b64("50|5")
    assert page.next_cursor == b64("70|7")


def test_hidden_before_reaching_start():
    store = store_of([(i, i * 10) for i in range(1, 11)])
    page = store.list_page(limit=3, before=b64("30|3"))
    assert ids(page) == [1, 2]
    assert page.prev_cursor is None
    assert page.next_cursor == b64("20|2")
    page = store.list_page(limit=3, before=b64("10|1"))
    assert page.items == [] and page.prev_cursor is None and page.next_cursor is None


def test_hidden_before_within_a_burst():
    store = store_of([(1, 5), (2, 7), (3, 7), (4, 7), (5, 7), (6, 9)])
    page = store.list_page(limit=2, before=b64("7|5"))
    assert ids(page) == [3, 4]
    page = store.list_page(limit=2, before=page.prev_cursor)
    assert ids(page) == [1, 2]
    assert page.prev_cursor is None


@pytest.mark.parametrize("limit", [1, 3, 8, 25])
def test_hidden_backward_walk_retraces_forward_pages(limit):
    pairs = bursty_pairs(seed=3, n=50)
    store = store_of(pairs)
    forward = walk_forward(store, limit)
    backward = [forward[-1]]
    while backward[-1].prev_cursor is not None:
        backward.append(store.list_page(limit=limit, before=backward[-1].prev_cursor))
        assert len(backward) <= len(forward)
    assert [ids(p) for p in reversed(backward)] == [ids(p) for p in forward]


def test_hidden_cursor_survives_deleted_event():
    store = store_of([(1, 10), (2, 10), (3, 10), (4, 10), (5, 20)])
    page = store.list_page(limit=2)
    store.delete(2)
    page = store.list_page(limit=2, after=page.next_cursor)
    assert ids(page) == [3, 4]
    store.delete(4)
    page = store.list_page(limit=5, before=b64("10|4"))
    assert ids(page) == [1, 3]
    assert ids(store.list_page(limit=5, after=b64("10|4"))) == [5]


def test_hidden_cursor_past_the_end():
    store = store_of([(1, 10), (2, 20)])
    page = store.list_page(limit=5, after=b64("999|1"))
    assert page.items == [] and page.next_cursor is None and page.prev_cursor is None
    page = store.list_page(limit=5, before=b64("999|1"))
    assert ids(page) == [1, 2]
    assert page.prev_cursor is None and page.next_cursor is None


def test_hidden_page_ending_exactly_at_last_event():
    store = store_of([(1, 10), (2, 10), (3, 10), (4, 10)])
    page = store.list_page(limit=2, after=b64("10|2"))
    assert ids(page) == [3, 4]
    assert page.next_cursor is None
    assert page.prev_cursor == b64("10|3")


def test_hidden_new_events_in_same_second_after_cursor():
    store = store_of([(1, 10), (2, 10)])
    assert store.list_page(limit=2).next_cursor is None
    store.add(ev(3, 10))
    store.add(ev(4, 11))
    cursor = store.list_page(limit=2).next_cursor
    assert cursor == b64("10|2")
    assert ids(store.list_page(limit=10, after=cursor)) == [3, 4]
