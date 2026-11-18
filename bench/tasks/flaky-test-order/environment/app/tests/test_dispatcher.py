import pytest

from alertflow import Digest, Dispatcher, UnknownChannel, make_event, render


def test_new_dispatcher_has_only_the_log_channel():
    assert Dispatcher().channels() == ["log"]


def test_log_channel():
    dispatcher = Dispatcher()
    line = dispatcher.dispatch("log", make_event("deploy", "v1.2 deployed", tags=["release"]))
    assert line == "INFO deploy: v1.2 deployed"
    assert dispatcher.log == ["INFO deploy: v1.2 deployed"]


def test_unknown_channel():
    with pytest.raises(UnknownChannel):
        Dispatcher().dispatch("sms", make_event("deploy", "v1.2 deployed", tags=[]))


def test_register_localised_channel():
    dispatcher = Dispatcher()
    dispatcher.register("pager-de", lambda event: render("disk_full", event, locale="de"))
    event = make_event("disk_full", "disk full", severity="critical", tags=["db"],
                       host="db-1", usage=95)
    assert dispatcher.dispatch("pager-de", event) == "Festplatte voll auf db-1: 95 % belegt"
    assert dispatcher.channels() == ["log", "pager-de"]


def test_digest_channel():
    digest = Digest("Pager")
    dispatcher = Dispatcher()
    dispatcher.register("digest", digest.add)
    dispatcher.dispatch("digest", make_event("db_down", "db down", severity="critical", tags=["db"]))
    assert digest.events[-1].kind == "db_down"
    assert digest.worst() == "critical"


def test_log_channel_cannot_be_removed():
    with pytest.raises(ValueError):
        Dispatcher().unregister("log")
