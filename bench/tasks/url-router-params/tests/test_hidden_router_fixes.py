import pytest

from minirouter import App, Match, Redirect, Router


def h(label):
    def handler(**params):
        return label
    handler.__name__ = label
    return handler


def winner(router, path):
    result = router.match(path)
    assert isinstance(result, Match), result
    return result.route.pattern


# --- 1. precedence

def test_hidden_static_beats_earlier_dynamic():
    router = Router()
    router.add("/users/<name>", h("user"))
    router.add("/users/me", h("me"))
    assert winner(router, "/users/me") == "/users/me"
    assert winner(router, "/users/ada") == "/users/<name>"


def test_hidden_static_beats_earlier_int_route():
    router = Router()
    router.add("/items/<int:id>", h("item"))
    router.add("/items/0", h("zero"))
    assert winner(router, "/items/0") == "/items/0"
    assert winner(router, "/items/5") == "/items/<int:id>"


def test_hidden_fewer_params_win():
    router = Router()
    router.add("/<section>/<a>/posts", h("generic"))
    router.add("/users/<int:id>/posts", h("user_posts"))
    assert winner(router, "/users/7/posts") == "/users/<int:id>/posts"
    assert winner(router, "/teams/7/posts") == "/<section>/<a>/posts"


def test_hidden_same_param_count_registration_order():
    router = Router()
    router.add("/users/<int:id>", h("by_id"))
    router.add("/users/<name>", h("by_name"))
    assert winner(router, "/users/7") == "/users/<int:id>"
    assert winner(router, "/users/ada") == "/users/<name>"

    router = Router()
    router.add("/users/<name>", h("by_name"))
    router.add("/users/<int:id>", h("by_id"))
    assert winner(router, "/users/7") == "/users/<name>"
    assert router.match("/users/7").params == {"name": "7"}


def test_hidden_three_levels():
    router = Router()
    router.add("/<a>/<b>", h("two"))
    router.add("/files/<b>", h("one"))
    router.add("/files/readme", h("zero"))
    assert winner(router, "/files/readme") == "/files/readme"
    assert winner(router, "/files/other") == "/files/<b>"
    assert winner(router, "/docs/other") == "/<a>/<b>"


def test_hidden_static_wins_in_app():
    app = App()

    @app.route("/users/<name>")
    def user(name):
        return f"user {name}"

    @app.route("/users/me")
    def me():
        return "me"

    assert app.handle("/users/me") == (200, {}, "me")
    assert app.handle("/users/bob") == (200, {}, "user bob")


# --- 2. int converter

@pytest.mark.parametrize("segment, value", [
    ("0", 0), ("7", 7), ("10", 10), ("1234567890123", 1234567890123),
])
def test_hidden_int_accepts(segment, value):
    router = Router()
    router.add("/users/<int:id>", h("user"))
    result = router.match(f"/users/{segment}")
    assert result.params == {"id": value}
    assert type(result.params["id"]) is int


@pytest.mark.parametrize("segment", [
    "-1", "+1", "01", "00", "007", "1_000", " 1", "1 ", "٣", "１", "1.0", "0x1",
])
def test_hidden_int_rejects(segment):
    router = Router()
    router.add("/users/<int:id>", h("user"))
    assert router.match(f"/users/{segment}") is None


def test_hidden_int_rejection_falls_through():
    router = Router()
    router.add("/users/<int:id>", h("by_id"))
    router.add("/users/<name>", h("by_name"))
    result = router.match("/users/-1")
    assert result.route.pattern == "/users/<name>"
    assert result.params == {"name": "-1"}
    assert router.match("/users/01").params == {"name": "01"}


def test_hidden_url_for_rejects_negative_int():
    router = Router()
    router.add("/users/<int:id>", h("user"), "user")
    assert router.url_for("user", id=0) == "/users/0"
    with pytest.raises(ValueError):
        router.url_for("user", id=-1)


# --- 3. trailing slashes, strict (default)

def strict_router():
    router = Router()
    router.add("/", h("index"))
    router.add("/docs/", h("docs"))
    router.add("/about", h("about"))
    router.add("/users/<int:id>/", h("user"))
    return router


def test_hidden_strict_is_default():
    assert Router().strict_slashes is True


def test_hidden_strict_exact_matches():
    router = strict_router()
    assert winner(router, "/") == "/"
    assert winner(router, "/docs/") == "/docs/"
    assert winner(router, "/about") == "/about"
    assert router.match("/users/7/").params == {"id": 7}


def test_hidden_strict_redirects_to_slash():
    router = strict_router()
    assert router.match("/docs") == Redirect("/docs/")
    assert router.match("/docs") == Redirect(location="/docs/", status=308)
    assert router.match("/users/7") == Redirect("/users/7/")


def test_hidden_strict_no_redirect_removing_slash():
    router = strict_router()
    assert router.match("/about/") is None


def test_hidden_strict_no_redirect_when_nothing_matches():
    router = strict_router()
    assert router.match("/missing") is None
    assert router.match("/missing/") is None
    assert router.match("/users/-1") is None
    assert router.match("/docs//") is None


def test_hidden_exact_match_beats_redirect():
    router = Router()
    router.add("/users/me/", h("me"))
    router.add("/users/<name>", h("user"))
    assert winner(router, "/users/me") == "/users/<name>"
    assert winner(router, "/users/me/") == "/users/me/"
    assert router.match("/users/ada/") is None


def test_hidden_strict_redirect_through_app():
    app = App(strict_router())
    assert app.handle("/docs") == (308, {"Location": "/docs/"}, "")
    assert app.handle("/docs/") == (200, {}, "docs")
    assert app.handle("/about/") == (404, {}, "Not Found")


# --- 3. trailing slashes, non-strict

def lenient_router():
    router = Router(strict_slashes=False)
    router.add("/", h("index"))
    router.add("/docs/", h("docs"))
    router.add("/about", h("about"))
    router.add("/users/<int:id>/", h("user"))
    return router


@pytest.mark.parametrize("path, pattern", [
    ("/", "/"), ("/docs/", "/docs/"), ("/docs", "/docs/"), ("/about", "/about"),
    ("/about/", "/about"), ("/users/7", "/users/<int:id>/"), ("/users/7/", "/users/<int:id>/"),
])
def test_hidden_lenient_matches_both_forms(path, pattern):
    assert winner(lenient_router(), path) == pattern


def test_hidden_lenient_params_and_misses():
    router = lenient_router()
    assert router.match("/users/7").params == {"id": 7}
    assert router.match("/users/07") is None
    assert router.match("/missing/") is None


def test_hidden_lenient_never_redirects():
    app = App(lenient_router())
    assert app.handle("/docs") == (200, {}, "docs")
    assert app.handle("/about/") == (200, {}, "about")


def test_hidden_lenient_precedence():
    router = Router(strict_slashes=False)
    router.add("/users/<name>", h("user"))
    router.add("/users/me/", h("me"))
    assert winner(router, "/users/me") == "/users/me/"
    assert winner(router, "/users/me/") == "/users/me/"
    assert winner(router, "/users/ada/") == "/users/<name>"
