"""Deep-tree builders and iterative reference renderers for test_hidden_deep.py.

Run in a fresh interpreter (``python -c "import deep_reference; deep_reference.main(...)"``)
so that a RecursionError or a crash only fails that one case. The references only read
``title``, ``id``, ``body`` and ``children``, and match the shallow golden outputs
(checked by test_hidden_golden.py).
"""

import json
import re
import sys
from html import escape

_NON_WORD = re.compile(r"[^a-z0-9]+")


# --- builders ---------------------------------------------------------------------------

def chain(n):
    from outliner import Document, Section

    root = Section("Chapter 0", body=["start"])
    node = root
    for i in range(1, n):
        body = [f"line {i}", "more & <text>"] if i % 97 == 0 else []
        node = node.add(Section(f"Chapter {i}", id=f"c{i}" if i % 1000 == 0 else None, body=body))
    return Document([root], meta={"title": "Chain"})


def zigzag(n):
    """A spine of ``n`` levels; every spine node has a leaf before and after its child."""
    from outliner import Document, Section

    def spine(d):
        title = "Appendix" if d % 500 == 0 else f"Part {d}"
        body = [f"text {d}", ""] if d % 7 == 0 else []
        return Section(title, id=f"p{d}" if d % 1000 == 1 else None, body=body)

    top = spine(0)
    node = top
    for d in range(1, n):
        child = spine(d)
        node.children = [Section(f"a{d}"), child, Section(f"b{d}", body=[f"after {d}"])]
        node = child
    node.children = [Section("End")]
    return Document([Section("Preface"), top, Section("Index")], meta={"title": "Zig & zag"})


def deep_file_text(n):
    """Outline text ``n`` levels deep (with a leaf beside some levels, notes on others)."""
    lines = ["%title Deep"]
    for d in range(n):
        pad = "  " * d
        lines.append(f"{pad}Level {d}")
        if d % 5 == 0:
            lines.append(f"{pad}  | note {d}")
        if d % 3 == 0 and d:
            lines.append(f"{pad}  Leaf {d}")
    lines.append("Tail")
    return "\n".join(lines) + "\n"


def deep_file(n):
    """The tree ``parse(deep_file_text(n))`` must produce."""
    from outliner import Document, Section

    top = Section("Level 0", body=["note 0"])
    node = top
    for d in range(1, n):
        child = Section(f"Level {d}", body=[f"note {d}"] if d % 5 == 0 else [])
        node.children.append(child)
        if d % 3 == 0:
            child.children.append(Section(f"Leaf {d}"))
        node = child
    return Document([top, Section("Tail")], meta={"title": "Deep"})


# --- iterative references ---------------------------------------------------------------

def preorder(sections, level=1):
    stack = [(level, s, None) for s in reversed(sections)]
    while stack:
        lvl, s, parent = stack.pop()
        yield lvl, s, parent
        for c in reversed(s.children):
            stack.append((lvl + 1, c, s))


def slug(title):
    return _NON_WORD.sub("-", title.lower()).strip("-") or "section"


def anchors(doc):
    used, out = set(), {}
    for _, s, _ in preorder(doc.sections):
        base = s.id or slug(s.title)
        a, n = base, 2
        while a in used:
            a, n = f"{base}-{n}", n + 1
        used.add(a)
        out[id(s)] = a
    return out


def numbers(doc):
    out = {}
    stack = [(s, str(i)) for i, s in enumerate(doc.sections, 1)][::-1]
    while stack:
        s, num = stack.pop()
        out[id(s)] = num
        for i in range(len(s.children), 0, -1):
            stack.append((s.children[i - 1], f"{num}.{i}"))
    return out


def html(doc, numbered=False):
    a = anchors(doc)
    nums = numbers(doc) if numbered else None
    out = ["<article>\n"]
    if doc.meta.get("title"):
        out.append(f"<header><h1>{escape(doc.meta['title'])}</h1></header>\n")
    close = object()
    stack = [(s, 1) for s in reversed(doc.sections)]
    while stack:
        item = stack.pop()
        if item is close:
            out.append("</section>\n")
            continue
        s, lvl = item
        tag = f"h{min(lvl + 1, 6)}"
        head = escape(s.title)
        if nums is not None:
            head = f"{nums[id(s)]} {head}"
        out.append(f'<section id="{a[id(s)]}">\n<{tag}>{head}</{tag}>\n')
        out.extend(f"<p>{escape(line)}</p>\n" for line in s.body)
        stack.append(close)
        stack.extend((c, lvl + 1) for c in reversed(s.children))
    out.append("</article>\n")
    return "".join(out)


def markdown(doc):
    blocks = [f"# {doc.meta['title']}"] if doc.meta.get("title") else []
    for lvl, s, _ in preorder(doc.sections):
        blocks.append("#" * min(lvl + 1, 6) + " " + s.title)
        if s.body:
            blocks.append("\n".join(s.body))
    return "\n\n".join(blocks) + "\n"


