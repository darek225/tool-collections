#!/usr/bin/env python3
"""AgentRunCard: turn agent run logs into a one-page HTML morning report.

Reads JSONL files and plain-text logs, one file per run, and reports:

  - how many runs and events were found, and the time span they cover
  - durations: the run's first-to-last timestamp span, plus any explicit
    duration fields the log carries (duration_ms, elapsed_s, ...)
  - pass / fail counts, only where the log itself carries a status
  - errors, grouped by normalized message so repeats collapse

The parser is deliberately tolerant. A line that is not JSON is read as
plain text; a record with no recognizable fields still counts as an
event; a file that cannot be read becomes a noted row, not a crash.
Unknown formats degrade to counts and timestamps, never to an exception.

Usage: python3 agent_run_card.py LOG_OR_DIR [LOG_OR_DIR ...] [--out report.html]
Exit code: 0 when a report was written, 2 on bad input.
"""

import argparse
import html
import json
import os
import re
import sys
from datetime import datetime, timezone

TS_FIELDS = ("ts", "time", "timestamp", "created_at", "datetime", "date", "at")
STATUS_FIELDS = ("status", "result", "outcome", "verdict", "state")
NAME_FIELDS = ("task", "name", "event", "action", "job", "step", "type")
ERROR_FIELDS = ("error", "exception", "failure", "reason")
DURATION_FIELDS_MS = ("duration_ms", "elapsed_ms", "took_ms", "ms")
DURATION_FIELDS_S = ("duration_s", "elapsed_s", "duration", "took_s", "seconds")

PASS_WORDS = {"pass", "passed", "ok", "success", "succeeded", "successful",
              "complete", "completed", "done", "green", "true", "win", "won"}
FAIL_WORDS = {"fail", "failed", "failure", "error", "errored", "exception",
              "timeout", "timed_out", "cancelled", "canceled", "false",
              "crash", "crashed", "lose", "lost", "rejected"}

LEADING_TS_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})?")
ERROR_LINE_RE = re.compile(r"\b(error|exception|failed|failure|traceback)\b",
                           re.IGNORECASE)


