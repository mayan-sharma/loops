# pulse

The in-process event bus and price cache behind the pricing dashboard. Each open browser
tab gets a `Dashboard`, which reads prices from a `PriceBook` and follows price events on
the shared `EventBus`. The API contracts are in the module docstrings
(`pulse/bus.py`, `pulse/pricing.py`, `pulse/dashboard.py`).

```
python -m pytest           # unit tests
python -m pulse.soak 2000  # simulate a long-running server and report what is still alive
```
