# shelfmate

Loans desk for the Lindenhof community library: the catalogue, the members, and who has
which book until when.

```
python -m shelfmate [--data-dir DIR] [--today YYYY-MM-DD] COMMAND ...
```

| command                                         | what it does                              |
|-------------------------------------------------|-------------------------------------------|
| `add-book ISBN TITLE --author A [--copies N]`   | add a title to the catalogue              |
| `books [--available]`                           | list the catalogue                        |
| `add-member NAME [--email E]`                   | register a member                         |
| `members`                                       | list members and their active loans       |
| `lend ISBN MEMBER_ID [--days N]`                | lend a copy (default loan period 14 days) |
| `return ISBN MEMBER_ID`                         | take a copy back, charging any late fee   |
| `renew ISBN MEMBER_ID`                          | extend a loan by another loan period      |
| `loans [--member ID]`                           | active loans                              |
| `overdue`                                       | active loans past their due date          |
| `stats`                                         | catalogue and loan totals                 |
| `export PATH`                                   | write every loan (history too) as CSV     |
| `import-books CSV`                              | add titles from `isbn,title,author[,copies]` |
| `check`                                         | look for mistakes in the data files       |

Data lives in `books.json`, `members.json` and `loans.json` in the data directory:
`--data-dir DIR`, else `$SHELFMATE_DATA_DIR`, else `data/` next to the package.
"Today" is `--today`, else `$SHELFMATE_TODAY`, else the system date.

House rules (see `shelfmate/utils/config.py`): a member may have 3 books at once, a loan
can be renewed twice, and a late return costs €0.25 per day, at most €5.00.

Exit status: 0 on success, 1 for an error in the request or the data (printed to stderr
as `error: ...`), 2 for a usage error.

Run the tests with `python -m pytest`.
