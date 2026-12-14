#!/usr/bin/env python3
"""BackupWindow: read a backup run log and report how the runs fit a
stated nightly window.

Standard library only.
"""

import argparse
import csv
import io
import re
import sys
from datetime import datetime, time, timedelta

CSV_COLUMNS = ["job", "start", "duration_min"]
TEXT_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) (\S+) (\d+)m$"
)
WINDOW_RE = re.compile(r"^(\d{2}):(\d{2})-(\d{2}):(\d{2})$")
DEFAULT_WINDOW = "01:00-05:00"


def parse_window(value):
    """Parse HH:MM-HH:MM into (open_time, close_time, open_text, close_text)."""
    match = WINDOW_RE.match(value.strip())
    if not match:
        raise argparse.ArgumentTypeError(
            "bad --window %r (expected HH:MM-HH:MM)" % value
        )
    open_h, open_m, close_h, close_m = (int(part) for part in match.groups())
    try:
        open_time = time(open_h, open_m)
        close_time = time(close_h, close_m)
    except ValueError:
        raise argparse.ArgumentTypeError(
            "bad --window %r (hour or minute out of range)" % value
        )
    return open_time, close_time


def window_bounds(start, open_time, close_time):
    """Return (window_open, window_close) datetimes for a run start.

    Anchoring rule: a run is anchored to the window instance that starts
    on the run's calendar date. If the window crosses midnight and the
    run starts in the early hours at or before window close, it belongs
    to the window that started on the previous date.
    """
    open_minutes = open_time.hour * 60 + open_time.minute
    close_minutes = close_time.hour * 60 + close_time.minute
    if close_minutes <= open_minutes:
        duration = timedelta(minutes=(1440 - open_minutes) + close_minutes)
        crosses = True
    else:
        duration = timedelta(minutes=close_minutes - open_minutes)
        crosses = False

    anchor_date = start.date()
    if crosses and start.time() <= close_time:
        anchor_date = anchor_date - timedelta(days=1)
    window_open = datetime.combine(anchor_date, open_time)
    window_close = window_open + duration
    return window_open, window_close


def parse_csv_lines(lines):
    """Parse CSV log lines. Returns (runs, malformed)."""
    runs = []
    malformed = []
    text = "".join(lines)
    reader = csv.DictReader(io.StringIO(text))
    headers = [(name or "").strip() for name in (reader.fieldnames or [])]
    missing = [col for col in CSV_COLUMNS if col not in headers]
    if missing:
        return None, missing
    for line_number, raw_row in enumerate(reader, start=2):
        if raw_row is None:
            continue
        row = {}
        for key, value in raw_row.items():
            if key is None:
                continue
            row[key.strip()] = value.strip() if isinstance(value, str) else value
        if not any((value or "") for value in row.values()):
            continue
        job = row.get("job") or ""
        start_raw = row.get("start") or ""
        duration_raw = row.get("duration_min") or ""
        if not job:
            malformed.append((line_number, "missing job"))
            continue
        try:
            start = datetime.fromisoformat(start_raw)
        except ValueError:
            malformed.append((line_number, "bad start: %r" % start_raw))
            continue
        try:
            duration = int(duration_raw)
        except ValueError:
            malformed.append(
                (line_number, "non-integer duration_min: %r" % duration_raw)
            )
            continue
        if duration < 0:
            malformed.append(
                (line_number, "negative duration_min: %r" % duration_raw)
            )
            continue
        runs.append({"job": job, "start": start, "duration": duration})
    return (runs, malformed), None


def parse_text_lines(lines):
    """Parse plain text log lines. Returns (runs, malformed)."""
    runs = []
    malformed = []
    for line_number, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            continue
        match = TEXT_RE.match(line)
        if not match:
            malformed.append((line_number, "could not parse line: %r" % line))
            continue
        date_part, time_part, job, duration_raw = match.groups()
        try:
            start = datetime.strptime(
                "%s %s" % (date_part, time_part), "%Y-%m-%d %H:%M"
            )
        except ValueError:
            malformed.append((line_number, "bad date or time: %r" % line))
            continue
        runs.append(
            {"job": job, "start": start, "duration": int(duration_raw)}
        )
    return runs, malformed


def build_parser():
    parser = argparse.ArgumentParser(
        prog="backup_window.py",
        description=(
            "Read a backup run log (CSV or plain text) and report how "
            "the runs fit a stated nightly window."
        ),
    )
    parser.add_argument("log_file", help="path to the backup run log file")
    parser.add_argument(
        "--window",
        type=parse_window,
        default=None,
        metavar="HH:MM-HH:MM",
        help="nightly window (default: %s); may cross midnight" % DEFAULT_WINDOW,
    )
    return parser


def fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.window is None:
        open_time, close_time = parse_window(DEFAULT_WINDOW)
    else:
        open_time, close_time = args.window
    window_text = "%02d:%02d-%02d:%02d" % (
        open_time.hour, open_time.minute, close_time.hour, close_time.minute,
    )

    try:
        with open(args.log_file, encoding="utf-8-sig") as handle:
            lines = handle.readlines()
    except FileNotFoundError:
        print("Error: file not found: %s" % args.log_file, file=sys.stderr)
        return 1
    except OSError as exc:
        print(
            "Error: cannot read %s: %s" % (args.log_file, exc.strerror or exc),
            file=sys.stderr,
        )
        return 1

    first = ""
    for raw_line in lines:
        if raw_line.strip():
            first = raw_line.strip().lower()
            break

    if "job" in first and "start" in first:
        parsed, missing = parse_csv_lines(lines)
        if missing is not None:
            print(
                "Error: missing required header columns: %s" % ", ".join(missing),
                file=sys.stderr,
            )
            return 1
        runs, malformed = parsed
    else:
        runs, malformed = parse_text_lines(lines)

    runs.sort(key=lambda r: (r["start"], r["job"]))

    for run in runs:
        run["end"] = run["start"] + timedelta(minutes=run["duration"])
        window_open, window_close = window_bounds(
            run["start"], open_time, close_time
        )
        run["window_open"] = window_open
        run["window_close"] = window_close
        run["started_in"] = window_open <= run["start"] <= window_close
        run["finished_in"] = window_open <= run["end"] <= window_close
        # Overrun counts only when the run was in the window at close
        # time (it started at or before window close) and ends after it.
        # A run that starts after window close is fully outside, not late.
        if run["start"] <= window_close:
            run["overrun"] = max(
                0, int((run["end"] - window_close).total_seconds() // 60)
            )
        else:
            run["overrun"] = 0
        run["early"] = max(
            0, int((window_open - run["start"]).total_seconds() // 60)
        )
        run["fully_in"] = run["started_in"] and run["finished_in"]
        run["fully_outside"] = (
            run["end"] < window_open or run["start"] > window_close
        )
        run["collision"] = False

    pair_count = 0
    for i in range(len(runs)):
        for j in range(i + 1, len(runs)):
            first_run = runs[i]
            second_run = runs[j]
            if (
                first_run["start"] < second_run["end"]
                and second_run["start"] < first_run["end"]
            ):
                first_run["collision"] = True
                second_run["collision"] = True
                pair_count += 1

    fully_in_count = sum(1 for r in runs if r["fully_in"])
    late_runs = [r for r in runs if r["overrun"] > 0]
    total_overrun = sum(r["overrun"] for r in late_runs)
    early_count = sum(1 for r in runs if r["early"] > 0)
    outside_count = sum(1 for r in runs if r["fully_outside"])
    collision_count = sum(1 for r in runs if r["collision"])
    worst = None
    if late_runs:
        worst = max(late_runs, key=lambda r: r["overrun"])
    top_late = sorted(
        late_runs, key=lambda r: (-r["overrun"], r["start"], r["job"])
    )[:3]

    out = []
    out.append("BackupWindow report")
    out.append("Log file: %s" % args.log_file)
    out.append("Window: %s" % window_text)
    out.append(
        "Anchoring rule: each run is anchored to the window instance that "
        "starts on the run's calendar date. If the window crosses midnight "
        "and a run starts in the early hours before window close, it "
        "belongs to the window that started on the previous date."
    )
    out.append(
        "Collision rule: a run is flagged COLLISION if it overlaps any "
        "other run; both runs in an overlapping pair are flagged."
    )
    out.append("")

    out.append("Runs (in start order) (%d)" % len(runs))
    if runs:
        for run in runs:
            flags = []
            if run["collision"]:
                flags.append("COLLISION")
            if run["early"] > 0:
                flags.append("EARLY START")
            if run["overrun"] > 0:
                flags.append("LATE FINISH")
            if run["fully_outside"]:
                flags.append("FULLY OUTSIDE")
            flag_text = ", ".join(flags) if flags else "none"
            out.append(
                "- %s | start: %s | end: %s | duration: %dm | "
                "started in window: %s | finished in window: %s | "
                "overrun: %dm | early by: %dm | flags: %s"
                % (
                    run["job"],
                    fmt(run["start"]),
                    fmt(run["end"]),
                    run["duration"],
                    "yes" if run["started_in"] else "no",
                    "yes" if run["finished_in"] else "no",
                    run["overrun"],
                    run["early"],
                    flag_text,
                )
            )
    else:
        out.append("- (none)")
    out.append("")

    out.append("Summary")
    out.append("Total runs: %d" % len(runs))
    out.append("Runs fully in window: %d" % fully_in_count)
    out.append("Runs finishing late: %d" % len(late_runs))
    out.append("Total overrun minutes: %d" % total_overrun)
    if worst is not None:
        out.append(
            "Worst overrun: %dm (%s, %s)"
            % (worst["overrun"], worst["job"], worst["start"].date().isoformat())
        )
    else:
        out.append("Worst overrun: 0m (none)")
    out.append("Runs starting early: %d" % early_count)
    out.append("Runs fully outside the window: %d" % outside_count)
    out.append(
        "Collisions: %d runs in %d overlapping pair%s"
        % (collision_count, pair_count, "" if pair_count == 1 else "s")
    )
    out.append("")

    out.append("Worst overruns (top 3 late finishes)")
    if top_late:
        for run in top_late:
            out.append(
                "- %s | date: %s | overrun: %dm"
                % (run["job"], run["start"].date().isoformat(), run["overrun"])
            )
    else:
        out.append("- (none)")
    out.append("")

    out.append(
        "Malformed lines: %d (excluded from the runs above)" % len(malformed)
    )
    for line_number, reason in malformed:
        out.append("- line %d: %s" % (line_number, reason))

    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
