#!/usr/bin/env python3
"""PairShare: show the composition of two paired bill histories.

Input: two positional CSV files, each in BillPair format
(header date,amount; date YYYY-MM or YYYY-MM-DD), plus a required
--year YYYY. Optional --out PATH writes the report to a file
instead of stdout. Optional --labels "Electric,Gas" names the two
bills in the report; the defaults are the two file basenames
without extension.

For each paired month the report shows bill A amount, bill B
amount, the combined total, and each bill's share percent of
the combined total. Shares are percents with 1 decimal, rounded
with ROUND_HALF_UP. All money and percents are Decimal.

Crossing definition: the crossing is the first month where the
bill that was the smaller share in the first paired month
reaches or passes 50 percent. If it never happens, the report
prints "no crossing" plainly. If the two bills are exactly
50/50 in the first paired month, there is no smaller bill and
no crossing is tracked.

Average shares are computed from summed amounts over the paired
months: total A divided by total combined, and total B divided
by total combined. Unpaired months are excluded from shares and
listed by name, never zero-filled. A paired month where both
bills are zero has no shares and is listed as such.

Malformed rows and duplicate months are excluded and listed as
findings by line number per file. The first occurrence of a
month is kept and duplicates are never merged. Amounts are
Decimal, quantized to cents with ROUND_HALF_UP on load.

Exit codes: 0 clean, 1 when findings exist (the report is still
printed), 2 on usage or IO error, a bad header, or a file with
zero valid rows at all.
"""

