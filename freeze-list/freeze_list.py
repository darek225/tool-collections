#!/usr/bin/env python3
"""FreezeList: read a freezer/fridge inventory CSV and print a use-first list.

Standard library only.
"""

import argparse
import calendar
import csv
import re
import sys
from datetime import date, timedelta

REQUIRED_COLUMNS = ["item", "quantity", "date_in", "use_by_months"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DUE_SOON_DAYS = 30


def parse_date(value):
    """Parse a strict YYYY-MM-DD date, or return None."""
    if not DATE_RE.match(value):
        return None
    try:
        year, month, day = (int(part) for part in value.split("-"))
        return date(year, month, day)
    except ValueError:
        return None


def add_months(start, months):
    """Add months to a date, clamping the day to the end of the target
    month when the day does not exist there (Jan 31 + 1 month = Feb 28/29).
    """
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(start.day, last_day))


def valid_today(value):
    parsed = parse_date(value)
    if parsed is None:
        raise argparse.ArgumentTypeError(
            "bad --today date %r (expected YYYY-MM-DD)" % value
        )
    return parsed


def build_parser():
    parser = argparse.ArgumentParser(
        prog="freeze_list.py",
        description=(
            "Read a freezer/fridge inventory CSV and print a use-first "
            "list grouped into PAST DUE, DUE SOON, OK, and NO DATE."
        ),
    )
    parser.add_argument("csv_file", help="path to the inventory CSV file")
    parser.add_argument(
        "--today",
        type=valid_today,
        default=None,
        metavar="YYYY-MM-DD",
        help="override today's date (default: the real today)",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    today = args.today if args.today is not None else date.today()

    try:
        handle = open(args.csv_file, newline="", encoding="utf-8-sig")
    except FileNotFoundError:
        print("Error: file not found: %s" % args.csv_file, file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read %s: %s" % (args.csv_file, exc.strerror or exc),
              file=sys.stderr)
        return 1

    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            print("Error: %s has no header row" % args.csv_file, file=sys.stderr)
            return 1
        headers = [(name or "").strip() for name in reader.fieldnames]
        missing = [col for col in REQUIRED_COLUMNS if col not in headers]
        if missing:
            print(
                "Error: missing required header columns: %s" % ", ".join(missing),
                file=sys.stderr,
            )
            return 1
        has_location = "location" in headers

        past_due = []
        due_soon = []
        ok = []
        no_date = []
        malformed = []

        for line_number, raw_row in enumerate(reader, start=2):
            row = {}
            for key, value in raw_row.items():
                if key is None:
                    continue
                row[key.strip()] = value.strip() if isinstance(value, str) else value

            item = row.get("item") or ""
            if not item:
                malformed.append((line_number, "missing item"))
                continue

            quantity = row.get("quantity") or ""
            location = (row.get("location") or "") if has_location else None
            date_in_raw = row.get("date_in") or ""
            months_raw = row.get("use_by_months") or ""

            missing_fields = []
            if not date_in_raw:
                missing_fields.append("date_in")
            if not months_raw:
                missing_fields.append("use_by_months")

            date_in = None
            if date_in_raw:
                date_in = parse_date(date_in_raw)
                if date_in is None:
                    malformed.append(
                        (line_number, "bad date_in: %r" % date_in_raw)
                    )
                    continue

            months = None
            if months_raw:
                try:
                    months = int(months_raw)
                except ValueError:
                    malformed.append(
                        (line_number,
                         "non-integer use_by_months: %r" % months_raw)
                    )
                    continue
                if str(months) != months_raw.lstrip("+") and months_raw not in (
                    str(months),
                ):
                    # int() accepts things like "1_0"; treat those as malformed.
                    if "_" in months_raw:
                        malformed.append(
                            (line_number,
                             "non-integer use_by_months: %r" % months_raw)
                        )
                        continue
                if months < 0:
                    malformed.append(
                        (line_number,
                         "negative use_by_months: %r" % months_raw)
                    )
                    continue

            entry = {
                "item": item,
                "quantity": quantity,
                "location": location,
                "date_in": date_in,
                "date_in_raw": date_in_raw,
            }

            if missing_fields:
                entry["missing"] = missing_fields
                no_date.append(entry)
                continue

            use_by = add_months(date_in, months)
            days_remaining = (use_by - today).days
            entry["use_by"] = use_by
            entry["days_remaining"] = days_remaining
            if days_remaining < 0:
                past_due.append(entry)
            elif days_remaining <= DUE_SOON_DAYS:
                due_soon.append(entry)
            else:
                ok.append(entry)

    for section in (past_due, due_soon, ok):
        section.sort(key=lambda e: (e["use_by"], e["item"].lower()))

    window_end = today + timedelta(days=DUE_SOON_DAYS)

    lines = []
    lines.append("FreezeList report")
    lines.append("Today: %s" % today.isoformat())
    lines.append(
        "Due soon window: %d days from today (%s through %s, inclusive)"
        % (DUE_SOON_DAYS, today.isoformat(), window_end.isoformat())
    )
    lines.append(
        "Month-clamp rule: use-by date = date_in + use_by_months months, "
        "clamped to the end of the target month when the day does not "
        "exist there (e.g. Jan 31 + 1 month = Feb 28/29)."
    )
    lines.append("")

    def dated_line(entry):
        parts = [entry["item"], "qty: %s" % (entry["quantity"] or "")]
        if entry["location"] is not None:
            parts.append("location: %s" % (entry["location"] or "(not specified)"))
        parts.append("date in: %s" % entry["date_in"].isoformat())
        parts.append("use by: %s" % entry["use_by"].isoformat())
        days = entry["days_remaining"]
        if days < 0:
            parts.append(
                "days remaining: %d (%d days overdue)" % (days, -days)
            )
        else:
            parts.append("days remaining: %d" % days)
        return "- " + " | ".join(parts)

    def no_date_line(entry):
        parts = [entry["item"], "qty: %s" % (entry["quantity"] or "")]
        if entry["location"] is not None:
            parts.append("location: %s" % (entry["location"] or "(not specified)"))
        parts.append("date in: %s" % (entry["date_in_raw"] or "(missing)"))
        parts.append("use by: unknown")
        parts.append("missing: %s" % ", ".join(entry["missing"]))
        return "- " + " | ".join(parts)

    sections = [
        ("PAST DUE", past_due, dated_line),
        ("DUE SOON", due_soon, dated_line),
        ("OK", ok, dated_line),
        ("NO DATE", no_date, no_date_line),
    ]
    for name, entries, formatter in sections:
        lines.append("%s (%d)" % (name, len(entries)))
        if entries:
            for entry in entries:
                lines.append(formatter(entry))
        else:
            lines.append("- (none)")
        lines.append("")

    lines.append("Malformed rows: %d (excluded from the sections above)"
                 % len(malformed))
    for line_number, reason in malformed:
        lines.append("- line %d: %s" % (line_number, reason))

    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
