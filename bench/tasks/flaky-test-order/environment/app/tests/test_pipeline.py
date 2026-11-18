from alertflow import Pipeline, has_tag, kind_in, make_event, severity_at_least


def sample():
    return [
        make_event("db_down", "primary unreachable", severity="critical", tags=["db"]),
        make_event("deploy", "v2.4.1 deployed", severity="info", tags=["web"]),
        make_event("disk_full", "disk full", severity="error", tags=["host"]),
        make_event("slow_query", "slow query", severity="warning", tags=["db"]),
    ]


def test_new_pipeline_passes_everything():
    events = sample()
    assert Pipeline().filters == []
    assert Pipeline().run(events) == events


def test_severity_filter():
    pipeline = Pipeline().add_filter(severity_at_least("error"))
    assert [e.kind for e in pipeline.run(sample())] == ["db_down", "disk_full"]


def test_filters_combine():
    pipeline = Pipeline().add_filter(severity_at_least("error")).add_filter(has_tag("db"))
    assert [e.kind for e in pipeline.run(sample())] == ["db_down"]


def test_kind_filter():
    check = kind_in("deploy", "slow_query")
    assert [e.kind for e in sample() if check(e)] == ["deploy", "slow_query"]
