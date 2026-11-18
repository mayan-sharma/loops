import pytest

from alertflow import make_event


def test_make_event_default_tags():
    event = make_event("disk_full", "disk full on db-1")
    assert event.tags == ["kind:disk_full"]
    assert event.severity == "info"
    assert event.attrs == {}


def test_make_event_with_tags_and_attrs():
    event = make_event("slow_query", "slow query", severity="warning", tags=["db", "eu"],
                       host="db-2", ms=1200)
    assert event.tags == ["db", "eu", "kind:slow_query"]
    assert event.attrs == {"host": "db-2", "ms": 1200}
    assert event.has_tag("eu")
    assert not event.has_tag("us")


def test_unknown_severity():
    with pytest.raises(ValueError, match="unknown severity 'loud'"):
        make_event("noise", "very loud", severity="loud", tags=[])
