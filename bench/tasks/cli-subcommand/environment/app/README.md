# todo

A tiny command-line todo list that keeps its items in a JSON file.

```
$ python -m todo add Buy milk
Added 1: Buy milk
$ python -m todo add Pay rent
Added 2: Pay rent
$ python -m todo done 2
Completed 2: Pay rent
$ python -m todo list
  1 [ ] Buy milk
  2 [x] Pay rent (done 2024-03-01)
$ python -m todo --store ~/work.json list --pending
No items.
```

The store defaults to `todo.json` in the current directory; `--store PATH` (before the command)
or the `TODO_STORE` environment variable selects another file.

## Store format

The store is a JSON list of items:

```json
[
  {"id": 1, "title": "Buy milk", "done": false, "created": "2024-02-27", "completed": null},
  {"id": 2, "title": "Pay rent", "done": true, "created": "2024-02-27", "completed": "2024-03-01"}
]
```

Dates are ISO `YYYY-MM-DD`. `completed` is set when an item is marked done.

## Development

`todo.cli.main(argv)` runs the CLI and returns the exit status. Run the tests with
`python -m pytest tests`.
