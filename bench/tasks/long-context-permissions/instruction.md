Feature request for `deskq`, our helpdesk tool (repo in `/app`): **role-based
permissions** (DESK-212). Today anyone with an account can do anything. Someone started
on this in `deskq/policies/` but only got as far as a draft matrix that is checked in
one place; finish the job.

## Roles and permissions

Every user has a role: `viewer`, `agent` or `admin` (see `users.json` in the data
directory). Each operation needs one permission, and a role either has it or not:

| permission     | viewer | agent | admin |
|----------------|:------:|:-----:|:-----:|
| `view`         | yes    | yes   | yes   |
| `create`       | yes    | yes   | yes   |
| `comment`      | no     | yes   | yes   |
| `edit`         | no     | yes   | yes   |
| `assign`       | no     | yes   | yes   |
| `close`        | no     | yes   | yes   |
| `reopen`       | no     | no    | yes   |
| `delete`       | no     | no    | yes   |
| `manage_users` | no     | no    | yes   |

(The draft in `deskq/policies/permissions.py` is wrong in places; this table is the
reviewed version.)

Which permission each operation needs:

| service method (the `actor` is the user doing it)                         | CLI command                     | permission     |
|---------------------------------------------------------------------------|---------------------------------|----------------|
| `TicketService.get`, `TicketService.list`                                 | `show`, `list`                  | `view`         |
| `CommentService.list`                                                     | `comments` (and `show`)         | `view`         |
| `SearchService.search`                                                    | `search`                        | `view`         |
| `ReportService.summary`                                                   | `report`                        | `view`         |
| `AssignmentService.workload`                                              | `workload`                      | `view`         |
| `UserService.list`                                                        | `users`                         | `view`         |
| `ExportService.export`                                                    | `export`                        | `view`         |
| `TicketService.create`                                                    | `create`                        | `create`       |
| `CommentService.add`                                                      | `comment`                       | `comment`      |
| `TicketService.update`, `TicketService.start`, `TicketService.wait`       | `edit`, `start`, `wait`         | `edit`         |
| `AssignmentService.assign`, `AssignmentService.unassign`                  | `assign`, `unassign`            | `assign`       |
| `TicketService.close`, `MaintenanceService.close_stale` (also `dry_run`)  | `close`, `close-stale`          | `close`        |
| `TicketService.reopen`                                                    | `reopen`                        | `reopen`       |
| `TicketService.delete`                                                    | `delete`                        | `delete`       |
| `UserService.add`, `UserService.set_role`, `UserService.deactivate`       | `user-add`, `set-role`, `deactivate` | `manage_users` |

## Behaviour

- The services enforce the permissions (not just the CLI): calling one of the methods
  above with an actor whose role lacks the permission raises `PermissionDenied`.
- The permission check comes **first**, before the ticket or user is looked up and
  before any input is validated. For example a viewer commenting on a ticket that
  doesn't exist gets `PermissionDenied`, not "no ticket #99"; an agent running
  `set-role` with a role name that doesn't exist gets `PermissionDenied`, not
  "unknown role".
- A denied operation changes nothing: no ticket, comment or user data is written and
  nothing is added to the audit log.
- Allowed operations behave exactly as they do today.

## `PermissionDenied`

Add it to `deskq/errors.py`, as a subclass of `DeskqError`:

```python
PermissionDenied(action, role)   # e.g. PermissionDenied("comment", "viewer")
```

- `exc.action` is the permission name (`"comment"`), `exc.role` the role name
  (`"viewer"`), both plain strings;
- `str(exc)` is `permission denied: <role> cannot <action>`, e.g.
  `permission denied: viewer cannot comment`.

## CLI

When a command is denied, the CLI (`deskq.cli.main.main(argv, environ)`,
`python -m deskq --as USER ...`) prints `error: ` followed by that message to stderr,
for example

```
$ python -m deskq --as dave comment 3 "any news?"
error: permission denied: viewer cannot comment
```

prints nothing to stdout, and exits with status **3**. The other exit statuses don't
change (0 success, 1 other errors such as an unknown ticket or user, 2 usage errors).

Keep the existing tests in `/app/tests` passing.
