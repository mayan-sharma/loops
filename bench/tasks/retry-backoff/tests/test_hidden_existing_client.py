import pytest

from parcelapi import ApiError, NotFoundError, ParcelClient, Response, TrackingEvent, TransientError

class ScriptedTransport:
    """Replays queued outcomes: a Response is returned, an exception is raised."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []

    def request(self, method, path, body=None):
        self.requests.append((method, path, body))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def tracking_body(*statuses):
    return {
        "events": [
            {"timestamp": f"2024-05-0{i + 1}T09:00:00Z", "status": s, "location": "Leeds"}
            for i, s in enumerate(statuses)
        ]
    }


def ok_tracking(*statuses):
    return Response(200, tracking_body(*statuses))


def test_hidden_track_parses_events():
    transport = ScriptedTransport(ok_tracking("accepted", "in transit"))
    events = ParcelClient(transport).track("CX1")
    assert events == [
        TrackingEvent("2024-05-01T09:00:00Z", "accepted", "Leeds"),
        TrackingEvent("2024-05-02T09:00:00Z", "in transit", "Leeds"),
    ]
    assert transport.requests == [("GET", "/tracking/CX1", None)]


def test_hidden_tracking_number_is_quoted():
    transport = ScriptedTransport(ok_tracking())
    ParcelClient(transport).track("CX 1/2")
    assert transport.requests[0][1] == "/tracking/CX%201/2"


def test_hidden_get_shipment():
    transport = ScriptedTransport(Response(200, {"id": "S1", "state": "booked"}))
    assert ParcelClient(transport).get_shipment("S1") == {"id": "S1", "state": "booked"}


def test_hidden_create_shipment_posts_body():
    transport = ScriptedTransport(Response(201, {"id": "S2"}))
    result = ParcelClient(transport).create_shipment({"name": "Ada"}, [{"weight_kg": 1}])
    assert result == {"id": "S2"}
    assert transport.requests == [
        ("POST", "/shipments", {"recipient": {"name": "Ada"}, "parcels": [{"weight_kg": 1}]})
    ]


@pytest.mark.parametrize(
    "status, error",
    [(404, NotFoundError), (503, TransientError), (429, TransientError), (400, ApiError)],
)
def test_hidden_error_statuses(status, error):
    transport = ScriptedTransport(Response(status, {"error": "nope"}))
    with pytest.raises(error) as info:
        ParcelClient(transport).get_shipment("S1")
    assert info.value.status == status
    assert info.value.message == "nope"
