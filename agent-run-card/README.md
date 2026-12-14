# AgentRunCard

AgentRunCard reads agent run logs and produces a one-page HTML morning report: how many runs happened, how long they took, what passed and failed where the log says so, and the errors grouped so repeats collapse into one line with a count.

Single Python 3 file, standard library only. The output is one self-contained HTML file, no external assets, open it in any browser.

## Run it

```bash
python3 agent_run_card.py LOG_OR_DIR [LOG_OR_DIR ...] [--out report.html] [--title "Night Runs"]
```

Pass log files, or folders (scanned recursively for `.jsonl`, `.log`, and `.txt`). Each file counts as one run. Default output is `run-card.html` in the current folder.

## What it reads

- **JSONL records.** Timestamps from `ts`, `time`, `timestamp`, `created_at`, and similar fields (ISO strings or epoch numbers). Status from `status`, `result`, `outcome`, `verdict`, or a boolean `ok` / `success`. Durations from `duration_ms`, `elapsed_s`, and similar fields. Errors from `error` / `exception` / `reason` on failed records.
- **Plain text lines.** A leading ISO timestamp is picked up when present, and lines containing error, exception, failed, or traceback are collected as errors.

Pass and fail are counted only where the log itself carries a status. A log with no status field reports its events and time span and shows the pass rate as n/a rather than inventing a verdict.

## How it handles bad input

The parser is tolerant on purpose, because real run logs are messy. A line that is not JSON is read as plain text. A record with no recognizable fields still counts as an event. A file that cannot be read becomes a noted row in the report. Nothing in a log file can crash the report; unknown formats degrade to counts and timestamps.

## Example

Real output from running it on this machine's poker bot decision log, a live JSONL file the bot appends to while it plays:

```text
$ python3 agent_run_card.py ~/workspace/poker-assistant/decisions.jsonl --out poker-card.html
AgentRunCard: 1 run(s), 1741 events, 0 passed, 0 failed
Report written to poker-card.html
```

The report shows 1,741 events spanning 19 hours (2026-12-12 04:55 to 2026-12-13 00:01 UTC). That log records decisions, not outcomes, so passed and failed are honestly 0 and the pass rate reads n/a. The sample report is kept in `real-run/` next to this README.

## Smoke test

```bash
python3 smoke_test.py
```

Builds three fixture logs: a JSONL run with passes, failures, and the same error repeated with different port numbers (must group into one error of count 2); a plain text log with timestamps and an error line; and a garbage file that must be counted without crashing anything. Also checks that a nonexistent input path exits 2 with a clean error. Prints PASS when all behave.
