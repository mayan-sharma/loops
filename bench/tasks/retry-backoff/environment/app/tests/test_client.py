import pytest

from parcelapi import ApiError, NotFoundError, ParcelClient, Response, TrackingEvent, TransientError

from fakes import ScriptedTransport, ok_tracking


def test_track_parses_events():
    transport = ScriptedTransport(ok_tracking("accepted", "in transit"))
    events = ParcelClient(transport).track("CX1")
    assert events == [
        TrackingEvent("2024-05-01T09:00:00Z", "accepted", "Leeds"),
        TrackingEvent("2024-05-02T09:00:00Z", "in transit", "Leeds"),
    ]
    assert transport.requests == [("GET", "/tracking/CX1", None)]


def test_tracking_number_is_quoted():
    transport = ScriptedTransport(ok_tracking())
    ParcelClient(transport).track("CX 1/2")
    assert transport.requests[0][1] == "/tracking/CX%201/2"


def test_get_shipment():
    transport = ScriptedTransport(Response(200, {"id": "S1", "state": "booked"}))
    assert ParcelClient(transport).get_shipment("S1") == {"id": "S1", "state": "booked"}


def test_create_shipment_posts_body():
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
def test_error_statuses(status, error):
    transport = ScriptedTransport(Response(status, {"error": "nope"}))
    with pytest.raises(error) as info:
        ParcelClient(transport).get_shipment("S1")
    assert info.value.status == status
    assert info.value.message == "nope"
