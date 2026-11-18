# minirouter

URL routing for the internal admin service.

```python
from minirouter import App

app = App()

@app.route("/users/<int:id>")
def user(id):
    return f"user {id}"

@app.route("/users/<name>/posts/")
def posts(name):
    return f"posts by {name}"

app.handle("/users/42")            # (200, {}, 'user 42')
app.router.url_for("user", id=42)  # '/users/42'
```

- Patterns are made of static text and parameters, `<name>` (any one path segment, a `str`)
  or `<int:name>` (an `int`). A parameter always matches exactly one segment (no `/`).
- `Router.match(path)` returns a `Match` (`route`, `params`, `handler`), a `Redirect`
  (`location`, `status`) or `None`. `App.handle(path)` turns that into
  `(status, headers, body)`: 200, the redirect status with a `Location` header, or 404.
- `Router(strict_slashes=True)` controls how trailing slashes are treated.
- `Router.url_for(route_name, /, **params)` builds a path; it raises `ValueError` when a value does
  not fit its parameter and `LookupError` for an unknown route name.

Run the tests with `python -m pytest tests`.
