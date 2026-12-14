#!/usr/bin/env python3
"""ShiftSwap: threshold checks for a schedule CSV.

Input CSV header: person,date,start,end,role (role is optional).
Dates are YYYY-MM-DD. Times are HH:MM in 24h form.
A shift whose end is at or before its start crosses midnight and
ends on the next day.
A week is the ISO week (Monday to Sunday) of the shift start date.
Weekly hours are charged to the ISO week of the shift start date.
Consecutive days are counted by shift start date.

Findings are threshold checks only. This tool does not judge legality.
"""

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta


def parse_date(text):
    return datetime.strptime(text, "%Y-%m-%d").date()


def parse_time(text):
    parts = text.split(":")
    if len(parts) != 2:
        raise ValueError("bad time")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("bad time")
    if len(parts[0]) != 2 or len(parts[1]) != 2:
        raise ValueError("bad time")
    return time(hour, minute)


def fmt_hours(value):
    if value == int(value):
        return str(int(value))
    return ("%.2f" % value).rstrip("0").rstrip(".")


def load_schedule(path):
    """Return (shifts, malformed) where malformed is a list of (line, reason)."""
    shifts = []
    malformed = []
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            return shifts, [(1, "empty file, no header row")]
        header = [h.strip().lower() for h in header]
        required = ["person", "date", "start", "end"]
        missing_cols = [c for c in required if c not in header]
        if missing_cols:
            return shifts, [(1, "missing header column(s): " + ", ".join(missing_cols))]
        idx = {name: header.index(name) for name in header}
        for lineno, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                malformed.append((lineno, "empty row"))
                continue
            def field(name):
                pos = idx.get(name)
                if pos is None or pos >= len(row):
                    return ""
                return row[pos].strip()
            person = field("person")
            date_text = field("date")
            start_text = field("start")
            end_text = field("end")
            role = field("role")
            missing = [
                name
                for name, val in (
                    ("person", person),
                    ("date", date_text),
                    ("start", start_text),
                    ("end", end_text),
                )
                if not val
            ]
            if missing:
                malformed.append((lineno, "missing field(s): " + ", ".join(missing)))
                continue
            try:
                day = parse_date(date_text)
            except ValueError:
                malformed.append((lineno, "bad date: " + date_text))
                continue
            try:
                start_t = parse_time(start_text)
                end_t = parse_time(end_text)
            except ValueError:
                malformed.append(
                    (lineno, "bad time: start=" + start_text + " end=" + end_text)
                )
                continue
            start_dt = datetime.combine(day, start_t)
            end_dt = datetime.combine(day, end_t)
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)
            hours = (end_dt - start_dt).total_seconds() / 3600.0
            shifts.append(
                {
                    "person": person,
                    "date": day,
                    "start": start_dt,
                    "end": end_dt,
                    "hours": hours,
                    "role": role,
                    "line": lineno,
                }
            )
    return shifts, malformed


def iso_week_key(day):
    iso = day.isocalendar()
    monday = day - timedelta(days=day.weekday())
    return (iso[0], iso[1], monday)


def longest_run(days_sorted):
    best = 0
    current = 0
    prev = None
    for day in days_sorted:
        if prev is not None and (day - prev).days == 1:
            current += 1
        else:
            current = 1
        best = max(best, current)
        prev = day
    return best


