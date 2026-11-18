# cronsched

Cron expressions and a tiny crontab-style scheduler for our job runner.

```python
import datetime as dt
from cronsched import next_run, parse

next_run("*/15 9-17 * * 1-5", dt.datetime(2024, 3, 8, 16, 50))  # 2024-03-08 17:00
parse("0 2 * * *").hours                                         # frozenset({2})
```

Command line:

```
$ python -m cronsched next "0 9 * * 1-5" --after "2024-03-08 09:00" --count 2
2024-03-11 09:00 Mon
2024-03-12 09:00 Tue
$ python -m cronsched due /etc/cronsched/crontab --at "2024-03-04 02:00"
```

Run the tests with `python -m pytest` from the repository root.
