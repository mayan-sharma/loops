Bug report for `cronsched` (repo in `/app`), the package our job runner uses to work out
when cron jobs fire next. Three schedules from the ops team's crontab come out wrong:

1. "9am on the 1st of the month **and** every Monday":

   ```
   $ python -m cronsched next "0 9 1 * 1" --after "2024-03-01 10:00"
   2024-04-01 09:00 Mon
   ```

   Expected `2024-03-04 09:00 Mon`. It only fires on days that are both the 1st and a
   Monday.

2. "6:30 every Sunday", written the way half the team writes Sundays:

   ```
   $ python -m cronsched next "30 6 * * 7" --after "2024-03-01 10:00"
   error: day-of-week value 7 out of range 0-6
   ```

   Expected `2024-03-03 06:30 Sun`.

3. "Every 5 minutes from :10 to :30":

   ```
   $ python -m cronsched next "10-30/5 * * * *" --after "2024-05-05 12:26"
   2024-05-05 13:10 Sun
   ```

   Expected `2024-05-05 12:30 Sun`.

Please fix the package so it follows the cron semantics below, everywhere they apply
(`parse`, `CronExpression.matches`, `next_run`, `next_runs`, `Scheduler`, the CLI).
Keep the public API as it is, and keep the existing tests in `/app/tests` passing.

## Supported grammar

An expression is either one of the macros `@yearly`/`@annually` (`0 0 1 1 *`),
`@monthly` (`0 0 1 * *`), `@weekly` (`0 0 * * 0`), `@daily`/`@midnight` (`0 0 * * *`),
`@hourly` (`0 * * * *`), or five fields separated by whitespace:

| field        | allowed values                           |
|--------------|------------------------------------------|
| minute       | 0-59                                     |
| hour         | 0-23                                     |
| day of month | 1-31                                     |
| month        | 1-12                                     |
| day of week  | 0-7, where both 0 and 7 mean Sunday (1 = Monday, ..., 6 = Saturday) |

Each field is a comma-separated list of items. An item is one of:

- `*`: every allowed value (for day of week: 0-6);
- `*/S`: every `S`th value of the field's range, starting at its lowest value;
- `N`: a single value;
- `N-M`: every value from `N` to `M`, both included (`N` must not be greater than `M`);
- `N-M/S`: every `S`th value from `N` up to and including `M`, starting at `N`
  (so `10-30/5` is 10, 15, 20, 25, 30 and `1-10/4` is 1, 5, 9).

Values are decimal digits; the step `S` is a whole number of at least 1 and may be
larger than the range. Names (`MON`, `JAN`), `?`, `L`, `W`, `#`, and a step without `*`
or a range (`5/10`) are not supported and raise `CronSyntaxError`, as do out-of-range
values (such as 8 for day of week) and backwards ranges.

`CronExpression.days_of_week` holds values 0-6 with Sunday as 0: a 7 in the expression
is stored as 0.

## Which days match

A time matches when its minute, hour and month are in their fields and its day matches:

- if the day-of-month field and the day-of-week field are **both** restricted (anything
  other than exactly `*`), the day matches when **either** the day of month **or** the
  day of week is in its field;
- otherwise (at least one of them is exactly `*`), the day must be in both fields (the
  `*` one allows every day).

`next_run(expr, after)` returns the first matching whole minute strictly after `after`,
and raises `ScheduleError` if nothing matches within ten years (for example
`0 0 31 2 *`).
