import pytest

from alertflow import Dispatcher, TemplateError, make_event, render


def test_render_english():
    event = make_event("disk_full", "disk full", severity="critical", host="db-1", usage=95)
    assert render("disk_full", event) == "Disk full on db-1: 95% used"


def test_render_german_service():
    event = make_event("service_down", "down", severity="error", tags=["api"],
                       service="checkout-api")
    assert render("service_down", event, locale="de") == "checkout-api ist ausgefallen (error)"


def test_unknown_locale_falls_back_to_english():
    event = make_event("backup", "Backup finished", tags=[])
    assert render("generic", event, locale="nl") == "[info] Backup finished"


def test_missing_attribute():
    with pytest.raises(TemplateError, match="needs host, usage"):
        render("disk_full", make_event("disk_full", "disk full", tags=[]), locale="fr")


def test_unknown_template():
    with pytest.raises(TemplateError):
        render("nope", make_event("x", "y", tags=[]))


def test_chat_channel_renders_templates():
    dispatcher = Dispatcher()
    dispatcher.register("chat", lambda event: render("generic", event, locale="fr"))
    event = make_event("search_down", "search is down", severity="critical", tags=["api"])
    assert dispatcher.dispatch("chat", event) == "[critical] search is down"
