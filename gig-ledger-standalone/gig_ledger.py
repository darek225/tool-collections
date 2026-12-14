#!/usr/bin/env python3
"""GigLedger: total money in by gig source, net of platform fees.

Input CSV header: date,source,gross,fee. Dates are YYYY-MM-DD or
YYYY-MM. One row per gig payment.

For each source the report shows gross total, fee total, net total
(gross minus fee), and the fee percent (fee divided by gross times
100, 1 decimal place, ROUND_HALF_UP; printed as n/a when a source
gross total is 0). Sources are ranked by net descending, with ties
broken by source name ascending. Grand totals and an overall fee
percent are printed the same way.

Negative gross or fee values are accepted: chargebacks and refunds
exist, and a negative fee raises the net for that row.

Malformed rows are excluded and listed as findings by line number,
never silently dropped. All money math is Decimal, quantized to
cents with ROUND_HALF_UP on load.

A --template PLATFORM mode writes a ready-to-fill CSV template for
a common gig platform (header plus two example rows with the source
already filled in) so a new user does not have to guess the format.
--template list prints the platform keys. Template mode reads no
input file and changes nothing about the report path.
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


def compute(rows):
    """Return ranked per-source totals, grand totals and by-month totals."""
    by_source = {}
    by_month = {}
    for row in rows:
        entry = by_source.setdefault(
            row["source"],
            {"source": row["source"], "gross": Decimal("0.00"),
             "fee": Decimal("0.00")},
        )
        entry["gross"] += row["gross"]
        entry["fee"] += row["fee"]
        month = by_month.setdefault(
            row["key"],
            {"key": row["key"], "gross": Decimal("0.00"),
             "fee": Decimal("0.00")},
        )
        month["gross"] += row["gross"]
        month["fee"] += row["fee"]
    sources = []
    for entry in by_source.values():
        entry = dict(entry)
        entry["net"] = entry["gross"] - entry["fee"]
        entry["percent"] = fee_percent(entry["fee"], entry["gross"])
        sources.append(entry)
    sources.sort(key=lambda e: (-e["net"], e["source"]))
    months = []
    for key in sorted(by_month):
        entry = dict(by_month[key])
        entry["net"] = entry["gross"] - entry["fee"]
        months.append(entry)
    total_gross = sum((e["gross"] for e in sources), Decimal("0.00"))
    total_fee = sum((e["fee"] for e in sources), Decimal("0.00"))
    total_net = total_gross - total_fee
    highest_fee = None
    for entry in sources:
        if entry["percent"] is None:
            continue
        if highest_fee is None or entry["percent"] > highest_fee["percent"]:
            highest_fee = entry
    best_month = None
    for entry in months:
        if best_month is None or entry["net"] > best_month["net"]:
            best_month = entry
    keys = [row["key"] for row in rows]
    return {
        "sources": sources,
        "months": months,
        "total_gross": total_gross,
        "total_fee": total_fee,
        "total_net": total_net,
        "overall_percent": fee_percent(total_fee, total_gross),
        "highest_fee": highest_fee,
        "best_month": best_month,
        "first_month": min(keys),
        "last_month": max(keys),
        "count": len(rows),
    }


def build_report(source, rows, findings, result):
    lines = []
    lines.append("GigLedger Report")
    lines.append("================")
    lines.append("Gigs file: " + source)
    lines.append(
        "Date range: %s to %s"
        % (month_label(result["first_month"]), month_label(result["last_month"]))
    )
    lines.append("Valid rows: %d" % result["count"])
    highest = result["highest_fee"]
    if highest is None:
        lines.append("Highest fee percent: n/a")
    else:
        lines.append(
            "Highest fee percent: %s at %s"
            % (highest["source"], percent_text(highest["percent"]))
        )
    lines.append("")
    lines.append(
        "Total gross: %s" % money(result["total_gross"])
    )
    lines.append("Total fees: %s" % money(result["total_fee"]))
    lines.append("Total net: %s" % money(result["total_net"]))
    lines.append(
        "Overall fee percent: %s" % percent_text(result["overall_percent"])
    )
    lines.append("")
    lines.append("Sources ranked by net (ties: source name ascending):")
    lines.append(
        "%-20s %12s %12s %12s %10s"
        % ("Source", "Gross", "Fees", "Net", "Fee %")
    )
    for entry in result["sources"]:
        lines.append(
            "%-20s %12s %12s %12s %10s"
            % (
                entry["source"],
                money(entry["gross"]),
                money(entry["fee"]),
                money(entry["net"]),
                percent_text(entry["percent"]),
            )
        )
    lines.append("")
    lines.append("By month:")
    lines.append(
        "%-8s %12s %12s %12s" % ("Month", "Gross", "Fees", "Net")
    )
    for entry in result["months"]:
        lines.append(
            "%-8s %12s %12s %12s"
            % (
                month_label(entry["key"]),
                money(entry["gross"]),
                money(entry["fee"]),
                money(entry["net"]),
            )
        )
    lines.append("")
    best = result["best_month"]
    lines.append(
        "Best net month: %s at %s"
        % (month_label(best["key"]), money(best["net"]))
    )
    if findings:
        lines.append("")
        lines.append("Findings: %d" % len(findings))
        for lineno, text in findings:
            lines.append("  line %d: %s" % (lineno, text))
    return "\n".join(lines) + "\n"


TEMPLATES = {
    "uber": {
        "source": "Uber",
        "note": "From your Uber weekly earnings statement: gross is "
                "the total earnings for the period before Uber's "
                "service fee, fee is the service fee total shown on "
                "the same statement. One row per payout period works.",
        "rows": [("2026-01-05", "640.00", "160.00"),
                 ("2026-01-12", "585.50", "141.25")],
    },
    "lyft": {
        "source": "Lyft",
        "note": "From your Lyft earnings summary: gross is total "
                "earnings before Lyft's share, fee is the Lyft "
                "platform fee / service fee total shown there.",
        "rows": [("2026-01-05", "412.00", "103.00"),
                 ("2026-01-12", "388.25", "97.10")],
    },
    "doordash": {
        "source": "DoorDash",
        "note": "DoorDash pay is per delivery (base pay plus tips) "
                "and there is normally no platform fee deducted, so "
                "fee is usually 0.00. Gross is the payout total for "
                "the period from your earnings tab; use fee only for "
                "any amount actually deducted.",
        "rows": [("2026-01-05", "512.75", "0.00"),
                 ("2026-01-12", "467.20", "0.00")],
    },
    "instacart": {
        "source": "Instacart",
        "note": "Instacart pay is per batch (batch earnings plus "
                "tips) and there is normally no platform fee "
                "deducted, so fee is usually 0.00. Gross is the "
                "period total from your earnings screen; use fee "
                "only for any amount actually deducted.",
        "rows": [("2026-01-05", "356.40", "0.00"),
                 ("2026-01-12", "402.90", "0.00")],
    },
    "ubereats": {
        "source": "Uber Eats",
        "note": "From your Uber Eats earnings statement: gross is "
                "the total before the service fee, fee is the "
                "service fee total shown on the same statement.",
        "rows": [("2026-01-05", "298.60", "74.65"),
                 ("2026-01-12", "315.00", "78.75")],
    },
    "grubhub": {
        "source": "Grubhub",
        "note": "From your Grubhub earnings summary: gross is the "
                "period total before any deductions, fee is any "
                "amount deducted (0.00 when nothing was).",
        "rows": [("2026-01-05", "274.30", "0.00"),
                 ("2026-01-12", "289.15", "0.00")],
    },
    "amazon-flex": {
        "source": "Amazon Flex",
        "note": "Amazon Flex pays per block at the offered rate and "
                "there is normally no platform fee, so fee is "
                "usually 0.00. Gross is the block payment total for "
                "the period from your earnings screen.",
        "rows": [("2026-01-05", "432.00", "0.00"),
                 ("2026-01-12", "378.00", "0.00")],
    },
    "fiverr": {
        "source": "Fiverr",
        "note": "From your Fiverr earnings page: gross is the order "
                "total the buyer paid, fee is the service fee "
                "Fiverr deducted from it. One row per order, or one "
                "row per payout period with the totals.",
        "rows": [("2026-01-05", "250.00", "50.00"),
                 ("2026-01-12", "180.00", "36.00")],
    },
    "upwork": {
        "source": "Upwork",
        "note": "From your Upwork transaction history: gross is the "
                "amount billed to the client, fee is the freelancer "
                "service fee Upwork deducted on that transaction.",
        "rows": [("2026-01-05", "1200.00", "120.00"),
                 ("2026-01-12", "850.00", "85.00")],
    },
}


def template_csv(key):
    """The ready-to-fill CSV text for one platform key."""
    entry = TEMPLATES[key]
    lines = ["date,source,gross,fee"]
    for date_text, gross, fee in entry["rows"]:
        lines.append("%s,%s,%s,%s" % (date_text, entry["source"], gross, fee))
    return "\n".join(lines) + "\n"


def run_template(args):
    """Template mode. Returns an exit code."""
    if args.template == "list":
        for key in sorted(TEMPLATES):
            print("%s (%s)" % (key, TEMPLATES[key]["source"]))
        return 0
    key = args.template.strip().lower()
    if key not in TEMPLATES:
        print(
            "error: unknown template %r (want one of: %s, or list)"
            % (args.template, ", ".join(sorted(TEMPLATES))),
            file=sys.stderr,
        )
        return 2
    if args.input:
        print(
            "error: --template does not take an input file",
            file=sys.stderr,
        )
        return 2
    entry = TEMPLATES[key]
    text = template_csv(key)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as exc:
            print(
                "error: cannot write %s: %s" % (args.out, exc),
                file=sys.stderr,
            )
            return 2
        print("Wrote the %s template to %s" % (entry["source"], args.out))
    else:
        sys.stdout.write(text)
    print("note: %s" % entry["note"], file=sys.stderr)
    print(
        "note: the two rows in the template are examples with made-up "
        "amounts. Replace them with your real payouts, one row per "
        "payment, keeping the header exactly as written.",
        file=sys.stderr,
    )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="GigLedger: total gig income by source, net of fees."
    )
    parser.add_argument(
        "input", nargs="?", default=None,
        help="gigs CSV with header date,source,gross,fee",
    )
    parser.add_argument(
        "--out", default=None,
        help="write the report (or template) to this file instead of stdout",
    )
    parser.add_argument(
        "--template", default=None, metavar="PLATFORM",
        help="write a ready-to-fill CSV template for a gig platform "
             "(uber, lyft, doordash, instacart, ubereats, grubhub, "
             "amazon-flex, fiverr, upwork) instead of reporting; "
             "use --template list to see the keys",
    )
    args = parser.parse_args(argv)

    if args.template is not None:
        return run_template(args)
    if not args.input:
        parser.error("an input CSV is required unless --template is used")

    try:
        rows, findings = load_gigs(args.input)
    except FileNotFoundError:
        print("error: file not found: " + args.input, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.input, exc), file=sys.stderr)
        return 2
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    if not rows:
        print("error: no valid rows found", file=sys.stderr)
        return 2

    result = compute(rows)
    report = build_report(args.input, rows, findings, result)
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
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
