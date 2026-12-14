#!/usr/bin/env python3
"""GigPair: compare gig income between two files, aligned by source.

Input: two CSVs in GigLedger's format (header date,source,gross,fee;
dates YYYY-MM-DD or YYYY-MM; one row per gig payment), one per
period, plus required --label-a and --label-b flags naming the two
periods. Input form:

    python3 gig_pair.py FILE_A FILE_B --label-a LABEL_A --label-b LABEL_B

For each source present in BOTH files the report shows, for label A
and label B: gross total, fee total and net total (gross minus fee),
then the net change in dollars and the net change percent
(Decimal). The net change percent is computed only when the A net
is positive: percent = (B net - A net) / A net * 100, 1 decimal
place, ROUND_HALF_UP. When the A net is zero or negative the
percent prints n/a and the row is flagged; it is never headlined.
A computed percent is also flagged when the A net is below the
small-base threshold (default 100.00, set with --small-base),
because a percent on a tiny base overstates the move.

Sources in both files are ranked by net change in dollars,
descending, ties broken by source name ascending.

Sources in only one file are listed one-sided: ENTERED for sources
only in file B and EXITED for sources only in file A, each with
that file's gross, fees and net. They get no change figures and
are never zero-filled.

The header names, if any exist, the source(s) whose gross ROSE
while its net FELL. If none, the header says so.

Totals: a totals row for the both-files sources, plus a grand
total per file over all of that file's sources.

Negative gross or fee values are accepted: chargebacks and refunds
exist, and a negative fee raises the net for that row.

Malformed rows are excluded and listed as findings by line number
per file, never silently dropped. All money math is Decimal,
quantized to cents with ROUND_HALF_UP on load. The CSV parsing
functions below (parse_month, month_label, money, percent_text,
fee_percent, parse_amount, load_gigs) are copied verbatim from
GigLedger (batch48/gig-ledger/gig_ledger.py).
"""

import argparse
import csv
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
TENTH = Decimal("0.1")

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
    if value < 0:
        return "-$" + format(-value, ",.2f")
    return "$" + format(value, ",.2f")

def percent_text(value):
    if value is None:
        return "n/a"
    return format(value, ".1f") + "%"

def fee_percent(fees, gross):
    """Fee percent with 1 decimal place, or None when gross is 0."""
    if gross == 0:
        return None
    return (fees / gross * Decimal("100")).quantize(
        TENTH, rounding=ROUND_HALF_UP
    )

