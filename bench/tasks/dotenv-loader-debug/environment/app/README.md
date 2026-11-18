# notifier

Sends alert e-mails and chat messages for the ops team. This repository holds the
configuration layer: a small `.env` loader (`notifier/dotenv.py`) and the typed
settings built from it (`notifier/settings.py`).

```
python -m notifier --env .env.production --check   # validate a config and exit
python -m pytest                                    # run the tests
```

## `.env` syntax

- The file is UTF-8 text. Lines end with `\n`; a `\r` right before it is ignored.
- Leading and trailing spaces and tabs on a line are ignored. A line that is then empty,
  or whose first character is `#`, is skipped.
- Every other line is an assignment `KEY=VALUE`, optionally preceded by the word
  `export` and at least one space or tab (`export KEY=VALUE`). Spaces and tabs are
  allowed around the key and around the `=`.
- A key is a letter or `_` followed by letters, digits or `_` (`[A-Za-z_][A-Za-z0-9_]*`).
- The value is the rest of the line after the `=`, in one of three forms, decided by its
  first character after any leading spaces/tabs:
  - **Single-quoted** `'...'`: everything up to the next `'` is taken literally. There
    are no escapes; `#`, `\` and `"` are ordinary characters.
  - **Double-quoted** `"..."`: ends at the first `"` that is not escaped. The escapes
    are `\n` (newline), `\t` (tab), `\"` (`"`) and `\\` (`\`); a backslash followed by
    any other character is kept as is, backslash included. `#` and `'` are ordinary
    characters.
  - After the closing quote of a quoted value only spaces/tabs may follow, optionally
    followed by a comment starting with `#`.
  - **Unquoted** (anything else): runs to the end of the line. A `#` preceded by a space
    or tab starts a comment, which is dropped together with that whitespace; any other
    `#` is part of the value (`URL=https://example.com/#top`). Leading and trailing
    spaces/tabs are removed. The value may be empty (`KEY=` gives `""`).
- There is no variable expansion: `$NAME` and `${NAME}` stay exactly as written.
- Values never span lines.
- If a key appears more than once, the last assignment wins.

Anything else is an error: `parse_dotenv` raises `DotenvError` whose `lineno` attribute
is the 1-based line number and whose message starts with `line <lineno>: `. That covers
a line without `=`, an invalid key, a quoted value without its closing quote, and any
text other than a comment after a closing quote.
