import pytest

from minitpl import Template, TemplateError, UndefinedError, escape, render


class User:
    def __init__(self, name, email):
        self.name = name
        self.email = email
        self._password = "hunter2"


def test_plain_substitution():
    assert render("Hi {{name}}, you have {{ count }} new messages.", {"name": "Ana", "count": 3}) == (
        "Hi Ana, you have 3 new messages."
    )


def test_text_outside_tags_is_untouched():
    assert render("<b>{{ x }}</b> & more", {"x": "y"}) == "<b>y</b> & more"


def test_escapes_variables():
    assert render("<p>{{ comment }}</p>", {"comment": '<a href="x">Tom & Jerry</a>'}) == (
        "<p>&lt;a href=&quot;x&quot;&gt;Tom &amp; Jerry&lt;/a&gt;</p>"
    )


def test_escape_function():
    assert escape("a < b && c > d") == "a &lt; b &amp;&amp; c &gt; d"


def test_filters():
    ctx = {"name": "  ada lovelace ", "tags": ["x", "y", "z"]}
    assert render("{{ name|trim|title }}", ctx) == "Ada Lovelace"
    assert render("{{ name | trim | upper }}", ctx) == "ADA LOVELACE"
    assert render("{{ tags|length }} {{ tags|first }} {{ tags|last }}", ctx) == "3 x z"
    assert render("{{ tags|join }}", ctx) == "x, y, z"


def test_dotted_lookups():
    ctx = {"order": {"items": [{"title": "Lamp"}, {"title": "Desk"}]}, "user": User("Ana", "a@x")}
    assert render("{{ order.items.1.title }}", ctx) == "Desk"
    assert render("{{ user.name|upper }} <{{ user.email }}>", ctx) == "ANA <a@x>"


def test_none_renders_empty():
    assert render("[{{ x }}]", {"x": None}) == "[]"


def test_undefined():
    with pytest.raises(UndefinedError, match="'missing' is undefined"):
        render("{{ missing }}", {})
    with pytest.raises(UndefinedError, match="'user.phone' is undefined"):
        render("{{ user.phone }}", {"user": User("Ana", "a@x")})
    with pytest.raises(UndefinedError):
        render("{{ user._password }}", {"user": User("Ana", "a@x")})
    with pytest.raises(UndefinedError):
        render("{{ items.5 }}", {"items": [1, 2]})


def test_unknown_filter():
    with pytest.raises(TemplateError, match="unknown filter"):
        Template("{{ x|shout }}")


def test_invalid_expression():
    with pytest.raises(TemplateError):
        Template("{{ 1x }}")


def test_safe():
    assert render("{{ banner|safe }}", {"banner": "<b>Sale!</b>"}) == "<b>Sale!</b>"


def test_autoescape_off():
    tpl = Template("{{ x }} {{ x|upper }}", autoescape=False)
    assert tpl.render({"x": "<i>"}) == "<i> <I>"


def test_template_is_reusable():
    tpl = Template("{{ a }}-{{ b }}")
    assert tpl.render({"a": 1, "b": 2}) == "1-2"
    assert tpl.render({"a": "x", "b": "y"}) == "x-y"
