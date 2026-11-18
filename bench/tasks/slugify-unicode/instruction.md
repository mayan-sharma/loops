# `slugify` mangles accented titles, leaves stray dashes and cuts words in half

Our French and German authors keep getting broken post URLs from `blogkit.slugify`:

```python
>>> slugify("Crème brûlée")
'cr-me-br-l-e'                  # expected 'creme-brulee'
>>> slugify("  Hello, World!  ")
'-hello-world-'                 # expected 'hello-world'
>>> slugify("How we cut our build times in half", max_length=14)
'how-we-cut-our'                # fine
>>> slugify("How we cut our build times in half", max_length=12)
'how-we-cut-o'                  # expected 'how-we-cut'
>>> slugify("!!!")
'-'                             # expected 'untitled'
```

Please make `slugify(title, max_length=60)` follow this spec exactly (the signature, the
default and the `ValueError` for a `max_length` below 1 stay as they are):

1. Normalize the title with `unicodedata.normalize("NFKD", ...)` and drop every combining
   character (`unicodedata.combining(ch)` is non-zero). So `é` becomes `e`, `ﬁ` becomes `fi`,
   `①` becomes `1` and full-width `Ａ` becomes `A`.
2. Lowercase.
3. Replace every run of one or more characters that are not ASCII lowercase letters or digits
   (`a`-`z`, `0`-`9`) with a single `-`. Characters with no ASCII decomposition (e.g. `日本`,
   `Привет`) count as such characters, so they are not kept.
4. Remove leading and trailing `-`.
5. If `max_length` is not `None` and the slug is longer than `max_length`, shorten it to the
   longest prefix that ends at a word boundary (the end of a word, i.e. the slug continues with
   `-` right after it) and is at most `max_length` characters, without a trailing `-`. If not
   even the first word fits, cut the slug hard to exactly `max_length` characters
   (`slugify("Supercalifragilistic", max_length=5) == "super"`).
6. If the result is empty, return `"untitled"` (whatever `max_length` is).

`unique_slug()` and `new_post()` in `blogkit.posts` build on `slugify`, so they should pick up
the fix without changes; their behaviour for titles that already worked must stay the same.