import argparse
import csv
import os
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
MONTH_NAMES = [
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


def percent(part, whole):
    """Return part as a percent of whole, 1 decimal, ROUND_HALF_UP."""
    value = (part * Decimal("100") / whole).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    return format(value, ".1f") + "%"


def load_bills(path):
    """Return (rows, findings).

    rows is a list of dicts with key (year, month), amount (Decimal)
    and line, sorted by month. findings is a list of (line, text)
    for malformed rows and duplicate months, in line order. Each
    finding row is excluded; the first occurrence of a month is
    kept and duplicate months are never merged.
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


def split_year(rows, year):
    """Return (in_year dict by month number, outside_year count)."""
    in_year = {}
    outside = 0
    for row in rows:
        if row["key"][0] == year:
            in_year[row["key"][1]] = row["amount"]
        else:
            outside += 1
    return in_year, outside


def crossing_info(paired, in_a, in_b, label_a, label_b, year):
    """Return the CROSSING line text.

    The crossing is the first month where the bill that was the
    smaller share in the first paired month reaches or passes
    50 percent.
    """
    usable = [m for m in paired if (in_a[m] + in_b[m]) != 0]
    if not paired:
        return "CROSSING: no crossing (no paired months)"
    if not usable:
        return (
            "CROSSING: no crossing (every paired month is $0.00 "
            "for both bills, so no shares exist)"
        )
    first = usable[0]
    first_a = in_a[first]
    first_b = in_b[first]
    if first_a == first_b:
        return (
            "CROSSING: no crossing tracked - %s and %s are exactly "
            "50/50 in the first paired month %s (%04d-%02d), so "
            "there is no smaller bill"
            % (
                label_a, label_b,
                MONTH_NAMES[first - 1], year, first,
            )
        )
    if first_a < first_b:
        smaller_is_a = True
        smaller_label = label_a
    else:
        smaller_is_a = False
        smaller_label = label_b
    for m in usable:
        combined = in_a[m] + in_b[m]
        smaller_amount = in_a[m] if smaller_is_a else in_b[m]
        if smaller_amount * Decimal("2") >= combined:
            return (
                "CROSSING: %s (%04d-%02d) - %s, the smaller bill "
                "in %s (%04d-%02d), reaches %s of the combined "
                "total"
                % (
                    MONTH_NAMES[m - 1], year, m,
                    smaller_label,
                    MONTH_NAMES[first - 1], year, first,
                    percent(smaller_amount, combined),
                )
            )
    return (
        "CROSSING: no crossing - %s, the smaller bill in %s "
        "(%04d-%02d), never reaches 50 percent in any paired month"
        % (smaller_label, MONTH_NAMES[first - 1], year, first)
    )


def build_report(path_a, path_b, label_a, label_b, year,
                 rows_a, rows_b, findings_a, findings_b):
    in_a, outside_a = split_year(rows_a, year)
    in_b, outside_b = split_year(rows_b, year)

    paired = [m for m in range(1, 13) if m in in_a and m in in_b]
    unpaired = []
    for m in range(1, 13):
        if (m in in_a) != (m in in_b):
            missing = label_b if m in in_a else label_a
            unpaired.append((m, missing))
        elif m not in in_a and m not in in_b:
            unpaired.append((m, None))

    paired_a = sum((in_a[m] for m in paired), Decimal("0.00"))
    paired_b = sum((in_b[m] for m in paired), Decimal("0.00"))
    combined_total = paired_a + paired_b

    crossing = crossing_info(
        paired, in_a, in_b, label_a, label_b, year
    )

    lines = []
    lines.append("PairShare Report")
    lines.append("================")
    lines.append("Year: %d" % year)
    lines.append("Bill A file: %s" % path_a)
    lines.append("Bill A label: %s" % label_a)
    lines.append("Bill B file: %s" % path_b)
    lines.append("Bill B label: %s" % label_b)
    lines.append("Paired months: %d" % len(paired))
    lines.append(
        "Crossing definition: the first month where the bill "
        "that was the smaller share in the first paired month "
        "reaches or passes 50 percent."
    )
    lines.append(crossing)
    if outside_a:
        lines.append(
            "Note: %d rows in %s fall outside %d and were not paired."
            % (outside_a, os.path.basename(path_a), year)
        )
    if outside_b:
        lines.append(
            "Note: %d rows in %s fall outside %d and were not paired."
            % (outside_b, os.path.basename(path_b), year)
        )
    lines.append("")
    lines.append(
        "%-6s %12s %12s %12s %10s %10s"
        % ("Month", label_a, label_b, "Combined",
           label_a + " %", label_b + " %")
    )
    zero_months = []
    for m in paired:
        name = MONTH_NAMES[m - 1]
        combined = in_a[m] + in_b[m]
        if combined == 0:
            zero_months.append(m)
            lines.append(
                "%-6s %12s %12s %12s %10s %10s"
                % (name, money(in_a[m]), money(in_b[m]),
                   money(combined), "-", "-")
            )
        else:
            lines.append(
                "%-6s %12s %12s %12s %10s %10s"
                % (name, money(in_a[m]), money(in_b[m]),
                   money(combined),
                   percent(in_a[m], combined),
                   percent(in_b[m], combined))
            )
    if not paired:
        lines.append("(no paired months)")
    lines.append("")
    if zero_months:
        parts = [
            "%s (%04d-%02d)" % (MONTH_NAMES[m - 1], year, m)
            for m in zero_months
        ]
        lines.append(
            "Zero months (paired, both bills $0.00, no shares): "
            + ", ".join(parts)
        )
    if unpaired:
        parts = []
        for m, missing in unpaired:
            if missing is None:
                parts.append(
                    "%s (%04d-%02d) - missing both"
                    % (MONTH_NAMES[m - 1], year, m)
                )
            else:
                parts.append(
                    "%s (%04d-%02d) - missing %s"
                    % (MONTH_NAMES[m - 1], year, m, missing)
                )
        lines.append("Unpaired months: " + "; ".join(parts))
    else:
        lines.append("Unpaired months: none")
    lines.append("")
    lines.append(
        "Average shares (summed-amounts basis: each bill total "
        "over paired months divided by the combined paired total):"
    )
    lines.append(
        "  %s total (paired months): %s"
        % (label_a, money(paired_a))
    )
    lines.append(
        "  %s total (paired months): %s"
        % (label_b, money(paired_b))
    )
    lines.append(
        "  Combined total (paired months): %s" % money(combined_total)
    )
    if paired and combined_total != 0:
        lines.append(
            "  Average share: %s %s, %s %s"
            % (
                label_a, percent(paired_a, combined_total),
                label_b, percent(paired_b, combined_total),
            )
        )
    elif paired:
        lines.append(
            "  Average share: not shown, combined paired total "
            "is $0.00"
        )
    else:
        lines.append(
            "  Average share: not shown, no paired months"
        )
    lines.append(
        "Share rounding: 1 decimal, ROUND_HALF_UP."
    )
    findings_total = len(findings_a) + len(findings_b)
    if findings_total:
        lines.append("")
        lines.append("Findings: %d" % findings_total)
        for path, findings in ((path_a, findings_a), (path_b, findings_b)):
            for lineno, text in findings:
                lines.append(
                    "  %s line %d: %s"
                    % (os.path.basename(path), lineno, text)
                )
    return "\n".join(lines) + "\n"


def parse_year(text):
    try:
        year = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("bad year: " + text)
    if len(text) != 4 or year < 1:
        raise argparse.ArgumentTypeError("bad year: " + text)
    return year


def parse_labels(text, path_a, path_b):
    if text is None:
        label_a = os.path.splitext(os.path.basename(path_a))[0]
        label_b = os.path.splitext(os.path.basename(path_b))[0]
        return label_a, label_b
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    return parts[0], parts[1]


def load_one(path):
    """Load one file, returning (rows, findings) or raising."""
    return load_bills(path)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="PairShare: show the composition of two "
        "paired bill histories for one stated year."
    )
    parser.add_argument("file_a", help="first bills CSV, header date,amount")
    parser.add_argument("file_b", help="second bills CSV, header date,amount")
    parser.add_argument(
        "--year", required=True, type=parse_year,
        help="year to pair, YYYY (required)",
    )
    parser.add_argument(
        "--out", default=None,
        help="write the report to this file instead of stdout",
    )
    parser.add_argument(
        "--labels", default=None,
        help='two labels separated by a comma, e.g. "Electric,Gas"; '
        "defaults are the two file basenames without extension",
    )
    args = parser.parse_args(argv)

    labels = parse_labels(args.labels, args.file_a, args.file_b)
    if labels is None:
        print(
            "error: --labels must give exactly two non-empty labels "
            "separated by a comma",
            file=sys.stderr,
        )
        return 2
    label_a, label_b = labels

    loaded = []
    for path in (args.file_a, args.file_b):
        try:
            rows, findings = load_one(path)
        except FileNotFoundError:
            print("error: file not found: " + path, file=sys.stderr)
            return 2
        except OSError as exc:
            print(
                "error: cannot read %s: %s" % (path, exc), file=sys.stderr
            )
            return 2
        except ValueError as exc:
            print(
                "error: %s: %s" % (os.path.basename(path), exc),
                file=sys.stderr,
            )
            return 2
        if not rows:
            print(
                "error: %s has zero valid rows" % path, file=sys.stderr
            )
            return 2
        loaded.append((rows, findings))
    (rows_a, findings_a), (rows_b, findings_b) = loaded

    report = build_report(
        args.file_a, args.file_b, label_a, label_b, args.year,
        rows_a, rows_b, findings_a, findings_b,
    )
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(report)
        except OSError as exc:
            print(
                "error: cannot write %s: %s" % (args.out, exc),
                file=sys.stderr,
            )
            return 2
    else:
        sys.stdout.write(report)
    return 1 if (findings_a or findings_b) else 0


if __name__ == "__main__":
    sys.exit(main())
