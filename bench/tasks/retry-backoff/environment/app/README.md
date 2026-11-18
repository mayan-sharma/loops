# parcelapi

A small client for the carrier's parcel API (shipments and tracking).

```python
from parcelapi import HttpTransport, ParcelClient

client = ParcelClient(HttpTransport("https://api.carrier.example/v2", token="..."))
client.create_shipment({"name": "Ada", "postcode": "N1 9GU"}, [{"weight_kg": 1.2}])
for event in client.track("CX123456789GB"):
    print(event.timestamp, event.status, event.location)
```

Errors (`parcelapi/errors.py`): `ConnectionFailed` when no response arrives, `NotFoundError`
for 404, `TransientError` for 429/502/503/504, `ApiError` for any other error status. All
derive from `ParcelApiError`.

Tests use a scripted fake transport (`tests/fakes.py`), never the network. Run them with
`python -m pytest tests`.