def parse_amount(text, label, lineno, findings):
    """Parse one money field, or record a finding and return None."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        findings.append(
            (lineno, "malformed row excluded: bad %s: %s" % (label, text))
        )
        return None
    if not value.is_finite():
        findings.append(
            (lineno, "malformed row excluded: bad %s: %s" % (label, text))
        )
        return None
    return value.quantize(CENT, rounding=ROUND_HALF_UP)

def load_gigs(path):
    """Return (rows, findings).

    rows is a list of dicts with key (year, month), source, gross,
    fee and line. findings is a list of (line, text) for malformed
    rows, in line order; each finding row is excluded.
    Raise ValueError with a one-line message on a header problem.
    """
    rows = []
    findings = []
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("empty file, no header row")
        header = [h.strip().lower() for h in header]
        missing = [
            c for c in ("date", "source", "gross", "fee") if c not in header
        ]
        if missing:
            raise ValueError(
                "missing header column(s): " + ", ".join(missing)
            )
        date_idx = header.index("date")
        source_idx = header.index("source")
        gross_idx = header.index("gross")
        fee_idx = header.index("fee")
        needed = max(date_idx, source_idx, gross_idx, fee_idx) + 1
        for lineno, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                findings.append((lineno, "malformed row excluded: empty row"))
                continue
            if len(row) < needed:
                findings.append(
                    (lineno, "malformed row excluded: missing fields")
                )
                continue
            date_text = row[date_idx].strip()
            source = row[source_idx].strip()
            gross_text = row[gross_idx].strip()
            fee_text = row[fee_idx].strip()
            if not date_text or not source or not gross_text or not fee_text:
                findings.append(
                    (
                        lineno,
                        "malformed row excluded: missing date, source, "
                        "gross or fee",
                    )
                )
                continue
            try:
                key = parse_month(date_text)
            except ValueError:
                findings.append(
                    (lineno, "malformed row excluded: bad date: " + date_text)
                )
                continue
            gross = parse_amount(gross_text, "gross", lineno, findings)
            if gross is None:
                continue
            fee = parse_amount(fee_text, "fee", lineno, findings)
            if fee is None:
                continue
            rows.append(
                {
                    "key": key,
                    "source": source,
                    "gross": gross,
                    "fee": fee,
                    "line": lineno,
                }
            )
    return rows, findings

def aggregate(rows):
    """Return {source: {source, gross, fee, net}} totals for one file."""
    by_source = {}
    for row in rows:
        entry = by_source.setdefault(
            row["source"],
            {"source": row["source"], "gross": Decimal("0.00"),
             "fee": Decimal("0.00")},
        )
        entry["gross"] += row["gross"]
        entry["fee"] += row["fee"]
    for entry in by_source.values():
        entry["net"] = entry["gross"] - entry["fee"]
    return by_source


def net_change_percent(net_a, net_b):
    """Net change percent with 1 decimal place, or None.

    None when the A net is zero or negative: a percent on a
    non-positive base is not meaningful and is never headlined.
    """
    if net_a <= 0:
        return None
    return ((net_b - net_a) / net_a * Decimal("100")).quantize(
        TENTH, rounding=ROUND_HALF_UP
    )


def signed_money(value):
    if value < 0:
        return money(value)
    return "+" + money(value)


def signed_percent_text(value):
    if value is None:
        return "n/a"
    return format(value, "+.1f") + "%"


def compute_pair(totals_a, totals_b, small_base):
    """Align two per-source total maps and compute the comparison."""
    compared = []
    entered = []
    exited = []
    for source in sorted(set(totals_a) | set(totals_b)):
        in_a = source in totals_a
        in_b = source in totals_b
        if in_a and in_b:
            a = totals_a[source]
            b = totals_b[source]
            change = b["net"] - a["net"]
            percent = net_change_percent(a["net"], b["net"])
            flags = []
            if percent is None:
                flags.append("A net not positive, percent n/a")
            elif a["net"] < small_base:
                flags.append(
                    "small base: A net below " + money(small_base)
                )
            compared.append(
                {
                    "source": source,
                    "a_gross": a["gross"],
                    "a_fee": a["fee"],
                    "a_net": a["net"],
                    "b_gross": b["gross"],
                    "b_fee": b["fee"],
                    "b_net": b["net"],
                    "change": change,
                    "percent": percent,
                    "flags": flags,
                }
            )
        elif in_b:
            entered.append(dict(totals_b[source]))
        else:
            exited.append(dict(totals_a[source]))
    compared.sort(key=lambda e: (-e["change"], e["source"]))
    entered.sort(key=lambda e: (-e["net"], e["source"]))
    exited.sort(key=lambda e: (-e["net"], e["source"]))
    gross_up_net_down = [
        e for e in compared
        if e["b_gross"] > e["a_gross"] and e["b_net"] < e["a_net"]
    ]
    both_a_gross = sum(
        (e["a_gross"] for e in compared), Decimal("0.00")
    )
    both_a_fee = sum((e["a_fee"] for e in compared), Decimal("0.00"))
    both_a_net = sum((e["a_net"] for e in compared), Decimal("0.00"))
    both_b_gross = sum(
        (e["b_gross"] for e in compared), Decimal("0.00")
    )
    both_b_fee = sum((e["b_fee"] for e in compared), Decimal("0.00"))
    both_b_net = sum((e["b_net"] for e in compared), Decimal("0.00"))
    grand_a_gross = sum(
        (e["gross"] for e in totals_a.values()), Decimal("0.00")
    )
    grand_a_fee = sum(
        (e["fee"] for e in totals_a.values()), Decimal("0.00")
    )
    grand_b_gross = sum(
        (e["gross"] for e in totals_b.values()), Decimal("0.00")
    )
    grand_b_fee = sum(
        (e["fee"] for e in totals_b.values()), Decimal("0.00")
    )
    return {
        "compared": compared,
        "entered": entered,
        "exited": exited,
        "gross_up_net_down": gross_up_net_down,
        "both": {
            "a_gross": both_a_gross,
            "a_fee": both_a_fee,
            "a_net": both_a_net,
            "b_gross": both_b_gross,
            "b_fee": both_b_fee,
            "b_net": both_b_net,
            "change": both_b_net - both_a_net,
        },
        "grand_a": {
            "gross": grand_a_gross,
            "fee": grand_a_fee,
            "net": grand_a_gross - grand_a_fee,
        },
        "grand_b": {
            "gross": grand_b_gross,
            "fee": grand_b_fee,
            "net": grand_b_gross - grand_b_fee,
        },
    }


def build_report(path_a, path_b, label_a, label_b, count_a, count_b,
                 result, small_base, findings_a, findings_b):
    lines = []
    lines.append("GigPair Report")
    lines.append("==============")
    lines.append(
        "Input form: python3 gig_pair.py FILE_A FILE_B "
        "--label-a LABEL_A --label-b LABEL_B"
    )
    lines.append("File A (%s): %s" % (label_a, path_a))
    lines.append("File B (%s): %s" % (label_b, path_b))
    lines.append(
        "Valid rows: %d in %s, %d in %s"
        % (count_a, label_a, count_b, label_b)
    )
    lines.append(
        "Small-base threshold: %s (a computed percent is flagged "
        "when the %s net is below this)" % (money(small_base), label_a)
    )
    up_down = result["gross_up_net_down"]
    if up_down:
        lines.append(
            "Gross rose but net fell: "
            + ", ".join(e["source"] for e in up_down)
        )
    else:
        lines.append(
            "Gross rose but net fell: none (no source in both files "
            "grew gross while its net fell)"
        )
    lines.append("")
    lines.append(
        "Sources in both files, ranked by net change in dollars "
        "(descending, ties: source name ascending):"
    )
    lines.append(
        "%-18s %11s %11s %11s %11s %11s %11s %11s %9s  %s"
        % (
            "Source",
            label_a + " Gross",
            label_a + " Fees",
            label_a + " Net",
            label_b + " Gross",
            label_b + " Fees",
            label_b + " Net",
            "Net Change",
            "Change %",
            "Flags",
        )
    )
    if result["compared"]:
        for entry in result["compared"]:
            lines.append(
                "%-18s %11s %11s %11s %11s %11s %11s %11s %9s  %s"
                % (
                    entry["source"],
                    money(entry["a_gross"]),
                    money(entry["a_fee"]),
                    money(entry["a_net"]),
                    money(entry["b_gross"]),
                    money(entry["b_fee"]),
                    money(entry["b_net"]),
                    signed_money(entry["change"]),
                    signed_percent_text(entry["percent"]),
                    "; ".join(entry["flags"]),
                )
            )
    else:
        lines.append("  none")
    both = result["both"]
    lines.append(
        "%-18s %11s %11s %11s %11s %11s %11s %11s"
        % (
            "TOTAL (both)",
            money(both["a_gross"]),
            money(both["a_fee"]),
            money(both["a_net"]),
            money(both["b_gross"]),
            money(both["b_fee"]),
            money(both["b_net"]),
            signed_money(both["change"]),
        )
    )
    lines.append("")
    lines.append(
        "ENTERED (only in %s):" % label_b
    )
    lines.append(
        "%-18s %11s %11s %11s" % ("Source", "Gross", "Fees", "Net")
    )
    if result["entered"]:
        for entry in result["entered"]:
            lines.append(
                "%-18s %11s %11s %11s"
                % (
                    entry["source"],
                    money(entry["gross"]),
                    money(entry["fee"]),
                    money(entry["net"]),
                )
            )
    else:
        lines.append("  none")
    lines.append("")
    lines.append("EXITED (only in %s):" % label_a)
    lines.append(
        "%-18s %11s %11s %11s" % ("Source", "Gross", "Fees", "Net")
    )
    if result["exited"]:
        for entry in result["exited"]:
            lines.append(
                "%-18s %11s %11s %11s"
                % (
                    entry["source"],
                    money(entry["gross"]),
                    money(entry["fee"]),
                    money(entry["net"]),
                )
            )
    else:
        lines.append("  none")
    lines.append("")
    lines.append("Grand totals (all sources in each file):")
    grand_a = result["grand_a"]
    grand_b = result["grand_b"]
    lines.append(
        "  %s: gross %s, fees %s, net %s"
        % (
            label_a,
            money(grand_a["gross"]),
            money(grand_a["fee"]),
            money(grand_a["net"]),
        )
    )
    lines.append(
        "  %s: gross %s, fees %s, net %s"
        % (
            label_b,
            money(grand_b["gross"]),
            money(grand_b["fee"]),
            money(grand_b["net"]),
        )
    )
    total_findings = len(findings_a) + len(findings_b)
    if total_findings:
        lines.append("")
        lines.append("Findings: %d" % total_findings)
        for lineno, text in findings_a:
            lines.append(
                "  %s line %d: %s" % (label_a, lineno, text)
            )
        for lineno, text in findings_b:
            lines.append(
                "  %s line %d: %s" % (label_b, lineno, text)
            )
    return "\n".join(lines) + "\n"


def load_one(path):
    """Load one file, returning (rows, findings) or raising."""
    return load_gigs(path)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="GigPair: compare gig income between two files, "
        "aligned by source."
    )
    parser.add_argument(
        "file_a", help="first gigs CSV (header date,source,gross,fee)"
    )
    parser.add_argument(
        "file_b", help="second gigs CSV (header date,source,gross,fee)"
    )
    parser.add_argument(
        "--label-a", required=True,
        help="name for the first period, e.g. 2025",
    )
    parser.add_argument(
        "--label-b", required=True,
        help="name for the second period, e.g. 2026",
    )
    parser.add_argument(
        "--small-base", default="100.00",
        help="flag a computed percent when the A net is below this "
        "amount (default 100.00)",
    )
    parser.add_argument(
        "--out", default=None,
        help="write the report to this file instead of stdout",
    )
    args = parser.parse_args(argv)

    try:
        small_base = Decimal(args.small_base)
    except InvalidOperation:
        print(
            "error: bad --small-base value: " + args.small_base,
            file=sys.stderr,
        )
        return 2
    if not small_base.is_finite() or small_base < 0:
        print(
            "error: bad --small-base value: " + args.small_base,
            file=sys.stderr,
        )
        return 2
    small_base = small_base.quantize(CENT, rounding=ROUND_HALF_UP)

    loaded = []
    for path in (args.file_a, args.file_b):
        try:
            rows, findings = load_one(path)
        except FileNotFoundError:
            print("error: file not found: " + path, file=sys.stderr)
            return 2
        except OSError as exc:
            print(
                "error: cannot read %s: %s" % (path, exc),
                file=sys.stderr,
            )
            return 2
        except ValueError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        if not rows:
            print(
                "error: no valid rows found in " + path,
                file=sys.stderr,
            )
            return 2
        loaded.append((rows, findings))
    (rows_a, findings_a), (rows_b, findings_b) = loaded

    result = compute_pair(
        aggregate(rows_a), aggregate(rows_b), small_base
    )
    report = build_report(
        args.file_a, args.file_b, args.label_a, args.label_b,
        len(rows_a), len(rows_b), result, small_base,
        findings_a, findings_b,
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
