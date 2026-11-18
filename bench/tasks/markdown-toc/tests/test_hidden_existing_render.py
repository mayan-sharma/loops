import re

from sitegen import render


def test_hidden_heading_levels():
    for level in range(1, 7):
        out = render("#" * level + " Title *here*")
        assert re.fullmatch(rf"<h{level}\b[^>]*>Title <em>here</em></h{level}>\n", out)


def test_hidden_paragraphs():
    assert render("one\ntwo\n\nthree\n") == "<p>one\ntwo</p>\n<p>three</p>\n"


def test_hidden_code_fence():
    src = "```py\nx = 1 < 2\n\n# comment\n```\n"
    assert render(src) == '<pre><code class="language-py">x = 1 &lt; 2\n\n# comment</code></pre>\n'


def test_hidden_code_fence_without_language_and_unclosed():
    assert render("```\nraw *text*") == "<pre><code>raw *text*</code></pre>\n"


def test_hidden_lists():
    src = "- a\n- b\n  continued\n\n1. one\n2. two\n"
    assert render(src) == (
        "<ul>\n<li>a</li>\n<li>b continued</li>\n</ul>\n<ol>\n<li>one</li>\n<li>two</li>\n</ol>\n"
    )


def test_hidden_rule_and_mixed():
    out = render("intro\n---\n## Next\ntext")
    lines = out.splitlines()
    assert lines[0] == "<p>intro</p>"
    assert lines[1] == "<hr>"
    assert re.fullmatch(r"<h2\b[^>]*>Next</h2>", lines[2])
    assert lines[3] == "<p>text</p>"


def test_hidden_hash_without_space_is_text():
    assert render("#hashtag") == "<p>#hashtag</p>\n"


def test_hidden_empty_document():
    assert render("") == ""
    assert render("\n\n") == ""