def toc(doc, max_depth=None):
    a = anchors(doc)
    entries = []
    stack = [(s, str(i), 1) for i, s in enumerate(doc.sections, 1)][::-1]
    while stack:
        s, num, lvl = stack.pop()
        if max_depth is not None and lvl > max_depth:
            continue
        entries.append((lvl, num, s.title, a[id(s)]))
        for i in range(len(s.children), 0, -1):
            stack.append((s.children[i - 1], f"{num}.{i}", lvl + 1))
    return entries


def toc_text(doc, max_depth=None):
    return "".join("  " * (lvl - 1) + f"{num} {title}\n" for lvl, num, title, _ in toc(doc, max_depth))


def flat(doc):
    a = anchors(doc)
    return [(lvl, a[id(s)], a[id(p)] if p is not None else None, s.title)
            for lvl, s, p in preorder(doc.sections)]


def flat_text(doc):
    return "".join(f"{lvl}\t{anc}\t{par or '-'}\t{title}\n" for lvl, anc, par, title in flat(doc))


def outline(doc):
    lines = [f"%{k} {v}" for k, v in doc.meta.items()]
    for lvl, s, _ in preorder(doc.sections, 0):
        pad = "  " * lvl
        lines.append(pad + s.title + (f" {{#{s.id}}}" if s.id else ""))
        lines.extend(f"{pad}  | {line}" for line in s.body)
    return "".join(line + "\n" for line in lines)


def stats(doc):
    t = {"sections": 0, "max_depth": 0, "leaves": 0, "words": 0}
    for lvl, s, _ in preorder(doc.sections):
        t["sections"] += 1
        t["max_depth"] = max(t["max_depth"], lvl)
        t["leaves"] += 0 if s.children else 1
        t["words"] += len(s.title.split()) + sum(len(line.split()) for line in s.body)
    return t


def stats_text(doc):
    s = stats(doc)
    return (f"sections: {s['sections']}\nmax depth: {s['max_depth']}\n"
            f"leaves: {s['leaves']}\nwords: {s['words']}\n")


def same_tree(x_sections, y_sections):
    """Structural equality (title, id, body, children) without recursion."""
    if len(x_sections) != len(y_sections):
        return False
    stack = list(zip(x_sections, y_sections))
    while stack:
        a, b = stack.pop()
        if (a.title, a.id, list(a.body), len(a.children)) != (b.title, b.id, list(b.body), len(b.children)):
            return False
        stack.extend(zip(a.children, b.children))
    return True


def pruned_shape(doc, max_depth):
    return [(lvl, s.title, s.id, list(s.body), len(s.children) if lvl < max_depth else 0)
            for lvl, s, _ in preorder(doc.sections) if lvl <= max_depth]


def shape(doc):
    return [(lvl, s.title, s.id, list(s.body), len(s.children)) for lvl, s, _ in preorder(doc.sections)]


# --- cases ------------------------------------------------------------------------------

def check(cond, what):
    if not cond:
        raise AssertionError(what)


def case_html(build, n, numbered=False):
    import outliner
    doc = build(n)
    check(outliner.render_html(doc, numbered=numbered) == html(doc, numbered), "render_html output differs")


def case_markdown(build, n):
    import outliner
    doc = build(n)
    check(outliner.render_markdown(doc) == markdown(doc), "render_markdown output differs")


def case_toc(build, n, max_depth=None):
    import outliner
    doc = build(n)
    got = [tuple(e) for e in outliner.toc_entries(doc, max_depth)]
    check(got == toc(doc, max_depth), "toc_entries differ")
    check(outliner.render_toc(doc, max_depth) == toc_text(doc, max_depth), "render_toc differs")


def case_flat(build, n):
    import outliner
    doc = build(n)
    check([tuple(r) for r in outliner.flatten(doc)] == flat(doc), "flatten differs")
    check(outliner.render_flat(doc) == flat_text(doc), "render_flat differs")


def case_stats(build, n):
    import outliner
    doc = build(n)
    check(outliner.stats(doc) == stats(doc), "stats differ")
    check(outliner.render_stats(doc) == stats_text(doc), "render_stats differs")


def case_anchors(build, n):
    import outliner
    doc = build(n)
    check(outliner.assign_anchors(doc) == anchors(doc), "assign_anchors differs")


def case_numbers(build, n):
    import outliner
    doc = build(n)
    check(outliner.section_numbers(doc) == numbers(doc), "section_numbers differs")


def case_outline_round_trip(build, n):
    import outliner
    doc = build(n)
    text = outliner.to_outline(doc)
    check(text == outline(doc), "to_outline differs")
    parsed = outliner.parse(text)
    check(parsed.meta == doc.meta, "parsed meta differs")
    check(same_tree(parsed.sections, doc.sections), "parse(to_outline(doc)) has a different tree")


