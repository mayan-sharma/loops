from sitegen.inline import render_inline


def test_hidden_plain_text_escaped():
    assert render_inline("a < b & c") == "a &lt; b &amp; c"


def test_hidden_code_span_is_literal():
    assert render_inline("use `**x** < y`") == "use <code>**x** &lt; y</code>"


def test_hidden_bold_and_em():
    assert render_inline("**bold** and *em*") == "<strong>bold</strong> and <em>em</em>"


def test_hidden_link():
    assert render_inline("see [the docs](https://x.org/a?b=1&c=2)") == (
        'see <a href="https://x.org/a?b=1&amp;c=2">the docs</a>'
    )


def test_hidden_bold_link_text():
    assert render_inline("[**go**](/start)") == '<a href="/start"><strong>go</strong></a>'


def test_hidden_lone_asterisks():
    assert render_inline("2 * 3 * 4") == "2 * 3 * 4"
