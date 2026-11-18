# Feature request: `todo archive --before YYYY-MM-DD`

My store has a few hundred completed items and `todo list` has become useless. I'd like a command
that moves old completed items out of the store into an archive file.

```
$ python -m todo --store ~/todo.json archive --before 2024-03-01
Archived 12 item(s).
```

Behaviour:

- `archive` is a new subcommand with a required option `--before YYYY-MM-DD`. It works with the
  existing global `--store PATH` option like the other commands.
- It moves every item that is done **and** whose `completed` date is strictly before the given
  date. Items completed on that date or later, and items that are not done, stay in the store.
- Archived items go to `archive.json` in the **same directory as the store file**. The archive uses
  the same format as the store (a JSON list of items with the same fields and values). If
  `archive.json` already exists, its items are kept and the newly archived items are appended after
  them, in the order they had in the store.
- The items left in the store keep their ids, fields and order.
- On success it prints exactly `Archived N item(s).` to stdout (N is the number moved, also when it
  is 1) and exits with status 0. When nothing matches it prints `Archived 0 item(s).` and changes no
  files (in particular, it does not create `archive.json`).
- If the `--before` value is not a valid calendar date in `YYYY-MM-DD` form (for example
  `2024-13-01`, `2024-02-30`, `yesterday` or `03/01/2024`), it prints an error message to stderr,
  exits with status 2, and changes no files. (Like other argparse usage errors, it is fine for
  `main()` to raise `SystemExit(2)` here instead of returning 2.)

`todo.cli.main(argv)` should keep returning the exit status for everything else.
