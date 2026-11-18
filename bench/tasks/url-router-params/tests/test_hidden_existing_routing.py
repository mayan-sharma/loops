import pytest

from minirouter import Match, Route, Router


def handler(**params):
    return params


def test_hidden_static_route():
    router = Router()
    router.add("/health", handler, "health")
    result = router.match("/health")
    assert isinstance(result, Match)
    assert result.route.pattern == "/health"
    assert result.params == {}
    assert result.handler is handler


def test_hidden_no_match():
    router = Router()
    router.add("/health", handler)
    assert router.match("/nope") is None
    assert router.match("/healthz") is None


def test_hidden_str_and_int_params():
    router = Router()
    router.add("/users/<int:id>/posts/<slug>", handler)
    result = router.match("/users/42/posts/hello-world")
    assert result.params == {"id": 42, "slug": "hello-world"}
    assert isinstance(result.params["id"], int)


def test_hidden_param_is_one_segment():
    router = Router()
    router.add("/files/<name>", handler)
    assert router.match("/files/a/b") is None
    assert router.match("/files/a").params == {"name": "a"}


def test_hidden_int_rejects_letters():
    router = Router()
    router.add("/users/<int:id>", handler)
    assert router.match("/users/abc") is None
    assert router.match("/users/12a") is None


def test_hidden_root_route():
    router = Router()
    router.add("/", handler, "index")
    assert router.match("/").route.name == "index"


def test_hidden_pattern_must_start_with_slash():
    with pytest.raises(ValueError):
        Route("users", handler)


def test_hidden_unknown_converter():
    with pytest.raises(ValueError):
        Route("/x/<float:v>", handler)


def test_hidden_duplicate_param():
    with pytest.raises(ValueError):
        Route("/<a>/<a>", handler)


def test_hidden_duplicate_route_name():
    router = Router()
    router.add("/a", handler, "a")
    with pytest.raises(ValueError):
        router.add("/b", handler, "a")


def test_hidden_decorator_uses_function_name():
    router = Router()

    @router.route("/users/<int:id>")
    def show_user(id):
        return id

    assert router.match("/users/7").handler is show_user
    assert router.url_for("show_user", id=7) == "/users/7"


def test_hidden_url_for():
    router = Router()
    router.add("/users/<int:id>/posts/<slug>", handler, "post")
    assert router.url_for("post", id=3, slug="intro") == "/users/3/posts/intro"


def test_hidden_url_for_errors():
    router = Router()
    router.add("/users/<int:id>", handler, "user")
    with pytest.raises(LookupError):
        router.url_for("nope")
    with pytest.raises(ValueError):
        router.url_for("user")
    with pytest.raises(ValueError):
        router.url_for("user", id="abc")
    with pytest.raises(ValueError):
        router.url_for("user", id=1, extra=2)


def test_hidden_url_for_str_param_cannot_contain_slash():
    router = Router()
    router.add("/files/<name>", handler, "file")
    with pytest.raises(ValueError):
        router.url_for("file", name="a/b")
