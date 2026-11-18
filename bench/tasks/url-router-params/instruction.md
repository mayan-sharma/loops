# Router: wrong route wins, `int` params accept junk, trailing slashes are inconsistent

Three routing bugs showed up in the admin service this week. All of them are in
`minirouter` (`Router.match`, the `int` converter); please fix them without changing the
public API.

## 1. A dynamic route registered first shadows a static one

```python
router = Router()
router.add("/users/<name>", show_user)
router.add("/users/me", show_me)
router.match("/users/me").handler      # show_user, should be show_me
```

When several routes match a path, the winner must be decided by precedence, not just by
registration order:

1. the route with the **fewest parameters** wins (a static route has none, so it beats any
   dynamic route);
2. among routes with the same number of parameters, the one **registered first** wins.

Example: for `/users/7/posts`, a route `/users/<int:id>/posts` beats `/<section>/<a>/posts`
even if registered later, and `/users/<int:id>` registered before `/users/<name>` wins for
`/users/7`.

## 2. `<int:...>` accepts `-1`, `+1`, `01` and non-ASCII digits

`/users/-1`, `/users/+1` and `/users/01` all match `/users/<int:id>` today (and so do digits
like `"٣"`). An `int` parameter must match only the canonical spelling of a non-negative
integer: either `0`, or an ASCII digit `1`-`9` followed by any number of ASCII digits `0`-`9`
(regex `0|[1-9][0-9]*`). Anything else does not match that route (so another route may still
match the path), and the value is passed to the handler as an `int`. `url_for` must refuse
(`ValueError`) values that would not match, e.g. `url_for("user", id=-1)`.

## 3. Trailing slashes

`/docs/` and `/docs` both render the docs page directly, and so do `/about` and `/about/`; the
`Redirect` result is never returned. The intended behaviour, like Flask's:

**`Router(strict_slashes=True)` (the default)**

- A path matches a route only if it matches the pattern exactly, slash included: `/docs/`
  matches `/docs/` but not `/docs`; `/about/` does not match `/about`.
- If no route matches the path exactly, the path does not end with `/`, and `path + "/"` would
  match some route, the result is `Redirect(path + "/")`, i.e. `Redirect(location=path + "/",
  status=308)`. So `/docs` redirects to `/docs/`, and `/users/7` redirects to `/users/7/` when
  the only route is `/users/<int:id>/`.
- An exact match always wins over a redirect (if both `/users/<name>` and `/users/me/` exist,
  `/users/me` matches the first one).
- There is never a redirect that removes a slash: `/about/` with only an `/about` route is
  `None` (404).

**`Router(strict_slashes=False)`**

- A trailing slash is optional everywhere: a route matches if it matches the path as given or
  the path with its trailing `/` removed or added (`/docs`, `/docs/`, `/about` and `/about/` all
  match directly). The root path `/` only matches itself. Never return a `Redirect`.
- Precedence (fewest parameters, then registration order) applies to all routes that match in
  either form.

`App.handle()` already turns a `Redirect` into `(308, {"Location": ...}, "")`, so it should
just work once `match()` returns redirects.
