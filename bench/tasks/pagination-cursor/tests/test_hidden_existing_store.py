import pytest

from auditlog import Event, EventStore


def make_store(timestamps):
    store = EventStore()
    for i, ts in enumerate(timestamps, start=1):
        store.add(Event(id=i, actor=f"user{i}", action="login", created_at=ts))
    return store


def ids(page):
    return [e.id for e in page.items]


def test_hidden_first_page():
    store = make_store([10, 20, 30, 40, 50])
    page = store.list_page(limit=2)
    assert ids(page) == [1, 2]
    assert page.next_cursor is not None
    assert page.prev_cursor is None


def test_hidden_walk_forward():
    store = make_store([10, 20, 30, 40, 50])
    page = store.list_page(limit=2)
    page = store.list_page(limit=2, after=page.next_cursor)
    assert ids(page) == [3, 4]
    page = store.list_page(limit=2, after=page.next_cursor)
    assert ids(page) == [5]
    assert page.next_cursor is None
    assert page.prev_cursor is not None


def test_hidden_listing_is_oldest_first():
    store = make_store([50, 10, 40, 20, 30])
    assert ids(store.list_page(limit=10)) == [2, 4, 5, 3, 1]


def test_hidden_before_cursor_near_start():
    store = make_store([10, 20, 30, 40, 50])
    third = store.list_page(limit=3).items[2]
    from auditlog import encode_cursor

    page = store.list_page(limit=5, before=encode_cursor(third))
    assert ids(page) == [1, 2]
    assert page.prev_cursor is None
    assert page.next_cursor is not None


def test_hidden_iter_all():
    store = make_store([10, 20, 30, 40, 50, 60, 70])
    assert [e.id for e in store.iter_all(page_size=3)] == [1, 2, 3, 4, 5, 6, 7]


def test_hidden_empty_store():
    page = EventStore().list_page()
    assert page.items == []
    assert page.next_cursor is None and page.prev_cursor is None


def test_hidden_limit_validation():
    store = make_store([10])
    for bad in (0, 101, -1):
        with pytest.raises(ValueError):
            store.list_page(limit=bad)


def test_hidden_after_and_before_together():
    store = make_store([10, 20])
    cursor = store.list_page(limit=1).next_cursor
    with pytest.raises(ValueError):
        store.list_page(after=cursor, before=cursor)


def test_hidden_add_validation():
    store = make_store([10])
    with pytest.raises(ValueError):
        store.add(Event(id=1, actor="x", action="y", created_at=5))
    with pytest.raises(ValueError):
        store.add(Event(id=0, actor="x", action="y", created_at=5))
    with pytest.raises(ValueError):
        store.add(Event(id=9, actor="x", action="y", created_at=-1))
