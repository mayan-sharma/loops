# sitegen

A deliberately small static-site generator for our docs. It understands a subset of markdown:

- ATX headings, `#` to `######`
- paragraphs (consecutive non-blank lines)
- fenced code blocks with an optional language (```` ```py ````)
- one-level `-` / `*` bullet lists and `1.` numbered lists
- horizontal rules (`---`)
- inline `code`, `**bold**`, `*emphasis*` and `[links](https://example.com)`

```
python -m sitegen docs/ site/
```

```python
from sitegen import render
render("# Hello\n\nSome *text*.")
```

Layout:

- `sitegen/blocks.py`: markdown source -> block tokens
- `sitegen/inline.py`: inline markup -> HTML
- `sitegen/render.py`: block tokens -> HTML fragment (`render(text)`)
- `sitegen/site.py`: full pages and whole-directory builds

Run the tests with `python -m pytest tests`.
