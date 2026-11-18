# HTML injection through templates: dotted lookups and `'` are not escaped, `|safe` breaks chains

A security review of our notification e-mails and status page found three problems in
`minitpl`'s auto-escaping (`Template(source)` with the default `autoescape=True`).

**1. Values reached through dotted lookups are never escaped.**

```python
render("<p>{{ user.bio }}</p>", {"user": {"bio": "<script>steal()</script>"}})
# '<p><script>steal()</script></p>'    -- should be escaped
```

A value must be escaped the same way no matter how it was looked up: plain names, mapping keys,
attributes and list indexes, at any depth (`{{ a }}`, `{{ a.b }}`, `{{ order.items.0.title }}`),
with or without filters.

**2. `'` is not escaped**, so `<input value='{{ query }}'>` can be broken out of. The
escaping table must be exactly:

| character | replacement |
|---|---|
| `&` | `&amp;` |
| `<` | `&lt;` |
| `>` | `&gt;` |
| `"` | `&quot;` |
| `'` | `&#x27;` |

No other character is changed, and every `&` is escaped, including one that already starts an
entity (`"&amp;"` becomes `"&amp;amp;"`). The public `minitpl.escape(text)` must use the same
table.

**3. `safe` only works as the last filter.** It is applied in place, turning the value into a
string early, so the filters after it see the wrong value or drop the mark:

```python
render("{{ banner|safe|trim }}", {"banner": "  <b>Sale!</b> "})
# '&lt;b&gt;Sale!&lt;/b&gt;'   -- should be '<b>Sale!</b>'
render("{{ links|safe|join }}", {"links": ["<a href=/a>a</a>", "<a href=/b>b</a>"]})
# joins the characters of a string -- should be '<a href=/a>a</a>, <a href=/b>b</a>'
```

The rule for a `{{ expr|f1|f2... }}` tag must be:

1. Look up `expr`.
2. Apply every filter except `safe` in order, left to right, each to the result of the previous
   one. Filters always work on the original, unescaped value (`{{ name|length }}` for `"<b>"`
   is `3`). `safe` does not change the value and may appear anywhere in the chain, any number
   of times.
3. Convert the result to text (`None` becomes `""`, anything else `str()`).
4. If auto-escaping is on and `safe` does not appear anywhere in the chain, escape the text with
   the table above. Otherwise insert it as it is.

With `autoescape=False` nothing is ever escaped (dotted lookups included) and `safe` makes no
difference. Everything else (lookup rules, `UndefinedError`, filters, `TemplateError` for unknown
filters or bad expressions) should keep working as documented in the README.
