#!/usr/bin/env python3
"""CrewCost: whole-schedule labor cost from a schedule CSV.

Input CSV header: person,date,start,end,role (role is optional).
Dates are YYYY-MM-DD. Times are HH:MM in 24h form.
A shift whose end is at or before its start crosses midnight and
ends on the next day.

Rates come from a rates CSV with header name,rate, keyed by person.
Every hour is charged at the person's straight rate. There is no
overtime rule in this tool: ShiftPay owns overtime. Shift cost is
hours times rate, summed unrounded; rounding happens only when
money is printed.

Persons in the schedule with no rate in the rates file are listed
in the UNRATED section: their hours count in the hour totals and
they are priced at $0.00 in the cost totals. They are never
silently skipped.

All money is Decimal and printed to the cent.

Entry mode: --enter SCHEDULE.csv builds the schedule CSV from
shifts entered on stdin (field prompts on a terminal, one
CSV-order line per shift when piped) instead of requiring a hand
authored file, then reports on it when --rates is given.
"""

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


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
    return ("%f" % value).rstrip("0").rstrip(".")


def fmt_money(value):
    return "$" + format(value.quantize(CENT, rounding=ROUND_HALF_UP), ",.2f")


def load_schedule(path):
    """Return (shifts, malformed) where malformed is a list of (line, reason).

    Copied from ShiftSwap (shift_swap.py) with one change: shift hours
    are Decimal, computed from whole seconds, so pay math is exact.
    The parsing, the midnight rule, and the malformed-row tolerance
    are unchanged.
    """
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
            seconds = Decimal(str((end_dt - start_dt).total_seconds()))
            hours = seconds / Decimal("3600")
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


def load_rates(path):
    """Return a dict of name to Decimal rate. Raise ValueError on bad rows."""
    rates = {}
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("rates file is empty, no header row")
        header = [h.strip().lower() for h in header]
        missing_cols = [c for c in ("name", "rate") if c not in header]
        if missing_cols:
            raise ValueError(
                "rates file missing header column(s): " + ", ".join(missing_cols)
            )
        name_pos = header.index("name")
        rate_pos = header.index("rate")
        for lineno, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                continue
            name = row[name_pos].strip() if name_pos < len(row) else ""
            rate_text = row[rate_pos].strip() if rate_pos < len(row) else ""
            if not name or not rate_text:
                raise ValueError("rates line %d: missing name or rate" % lineno)
            try:
                rate = Decimal(rate_text)
            except InvalidOperation:
                raise ValueError(
                    "rates line %d: bad rate for %s: %s" % (lineno, name, rate_text)
                )
            if rate < 0:
                raise ValueError("rates line %d: negative rate for %s" % (lineno, name))
            if name in rates:
                raise ValueError("rates line %d: duplicate rate for %s" % (lineno, name))
            rates[name] = rate
    return rates

def compute_costs(shifts, rates):
    """Return (person_rows, role_rows, day_rows, unrated).

    person_rows: dicts with person, hours, rate (None if unrated),
    and cost, sorted by cost descending, ties by name ascending.
    role_rows: dicts with role, hours, cost, same sort. An empty
    role is reported as "(no role)".
    day_rows: dicts with date, hours, cost, sorted by date ascending.
    unrated: dicts with person and hours for persons with no rate,
    sorted by name. Their cost is Decimal 0 everywhere.
    """
    person_hours = defaultdict(Decimal)
    person_cost = defaultdict(Decimal)
    role_hours = defaultdict(Decimal)
    role_cost = defaultdict(Decimal)
    day_hours = defaultdict(Decimal)
    day_cost = defaultdict(Decimal)
    for shift in shifts:
        person = shift["person"]
        rate = rates.get(person)
        cost = shift["hours"] * rate if rate is not None else Decimal("0")
        person_hours[person] += shift["hours"]
        person_cost[person] += cost
        role = shift["role"] if shift["role"] else "(no role)"
        role_hours[role] += shift["hours"]
        role_cost[role] += cost
        day_hours[shift["date"]] += shift["hours"]
        day_cost[shift["date"]] += cost

    person_rows = [
        {
            "person": person,
            "hours": person_hours[person],
            "rate": rates.get(person),
            "cost": person_cost[person],
        }
        for person in person_hours
    ]
    person_rows.sort(key=lambda row: (-row["cost"], row["person"]))

    role_rows = [
        {"role": role, "hours": role_hours[role], "cost": role_cost[role]}
        for role in role_hours
    ]
    role_rows.sort(key=lambda row: (-row["cost"], row["role"]))

    day_rows = [
        {"date": day, "hours": day_hours[day], "cost": day_cost[day]}
        for day in sorted(day_hours)
    ]

    unrated = [
        {"person": person, "hours": person_hours[person]}
        for person in sorted(person_hours)
        if person not in rates
    ]
    return person_rows, role_rows, day_rows, unrated


