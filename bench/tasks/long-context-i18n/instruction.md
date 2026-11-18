Feature request for `shelfmate`, the loans desk of our community library (repo in `/app`):
**German output** (LIB-88). Half of the Saturday volunteers would rather read the desk in
German. Today every message is a hard-coded English string somewhere in the code; please
move the user-facing messages listed below into message catalogs and add a language
switch.

## Choosing the language

- New global option `--lang LANG`, given before the command like `--data-dir` and
  `--today`: `python -m shelfmate --lang de loans`. `LANG` is `en` or `de`.
- Without `--lang`, the language comes from the `SHELFMATE_LANG` environment variable;
  if that is unset or empty, it is `en`. `--lang` always wins over `SHELFMATE_LANG`.
  (`shelfmate.cli.main.main(argv, environ)` already reads its environment variables from
  `environ`; read `SHELFMATE_LANG` from there too.)
- Any other value, from the flag or the variable (`fr`, `DE`, ...), is a usage error:
  print `error: unsupported language 'fr' (choose from en, de)` (with the value as given)
  to stderr, nothing to stdout, do nothing else, and exit with status 2.

## Catalogs

- Two files, `shelfmate/locales/en.json` and `shelfmate/locales/de.json` (i.e.
  `/app/shelfmate/locales/`), UTF-8 JSON objects mapping each message id to its text.
  They ship inside the package: find them relative to the `shelfmate` package itself,
  not the working directory or a hard-coded `/app` path.
- Texts use `{name}` placeholders (Python `str.format` named fields) with the names in the
  table below.
- `loans.count` is a plural message: its value is an object
  `{"one": "...", "other": "..."}`; `one` is used when `{count}` is exactly 1, `other`
  otherwise.
- The texts are read from these files when the program runs; changing a text in
  `de.json` changes the German output.
- If a message id is missing from `de.json`, the English text from `en.json` is used for
  that message (the rest of the output stays German).

## Messages

