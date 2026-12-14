#!/usr/bin/env python3
"""SleepShift: summarize a sleep log CSV.

Reads a CSV with columns date, bedtime, wake (one row per night, date is the
evening the night began) and prints a plain text report: a per-night table,
an overall summary, a weekly summary grouped by ISO week, and a list of any
malformed rows by line number.

Overnight rule: if the wake time is earlier than or equal to the bedtime,
the wake is taken to be the next morning.

Suspect rule: a duration of 0 minutes or over 16 hours is flagged as
suspect in the per-night table but is still counted in every statistic.

Time averaging: clock times are averaged as minutes since 12:00 noon.
Each time is converted to minutes elapsed since noon (so 23:00 is 660 and
01:00 is 780), the values are averaged, and the result is converted back.
This keeps bedtimes that cluster around midnight averaging correctly.

Standard library only.
"""
import argparse
import csv
import math
import re
import sys
from datetime import date

TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
MINUTES_PER_DAY = 1440
NOON = 720
SUSPECT_LIMIT = 16 * 60


def parse_time(text):
    """Parse HH:MM or H:MM (24h) into minutes since midnight, or None."""
    if text is None:
        return None
    m = TIME_RE.match(text.strip())
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2))
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def parse_date(text):
    """Parse a YYYY-MM-DD date, or return None."""
    if text is None:
        return None
    parts = text.strip().split("-")
    if len(parts) != 3:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


def fmt_clock(minutes_since_midnight):
    minutes_since_midnight %= MINUTES_PER_DAY
    return "{:02d}:{:02d}".format(minutes_since_midnight // 60,
                                  minutes_since_midnight % 60)


def fmt_duration(minutes):
    minutes = int(round(minutes))
    sign = "-" if minutes < 0 else ""
    minutes = abs(minutes)
    return "{}{}:{:02d}".format(sign, minutes // 60, minutes % 60)


def since_noon(minutes_since_midnight):
    """Minutes elapsed since 12:00 noon for a clock time."""
    return (minutes_since_midnight - NOON) % MINUTES_PER_DAY


def average_clock(times):
    """Average clock times (minutes since midnight) via minutes since noon."""
    offsets = [since_noon(t) for t in times]
    avg = sum(offsets) / len(offsets)
    return (NOON + int(round(avg))) % MINUTES_PER_DAY


def clock_spread(times):
    """Return (population std dev in minutes, range in minutes) for clock
    times, measured on minutes-since-noon offsets."""
    offsets = [since_noon(t) for t in times]
    return spread(offsets)


def spread(values):
    """Population standard deviation and max-min range of a list of numbers."""
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return math.sqrt(var), max(values) - min(values)


def fmt_spread(std_minutes, range_minutes):
    return "std dev {:.1f} min ({}), range {} min ({})".format(
        std_minutes, fmt_duration(int(round(std_minutes))),
        int(round(range_minutes)), fmt_duration(int(round(range_minutes))))


def load_rows(path):
    """Return (nights, malformed) where nights is a list of dicts and
    malformed is a list of (line_number, reason). Raises ValueError with a
    plain message for file-level problems."""
    nights = []
    malformed = []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("file is empty, no header row found")
        names = [h.strip().lower() for h in header]
        missing = [c for c in ("date", "bedtime", "wake") if c not in names]
        if missing:
            raise ValueError(
                "header is missing required column(s): {}".format(
                    ", ".join(missing)))
        idx = {c: names.index(c) for c in ("date", "bedtime", "wake")}
        need = max(idx.values()) + 1
        for row in reader:
            line_no = reader.line_num
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) < need:
                malformed.append((line_no, "missing columns"))
                continue
            night_date = parse_date(row[idx["date"]])
            if night_date is None:
                malformed.append(
                    (line_no, "unparseable date: {!r}".format(
                        row[idx["date"]].strip())))
                continue
            bedtime = parse_time(row[idx["bedtime"]])
            if bedtime is None:
                malformed.append(
                    (line_no, "unparseable bedtime: {!r}".format(
                        row[idx["bedtime"]].strip())))
                continue
            wake = parse_time(row[idx["wake"]])
            if wake is None:
                malformed.append(
                    (line_no, "unparseable wake time: {!r}".format(
                        row[idx["wake"]].strip())))
                continue
            duration = wake - bedtime
            if wake <= bedtime:
                duration += MINUTES_PER_DAY
            suspect = duration == 0 or duration > SUSPECT_LIMIT
            nights.append({
                "date": night_date,
                "bedtime": bedtime,
                "wake": wake,
                "duration": duration,
                "suspect": suspect,
            })
    return nights, malformed