def case_model(build, n):
    doc = build(n)
    order = [s for _, s, _ in preorder(doc.sections)]
    check(all(a is b for a, b in zip(doc.walk(), order)) and len(list(doc.walk())) == len(order),
          "Document.walk order differs")
    top = doc.sections[1] if len(doc.sections) > 1 else doc.sections[0]
    sub = [s for _, s, _ in preorder([top])]
    walked = list(top.walk())
    check(len(walked) == len(sub) and all(a is b for a, b in zip(walked, sub)), "Section.walk order differs")
    check(doc.count() == len(order), "Document.count")
    check(top.count() == len(sub), "Section.count")
    depth = max(lvl for lvl, _, _ in preorder(doc.sections))
    check(doc.height() == depth, "Document.height")
    check(top.height() == max(lvl for lvl, _, _ in preorder([top])), "Section.height")
    last = order[-2] if len(order) > 1 else order[-1]
    check(doc.find(last.title) is next(s for s in order if s.title == last.title), "Document.find")
    check(top.find(last.title) is next(s for s in sub if s.title == last.title), "Section.find")
    check(doc.find("no such title") is None and top.find("no such title") is None, "find missing")


def case_clone_eq(build, n):
    from outliner import Document
    doc = build(n)
    copy = doc.clone()
    check(isinstance(copy, Document) and copy.meta == doc.meta, "clone meta")
    check(same_tree(copy.sections, doc.sections), "clone has a different tree")
    originals = {id(s) for _, s, _ in preorder(doc.sections)}
    check(not any(id(s) in originals for _, s, _ in preorder(copy.sections)), "clone shares sections")
    check(copy == doc, "clone == original")
    check(copy.sections[1] == doc.sections[1], "Section == Section")
    check(not (copy != doc), "!= on equal documents")
    sub = doc.sections[1].clone()
    check(same_tree([sub], [doc.sections[1]]), "Section.clone")
    deepest = [s for _, s, _ in preorder(copy.sections)][-2]
    deepest.title += "!"
    check(copy != doc and not (copy == doc), "changed clone still equal")
    check(copy.sections[1] != doc.sections[1], "changed Section still equal")
    deepest.title = deepest.title[:-1]
    deepest.body.append("extra")
    check(copy != doc, "body change not detected")


def case_prune(build, n, max_depth):
    import outliner
    doc = build(n)
    before = shape(doc)
    pruned = outliner.prune(doc, max_depth)
    check(pruned.meta == doc.meta, "prune meta")
    check(shape(pruned) == pruned_shape(doc, max_depth), "prune result differs")
    check(shape(doc) == before, "prune changed its input")


def case_strip(build, n):
    import outliner
    doc = build(n)
    before = shape(doc)
    stripped = outliner.strip_bodies(doc)
    check(shape(stripped) == [(lvl, t, i, [], c) for lvl, t, i, _, c in before], "strip_bodies result")
    check(shape(doc) == before, "strip_bodies changed its input")


def ref_prune(doc, max_depth):
    from outliner import Document, Section

    def make(s):
        return Section(s.title, id=s.id, body=s.body)

    tops = [make(s) for s in doc.sections]
    stack = [(s, c, 1) for s, c in zip(doc.sections, tops)]
    while stack:
        s, c, lvl = stack.pop()
        if lvl < max_depth:
            for child in s.children:
                cc = make(child)
                c.children.append(cc)
                stack.append((child, cc, lvl + 1))
    return Document(tops, meta=doc.meta)


def case_parse_file(build, n):
    import outliner
    doc = outliner.parse(deep_file_text(n))
    expected = build(n)
    check(doc.meta == expected.meta, "parsed meta differs")
    check(same_tree(doc.sections, expected.sections), "parsed tree differs")


def case_cli(build, n, fmt, path, max_depth=None):
    import contextlib
    import io
    from outliner.cli import main as cli_main

    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(deep_file_text(n))
    argv = [path, "--format", fmt] + (["--max-depth", str(max_depth)] if max_depth else [])
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli_main(argv)
    check(code == 0, f"exit status {code}")
    doc = build(n)
    if max_depth:
        doc = ref_prune(doc, max_depth)
    expected = {"html": html, "md": markdown, "toc": toc_text, "flat": flat_text,
                "outline": outline, "stats": stats_text}[fmt](doc)
    check(out.getvalue() == expected, f"--format {fmt} output differs")


CASES = {
    "html": case_html, "markdown": case_markdown, "toc": case_toc, "flat": case_flat,
    "stats": case_stats, "anchors": case_anchors, "numbers": case_numbers,
    "outline": case_outline_round_trip, "model": case_model, "clone_eq": case_clone_eq,
    "prune": case_prune, "strip": case_strip, "parse_file": case_parse_file, "cli": case_cli,
}
BUILDERS = {"chain": chain, "zigzag": zigzag, "deep_file": deep_file}


def main(case, builder, n, **kwargs):
    start = sys.getrecursionlimit()
    CASES[case](BUILDERS[builder], n, **kwargs)
    print(json.dumps({"ok": True, "limit_before": start, "limit_after": sys.getrecursionlimit()}))
