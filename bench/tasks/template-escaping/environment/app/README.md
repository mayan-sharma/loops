# minitpl

A deliberately tiny template engine for the notification e-mails and the status page. It only
does variable substitution with filters; anything fancier belongs in the calling code.

```python
from minitpl import Template, render

Template("Hello {{ user.name|title }}!").render({"user": {"name": "ada lovelace"}})
# 'Hello Ada Lovelace!'

render("<p>{{ comment }}</p>", {"comment": "<script>"})
# '<p>&lt;script&gt;</p>'
```

## Syntax

- `{{ expr }}` is replaced by the value of `expr`; everything outside `{{ }}` is copied as is.
  Whitespace inside the braces is optional.
- `expr` is a variable name, optionally followed by dotted lookups: `user.name`,
  `order.items.0.title`. For each `.part`: if the current value is a mapping that has the key,
  use `value[part]`; else, if `part` is a number and the value is a list or tuple, use
  `value[int(part)]`; else use the attribute `part` (names starting with `_` are never looked
  up). Anything not found raises `UndefinedError` (a `TemplateError`) naming the dotted path.
- `expr|filter|filter...` applies filters left to right. Unknown filters raise `TemplateError`
  when the template is created.
- `None` renders as an empty string; other values are converted with `str()`.

## Filters

| filter | result |
|---|---|
| `upper`, `lower`, `title`, `trim` | the `str` method of the same name (`trim` is `strip`) |
| `length` | `len(value)` |
| `join` | the items converted with `str()` and joined with `", "` |
| `first`, `last` | the first / last item |
| `safe` | do not HTML-escape this value |

## Escaping

`Template(source, autoescape=True)` HTML-escapes every substituted value unless it is marked
`safe`. With `autoescape=False` values are inserted as they are.

## Development

Run the tests with `python -m pytest tests`.
