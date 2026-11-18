The `notifier` service (repo in `/app`) won't start in production. Ops shipped the
production config as `/app/.env.production`, and the config check fails:

```
$ cd /app && python -m notifier --env .env.production --check
notifier: cannot start: line 4: invalid key 'export APP_ENV'
```

The config file is fine; it follows the syntax we document. Our `.env` loader,
`parse_dotenv` / `load_dotenv` in `notifier/dotenv.py`, gets several parts of that
syntax wrong: it chokes on `export KEY=value`, cuts values at a `#` even inside quotes or
in the middle of a URL, treats single and double quotes the same, and trips over blank
and comment lines that start with spaces or tabs. Please fix the loader so that it
implements the syntax below exactly. Once it does,

```
python -m notifier --env .env.production --check
```

must exit with status 0 and print
`config ok: 15 keys, env=production, smtp=smtp.mail.internal:2525`.

Keep the public API as it is (`parse_dotenv(text) -> dict[str, str]`,
`load_dotenv(path) -> dict[str, str]`, `DotenvError` with its `lineno` attribute and
`line <lineno>: ...` message). The existing tests in `/app/tests` must keep passing.

## `.env` syntax (also in `/app/README.md`)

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