def parse_ts(value):
    """Best-effort timestamp parse. Returns an aware datetime or None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            if value > 1e12:  # epoch milliseconds
                value = value / 1000.0
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.replace(".", "", 1).isdigit():
            return parse_ts(float(text))
        candidate = text.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(candidate)
        except ValueError:
            m = LEADING_TS_RE.match(text)
            if not m:
                return None
            try:
                dt = datetime.fromisoformat(m.group(1) + "T" + m.group(2))
            except ValueError:
                return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    return None


def normalize_status(value):
    """Map a raw status value to 'pass', 'fail', or None."""
    if isinstance(value, bool):
        return "pass" if value else "fail"
    if isinstance(value, str):
        word = value.strip().lower()
        if word in PASS_WORDS:
            return "pass"
        if word in FAIL_WORDS:
            return "fail"
    return None


def normalize_error(text):
    """Collapse an error message into a group key."""
    text = str(text).lower()
    text = re.sub(r"0x[0-9a-f]+", "0x#", text)
    text = re.sub(r"\d+", "#", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:140] or "(empty error)"


def fmt_span(seconds):
    if seconds is None:
        return "n/a"
    seconds = int(round(seconds))
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm %02ds" % (seconds // 60, seconds % 60)
    return "%dh %02dm" % (seconds // 3600, (seconds % 3600) // 60)


def fmt_ts(dt):
    if dt is None:
        return "n/a"
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class RunStats:
    def __init__(self, path):
        self.path = path
        self.events = 0
        self.json_events = 0
        self.unparsed = 0
        self.first_ts = None
        self.last_ts = None
        self.duration_s_total = 0.0
        self.duration_count = 0
        self.passes = 0
        self.fails = 0
        self.errors = {}  # normalized -> [count, example]
        self.note = ""

    def span_s(self):
        if self.first_ts and self.last_ts:
            return max(0.0, (self.last_ts - self.first_ts).total_seconds())
        return None

    def add_ts(self, dt):
        if dt is None:
            return
        if self.first_ts is None or dt < self.first_ts:
            self.first_ts = dt
        if self.last_ts is None or dt > self.last_ts:
            self.last_ts = dt

    def add_error(self, text):
        key = normalize_error(text)
        if key in self.errors:
            self.errors[key][0] += 1
        else:
            self.errors[key] = [1, str(text)[:200]]


def read_record(run, record):
    """Fold one parsed JSON object into the run stats."""
    run.json_events += 1
    for field in TS_FIELDS:
        if field in record:
            run.add_ts(parse_ts(record[field]))
            break
    status = None
    for field in STATUS_FIELDS:
        if field in record:
            status = normalize_status(record[field])
            if status:
                break
    if status is None:
        for field in ("ok", "success"):
            if isinstance(record.get(field), bool):
                status = "pass" if record[field] else "fail"
                break
    if status == "pass":
        run.passes += 1
    elif status == "fail":
        run.fails += 1
    for field in DURATION_FIELDS_MS:
        if isinstance(record.get(field), (int, float)):
            run.duration_s_total += record[field] / 1000.0
            run.duration_count += 1
            break
    else:
        for field in DURATION_FIELDS_S:
            if isinstance(record.get(field), (int, float)):
                run.duration_s_total += float(record[field])
                run.duration_count += 1
                break
    if status == "fail":
        for field in ERROR_FIELDS + ("message", "msg"):
            if record.get(field):
                run.add_error(record[field])
                break
        else:
            run.add_error("(failure with no error message)")


def read_line(run, line):
    text = line.strip()
    if not text:
        return
    run.events += 1
    if text.startswith("{"):
        try:
            record = json.loads(text)
        except ValueError:
            record = None
        if isinstance(record, dict):
            read_record(run, record)
            return
    run.unparsed += 1
    m = LEADING_TS_RE.match(text)
    if m:
        run.add_ts(parse_ts(m.group(1) + "T" + m.group(2)))
    if ERROR_LINE_RE.search(text):
        run.add_error(text)


def read_run(path):
    run = RunStats(path)
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    read_line(run, line)
                except Exception:
                    run.unparsed += 1
    except OSError as exc:
        run.note = "could not read file: %s" % exc
    return run


def collect_files(paths):
    files = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
        elif os.path.isdir(p):
            for root, dirs, names in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for name in sorted(names):
                    if name.lower().endswith((".jsonl", ".log", ".txt")):
                        files.append(os.path.join(root, name))
        else:
            print("error: no such file or directory: %s" % p, file=sys.stderr)
            return None
    return files


def render_html(runs, title, generated):
    total_events = sum(r.events for r in runs)
    total_pass = sum(r.passes for r in runs)
    total_fail = sum(r.fails for r in runs)
    firsts = [r.first_ts for r in runs if r.first_ts]
    lasts = [r.last_ts for r in runs if r.last_ts]
    overall_span = None
    if firsts and lasts:
        overall_span = (max(lasts) - min(firsts)).total_seconds()

    merged_errors = {}
    for r in runs:
        for key, (count, example) in r.errors.items():
            if key in merged_errors:
                merged_errors[key][0] += count
            else:
                merged_errors[key] = [count, example]
    top_errors = sorted(merged_errors.items(), key=lambda kv: -kv[1][0])[:10]

    def esc(s):
        return html.escape(str(s))

    rows = []
    for r in sorted(runs, key=lambda r: (r.first_ts is None, r.first_ts or
                                         datetime.max.replace(tzinfo=timezone.utc),
                                         r.path)):
        top = ""
        if r.errors:
            key, (count, _ex) = max(r.errors.items(), key=lambda kv: kv[1][0])
            top = "%s (x%d)" % (key, count)
        avg = ""
        if r.duration_count:
            avg = " (avg %s over %d timed)" % (
                fmt_span(r.duration_s_total / r.duration_count), r.duration_count)
        rows.append(
            "<tr><td>%s</td><td>%d</td><td>%s</td><td>%s</td>"
            "<td>%s%s</td><td>%d</td><td>%d</td><td>%s</td></tr>" % (
                esc(os.path.basename(r.path)) + (
                    "<br><small>%s</small>" % esc(r.note) if r.note else ""),
                r.events, fmt_ts(r.first_ts), fmt_ts(r.last_ts),
                fmt_span(r.span_s()), avg, r.passes, r.fails, esc(top)))

    error_rows = "".join(
        "<tr><td>%d</td><td>%s</td><td>%s</td></tr>" % (count, esc(key), esc(example))
        for key, (count, example) in top_errors) or \
        "<tr><td colspan='3'>No errors found in the logs.</td></tr>"

    judged = total_pass + total_fail
    pass_rate = ("%.0f%%" % (100.0 * total_pass / judged)) if judged else "n/a"

    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>%s</title>
<style>
body { font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
       margin: 2rem auto; max-width: 960px; padding: 0 1rem; color: #1a1a1a; }
h1 { font-size: 1.5rem; margin-bottom: 0.2rem; }
.sub { color: #666; margin-bottom: 1.5rem; }
.cards { display: flex; flex-wrap: wrap; gap: 0.75rem; margin-bottom: 1.5rem; }
.card { border: 1px solid #ddd; border-radius: 8px; padding: 0.75rem 1rem;
        min-width: 130px; }
.card .n { font-size: 1.4rem; font-weight: 600; }
.card .l { color: #666; font-size: 0.85rem; }
table { border-collapse: collapse; width: 100%%; margin-bottom: 1.5rem; }
th, td { border: 1px solid #ddd; padding: 0.4rem 0.6rem; text-align: left;
         font-size: 0.9rem; vertical-align: top; }
th { background: #f5f5f5; }
small { color: #888; }
</style></head><body>
<h1>%s</h1>
<div class="sub">Generated %s by AgentRunCard. Counts come from the logs
themselves: pass/fail appears only where a log carries a status.</div>
<div class="cards">
<div class="card"><div class="n">%d</div><div class="l">runs (files)</div></div>
<div class="card"><div class="n">%d</div><div class="l">events</div></div>
<div class="card"><div class="n">%s</div><div class="l">total span</div></div>
<div class="card"><div class="n">%d</div><div class="l">passed</div></div>
<div class="card"><div class="n">%d</div><div class="l">failed</div></div>
<div class="card"><div class="n">%s</div><div class="l">pass rate (judged events)</div></div>
</div>
<h2>Runs</h2>
<table><tr><th>Log</th><th>Events</th><th>First</th><th>Last</th>
<th>Span / durations</th><th>Pass</th><th>Fail</th><th>Top error</th></tr>
%s
</table>
<h2>Errors, grouped</h2>
<table><tr><th>Count</th><th>Error (normalized)</th><th>Example</th></tr>
%s
</table>
</body></html>
""" % (esc(title), esc(title), esc(fmt_ts(generated)), len(runs), total_events,
       fmt_span(overall_span), total_pass, total_fail, pass_rate,
       "\n".join(rows), error_rows)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Turn agent run logs into a one-page HTML report.")
    parser.add_argument("paths", nargs="+", help="log files or folders of logs")
    parser.add_argument("--out", default="run-card.html",
                        help="output HTML file (default: run-card.html)")
    parser.add_argument("--title", default="Agent Run Card",
                        help="report title")
    args = parser.parse_args(argv)

    files = collect_files(args.paths)
    if files is None:
        return 2
    if not files:
        print("error: no log files found", file=sys.stderr)
        return 2

    runs = [read_run(p) for p in files]
    generated = datetime.now(timezone.utc)
    page = render_html(runs, args.title, generated)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(page)

    total_events = sum(r.events for r in runs)
    print("AgentRunCard: %d run(s), %d events, %d passed, %d failed"
          % (len(runs), total_events, sum(r.passes for r in runs),
             sum(r.fails for r in runs)))
    print("Report written to %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
