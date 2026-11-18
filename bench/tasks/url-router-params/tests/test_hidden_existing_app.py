from minirouter import App


def make_app():
    app = App()

    @app.route("/")
    def index():
        return "home"

    @app.route("/users/<int:id>")
    def user(id):
        return f"user {id + 1}"

    return app


def test_hidden_handle_ok():
    app = make_app()
    assert app.handle("/") == (200, {}, "home")
    assert app.handle("/users/41") == (200, {}, "user 42")


def test_hidden_handle_not_found():
    assert make_app().handle("/missing") == (404, {}, "Not Found")
