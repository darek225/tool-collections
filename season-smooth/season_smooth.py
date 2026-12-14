#!/usr/bin/env python3
"""SeasonSmooth: the seasonal shape of one variable bill over years.

Input CSV header: date,amount. Dates are YYYY-MM-DD or YYYY-MM.
One bill, one row per (year, month), spanning as many years as you
have. SeasonSmooth is the multi-year sibling of BillSmooth
(batch35): where BillSmooth levels a single history into one flat
amount, SeasonSmooth groups the history by calendar month and
averages each calendar month across the years that cover it, so
you can see which months of the year run expensive and which run
cheap for this bill.

For each calendar month present in the data the report shows the
average amount (sum over the contributing years divided by the
count of contributing years, Decimal, rounded to cents with
ROUND_HALF_UP), the count of contributing years, the minimum and
maximum actual amounts, and a Share column: the month's average as
a percent of the sum of the averages of the months present. A
month backed by exactly one year is marked single-year so its
average is not overtrusted. Calendar months with no data at all
are listed on a No data line.

Parsing follows BillSmooth's discipline: malformed rows and
duplicate (year, month) pairs are excluded and listed as findings
by line number, the first occurrence is kept, and duplicates are
never merged. Exit 1 when findings exist, else 0. Fewer than 2
valid rows, a missing or unreadable file, or a bad header is a
clean one-line error on stderr with exit 2.

Limits: one bill per run, amounts only. An average across years
hides any trend within a month: if January bills are rising year
over year, the January average understates the latest January.
All money math is Decimal.
"""

import argparse
import csv
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
TENTH = Decimal("0.1")

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
MONTH_SHORT = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def parse_month(text):
    """Return a (year, month) tuple for YYYY-MM or YYYY-MM-DD text."""
    text = text.strip()
    if len(text) == 7:
        parsed = datetime.strptime(text, "%Y-%m")
        return (parsed.year, parsed.month)
    if len(text) == 10:
        parsed = datetime.strptime(text, "%Y-%m-%d")
        return (parsed.year, parsed.month)
    raise ValueError("bad date: " + text)


def month_label(key):
    return "%04d-%02d" % key


def money(value):
    return "$" + format(value, ",.2f")


def load_bills(path):
    """Return (rows, findings).

    rows is a list of dicts with key (year, month), amount (Decimal)
    and line, sorted by (year, month). findings is a list of
    (line, text) for malformed rows and duplicate (year, month)
    pairs, in line order. Each finding row is excluded; the first
    occurrence of a (year, month) is kept and duplicates are never
    merged. Amounts are quantized to cents with ROUND_HALF_UP on
    load.
    Raise ValueError with a one-line message on a header problem.
    """
    rows = []
    findings = []
    seen = {}
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("empty file, no header row")
        header = [h.strip().lower() for h in header]
        missing = [c for c in ("date", "amount") if c not in header]
        if missing:
            raise ValueError(
                "missing header column(s): " + ", ".join(missing)
            )
        date_idx = header.index("date")
        amount_idx = header.index("amount")
        for lineno, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                findings.append((lineno, "malformed row excluded: empty row"))
                continue
            date_text = row[date_idx].strip() if date_idx < len(row) else ""
            amount_text = (
                row[amount_idx].strip() if amount_idx < len(row) else ""
            )
            if not date_text or not amount_text:
                findings.append(
                    (lineno, "malformed row excluded: missing date or amount")
                )
                continue
            try:
                key = parse_month(date_text)
            except ValueError:
                findings.append(
                    (lineno, "malformed row excluded: bad date: " + date_text)
                )
                continue
            try:
                amount = Decimal(amount_text)
            except InvalidOperation:
                findings.append(
                    (
                        lineno,
                        "malformed row excluded: bad amount: " + amount_text,
                    )
                )
                continue
            if not amount.is_finite() or amount < 0:
                findings.append(
                    (
                        lineno,
                        "malformed row excluded: bad amount: " + amount_text,
                    )
                )
                continue
            amount = amount.quantize(CENT, rounding=ROUND_HALF_UP)
            if key in seen:
                findings.append(
                    (
                        lineno,
                        "duplicate month %s excluded (first occurrence "
                        "on line %d kept, never merged)"
                        % (month_label(key), seen[key]),
                    )
                )
                continue
            seen[key] = lineno
            rows.append({"key": key, "amount": amount, "line": lineno})
    rows.sort(key=lambda r: r["key"])
    return rows, findings