def run_checks(shifts, max_week_hours, min_rest_hours, max_consecutive_days):
    by_person = defaultdict(list)
    for shift in shifts:
        by_person[shift["person"]].append(shift)
    for person in by_person:
        by_person[person].sort(key=lambda s: (s["start"], s["end"]))

    double_bookings = []
    rest_gaps = []
    for person in sorted(by_person):
        rows = by_person[person]
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                a = rows[i]
                b = rows[j]
                if a["start"] < b["end"] and b["start"] < a["end"]:
                    double_bookings.append(
                        (
                            person,
                            a["date"].isoformat(),
                            "shifts on line %d (%s to %s) and line %d (%s to %s) overlap"
                            % (
                                a["line"],
                                a["start"].strftime("%Y-%m-%d %H:%M"),
                                a["end"].strftime("%Y-%m-%d %H:%M"),
                                b["line"],
                                b["start"].strftime("%Y-%m-%d %H:%M"),
                                b["end"].strftime("%Y-%m-%d %H:%M"),
                            ),
                        )
                    )
        for prev, nxt in zip(rows, rows[1:]):
            if nxt["start"] >= prev["end"]:
                gap = (nxt["start"] - prev["end"]).total_seconds() / 3600.0
                if gap < min_rest_hours:
                    rest_gaps.append(
                        (
                            person,
                            prev["date"].isoformat(),
                            "gap of %s hours between shift ending %s and next shift starting %s (threshold %s hours)"
                            % (
                                fmt_hours(gap),
                                prev["end"].strftime("%Y-%m-%d %H:%M"),
                                nxt["start"].strftime("%Y-%m-%d %H:%M"),
                                fmt_hours(min_rest_hours),
                            ),
                        )
                    )

    weekly = []
    weekly_totals = defaultdict(float)
    for shift in shifts:
        key = (shift["person"],) + iso_week_key(shift["date"])
        weekly_totals[key] += shift["hours"]
    for key in sorted(weekly_totals):
        person, iso_year, iso_week, monday = key
        total = weekly_totals[key]
        if total > max_week_hours:
            sunday = monday + timedelta(days=6)
            weekly.append(
                (
                    person,
                    monday.isoformat(),
                    "%s hours in ISO week %d-W%02d (%s to %s), threshold %s hours"
                    % (
                        fmt_hours(total),
                        iso_year,
                        iso_week,
                        monday.isoformat(),
                        sunday.isoformat(),
                        fmt_hours(max_week_hours),
                    ),
                )
            )

    consecutive = []
    summaries = {}
    for person in sorted(by_person):
        rows = by_person[person]
        days = sorted({s["date"] for s in rows})
        total_hours = sum(s["hours"] for s in rows)
        run = longest_run(days)
        summaries[person] = {
            "total_hours": total_hours,
            "shifts": len(rows),
            "longest_run": run,
        }
        # Find each maximal run and flag the ones over the limit.
        start_of_run = days[0]
        prev = days[0]
        runs = []
        for day in days[1:]:
            if (day - prev).days == 1:
                prev = day
            else:
                runs.append((start_of_run, prev))
                start_of_run = day
                prev = day
        runs.append((start_of_run, prev))
        for run_start, run_end in runs:
            length = (run_end - run_start).days + 1
            if length > max_consecutive_days:
                consecutive.append(
                    (
                        person,
                        run_start.isoformat(),
                        "run of %d consecutive days from %s to %s (threshold %d days)"
                        % (
                            length,
                            run_start.isoformat(),
                            run_end.isoformat(),
                            max_consecutive_days,
                        ),
                    )
                )

    return {
        "double_bookings": double_bookings,
        "rest_gaps": rest_gaps,
        "weekly_hours": weekly,
        "consecutive_days": consecutive,
        "summaries": summaries,
    }


def build_report(source, shifts, malformed, results, args):
    lines = []
    lines.append("ShiftSwap Report")
    lines.append("================")
    lines.append("Input file: " + source)
    lines.append(
        "Thresholds: max-week-hours=%s, min-rest-hours=%s, max-consecutive-days=%d"
        % (
            fmt_hours(args.max_week_hours),
            fmt_hours(args.min_rest_hours),
            args.max_consecutive_days,
        )
    )
    lines.append(
        "Rules: a week is the ISO week (Monday to Sunday) of the shift start date; "
        "a shift whose end is at or before its start crosses midnight and ends the next day; "
        "consecutive days are counted by shift start date."
    )
    lines.append("Findings are threshold checks only. This tool does not judge legality.")
    lines.append("Valid shifts: %d" % len(shifts))
    lines.append("Malformed rows: %d" % len(malformed))
    for lineno, reason in malformed:
        lines.append("  line %d: %s" % (lineno, reason))
    lines.append("")
    sections = [
        ("Double bookings", results["double_bookings"]),
        ("Rest gaps", results["rest_gaps"]),
        ("Weekly hours", results["weekly_hours"]),
        ("Consecutive days", results["consecutive_days"]),
    ]
    total = 0
    for title, findings in sections:
        total += len(findings)
        lines.append("== %s (threshold check): %d ==" % (title, len(findings)))
        if findings:
            for person, day, detail in findings:
                lines.append("- %s | %s | %s" % (person, day, detail))
        else:
            lines.append("- none")
        lines.append("")
    lines.append("Total findings: %d" % total)
    lines.append("")
    lines.append("Per-person summary")
    lines.append("------------------")
    if results["summaries"]:
        for person in sorted(results["summaries"]):
            s = results["summaries"][person]
            lines.append(
                "- %s: %s hours, %d shifts, longest run %d days"
                % (person, fmt_hours(s["total_hours"]), s["shifts"], s["longest_run"])
            )
    else:
        lines.append("- none")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="ShiftSwap: threshold checks for a schedule CSV."
    )
    parser.add_argument("input", help="schedule CSV with header person,date,start,end,role")
    parser.add_argument("--max-week-hours", type=float, default=40)
    parser.add_argument("--min-rest-hours", type=float, default=8)
    parser.add_argument("--max-consecutive-days", type=int, default=6)
    parser.add_argument("--output", default=None, help="write the report to this file instead of stdout")
    args = parser.parse_args(argv)

    try:
        shifts, malformed = load_schedule(args.input)
    except FileNotFoundError:
        print("error: file not found: " + args.input, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.input, exc), file=sys.stderr)
        return 2

    results = run_checks(
        shifts, args.max_week_hours, args.min_rest_hours, args.max_consecutive_days
    )
    report = build_report(args.input, shifts, malformed, results, args)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
