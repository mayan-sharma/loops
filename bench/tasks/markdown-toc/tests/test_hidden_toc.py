import re

import pytest

from sitegen import build_page, build_site, render

EXAMPLE_MD = """# User guide

[[toc]]

## Install

### From `pip`

### From source

## Usage & tips

Run it:

```sh
# not a heading
sitegen docs/ site/
```

#### Flags

## Usage & tips
"""

EXAMPLE_HTML = """<h1 id="user-guide">User guide</h1>
<nav class="toc">
<ul>
<li><a href="#install">Install</a>
<ul>
<li><a href="#from-pip">From pip</a></li>
<li><a href="#from-source">From source</a></li>
</ul>
</li>
<li><a href="#usage-tips">Usage &amp; tips</a>
<ul>
<li><a href="#flags">Flags</a></li>
</ul>
</li>
<li><a href="#usage-tips-1">Usage &amp; tips</a></li>
</ul>
</nav>
<h2 id="install">Install</h2>
<h3 id="from-pip">From <code>pip</code></h3>
<h3 id="from-source">From source</h3>
<h2 id="usage-tips">Usage &amp; tips</h2>
<p>Run it:</p>
<pre><code class="language-sh"># not a heading
sitegen docs/ site/</code></pre>
<h4 id="flags">Flags</h4>
<h2 id="usage-tips-1">Usage &amp; tips</h2>
"""


def squash(html):
    """Drop whitespace between tags so structure can be compared on one line."""
    return re.sub(r">\s+<", "><", html.strip())


def heading_ids(html):
    return re.findall(r'<h[1-6] id="([^"]*)">', html)


def nav(html):
    found = re.findall(r'<nav class="toc">.*?</nav>', html, flags=re.S)
    assert len(found) == 1, html
    return squash(found[0])


def link(anchor, text):
    return f'<li><a href="#{anchor}">{text}</a>'


def test_hidden_example_exact():
    assert render(EXAMPLE_MD) == EXAMPLE_HTML


def test_hidden_example_crlf():
    assert render(EXAMPLE_MD.replace("\n", "\r\n")) == EXAMPLE_HTML


def test_hidden_all_levels_get_ids():
    src = "\n\n".join("#" * n + f" Level {n}" for n in range(1, 7))
    out = render(src)
    assert out == "".join(f'<h{n} id="level-{n}">Level {n}</h{n}>\n' for n in range(1, 7))


def test_hidden_heading_content_unchanged():
    assert render("## **Fast** mode") == '<h2 id="fast-mode"><strong>Fast</strong> mode</h2>\n'
    assert render("### See [the docs](/docs?a=1&b=2)") == (
        '<h3 id="see-the-docs">See <a href="/docs?a=1&amp;b=2">the docs</a></h3>\n'
    )


@pytest.mark.parametrize(
    "heading, slug",
    [
        ("Hello, World!", "hello-world"),
        ("Q&A", "q-a"),
        ("`render()` API", "render-api"),
        ("*emphasis* here", "emphasis-here"),
        ("[Docs](https://example.com/x) page", "docs-page"),
        ("Version 2.0 -- final", "version-2-0-final"),
        ("C++ / Rust", "c-rust"),
        ("snake_case_name", "snake-case-name"),
        ("  --Trim me--  ", "trim-me"),
        ("Café ☕ Notes", "caf-notes"),
        ("UPPER lower 123", "upper-lower-123"),
        ("!!!", "section"),
        ("日本語", "section"),
        ("<b> & co", "b-co"),
    ],
)
def test_hidden_slugs(heading, slug):
    assert heading_ids(render("## " + heading)) == [slug]


def test_hidden_duplicate_slugs():
    out = render("## Setup\n\n## Setup\n\n### Setup\n\n#### Setup")
    assert heading_ids(out) == ["setup", "setup-1", "setup-2", "setup-3"]


def test_hidden_duplicates_across_all_levels():
    out = render("# Intro\n\n###### Intro\n\n## Intro")
    assert heading_ids(out) == ["intro", "intro-1", "intro-2"]


def test_hidden_duplicate_skips_taken_suffix():
    out = render("## Setup\n\n## Setup 1\n\n## Setup")
    assert heading_ids(out) == ["setup", "setup-1", "setup-2"]


def test_hidden_duplicate_empty_slugs():
    out = render("## ???\n\n## !!!\n\n## Section")
    assert heading_ids(out) == ["section", "section-1", "section-2"]


def test_hidden_toc_nesting_three_levels():
    src = "[[toc]]\n\n## A\n\n### B\n\n#### C\n\n### D\n\n## E"
    expected = (
        '<nav class="toc"><ul>'
        + link("a", "A")
        + "<ul>"
        + link("b", "B")
        + "<ul>"
        + link("c", "C")
        + "</li></ul></li>"
        + link("d", "D")
        + "</li></ul></li>"
        + link("e", "E")
        + "</li></ul></nav>"
    )
    assert nav(render(src)) == expected


