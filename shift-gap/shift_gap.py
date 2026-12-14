#!/usr/bin/env python3
"""ShiftGap: day-by-day coverage gaps in a schedule CSV.

Input CSV header: person,date,start,end,role (role is optional).
Dates are YYYY-MM-DD. Times are HH:MM in 24h form.
A shift whose end is at or before its start crosses midnight and
ends on the next day. A shift is counted on its start date.

Every calendar day from the earliest to the latest date in the
schedule is checked. No days outside that range are invented.
A day is flagged UNDER MINIMUM when its headcount (distinct people
scheduled that day) is below the stated minimum, MISSING ROLE when
it lacks a required role, and NO COVERAGE when it has zero shifts.
A no coverage day also counts as under minimum.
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


def load_requirements(path):
    """Return required roles from a file, one role per line.

    Blank lines are ignored. Roles are returned in file order,
    with duplicates removed.
    """
    roles = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            role = line.strip()
            if role and role not in roles:
                roles.append(role)
    return roles


def compute_days(shifts, minimum, required):
    """Return (day_rows, thinnest) for every day in the schedule range.

    day_rows: dicts with date, headcount, hours, roles, and flags,
    sorted by date ascending. thinnest is the day row with the
    lowest headcount, ties broken by earliest date, or None when
    there are no shifts.
    """
    if not shifts:
        return [], None
    by_day = defaultdict(list)
    for shift in shifts:
        by_day[shift["date"]].append(shift)
    first = min(by_day)
    last = max(by_day)
    day_rows = []
    day = first
    while day <= last:
        rows = by_day.get(day, [])
        people = sorted({s["person"] for s in rows})
        roles = sorted({s["role"] for s in rows if s["role"]})
        hours = sum(s["hours"] for s in rows)
        flags = []
        if not rows:
            flags.append("NO COVERAGE")
        if len(people) < minimum:
            flags.append("UNDER MINIMUM")
        for role in required:
            if role not in roles:
                flags.append("MISSING ROLE: " + role)
        day_rows.append(
            {
                "date": day,
                "headcount": len(people),
                "hours": hours,
                "roles": roles,
                "flags": flags,
            }
        )
        day += timedelta(days=1)
    thinnest = min(day_rows, key=lambda row: (row["headcount"], row["date"]))
    return day_rows, thinnest


def build_report(source, shifts, malformed, day_rows, thinnest,
                 minimum, required):
    lines = []
    lines.append("ShiftGap Report")
    lines.append("===============")
    lines.append("Input file: " + source)
    if day_rows:
        lines.append(
            "Range: %s to %s (%d days)"
            % (
                day_rows[0]["date"].isoformat(),
                day_rows[-1]["date"].isoformat(),
                len(day_rows),
            )
        )
    else:
        lines.append("Range: none (0 days)")
    lines.append("Minimum headcount: %d" % minimum)
    if required:
        lines.append("Required roles: " + ", ".join(required))
    else:
        lines.append("Required roles: none")
    lines.append(
        "Rules: every calendar day from the earliest to the latest date in "
        "the schedule is checked; headcount is distinct people scheduled "
        "that day; the thinnest day is the lowest headcount day, ties "
        "broken by earliest date."
    )
    lines.append("Valid shifts: %d" % len(shifts))
    lines.append("Malformed rows: %d" % len(malformed))
    for lineno, reason in malformed:
        lines.append("  line %d: %s" % (lineno, reason))
    if thinnest is not None:
        lines.append(
            "Thinnest day: %s (headcount %d)"
            % (thinnest["date"].isoformat(), thinnest["headcount"])
        )
    else:
        lines.append("Thinnest day: none")
    lines.append("")
    lines.append("Per day")
    lines.append("-------")
    if day_rows:
        for row in day_rows:
            if row["roles"]:
                roles_text = ", ".join(row["roles"])
            elif row["headcount"]:
                roles_text = "(no role)"
            else:
                roles_text = "none"
            flags_text = ", ".join(row["flags"]) if row["flags"] else "none"
            lines.append(
                "- %s: headcount %d, %s hours, roles: %s | flags: %s"
                % (
                    row["date"].isoformat(),
                    row["headcount"],
                    fmt_hours(row["hours"]),
                    roles_text,
                    flags_text,
                )
            )
    else:
        lines.append("- none")
    lines.append("")
    lines.append("No coverage days")
    lines.append("----------------")
    no_coverage = [row for row in day_rows if row["headcount"] == 0]
    if no_coverage:
        for row in no_coverage:
            lines.append("- " + row["date"].isoformat())
    else:
        lines.append("- none")
    lines.append("")
    lines.append("Summary")
    lines.append("-------")
    under = [row for row in day_rows if "UNDER MINIMUM" in row["flags"]]
    missing = [
        row
        for row in day_rows
        if any(flag.startswith("MISSING ROLE") for flag in row["flags"])
    ]
    lines.append("Days checked: %d" % len(day_rows))
    lines.append("Days under minimum: %d" % len(under))
    lines.append("Days missing a required role: %d" % len(missing))
    lines.append("No coverage days: %d" % len(no_coverage))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="ShiftGap: day-by-day coverage gaps in a schedule CSV."
    )
    parser.add_argument("input", help="schedule CSV with header person,date,start,end,role")
    parser.add_argument("--min", type=int, default=2,
                        help="minimum headcount per day (default 2)")
    parser.add_argument("--require", action="append", default=None,
                        metavar="ROLE",
                        help="required role; repeat the flag for more than one role")
    parser.add_argument("--requirements", default=None,
                        help="file with one required role per line")
    parser.add_argument("--output", default=None,
                        help="write the report to this file instead of stdout")
    args = parser.parse_args(argv)

    if args.min < 0:
        print("error: --min must be 0 or greater", file=sys.stderr)
        return 2

    required = []
    for role in args.require or []:
        role = role.strip()
        if role and role not in required:
            required.append(role)
    if args.requirements:
        try:
            file_roles = load_requirements(args.requirements)
        except FileNotFoundError:
            print("error: file not found: " + args.requirements, file=sys.stderr)
            return 2
        except OSError as exc:
            print("error: cannot read %s: %s" % (args.requirements, exc),
                  file=sys.stderr)
            return 2
        for role in file_roles:
            if role not in required:
                required.append(role)

    try:
        shifts, malformed = load_schedule(args.input)
    except FileNotFoundError:
        print("error: file not found: " + args.input, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.input, exc), file=sys.stderr)
        return 2

    day_rows, thinnest = compute_days(shifts, args.min, required)
    report = build_report(
        args.input, shifts, malformed, day_rows, thinnest,
        args.min, required,
    )
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
