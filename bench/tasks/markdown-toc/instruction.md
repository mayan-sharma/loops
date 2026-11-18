# Feature: heading anchors and a `[[toc]]` table of contents

Our longer docs pages need a table of contents, and we want to be able to link to sections.
Two changes to `sitegen.render` (and therefore to `build_page` / `build_site`, which use it):

## 1. Every heading gets an `id`

All headings (`h1` to `h6`) get an `id` attribute, placed right after the tag name:
`<h2 id="install">Install</h2>`. The heading content is rendered exactly as today.

The id is a slug of the heading's **plain text**, meaning the text as it appears on the page, with
inline markup removed (``From `pip` `` -> `From pip`, `**Fast** mode` -> `Fast mode`,
`[Docs](/docs)` -> `Docs`, `Q&A` -> `Q&A`). To make the slug:

1. lower-case the plain text;
2. replace every run of characters that are not ASCII letters `a`-`z` or digits `0`-`9` with a
   single `-`;
3. strip leading and trailing `-`;
4. if nothing is left, use `section`.

Ids are unique within a document: if the slug was already used by an earlier heading (of any
level), append `-1`, `-2`, ... using the first number that gives an id not used yet. So three
headings `Setup`, `Setup`, `Setup` get `setup`, `setup-1`, `setup-2`.

## 2. `[[toc]]` is replaced by a table of contents

A line consisting of `[[toc]]` (surrounding whitespace allowed) is replaced by a nested list of
links to all `h2`, `h3` and `h4` headings of the document (including headings that come before the
marker). `[[toc]]` anywhere else (inside a sentence, inside a code block) stays literal text as
today. If there are several `[[toc]]` lines, each one is replaced. If the document has no `h2`-`h4`
headings, the `[[toc]]` line produces no output at all.

- A heading is nested under the nearest earlier TOC heading with a lower level number; if there
  is none, it is at the top level. (An `h4` right after an `h2` is nested one level under that `h2`.)
- Each link is `<a href="#ID">TEXT</a>` where ID is the heading's id and TEXT its plain text,
  HTML-escaped.
- Headings inside fenced code blocks are not headings: they get no id, take no slug and are not
  in the TOC.
- Layout: the `<nav class="toc">` element is one block of the output; every tag goes on its own
  line exactly as in the example below. An item without children is a single line
  `<li><a ...>...</a></li>`; an item with children is `<li><a ...>...</a>`, then its `<ul>`...`</ul>`,
  then `</li>`, each on its own line.

## Example

Input:

````markdown
# User guide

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
````

`render(text)` output:

```html
<h1 id="user-guide">User guide</h1>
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
```

Everything else about rendering should stay as it is.
