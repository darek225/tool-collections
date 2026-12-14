#!/usr/bin/env python3
"""PairSmooth: level the combined monthly amount of two bills.

Input: two positional CSV files, each in BillSmooth format
(header date,amount; date YYYY-MM or YYYY-MM-DD), plus a required
--year YYYY. Optional --out PATH writes the report to a file
instead of stdout. Optional --labels "Electric,Gas" names the two
bills in the report; the defaults are the two file basenames
without extension.

Pairing follows BillPair. Only rows in the stated year pair up.
Rows outside the stated year are excluded from pairing and
counted on a note line per file; they are never an error. A month
missing either bill is excluded from the level math and named on
the Unpaired months line. Missing months are never silently
treated as zero and are never zero-filled.

Level math follows BillSmooth, applied to the combined monthly
totals of the paired months only. The level combined amount is
the combined total of the paired months divided by the number of
paired months, rounded to cents with ROUND_HALF_UP. Because of
that rounding, the level amount times the number of paired
months can differ from the combined total by a cent or two; the
report prints that residual line honestly instead of hiding it.

The report shows a running-balance table over the paired months
in chronological order: for each paired month, bill A, bill B,
the combined amount, the level amount, that month's surplus or
deficit (level minus combined), and the running balance after
that month. The CUSHION line names the month where the running
balance was most negative, which is the cushion you would have
needed at the start to never go negative paying the level
combined amount. The PEAK line names the paired month with the
highest combined total.

Malformed rows and duplicate months are excluded and listed as
findings by line number per file. The first occurrence of a month
is kept and duplicates are never merged. Amounts are Decimal,
quantized to cents with ROUND_HALF_UP on load.

Exit codes: 0 clean, 1 when findings exist (the report is still
printed), 2 on usage or IO error, a bad header, or a file with
zero valid rows at all. A file with valid rows only in other
years is not an error; it simply pairs zero months. Zero paired
months is a clean report with the level shown as n/a, as long as
both files have valid rows. A combined total of 0 across paired
months gives a level of $0.00 and the table still prints.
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


def signed_money(value):
    if value > 0:
        return "+$" + format(value, ",.2f")
    if value < 0:
        return "-$" + format(-value, ",.2f")
    return "$" + format(value, ",.2f")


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


def build_report(path_a, path_b, label_a, label_b, year,
                 rows_a, rows_b, findings_a, findings_b):
    in_a, outside_a = split_year(rows_a, year)
    in_b, outside_b = split_year(rows_b, year)

    paired = [m for m in range(1, 13) if m in in_a and m in in_b]
    unpaired = []
    for m in range(1, 13):
        if m not in in_a or m not in in_b:
            missing = []
            if m not in in_a:
                missing.append(label_a)
            if m not in in_b:
                missing.append(label_b)
            unpaired.append((m, missing))

    combined_total = sum(
        (in_a[m] + in_b[m] for m in paired), Decimal("0.00")
    )

    if paired:
        level = (combined_total / len(paired)).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        residual = level * len(paired) - combined_total
    else:
        level = None
        residual = None

    table = []
    balance = Decimal("0.00")
    if paired:
        for m in paired:
            combined = in_a[m] + in_b[m]
            diff = level - combined
            balance += diff
            table.append(
                {
                    "month": m,
                    "amount_a": in_a[m],
                    "amount_b": in_b[m],
                    "combined": combined,
                    "diff": diff,
                    "balance": balance,
                }
            )

    lines = []
    lines.append("PairSmooth Report")
    lines.append("=================")
    lines.append("Year: %d" % year)
    lines.append("Bill A file: %s" % path_a)
    lines.append("Bill A label: %s" % label_a)
    lines.append("Bill B file: %s" % path_b)
    lines.append("Bill B label: %s" % label_b)
    lines.append("Paired months: %d of 12" % len(paired))
    lines.append(
        "Level covers only the paired months (%d paired months)."
        % len(paired)
    )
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
        "Combined total (paired months only, %d paired months): %s"
        % (len(paired), money(combined_total))
    )
    if paired:
        lines.append(
            "Level combined amount: %s (combined total / paired "
            "months, rounded to cents with ROUND_HALF_UP)"
            % money(level)
        )
        lines.append(
            "Residual: level amount x months = %s vs combined "
            "total %s, residual %s"
            % (
                money(level * len(paired)),
                money(combined_total),
                signed_money(residual),
            )
        )
    else:
        lines.append("Level combined amount: n/a (no paired months)")
        lines.append("Residual: n/a (no paired months)")
    lines.append("")
    lines.append(
        "%-8s %12s %12s %12s %12s %16s %12s"
        % ("Month", label_a, label_b, "Combined", "Level",
           "Surplus/Deficit", "Running")
    )
    for entry in table:
        lines.append(
            "%-8s %12s %12s %12s %12s %16s %12s"
            % (
                month_label((year, entry["month"])),
                money(entry["amount_a"]),
                money(entry["amount_b"]),
                money(entry["combined"]),
                money(level),
                signed_money(entry["diff"]),
                signed_money(entry["balance"]),
            )
        )
    lines.append("")
    if unpaired:
        parts = []
        for m, missing in unpaired:
            parts.append(
                "%s (%04d-%02d) - missing %s"
                % (MONTH_NAMES[m - 1], year, m, " and ".join(missing))
            )
        lines.append("Unpaired months: " + "; ".join(parts))
    else:
        lines.append("Unpaired months: none")
    if paired:
        peak_month = max(paired, key=lambda m: in_a[m] + in_b[m])
        lines.append(
            "PEAK: %s (%04d-%02d) had the highest combined total at %s."
            % (
                MONTH_NAMES[peak_month - 1],
                year,
                peak_month,
                money(in_a[peak_month] + in_b[peak_month]),
            )
        )
    else:
        lines.append("PEAK: no paired months, so no peak month.")
    if paired:
        worst = min(table, key=lambda r: r["balance"])
        worst_key = (year, worst["month"])
        if worst["balance"] < 0:
            lines.append(
                "CUSHION: most negative running balance was %s in %s; "
                "you would have needed %s at the start to never go "
                "negative paying the level combined amount."
                % (
                    signed_money(worst["balance"]),
                    month_label(worst_key),
                    money(-worst["balance"]),
                )
            )
        else:
            lines.append(
                "CUSHION: running balance never went negative; minimum "
                "balance was %s in %s."
                % (money(worst["balance"]), month_label(worst_key))
            )
    else:
        lines.append(
            "CUSHION: no paired months, so no cushion is needed."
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
        description="PairSmooth: level the combined monthly amount "
        "of two bill histories for one stated year."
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