def compute(rows):
    """Return per-calendar-month seasonal stats for the valid rows.

    For each calendar month (1..12) with at least one contributing
    year: the average amount across the contributing years (sum /
    count of contributing years, Decimal, ROUND_HALF_UP to cents),
    the count of contributing years, the min and max actual amounts,
    and the share: the month's average as a percent of the sum of
    the averages of the months present, 1 decimal, ROUND_HALF_UP.
    Most and least expensive are by average; ties go to the
    earliest calendar month.
    """
    by_month = {}
    for row in rows:
        by_month.setdefault(row["key"][1], []).append(row["amount"])
    months = []
    for month in sorted(by_month):
        amounts = by_month[month]
        total = sum(amounts, Decimal(0))
        average = (total / len(amounts)).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        months.append(
            {
                "month": month,
                "average": average,
                "years": len(amounts),
                "min": min(amounts),
                "max": max(amounts),
            }
        )
    sum_averages = sum((m["average"] for m in months), Decimal(0))
    for entry in months:
        entry["share"] = (entry["average"] / sum_averages * 100).quantize(
            TENTH, rounding=ROUND_HALF_UP
        )
    most = months[0]
    least = months[0]
    for entry in months[1:]:
        if entry["average"] > most["average"]:
            most = entry
        if entry["average"] < least["average"]:
            least = entry
    missing = [m for m in range(1, 13) if m not in by_month]
    years = sorted({row["key"][0] for row in rows})
    return {
        "months": months,
        "sum_averages": sum_averages,
        "most": most,
        "least": least,
        "missing": missing,
        "years": years,
    }


def build_report(source, rows, findings, result):
    lines = []
    lines.append("SeasonSmooth Report")
    lines.append("===================")
    lines.append("Bills file: " + source)
    lines.append(
        "Years covered: " + ", ".join(str(y) for y in result["years"])
    )
    lines.append("Valid rows: %d" % len(rows))
    lines.append(
        "Note: a partial year counts only for the months it covers."
    )
    if len(result["years"]) == 1:
        lines.append(
            "Note: only one year is present, so every average below "
            "is single-year."
        )
    lines.append("")
    lines.append(
        "%-6s %6s %10s %10s %10s %7s"
        % ("Month", "Years", "Average", "Min", "Max", "Share")
    )
    for entry in result["months"]:
        line = "%-6s %6d %10s %10s %10s %6s%%" % (
            MONTH_SHORT[entry["month"] - 1],
            entry["years"],
            money(entry["average"]),
            money(entry["min"]),
            money(entry["max"]),
            format(entry["share"], ".1f"),
        )
        if entry["years"] == 1:
            line += "  single-year"
        lines.append(line)
    lines.append("")
    lines.append(
        "Note: Share is each month's average as a percent of the sum "
        "of the averages of the months present (%s)."
        % money(result["sum_averages"])
    )
    lines.append(
        "Most expensive month on average: %s at %s"
        % (
            MONTH_NAMES[result["most"]["month"] - 1],
            money(result["most"]["average"]),
        )
    )
    lines.append(
        "Least expensive month on average: %s at %s"
        % (
            MONTH_NAMES[result["least"]["month"] - 1],
            money(result["least"]["average"]),
        )
    )
    lines.append(
        "Note: on a tie for most or least expensive, the earliest "
        "calendar month wins."
    )
    if result["missing"]:
        lines.append(
            "No data: "
            + ", ".join(MONTH_SHORT[m - 1] for m in result["missing"])
        )
    if findings:
        lines.append("")
        lines.append("Findings: %d" % len(findings))
        for lineno, text in findings:
            lines.append("  line %d: %s" % (lineno, text))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="SeasonSmooth: the seasonal shape of one variable "
        "bill from its multi-year monthly history CSV."
    )
    parser.add_argument("input", help="bills CSV with header date,amount")
    parser.add_argument(
        "--out", default=None,
        help="write the report to this file instead of stdout",
    )
    args = parser.parse_args(argv)

    try:
        rows, findings = load_bills(args.input)
    except FileNotFoundError:
        print("error: file not found: " + args.input, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.input, exc), file=sys.stderr)
        return 2
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    if len(rows) < 2:
        print(
            "error: need at least 2 valid monthly rows, found %d" % len(rows),
            file=sys.stderr,
        )
        return 2

    result = compute(rows)
    report = build_report(args.input, rows, findings, result)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(report)
        except OSError as exc:
            print("error: cannot write %s: %s" % (args.out, exc),
                  file=sys.stderr)
            return 2
    else:
        sys.stdout.write(report)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