def build_report(nights, malformed):
    lines = []
    lines.append("SleepShift report")
    lines.append("Overnight rule: if wake time is earlier than or equal to "
                 "bedtime, the wake is next morning.")
    lines.append("Suspect rule: a duration of 0 or over 16 hours is flagged "
                 "as suspect but still counted.")
    lines.append("Time averaging: clock times are averaged as minutes "
                 "since 12:00 noon.")
    lines.append("")
    lines.append("Per-night:")
    lines.append("{:<10}  {:<7}  {:<5}  {:<8}  {}".format(
        "Date", "Bedtime", "Wake", "Duration", "Flags"))
    for n in nights:
        flag = "SUSPECT" if n["suspect"] else ""
        lines.append("{:<10}  {:<7}  {:<5}  {:<8}  {}".format(
            n["date"].isoformat(), fmt_clock(n["bedtime"]),
            fmt_clock(n["wake"]), fmt_duration(n["duration"]), flag).rstrip())
    lines.append("")
    durations = [n["duration"] for n in nights]
    bedtimes = [n["bedtime"] for n in nights]
    wakes = [n["wake"] for n in nights]
    longest = max(nights, key=lambda n: n["duration"])
    shortest = min(nights, key=lambda n: n["duration"])
    bed_std, bed_range = clock_spread(bedtimes)
    wake_std, wake_range = clock_spread(wakes)
    lines.append("Summary:")
    lines.append("Nights counted: {}".format(len(nights)))
    lines.append("Average duration: {}".format(
        fmt_duration(sum(durations) / len(durations))))
    lines.append("Longest night: {} ({})".format(
        fmt_duration(longest["duration"]), longest["date"].isoformat()))
    lines.append("Shortest night: {} ({})".format(
        fmt_duration(shortest["duration"]), shortest["date"].isoformat()))
    lines.append("Average bedtime: {}".format(fmt_clock(average_clock(bedtimes))))
    lines.append("Average wake time: {}".format(fmt_clock(average_clock(wakes))))
    lines.append("Bedtime spread: {}".format(fmt_spread(bed_std, bed_range)))
    lines.append("Wake spread: {}".format(fmt_spread(wake_std, wake_range)))
    lines.append("")
    lines.append("Weekly summary:")
    lines.append("{:<9}  {:<6}  {:<16}  {}".format(
        "ISO week", "Nights", "Average duration", "Average bedtime"))
    weeks = {}
    order = []
    for n in nights:
        iso = n["date"].isocalendar()
        key = (iso[0], iso[1])
        if key not in weeks:
            weeks[key] = []
            order.append(key)
        weeks[key].append(n)
    for key in order:
        group = weeks[key]
        gdur = [g["duration"] for g in group]
        gbed = [g["bedtime"] for g in group]
        lines.append("{:<9}  {:<6}  {:<16}  {}".format(
            "{}-W{:02d}".format(key[0], key[1]), len(group),
            fmt_duration(sum(gdur) / len(gdur)),
            fmt_clock(average_clock(gbed))))
    lines.append("")
    lines.append("Malformed rows: {}".format(len(malformed)))
    for line_no, reason in malformed:
        lines.append("  line {}: {}".format(line_no, reason))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Summarize a sleep log CSV (date, bedtime, wake).")
    parser.add_argument("csv_file", help="path to the sleep log CSV")
    parser.add_argument("--out", "-o", default=None,
                        help="write the report to this file instead of stdout")
    args = parser.parse_args(argv)
    try:
        nights, malformed = load_rows(args.csv_file)
    except OSError as exc:
        print("Error: cannot read {}: {}".format(args.csv_file, exc.strerror or exc),
              file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1
    if not nights:
        print("Error: no valid rows found in {} ({} malformed row(s)).".format(
            args.csv_file, len(malformed)), file=sys.stderr)
        return 1
    report = build_report(nights, malformed)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
