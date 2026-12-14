#!/usr/bin/env python3
"""WhoHasIt: read an equipment checkout log CSV and report who has what.

Reads the log only. It does not track anything live.
Standard library only.
"""

import argparse
import csv
import sys
from datetime import date, datetime

REQUIRED_COLUMNS = ["item", "holder", "date_out", "date_due", "date_back"]
DATE_FORMAT = "%Y-%m-%d"


def parse_date(text):
    """Return a date for YYYY-MM-DD text, or None if it does not parse."""
    try:
        return datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        return None


def load_loans(path):
    """Read the CSV at path.

    Returns (loans, malformed) where each loan is a dict and each
    malformed entry is (line_number, reason). Raises ValueError with a
    one-line message for a missing file or missing required columns.
    """
    try:
        handle = open(path, newline="", encoding="utf-8")
    except OSError:
        raise ValueError("error: cannot open file: %s" % path)

    loans = []
    malformed = []
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(
                "error: missing required columns: %s"
                % ", ".join(REQUIRED_COLUMNS)
            )
        header = [name.strip() if name else "" for name in reader.fieldnames]
        missing = [col for col in REQUIRED_COLUMNS if col not in header]
        if missing:
            raise ValueError(
                "error: missing required columns: %s" % ", ".join(missing)
            )
        # DictReader uses the raw fieldnames as keys; normalize by row index.
        for offset, raw_row in enumerate(reader):
            line_number = offset + 2  # header is line 1
            row = {}
            for key, value in raw_row.items():
                if key is None:
                    continue
                row[key.strip()] = value.strip() if isinstance(value, str) else value

            item = row.get("item") or ""
            holder = row.get("holder") or ""
            date_out_text = row.get("date_out") or ""
            date_due_text = row.get("date_due") or ""
            date_back_text = row.get("date_back") or ""

            if not item:
                malformed.append((line_number, "missing item"))
                continue
            if not holder:
                malformed.append((line_number, "missing holder"))
                continue
            date_out = parse_date(date_out_text) if date_out_text else None
            if date_out is None:
                malformed.append((line_number, "bad date_out: %r" % date_out_text))
                continue
            date_due = None
            if date_due_text:
                date_due = parse_date(date_due_text)
                if date_due is None:
                    malformed.append(
                        (line_number, "bad date_due: %r" % date_due_text)
                    )
                    continue
            date_back = None
            if date_back_text:
                date_back = parse_date(date_back_text)
                if date_back is None:
                    malformed.append(
                        (line_number, "bad date_back: %r" % date_back_text)
                    )
                    continue
                if date_back < date_out:
                    malformed.append(
                        (line_number, "date_back before date_out")
                    )
                    continue

            loans.append(
                {
                    "item": item,
                    "holder": holder,
                    "date_out": date_out,
                    "date_due": date_due,
                    "date_back": date_back,
                }
            )
    return loans, malformed


def build_report(loans, malformed, today, source_name):
    lines = []
    lines.append("WhoHasIt report")
    lines.append("Source file: %s" % source_name)
    lines.append("Date used: %s" % today.isoformat())
    lines.append(
        "This report reads the checkout log only. It does not track "
        "anything live."
    )
    lines.append(
        "Rules: a row with an empty date_back is an open loan and its "
        "holder is the current holder."
    )
    lines.append(
        "Overdue means an open loan whose date_due is before the date "
        "used above."
    )
    lines.append(
        "An open loan with no date_due is out but never overdue. "
        "Days overdue is today minus date_due."
    )
    lines.append("")

    open_loans = [loan for loan in loans if loan["date_back"] is None]
    overdue = [
        loan
        for loan in open_loans
        if loan["date_due"] is not None and loan["date_due"] < today
    ]
    overdue.sort(
        key=lambda loan: (-(today - loan["date_due"]).days, loan["item"], loan["holder"])
    )
    overdue_ids = {id(loan) for loan in overdue}
    out_now = [loan for loan in open_loans if id(loan) not in overdue_ids]
    out_now.sort(key=lambda loan: (loan["date_out"], loan["item"], loan["holder"]))

    lines.append("OVERDUE")
    if overdue:
        for loan in overdue:
            days = (today - loan["date_due"]).days
            lines.append(
                "- %s | holder: %s | out: %s | due: %s | days overdue: %d"
                % (
                    loan["item"],
                    loan["holder"],
                    loan["date_out"].isoformat(),
                    loan["date_due"].isoformat(),
                    days,
                )
            )
    else:
        lines.append("- none")
    lines.append("")

    lines.append("OUT NOW")
    if out_now:
        for loan in out_now:
            due_text = (
                loan["date_due"].isoformat()
                if loan["date_due"] is not None
                else "no due date"
            )
            lines.append(
                "- %s | holder: %s | out: %s | due: %s"
                % (
                    loan["item"],
                    loan["holder"],
                    loan["date_out"].isoformat(),
                    due_text,
                )
            )
    else:
        lines.append("- none")
    lines.append("")

    history = {}
    for loan in loans:
        entry = history.setdefault(
            loan["item"], {"lent": 0, "out": 0, "last_returned": None}
        )
        entry["lent"] += 1
        if loan["date_back"] is None:
            entry["out"] += 1
        else:
            if (
                entry["last_returned"] is None
                or loan["date_back"] > entry["last_returned"]
            ):
                entry["last_returned"] = loan["date_back"]
    sorted_history = sorted(
        history.items(), key=lambda pair: (-pair[1]["lent"], pair[0])
    )

    lines.append("HISTORY")
    if sorted_history:
        for item, entry in sorted_history:
            last_text = (
                entry["last_returned"].isoformat()
                if entry["last_returned"] is not None
                else "never returned"
            )
            lines.append(
                "- %s | times lent: %d | currently out: %d | last returned: %s"
                % (item, entry["lent"], entry["out"], last_text)
            )
    else:
        lines.append("- none")
    lines.append("")

    lines.append(
        "Totals: loans recorded: %d | items tracked: %d | "
        "currently out: %d | overdue: %d"
        % (len(loans), len(history), len(open_loans), len(overdue))
    )

    if malformed:
        lines.append("")
        lines.append("MALFORMED ROWS: %d" % len(malformed))
        for line_number, reason in malformed:
            lines.append("- line %d: %s" % (line_number, reason))

    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Read an equipment checkout log CSV and print who has what "
            "now, what is overdue, and each item's lending history."
        )
    )
    parser.add_argument("csv_file", help="path to the checkout log CSV")
    parser.add_argument(
        "--today",
        metavar="YYYY-MM-DD",
        default=None,
        help="override today's date (default: the real today)",
    )
    args = parser.parse_args(argv)

    if args.today is not None:
        today = parse_date(args.today)
        if today is None:
            print(
                "error: bad --today date: %r (want YYYY-MM-DD)" % args.today,
                file=sys.stderr,
            )
            return 2
    else:
        today = date.today()

    try:
        loans, malformed = load_loans(args.csv_file)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    sys.stdout.write(build_report(loans, malformed, today, args.csv_file))
    return 0


if __name__ == "__main__":
    sys.exit(main())
