# LogLens

LogLens reads a log file and prints a plain text summary of it: line counts, the time span, counts by level word, the top repeated error messages grouped so the same error at different addresses counts once, and the first and last failure lines.

It is for anyone handed a log file who needs the shape of it before reading it line by line: a developer triaging an app log, or an operator checking what a job did overnight. It is a single Python 3 file, `log_lens.py`, and uses only the standard library. Nothing is installed and nothing is sent anywhere.

Worked example, using the sample log in this folder:

```
$ python3 log_lens.py sample-app.log
LogLens summary for: sample-app.log
Total lines: 8
Blank lines: 0
Non-blank lines: 8

Time span:
  First timestamp: 2026-12-12 09:00:01
  Last timestamp: 2026-12-12 09:07:08
  Span: 0:07:07

Levels:
  ERROR: 3
  WARN: 1
  INFO: 3
  DEBUG: 1

Top repeated error messages:
  3 x ERROR connection to <IP> failed

Failure lines:
  First failure: 2026-12-12 09:02:03 ERROR connection to 10.0.0.5:8080 failed
  Last failure: 2026-12-12 09:05:06 ERROR connection to 192.168.1.2:8080 failed
```

The three ERROR lines are the same connection error at different IP addresses and ports, so they group into one entry with a count of 3.

## How to run

```
python3 log_lens.py <logfile>
python3 log_lens.py -          (reads from stdin)
```

Example:

```
python3 log_lens.py /var/log/app.log
```

A missing file prints a clean error message and exits nonzero. There is no traceback for that. Weird input does not crash it: files are opened with `errors="replace"`, so binary junk, mixed encodings, and very long lines are handled. An empty file gets a plain message saying the file is empty.

## What the summary contains

- Total line count, plus how many lines were blank.
- Time span, described below.
- Counts by level word.
- Top 5 repeated error messages, grouped after normalization.
- First and last failure lines, quoted verbatim and truncated to about 200 characters each if longer.

Level words are matched case-insensitively as whole words: ERROR, WARN or WARNING (counted together as WARN), INFO, DEBUG, TRACE, and CRITICAL or FATAL (counted together as CRITICAL). Only levels that actually appear are reported.

For the top repeated messages, LogLens looks at lines containing ERROR or CRITICAL or FATAL. If there are no such lines, it falls back to all non-blank lines. Before grouping, each line is normalized: timestamps are removed, numbers become `<N>`, hex strings (both `0x...` and long hex) become `<HEX>`, IP addresses become `<IP>`, ports become `<PORT>`, the contents of quoted strings are dropped, and whitespace is collapsed. That means the same error reported at different ports, IPs, or times groups into one entry with one count. Lines that are JSON are normalized as parsed JSON instead, so their keys and string values stay readable while numbers become `<N>` and timestamp fields are dropped.

## Supported timestamp shapes

- ISO 8601: `2026-12-12T18:30:01`, with optional fractional seconds and a `Z` or numeric offset such as `+00:00`.
- Space separated: `2026-12-12 18:30:01`.
- Syslog: `Dec 12 18:30:01`. This shape carries no year, so a fixed placeholder year is used internally. Spans inside one log still come out right.
- Epoch seconds (10 digits) or epoch milliseconds (13 digits) at the start of a line.

The summary shows the first and last timestamp found in file order and the span between them. If no timestamp in any line parses, the summary says "no timestamps found" in plain words.

## What counts as a failure line

A failure line is any line that contains one of the following:

- The word ERROR, CRITICAL, or FATAL (case-insensitive, whole word).
- The word `Exception`.
- The word `Traceback`.

The summary quotes the first and the last such line in the file. If there are none, it says "no failure lines found".

## Real example

Target: `~/workspace/poker-assistant/bot.log`. This is a genuine log from the poker bot. It is a live JSON lines log: one JSON object per line, each with an `event` field and a `ts` timestamp field. It was still being appended to when this run was captured, so a later run will show slightly larger numbers.

Command:

```
python3 log_lens.py ~/workspace/poker-assistant/bot.log
```

Actual output:

```
LogLens summary for: /home/hatch/workspace/poker-assistant/bot.log
Total lines: 22577
Blank lines: 0
Non-blank lines: 22577

Time span:
  First timestamp: 2026-12-07T13:53:29
  Last timestamp: 2026-12-13T00:12:21
  Span: 5 days, 10:18:52

Levels:
  ERROR: 1249

Top repeated error messages:
  1122 x {"error": "no close frame received or sent", "event": "disconnect", "retry_in": "<N>"}
  91 x {"code": "already_seated", "event": "error", "message": "You are already at a table"}
  11 x {"code": "cannot_rebuy", "event": "error", "message": "Cannot rebuy \u2014 you still have chips."}
  6 x {"error": "timed out during opening handshake", "event": "disconnect", "retry_in": "<N>"}
  4 x {"code": "season_error", "event": "error", "message": "Season validation failed. Please try again."}

Failure lines:
  First failure: {"event": "error", "code": "already_seated", "message": "You are already at a table", "ts": "2026-12-07T14:41:51"}
  Last failure: {"event": "disconnect", "error": "no close frame received or sent", "retry_in": 60, "ts": "2026-12-13T00:12:21"}
```

Notes on this run, stated plainly:

- The 1,249 ERROR count comes from the word "error" appearing in JSON lines, both as an event value and as a field name. This log has no INFO, WARN, DEBUG, TRACE, or CRITICAL level words, so no other levels are reported.
- The headline problem in this log is disconnects: 1,122 lines with the error "no close frame received or sent", with the varying `retry_in` values grouped into one entry.
- The timestamps come from the `ts` field inside each JSON line. LogLens finds timestamps anywhere in a line, not only at the start.

## Tests

```
python3 smoke_test.py
```

The smoke test builds a fixture log with known counts and asserts them exactly: total and blank lines, counts per level, first and last timestamps and the span, the top error group (the same error at 3 different IP and port pairs must group to one entry with count 3), a distinct second error, and the first and last failure lines. It also feeds the tool a file with binary garbage bytes and an empty file, and checks a missing file produces a clean error. It prints PASS or FAIL per assertion and exits nonzero on any failure. Current result: 24 of 24 checks pass.
