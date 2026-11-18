from alertflow import Digest, Pipeline, has_tag, make_event


def test_empty_digest():
    assert Digest("Nightly").summary() == "Nightly: no alerts"
    assert Digest("Nightly").worst() is None
    assert len(Digest("Nightly")) == 0


def test_add_and_summary():
    digest = Digest("Nightly")
    digest.add(make_event("disk_full", "disk full", severity="critical", host="db-1", usage=97))
    digest.add(make_event("slow_query", "slow query", severity="warning", tags=["db"]))
    assert len(digest) == 2
    assert digest.summary() == "Nightly: 2 alerts (1 critical, 1 warning)"
    assert digest.worst() == "critical"


def test_digest_from_pipeline():
    events = [
        make_event("replica_lag", "replica lagging", severity="error", tags=["db"]),
        make_event("deploy", "v2.4.1 deployed", severity="info", tags=["web"]),
        make_event("slow_query", "slow query", severity="warning", tags=["db"]),
    ]
    pipeline = Pipeline().add_filter(has_tag("db"))
    digest = Digest("Database", pipeline.run(events))
    assert digest.summary() == "Database: 2 alerts (1 error, 1 warning)"


def test_single_alert_wording():
    digest = Digest("Web", [make_event("http_5xx", "5xx spike", severity="error", tags=["web"])])
    assert digest.summary() == "Web: 1 alert (1 error)"
