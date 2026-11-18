"""Order dependence reproduced with call sequences inside single tests."""

from alertflow import Digest, Dispatcher, Pipeline, has_tag, make_event, render, severity_at_least
from alertflow.dispatcher import UnknownChannel

import pytest


# --- make_event

def test_hidden_default_tags_do_not_accumulate():
    first = make_event("disk_full", "disk full")
    second = make_event("db_down", "db down")
    third = make_event("disk_full", "disk full again")
    assert first.tags == ["kind:disk_full"]
    assert second.tags == ["kind:db_down"]
    assert third.tags == ["kind:disk_full"]


def test_hidden_default_tag_lists_are_not_shared():
    first = make_event("a", "x")
    second = make_event("b", "y")
    first.tags.append("extra")
    assert second.tags == ["kind:b"]
    assert make_event("c", "z").tags == ["kind:c"]


def test_hidden_explicit_tags_still_work():
    event = make_event("slow_query", "slow", tags=["db", "eu"])
    assert event.tags == ["db", "eu", "kind:slow_query"]
    assert make_event("deploy", "v1").tags == ["kind:deploy"]


# --- render

def disk_event():
    return make_event("disk_full", "disk full", severity="critical", tags=["db"], host="db-1", usage=95)


def test_hidden_render_depends_on_locale_not_history():
    event = disk_event()
    assert render("disk_full", event, locale="de") == "Festplatte voll auf db-1: 95 % belegt"
    assert render("disk_full", event) == "Disk full on db-1: 95% used"
    assert render("disk_full", event, locale="fr") == "Disque plein sur db-1 : 95 % utilisé"
    assert render("disk_full", event, locale="en") == "Disk full on db-1: 95% used"
    assert render("disk_full", event, locale="de") == "Festplatte voll auf db-1: 95 % belegt"


def test_hidden_render_english_then_german():
    event = make_event("service_down", "down", severity="error", tags=["api"], service="billing")
    assert render("service_down", event) == "billing is down (error)"
    assert render("service_down", event, locale="de") == "billing ist ausgefallen (error)"
    assert render("service_down", event, locale="nl") == "billing is down (error)"


# --- Pipeline

def test_hidden_pipelines_are_independent():
    strict = Pipeline().add_filter(severity_at_least("critical"))
    fresh = Pipeline()
    assert fresh.filters == []
    events = [disk_event(), make_event("deploy", "v1", tags=["web"])]
    assert fresh.run(events) == events
    assert strict.run(events) == [events[0]]
    assert len(strict.filters) == 1


def test_hidden_pipeline_filters_belong_to_their_pipeline():
    a = Pipeline().add_filter(has_tag("db"))
    b = Pipeline().add_filter(has_tag("web"))
    events = [disk_event(), make_event("deploy", "v1", tags=["web"])]
    assert [e.kind for e in a.run(events)] == ["disk_full"]
    assert [e.kind for e in b.run(events)] == ["deploy"]


# --- Digest

def test_hidden_digests_are_independent():
    first = Digest("First")
    first.add(disk_event())
    second = Digest("Second")
    assert len(second) == 0
    assert second.summary() == "Second: no alerts"
    second.add(make_event("deploy", "v1", tags=[]))
    assert first.summary() == "First: 1 alert (1 critical)"
    assert second.summary() == "Second: 1 alert (1 info)"


def test_hidden_digest_with_events_still_works():
    digest = Digest("Given", [disk_event(), make_event("x", "y", severity="warning", tags=[])])
    assert digest.summary() == "Given: 2 alerts (1 critical, 1 warning)"
    assert Digest("Empty").summary() == "Empty: no alerts"


# --- Dispatcher

def test_hidden_dispatchers_have_their_own_channels():
    first = Dispatcher()
    first.register("pager", lambda event: "paged")
    second = Dispatcher()
    assert second.channels() == ["log"]
    assert first.channels() == ["log", "pager"]
    with pytest.raises(UnknownChannel):
        second.dispatch("pager", disk_event())
    assert first.dispatch("pager", disk_event()) == "paged"


def test_hidden_unregister_only_affects_one_dispatcher():
    first, second = Dispatcher(), Dispatcher()
    first.register("chat", lambda event: "a")
    second.register("chat", lambda event: "b")
    first.unregister("chat")
    assert first.channels() == ["log"]
    assert second.dispatch("chat", disk_event()) == "b"


def test_hidden_log_channel_writes_to_its_own_dispatcher():
    first = Dispatcher()
    second = Dispatcher()
    first.dispatch("log", make_event("deploy", "v1 deployed", tags=[]))
    assert first.log == ["INFO deploy: v1 deployed"]
    assert second.log == []


def test_hidden_broadcast_reaches_only_own_channels():
    first = Dispatcher()
    first.register("pager", lambda event: "paged")
    second = Dispatcher()
    assert second.broadcast(make_event("deploy", "v1", tags=[])) == {"log": "INFO deploy: v1"}
