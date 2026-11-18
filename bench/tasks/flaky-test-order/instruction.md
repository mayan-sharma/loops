The test suite of `alertflow` (repo in `/app`, tests in `/app/tests`) is flaky. Every
test file passes when it runs on its own, for example

```
cd /app && python -m pytest tests/test_events.py
```

but running the whole suite with `python -m pytest` fails, and *which* tests fail
changes when the files run in a different order (try them reversed) or when the tests
are shuffled. CI is about to start running tests in random order, so this has to be
fixed properly.

The tests are right; the bugs are in the library. Somewhere in `alertflow`, state leaks
from one call or object into the next. Please fix the package (not the tests) so that
every test in `/app/tests` passes in any file order and any test order, and the results
never depend on what ran before:

- every `make_event(...)` call returns a fresh event, unaffected by earlier calls;
- every new `Pipeline`, `Digest` and `Dispatcher` starts out in its documented initial
  state, and changing one of them never changes another;
- `render(name, event, locale)` returns the same text whatever was rendered before.

Keep the public API (`alertflow` and its modules, function signatures, return values,
messages) as it is. The tests only use the standard library and pytest; no plugins are
needed.
