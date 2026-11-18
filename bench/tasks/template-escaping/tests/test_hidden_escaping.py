import pytest

from minitpl import Template, escape, render


class Profile:
    def __init__(self, display, bio):
        self.display = display
        self.bio = bio


EVIL = "<script>alert('x' & \"y\")</script>"
EVIL_ESCAPED = "&lt;script&gt;alert(&#x27;x&#x27; &amp; &quot;y&quot;)&lt;/script&gt;"


def test_hidden_issue_repro_dotted_lookup():
    assert render("<p>{{ user.bio }}</p>", {"user": {"bio": "<script>steal()</script>"}}) == (
        "<p>&lt;script&gt;steal()&lt;/script&gt;</p>"
    )


@pytest.mark.parametrize(
    "source, context",
    [
        ("{{ a }}", {"a": EVIL}),
        ("{{ a.b }}", {"a": {"b": EVIL}}),
        ("{{ a.display }}", {"a": Profile(EVIL, "")}),
        ("{{ a.1 }}", {"a": ["ok", EVIL]}),
        ("{{ order.items.0.title }}", {"order": {"items": [{"title": EVIL}]}}),
        ("{{ u.profile.bio }}", {"u": {"profile": Profile("x", EVIL)}}),
        ("{{ rows.0.1 }}", {"rows": [("x", EVIL)]}),
    ],
)
def test_hidden_every_lookup_is_escaped(source, context):
    assert render(source, context) == EVIL_ESCAPED


def test_hidden_dotted_lookup_with_filters_is_escaped():
    ctx = {"user": {"name": " <b>ana</b> ", "tags": ["<x>", "y&z"]}}
    assert render("{{ user.name|trim|upper }}", ctx) == "&lt;B&gt;ANA&lt;/B&gt;"
    assert render("{{ user.tags|join }}", ctx) == "&lt;x&gt;, y&amp;z"
    assert render("{{ user.tags|first }}", ctx) == "&lt;x&gt;"
    assert render("{{ user.tags.1 }}", ctx) == "y&amp;z"


@pytest.mark.parametrize(
    "char, replacement",
    [("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"), ("'", "&#x27;")],
)
def test_hidden_escape_table(char, replacement):
    assert escape(char) == replacement
    assert render("{{ v }}", {"v": f"a{char}b"}) == f"a{replacement}b"
    assert render("{{ o.v }}", {"o": {"v": f"a{char}b"}}) == f"a{replacement}b"


def test_hidden_escape_leaves_other_characters_alone():
    text = "Zoë paid 5€ — 100% (ok) `x` = {y} / \\ ; #"
    assert escape(text) == text
    assert render("{{ t }}", {"t": text}) == text


def test_hidden_ampersand_always_escaped():
    assert escape("&amp; &lt;") == "&amp;amp; &amp;lt;"
    assert render("{{ a.b }}", {"a": {"b": "&#x27;"}}) == "&amp;#x27;"


def test_hidden_single_quote_attribute():
    tpl = Template("<input value='{{ q }}'><input value='{{ form.q }}'>")
    out = tpl.render({"q": "' onfocus='alert(1)", "form": {"q": "it's"}})
    assert out == (
        "<input value='&#x27; onfocus=&#x27;alert(1)'><input value='it&#x27;s'>"
    )


def test_hidden_issue_repro_safe_then_trim():
    assert render("{{ banner|safe|trim }}", {"banner": "  <b>Sale!</b> "}) == "<b>Sale!</b>"


def test_hidden_issue_repro_safe_then_join():
    links = ["<a href=/a>a</a>", "<a href=/b>b</a>"]
    assert render("{{ links|safe|join }}", {"links": links}) == (
        "<a href=/a>a</a>, <a href=/b>b</a>"
    )


