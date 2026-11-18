I need traffic numbers from our web front end for the capacity review, and I want a
script I can rerun every week. The access logs are in `/app/logs/`: `access.log`
(current), `access.log.1`, and the older, gzip-compressed rotations `access.log.2.gz` and
`access.log.3.gz`.

Please write `/app/logstats.py` (Python 3.12, standard library only):

```
python logstats.py LOGDIR OUT
```

It reads every file directly inside `LOGDIR` whose name starts with `access.log` (files
whose name ends in `.gz` are gzip-compressed; the rest are plain text) and ignores every
other file there. It writes the statistics as JSON to the file `OUT` and exits with status
0. If `LOGDIR` is not an existing directory it prints an error to stderr, writes nothing
and exits with status 2.

Then run it on the real logs so that `/app/stats.json` holds the result for
`/app/logs/`.

## Log format

Decode each file as UTF-8, replacing undecodable bytes (Python's `errors="replace"`).
Lines end with `\n`; a `\r` right before it is ignored. A well-formed line looks like
this:

```
203.0.113.7 - alice [02/Nov/2024:03:51:35 +0000] "GET /api/orders?id=3 HTTP/1.1" 200 512 "https://shop.example.com/" "curl/8.4.0" 37
```

Fields are separated by single spaces, in this order, with nothing else on the line:

1. client address, 2. ident, 3. user: each a non-empty run of non-space characters;
4. the time: `[`, one or more characters other than `]`, `]`;
5. the request: `"`, the method (one or more upper-case letters `A`-`Z`), a space, the
   target (starts with `/`, no spaces), a space, the protocol (`HTTP/` followed by one
   or more non-space characters), `"`;
6. the status: exactly three digits;
7. the response size: one or more digits, or `-`;
8. the referrer and 9. the user agent: each `"`, any characters other than `"`, `"`;
10. the latency in milliseconds: one or more digits.

Equivalently, the line (without its line ending) must fully match this Python regular
expression:

```
(\S+) (\S+) (\S+) \[([^\]]+)\] "([A-Z]+) (/\S*) (HTTP/\S+)" (\d{3}) (\d+|-) "([^"]*)" "([^"]*)" (\d+)
```

The logs also contain junk: lines from an older formatter without the latency, requests
logged as `"-"`, binary garbage, truncated lines and so on. Skip every line that is not
well-formed; only well-formed lines count as requests.

## Output

`OUT` must contain one JSON object with exactly these keys:

```json
{
  "total_requests": 1234,
  "status_counts": {"200": 1100, "304": 80, "404": 54},
  "top_paths": [
    {"path": "/api/orders", "count": 400},
    {"path": "/healthz", "count": 300}
  ],
  "latency_ms": {"p50": 31, "p95": 170}
}
```

- `total_requests`: the number of well-formed lines.
- `status_counts`: for every status that occurs, the status as a string (e.g. `"200"`)
  mapped to the number of requests with it.
- `top_paths`: the five paths with the most requests, as `{"path": ..., "count": ...}`
  objects, most requests first; paths with the same count are ordered by path ascending
  (plain string comparison). If there are fewer than five paths, list them all. The path
  is the request target with any query string removed: everything from the first `?` on
  is dropped, so `/api/orders?id=3` counts as `/api/orders`.
- `latency_ms`: the 50th and 95th percentile of the latencies of all requests, by the
  nearest-rank method: sort the `N` latencies ascending; the `p`-th percentile is the
  value at 1-based position `ceil(p * N / 100)`, computed in integer arithmetic as
  `(p * N + 99) // 100`. Both values are integers. When there are no requests,
  `total_requests` is `0`, `status_counts` is `{}`, `top_paths` is `[]` and both
  percentiles are `null`.

(The numbers above only show the shape.)