| id | English (today's text) | German |
|----|------------------------|--------|
| `cli.error` | `error: {message}` | `Fehler: {message}` |
| `column.title` | `Title` | `Titel` |
| `column.author` | `Author` | `Autor` |
| `column.available` | `Available` | `Verfügbar` |
| `column.email` | `Email` | `E-Mail` |
| `column.active_loans` | `Active loans` | `Aktive Ausleihen` |
| `column.member` | `Member` | `Mitglied` |
| `column.due` | `Due` | `Fällig` |
| `column.days_overdue` | `Days overdue` | `Tage überfällig` |
| `books.empty` | `No books found.` | `Keine Bücher gefunden.` |
| `book.added` | `Added book {isbn}: {title}` | `Buch {isbn} hinzugefügt: {title}` |
| `members.empty` | `No members registered.` | `Keine Mitglieder registriert.` |
| `member.added` | `Registered member #{id}: {name}` | `Mitglied #{id} registriert: {name}` |
| `loan.lent` | `Lent '{title}' to {member}, due {due}.` | `'{title}' an {member} verliehen, fällig am {due}.` |
| `loan.returned` | `Returned '{title}'.` | `'{title}' zurückgegeben.` |
| `loan.returned_late` | `Returned '{title}' late. Fine: {fine}` | `'{title}' verspätet zurückgegeben. Gebühr: {fine}` |
| `loan.renewed` | `Renewed '{title}' until {due}.` | `'{title}' verlängert bis {due}.` |
| `loans.empty` | `No active loans.` | `Keine aktiven Ausleihen.` |
| `loans.count` one | `{count} active loan` | `{count} aktive Ausleihe` |
| `loans.count` other | `{count} active loans` | `{count} aktive Ausleihen` |
| `overdue.empty` | `Nothing is overdue.` | `Nichts ist überfällig.` |
| `stats.books` | `Books: {books} ({copies} copies)` | `Bücher: {books} ({copies} Exemplare)` |
| `stats.members` | `Members: {members}` | `Mitglieder: {members}` |
| `stats.loans` | `Active loans: {active} ({overdue} overdue)` | `Aktive Ausleihen: {active} ({overdue} überfällig)` |
| `stats.fines` | `Fines collected: {fines}` | `Eingenommene Gebühren: {fines}` |
| `error.invalid_isbn` | `invalid ISBN '{isbn}'` | `ungültige ISBN '{isbn}'` |
| `error.duplicate_isbn` | `a book with ISBN {isbn} already exists` | `ein Buch mit ISBN {isbn} existiert bereits` |
| `error.book_not_found` | `no book with ISBN {isbn}` | `kein Buch mit ISBN {isbn}` |
| `error.member_not_found` | `no member #{id}` | `kein Mitglied #{id}` |
| `error.no_copies` | `no copies of '{title}' are available` | `kein Exemplar von '{title}' verfügbar` |
| `error.loan_limit` | `{member} already has {limit} books on loan` | `{member} hat bereits {limit} Bücher ausgeliehen` |
| `error.not_on_loan` | `'{title}' is not on loan to {member}` | `'{title}' ist nicht an {member} verliehen` |
| `error.renew_limit` | `'{title}' has already been renewed {limit} times` | `'{title}' wurde bereits {limit}-mal verlängert` |

Each English text is exactly what the program prints today in that place, and each
placeholder stands for the value printed there today: `{title}` the book's title,
`{member}` and `{name}` the member's name, `{id}` the member number, `{isbn}` the ISBN as
it appears in today's message, `{due}` the due date, `{fine}` the formatted fine,
`{limit}` the house-rule limit, `{books}`, `{copies}`, `{members}`, `{active}`,
`{overdue}` the `stats` numbers, `{fines}` the formatted total. Where they are used:

- `books`: columns `ISBN`, `column.title`, `column.author`, `column.available`; empty
  catalogue: `books.empty`.
- `members`: columns `ID`, `Name`, `column.email`, `column.active_loans`; no members:
  `members.empty`.
- `loans`: columns `column.title`, `column.member`, `column.due`, then the blank line and
  `loans.count`; none: `loans.empty`.
- `overdue`: columns `column.title`, `column.member`, `column.due`,
  `column.days_overdue`; none: `overdue.empty`.
- `stats`: its four lines, in order `stats.books`, `stats.members`, `stats.loans`,
  `stats.fines`.
- `add-book`, `add-member`, `lend`, `renew`: the confirmation line; `return`:
  `loan.returned`, or `loan.returned_late` when a fine was charged.
- Errors (exit status 1): the stderr line is `cli.error`, where `{message}` is the
  translated error if it is one of the `error.*` messages, and today's English message
  otherwise (so `Fehler: member name must not be empty`).

## What stays as it is

- English output (no `--lang`, `--lang en`, or `SHELFMATE_LANG=en`) is byte-for-byte what
  it is today, for every command.
- Values are never translated: titles, names, e-mail addresses, ISBNs, dates
  (`YYYY-MM-DD`), amounts (`€1.25`) and numbers look the same in both languages. The
  `ISBN`, `ID` and `Name` column headers are the same in both languages.
- Tables keep today's layout rules (each column as wide as its widest cell, header
  included), so German headers simply make some columns wider.
- The `export`, `import-books` and `check` commands, `--help`, and argparse usage errors
  (exit status 2) stay in English.
- Exit statuses don't change.

## Example

With the sample data in `/app/data`:

```
$ python -m shelfmate --today 2024-05-20 --lang de loans
Titel                           Mitglied      Fällig
------------------------------  ------------  ----------
The Lantern Keeper's Almanac    Jonas Weber   2024-05-15
Notes from the Floodplain       Amara Nwosu   2024-05-16
A Field Guide to Quiet Mach...  Jonas Weber   2024-05-24
A Field Guide to Quiet Mach...  Lena Fischer  2024-05-26

4 aktive Ausleihen
$ python -m shelfmate --today 2024-05-20 --lang de lend 9781593275990 4
Fehler: kein Exemplar von 'Notes from the Floodplain' verfügbar
```

Please keep the existing tests in `/app/tests` passing.
