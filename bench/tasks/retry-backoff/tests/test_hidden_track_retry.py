import random

import pytest

from parcelapi import (
    ApiError,
    ConnectionFailed,
    NotFoundError,
    ParcelClient,
    Response,
    TrackingEvent,
    TransientError,
)


class ScriptedTransport:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def request(self, method, path, body=None):
        self.requests.append((method, path, body))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def ok_tracking(*statuses):
    return Response(
        200,
        {
            "events": [
                {"timestamp": f"2024-05-0{i + 1}T09:00:00Z", "status": s, "location": "Leeds"}
                for i, s in enumerate(statuses)
            ]
        },
    )


def jittered(seed, caps):
    rng = random.Random(seed)
    return [rng.uniform(0, c) for c in caps]


def test_hidden_track_retries_transient_then_succeeds():
    sleeps = []
    transport = ScriptedTransport(
        Response(503, {"error": "busy"}),
        ConnectionFailed("reset"),
        Response(429),
        ok_tracking("delivered"),
    )
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(7))
    assert client.track("CX9") == [TrackingEvent("2024-05-01T09:00:00Z", "delivered", "Leeds")]
    assert transport.requests == [("GET", "/tracking/CX9", None)] * 4
    assert sleeps == jittered(7, [0.5, 1.0, 2.0])


def test_hidden_track_gives_up_after_four_attempts():
    sleeps = []
    last = Response(502, {"error": "bad gateway"})
    transport = ScriptedTransport(Response(503), Response(504), ConnectionFailed("x"), last, ok_tracking())
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(3))
    with pytest.raises(TransientError) as info:
        client.track("CX9")
    assert info.value.status == 502
    assert len(transport.requests) == 4
    assert sleeps == jittered(3, [0.5, 1.0, 2.0])


def test_hidden_track_last_connection_failure_raised():
    sleeps = []
    final = ConnectionFailed("final")
    transport = ScriptedTransport(Response(503), Response(503), Response(503), final)
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(0))
    with pytest.raises(ConnectionFailed) as info:
        client.track("CX9")
    assert info.value is final
    assert len(sleeps) == 3


def test_hidden_track_success_first_try_no_sleep():
    sleeps = []
    transport = ScriptedTransport(ok_tracking("accepted"))
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(0))
    assert len(client.track("CX1")) == 1
    assert sleeps == []


def test_hidden_track_not_found_not_retried():
    sleeps = []
    transport = ScriptedTransport(Response(404, {"error": "unknown"}), ok_tracking())
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(0))
    with pytest.raises(NotFoundError):
        client.track("NOPE")
    assert len(transport.requests) == 1
    assert sleeps == []


def test_hidden_track_other_api_error_not_retried():
    sleeps = []
    transport = ScriptedTransport(Response(503), Response(400, {"error": "bad number"}), ok_tracking())
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(5))
    with pytest.raises(ApiError) as info:
        client.track("??")
    assert info.value.status == 400
    assert len(transport.requests) == 2
    assert sleeps == jittered(5, [0.5])


def test_hidden_create_shipment_never_retried():
    sleeps = []
    transport = ScriptedTransport(Response(503), Response(201, {"id": "S1"}))
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(0))
    with pytest.raises(TransientError):
        client.create_shipment({"name": "Ada"}, [{"weight_kg": 1}])
    assert len(transport.requests) == 1
    assert sleeps == []


def test_hidden_get_shipment_never_retried():
    sleeps = []
    transport = ScriptedTransport(ConnectionFailed("down"), Response(200, {"id": "S1"}))
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(0))
    with pytest.raises(ConnectionFailed):
        client.get_shipment("S1")
    assert len(transport.requests) == 1
    assert sleeps == []


def test_hidden_client_rng_shared_across_track_calls():
    sleeps = []
    transport = ScriptedTransport(Response(503), ok_tracking(), Response(503), ok_tracking())
    client = ParcelClient(transport, sleep=sleeps.append, rng=random.Random(11))
    client.track("A")
    client.track("B")
    rng = random.Random(11)
    assert sleeps == [rng.uniform(0, 0.5), rng.uniform(0, 0.5)]


def test_hidden_client_default_rng_and_positional_transport():
    sleeps = []
    transport = ScriptedTransport(Response(503), Response(503), ok_tracking())
    client = ParcelClient(transport, sleep=sleeps.append)
    client.track("A")
    assert len(sleeps) == 2
    assert 0 <= sleeps[0] <= 0.5 and 0 <= sleeps[1] <= 1.0