def test_hidden_toc_skipped_level_and_siblings():
    src = "## A\n\n#### Deep\n\n### Mid\n\n[[toc]]"
    expected = (
        '<nav class="toc"><ul>'
        + link("a", "A")
        + "<ul>"
        + link("deep", "Deep")
        + "</li>"
        + link("mid", "Mid")
        + "</li></ul></li></ul></nav>"
    )
    assert nav(render(src)) == expected


def test_hidden_toc_starting_below_top_level():
    src = "[[toc]]\n\n### Early\n\n#### Child\n\n## Later"
    expected = (
        '<nav class="toc"><ul>'
        + link("early", "Early")
        + "<ul>"
        + link("child", "Child")
        + "</li></ul></li>"
        + link("later", "Later")
        + "</li></ul></nav>"
    )
    assert nav(render(src)) == expected


def test_hidden_toc_ignores_h1_h5_h6():
    src = "# Title\n\n[[toc]]\n\n## Only\n\n##### Five\n\n###### Six"
    out = render(src)
    assert nav(out) == '<nav class="toc"><ul>' + link("only", "Only") + "</li></ul></nav>"
    assert heading_ids(out) == ["title", "only", "five", "six"]


def test_hidden_toc_position_in_output():
    src = "Intro text.\n\n[[toc]]\n\n## One\n\nBody."
    assert render(src) == (
        "<p>Intro text.</p>\n"
        '<nav class="toc">\n<ul>\n<li><a href="#one">One</a></li>\n</ul>\n</nav>\n'
        '<h2 id="one">One</h2>\n'
        "<p>Body.</p>\n"
    )


def test_hidden_toc_text_is_plain_and_escaped():
    src = "[[toc]]\n\n## **Bold** `<code>` & [link](/x)"
    out = nav(render(src))
    assert out == (
        '<nav class="toc"><ul>'
        + link("bold-code-link", "Bold &lt;code&gt; &amp; link")
        + "</li></ul></nav>"
    )


def test_hidden_toc_without_headings_renders_nothing():
    assert render("# Title\n\n[[toc]]\n\ntext") == '<h1 id="title">Title</h1>\n<p>text</p>\n'
    assert render("[[toc]]") == ""
    assert render("[[toc]]\n\n##### Small") == '<h5 id="small">Small</h5>\n'


def test_hidden_marker_with_whitespace():
    out = render("   [[toc]]   \n\n## A")
    assert nav(out) == '<nav class="toc"><ul>' + link("a", "A") + "</li></ul></nav>"


def test_hidden_multiple_markers():
    out = render("[[toc]]\n\n## A\n\n[[toc]]")
    navs = re.findall(r'<nav class="toc">.*?</nav>', out, flags=re.S)
    assert len(navs) == 2
    assert navs[0] == navs[1]
    assert heading_ids(out) == ["a"]


def test_hidden_marker_inside_text_is_literal():
    assert render("See [[toc]] below.\n\n## A") == (
        '<p>See [[toc]] below.</p>\n<h2 id="a">A</h2>\n'
    )


def test_hidden_marker_inside_code_is_literal():
    src = "```\n[[toc]]\n## Not a heading\n```\n\n## Real"
    assert render(src) == (
        "<pre><code>[[toc]]\n## Not a heading</code></pre>\n" '<h2 id="real">Real</h2>\n'
    )


def test_hidden_fenced_headings_take_no_slug():
    src = "[[toc]]\n\n```md\n## Install\n### Usage\n```\n\n## Install\n\n## Usage"
    out = render(src)
    assert heading_ids(out) == ["install", "usage"]
    assert nav(out) == (
        '<nav class="toc"><ul>'
        + link("install", "Install")
        + "</li>"
        + link("usage", "Usage")
        + "</li></ul></nav>"
    )


def test_hidden_slugs_reset_per_document():
    assert heading_ids(render("## Setup")) == ["setup"]
    assert heading_ids(render("## Setup")) == ["setup"]


def test_hidden_build_site_pages(tmp_path):
    src = tmp_path / "docs"
    src.mkdir()
    (src / "guide.md").write_text("# Guide\n\n[[toc]]\n\n## Install\n\n## Use\n", encoding="utf-8")
    (src / "plain.md").write_text("## Install\n", encoding="utf-8")
    out = tmp_path / "site"
    build_site(src, out)
    guide = (out / "guide.html").read_text(encoding="utf-8")
    assert "<title>Guide</title>" in guide
    assert '<h1 id="guide">Guide</h1>' in guide
    assert '<li><a href="#install">Install</a></li>' in guide
    assert '<h2 id="use">Use</h2>' in guide
    plain = (out / "plain.html").read_text(encoding="utf-8")
    assert '<h2 id="install">Install</h2>' in plain
    assert "toc" not in plain


def test_hidden_build_page_has_toc():
    page = build_page("[[toc]]\n\n## A\n", "x")
    assert '<nav class="toc">' in page
    assert "[[toc]]" not in page
