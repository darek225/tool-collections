#!/usr/bin/env python3
"""LeadMonths: which bill led each paired month for two bills.

Input: two positional CSV files, each in BillPair format
(header date,amount; date YYYY-MM or YYYY-MM-DD). There is no
--year flag: the whole history of both files is used. Optional
--out PATH writes the report to a file instead of stdout.
Optional --labels "Electric,Gas" names the two bills in the
report; the defaults are the two file basenames without
extension.

Pairing follows BillPair: a month is paired when both files
have a valid row for that (year, month) key. The leader of a
paired month is the bill with the larger amount that month;
the margin is the absolute difference. An exactly tied month
leads for neither bill: it is reported as TIED with margin
$0.00 and counted as a tie month.

Per bill the report gives the count of months it led and its
longest run of consecutive led months. Runs are over paired
months only; a run continues only when the next paired month
is the next calendar month and the same bill leads; an
unpaired month between two paired months breaks the run
(calendar gap); a tied month breaks both runs. Ties for
longest run go to the earliest run.

Malformed rows and duplicate months are excluded and listed
as findings by line number per file. The first occurrence of
a month is kept and duplicates are never merged. Amounts are
Decimal, quantized to cents with ROUND_HALF_UP on load.

Exit codes mirror BillPair: 0 clean, 1 when findings exist
(the report is still printed), 2 on usage or IO error, a bad
header, a bad --labels, or a file with zero valid rows. If
there are zero paired months the report states that plainly
instead of erroring, unless a file has zero valid rows.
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

def parse_labels(text, path_a, path_b):
    if text is None:
        label_a = os.path.splitext(os.path.basename(path_a))[0]
        label_b = os.path.splitext(os.path.basename(path_b))[0]
        return label_a, label_b
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None
    return parts[0], parts[1]

def next_month(key):
    year, month = key
    if month == 12:
        return (year + 1, 1)
    return (year, month + 1)


def longest_run(paired_keys, leaders, target):
    """Return (length, start_key, end_key) for target, earliest wins."""
    best_len = 0
    best_start = None
    best_end = None
    cur_len = 0
    cur_start = None
    prev_key = None
    for key in paired_keys:
        if leaders[key] == target:
            if cur_len and prev_key is not None and next_month(prev_key) == key:
                cur_len += 1
            else:
                cur_len = 1
                cur_start = key
            if cur_len > best_len:
                best_len = cur_len
                best_start = cur_start
                best_end = key
        else:
            cur_len = 0
            cur_start = None
        prev_key = key
    return best_len, best_start, best_end


def build_report(path_a, path_b, label_a, label_b,
                 rows_a, rows_b, findings_a, findings_b):
    amounts_a = {row["key"]: row["amount"] for row in rows_a}
    amounts_b = {row["key"]: row["amount"] for row in rows_b}
    paired_keys = sorted(set(amounts_a) & set(amounts_b))
    unpaired_a = sorted(set(amounts_a) - set(amounts_b))
    unpaired_b = sorted(set(amounts_b) - set(amounts_a))
    unpaired_keys = sorted(set(unpaired_a) | set(unpaired_b))

    leaders = {}
    margins = {}
    tie_count = 0
    count_a = 0
    count_b = 0
    for key in paired_keys:
        amount_a = amounts_a[key]
        amount_b = amounts_b[key]
        if amount_a > amount_b:
            leaders[key] = label_a
            margins[key] = (amount_a - amount_b).quantize(
                CENT, rounding=ROUND_HALF_UP)
            count_a += 1
        elif amount_b > amount_a:
            leaders[key] = label_b
            margins[key] = (amount_b - amount_a).quantize(
                CENT, rounding=ROUND_HALF_UP)
            count_b += 1
        else:
            leaders[key] = "TIED"
            margins[key] = Decimal("0.00")
            tie_count += 1

    run_a = longest_run(paired_keys, leaders, label_a)
    run_b = longest_run(paired_keys, leaders, label_b)

    lines = []
    lines.append("LeadMonths Report")
    lines.append("=================")
    lines.append("Bill A file: %s" % path_a)
    lines.append("Bill A label: %s" % label_a)
    lines.append("Bill B file: %s" % path_b)
    lines.append("Bill B label: %s" % label_b)
    lines.append(
        "Rule: leadership is computed over paired months only. "
        "A month is paired when both files have a valid row for that "
        "month."
    )
    lines.append("Paired months: %d" % len(paired_keys))
    lines.append("Unpaired months: %d" % len(unpaired_keys))
    for key in unpaired_a:
        lines.append(
            "  Unpaired: %s (%s only)" % (month_label(key), label_a))
    for key in unpaired_b:
        lines.append(
            "  Unpaired: %s (%s only)" % (month_label(key), label_b))
    lines.append("Tie months: %d" % tie_count)
    if count_a > count_b:
        lines.append(
            "Overall leader: %s led more months (%d to %d)."
            % (label_a, count_a, count_b))
    elif count_b > count_a:
        lines.append(
            "Overall leader: %s led more months (%d to %d)."
            % (label_b, count_b, count_a))
    else:
        lines.append(
            "Overall leader: level (%d to %d)." % (count_a, count_b))
    lines.append(
        "Tie rule: an exactly tied month leads for neither bill; "
        "it is reported as TIED with margin $0.00 and counted as "
        "a tie month."
    )
    lines.append(
        "Run rules: runs are over paired months only; a run "
        "continues only when the next paired month is the next "
        "calendar month and the same bill leads; an unpaired month "
        "between two paired months breaks the run (calendar gap); "
        "a tied month breaks both runs. Ties for longest run: "
        "the earliest run wins."
    )
    lines.append("")
    if not paired_keys:
        lines.append(
            "No paired months: the two files share no month, so "
            "there is no leader to report for any month."
        )
        lines.append("")
        lines.append("Bill: %s" % label_a)
        lines.append("  Months led: 0")
        lines.append("  Longest lead run: none")
        lines.append("")
        lines.append("Bill: %s" % label_b)
        lines.append("  Months led: 0")
        lines.append("  Longest lead run: none")
        lines.append("")
    else:
        lines.append("Per-month results (paired months only):")
        lines.append(
            "  Month | %s | %s | Leader | Margin"
            % (label_a, label_b))
        for key in paired_keys:
            lines.append(
                "  %s | %s | %s | %s | %s"
                % (month_label(key), money(amounts_a[key]),
                   money(amounts_b[key]), leaders[key],
                   money(margins[key])))
        lines.append("")
        for label, count, run in (
                (label_a, count_a, run_a),
                (label_b, count_b, run_b)):
            lines.append("Bill: %s" % label)
            lines.append("  Months led: %d" % count)
            length, start_key, end_key = run
            if length == 0:
                lines.append("  Longest lead run: none")
            else:
                lines.append(
                    "  Longest lead run: %d months, %s to %s"
                    % (length, month_label(start_key),
                       month_label(end_key)))
            lines.append("")
    findings_total = len(findings_a) + len(findings_b)
    if findings_total:
        lines.append("Findings: %d" % findings_total)
        for path, findings in ((path_a, findings_a), (path_b, findings_b)):
            for lineno, text in findings:
                lines.append(
                    "  %s line %d: %s"
                    % (os.path.basename(path), lineno, text))
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="LeadMonths: which bill led each paired month "
        "for two paired bill histories."
    )
    parser.add_argument("file_a", help="first bills CSV, header date,amount")
    parser.add_argument("file_b", help="second bills CSV, header date,amount")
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
            rows, findings = load_bills(path)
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
        args.file_a, args.file_b, label_a, label_b,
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