@pytest.mark.parametrize(
    "source, expected",
    [
        ("{{ html|safe }}", " <i>Hi</i> "),
        ("{{ html|trim|safe }}", "<i>Hi</i>"),
        ("{{ html|safe|trim }}", "<i>Hi</i>"),
        ("{{ html|trim|safe|upper }}", "<I>HI</I>"),
        ("{{ html|safe|upper|safe }}", " <I>HI</I> "),
        ("{{ html|safe|length }}", "11"),
        ("{{ items|safe|length }}", "2"),
        ("{{ items|safe|first }}", "<u>1</u>"),
        ("{{ items|last|safe }}", "<u>2</u>"),
        ("{{ page.html|safe|trim }}", "<i>Hi</i>"),
        ("{{ page.items|safe|join }}", "<u>1</u>, <u>2</u>"),
    ],
)
def test_hidden_safe_anywhere_marks_final_value(source, expected):
    items = ["<u>1</u>", "<u>2</u>"]
    ctx = {"html": " <i>Hi</i> ", "items": items, "page": {"html": " <i>Hi</i> ", "items": items}}
    assert render(source, ctx) == expected


@pytest.mark.parametrize(
    "source, expected",
    [
        ("{{ s|length }}", "3"),
        ("{{ s|first }}", "&lt;"),
        ("{{ s|last }}", "&amp;"),
        ("{{ s|upper }}", "&lt;&gt;&amp;"),
        ("{{ o.s|length }}", "3"),
        ("{{ o.s|first }}", "&lt;"),
    ],
)
def test_hidden_filters_see_unescaped_value(source, expected):
    assert render(source, {"s": "<>&", "o": {"s": "<>&"}}) == expected


def test_hidden_without_safe_filter_results_are_escaped():
    ctx = {"items": ["<u>1</u>", "it's"], "p": Profile("<me>", None)}
    assert render("{{ items|first }}|{{ items|last }}", ctx) == "&lt;u&gt;1&lt;/u&gt;|it&#x27;s"
    assert render("{{ items|join }}", ctx) == "&lt;u&gt;1&lt;/u&gt;, it&#x27;s"
    assert render("[{{ p.bio }}]", ctx) == "[]"
    assert render("{{ p.display|lower }}", ctx) == "&lt;me&gt;"


def test_hidden_safe_on_one_tag_does_not_affect_others():
    tpl = Template("{{ a|safe }} {{ a }} {{ b.c|safe }} {{ b.c }}")
    assert tpl.render({"a": "<i>", "b": {"c": "'"}}) == "<i> &lt;i&gt; ' &#x27;"


def test_hidden_autoescape_off_never_escapes():
    tpl = Template(
        "{{ a }}|{{ o.a }}|{{ o.list.0 }}|{{ a|safe|trim }}|{{ o.a|upper }}", autoescape=False
    )
    ctx = {"a": " <'&\"> ", "o": {"a": "<'>", "list": ["&"]}}
    assert tpl.render(ctx) == " <'&\"> |<'>|&|<'&\">|<'>"


def test_hidden_numbers_through_dotted_lookup():
    assert render("{{ order.total }} / {{ order.lines|length }}", {"order": {"total": 42, "lines": [1, 2]}}) == "42 / 2"


def test_hidden_realistic_email():
    source = (
        "<h1>Hi {{ user.name|title }}</h1>\n"
        "<p>{{ comment.author.name }} wrote: {{ comment.body|trim }}</p>\n"
        "<a href=\"{{ comment.url }}\" title='{{ comment.title }}'>view</a>\n"
        "{{ footer|safe }}"
    )
    ctx = {
        "user": {"name": "o'brien"},
        "comment": {
            "author": Profile("x", ""),
            "body": "  <img src=x onerror=alert(1)>  ",
            "url": "/c?id=1&x=\"2\"",
            "title": "Bob's <reply>",
        },
        "footer": "<small>&copy; Acme</small>",
    }
    ctx["comment"]["author"].name = "Eve & <Mallory>"
    assert render(source, ctx) == (
        "<h1>Hi O&#x27;Brien</h1>\n"
        "<p>Eve &amp; &lt;Mallory&gt; wrote: &lt;img src=x onerror=alert(1)&gt;</p>\n"
        "<a href=\"/c?id=1&amp;x=&quot;2&quot;\" title='Bob&#x27;s &lt;reply&gt;'>view</a>\n"
        "<small>&copy; Acme</small>"
    )