def build_report(source, rates_source, shifts, malformed,
                 person_rows, role_rows, day_rows, unrated):
    lines = []
    lines.append("CrewCost Report")
    lines.append("===============")
    lines.append("Schedule file: " + source)
    lines.append("Rates file: " + rates_source)
    lines.append(
        "Cost rule: every hour at the person's straight rate; "
        "no overtime rule (ShiftPay owns overtime)."
    )
    lines.append("Valid shifts: %d" % len(shifts))
    lines.append("Malformed rows: %d" % len(malformed))
    for lineno, reason in malformed:
        lines.append("  line %d: %s" % (lineno, reason))
    if day_rows:
        best = max(day_rows, key=lambda row: row["cost"])
        lines.append(
            "Most expensive day: %s (%s)"
            % (best["date"].isoformat(), fmt_money(best["cost"]))
        )
    else:
        lines.append("Most expensive day: none")
    lines.append("")
    lines.append("Per person")
    lines.append("----------")
    lines.append("%-20s %8s %10s %12s" % ("Person", "Hours", "Rate", "Cost"))
    total_hours = Decimal("0")
    total_cost = Decimal("0")
    for row in person_rows:
        rate_text = fmt_money(row["rate"]) if row["rate"] is not None else "-"
        lines.append(
            "%-20s %8s %10s %12s"
            % (
                row["person"],
                fmt_hours(row["hours"]),
                rate_text,
                fmt_money(row["cost"]),
            )
        )
        total_hours += row["hours"]
        total_cost += row["cost"]
    lines.append("")
    lines.append("Per role")
    lines.append("--------")
    lines.append("%-20s %8s %12s" % ("Role", "Hours", "Cost"))
    for row in role_rows:
        lines.append(
            "%-20s %8s %12s"
            % (row["role"], fmt_hours(row["hours"]), fmt_money(row["cost"]))
        )
    lines.append("")
    lines.append("Per day")
    lines.append("-------")
    lines.append("%-20s %8s %12s" % ("Date", "Hours", "Cost"))
    for row in day_rows:
        lines.append(
            "%-20s %8s %12s"
            % (
                row["date"].isoformat(),
                fmt_hours(row["hours"]),
                fmt_money(row["cost"]),
            )
        )
    lines.append("")
    lines.append(
        "Grand total: %s hours, %s"
        % (fmt_hours(total_hours), fmt_money(total_cost))
    )
    lines.append("")
    lines.append("Unrated")
    lines.append("-------")
    if unrated:
        for row in unrated:
            lines.append(
                "%s: %s hours, priced at $0.00 (no rate in the rates file)"
                % (row["person"], fmt_hours(row["hours"]))
            )
        lines.append(
            "Unrated hours are counted in the hour totals but "
            "contribute $0.00 to the cost totals."
        )
    else:
        lines.append("Unrated: none")
    return "\n".join(lines) + "\n"


def read_entry_rows(stream, interactive):
    """Read shift rows for --enter mode.

    Interactive (stdin is a terminal): prompt per field, blank
    person ends entry. Line-based (piped stdin): one shift per
    line in the schedule CSV's own field order without the header,
    person,date,start,end,role (role optional), blank lines
    skipped, a line reading done ends entry. Returns a list of
    5-field string lists. Raises ValueError on a bad field count.
    """
    rows = []
    if interactive:
        while True:
            person = input("Person (blank to finish): ").strip()
            if not person:
                break
            date_text = input("Date (YYYY-MM-DD): ").strip()
            start = input("Start (HH:MM): ").strip()
            end = input("End (HH:MM): ").strip()
            role = input("Role (blank for none): ").strip()
            rows.append([person, date_text, start, end, role])
        return rows
    for line_no, line in enumerate(stream, start=1):
        text = line.strip()
        if not text:
            continue
        if text.lower() == "done":
            break
        parts = [part.strip() for part in text.split(",")]
        if len(parts) == 4:
            parts.append("")
        if len(parts) != 5:
            raise ValueError(
                "entry line %d: expected person,date,start,end,role "
                "(role optional), got %d fields" % (line_no, len(parts)))
        rows.append(parts)
    return rows


def run_enter(path):
    """Entry mode: build a schedule CSV at path from stdin rows."""
    rows = read_entry_rows(sys.stdin, sys.stdin.isatty())
    if not rows:
        print("error: no shifts entered", file=sys.stderr)
        return 2
    try:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["person", "date", "start", "end", "role"])
            writer.writerows(rows)
    except OSError as exc:
        print("error: cannot write %s: %s" % (path, exc), file=sys.stderr)
        return 2
    print("Entered %d shift(s) into %s" % (len(rows), path))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="CrewCost: whole-schedule labor cost from a schedule CSV."
    )
    parser.add_argument("input", nargs="?", default=None,
                        help="schedule CSV with header person,date,start,end,role")
    parser.add_argument("--rates", default=None,
                        help="rates CSV with header name,rate, keyed by person")
    parser.add_argument("--output", default=None,
                        help="write the report to this file instead of stdout")
    parser.add_argument("--enter", default=None, metavar="SCHEDULE.csv",
                        help="entry mode: build a schedule CSV at this path "
                             "from shifts entered on stdin (prompts on a "
                             "terminal, one CSV-order line per shift when "
                             "piped), then report on it if --rates is given")
    args = parser.parse_args(argv)

    if args.enter:
        try:
            entered = run_enter(args.enter)
        except ValueError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        if entered != 0:
            return entered
        if not args.rates:
            return 0
        args.input = args.enter
    if not args.input:
        parser.error("a schedule CSV is required (or use --enter)")
    if not args.rates:
        parser.error("--rates is required")

    try:
        shifts, malformed = load_schedule(args.input)
    except FileNotFoundError:
        print("error: file not found: " + args.input, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.input, exc), file=sys.stderr)
        return 2

    try:
        rates = load_rates(args.rates)
    except FileNotFoundError:
        print("error: file not found: " + args.rates, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.rates, exc), file=sys.stderr)
        return 2
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    person_rows, role_rows, day_rows, unrated = compute_costs(shifts, rates)
    report = build_report(
        args.input, args.rates, shifts, malformed,
        person_rows, role_rows, day_rows, unrated,
    )
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
