#!/usr/bin/env python3
"""ReceiptRoll: build a monthly expense roll from a folder of receipt files.

ReceiptRoll does NOT read the receipts themselves. It never opens image or
PDF contents and does no OCR. Every number in the report comes from two
inputs only: the receipt FILENAME, and an optional sidecar .txt file with
the same stem holding key=value lines.

Filename convention: date_vendor_amount.ext
  - The date is the first underscore-separated token.
  - The amount is the last underscore-separated token.
  - The vendor is everything in between (it may contain hyphens, and any
    extra underscores are kept as part of the vendor).
  - Dates accepted: YYYY-MM-DD or YYYYMMDD only. Anything else is
    unparseable.
  - Amounts: a plain decimal, with an optional leading $ and commas
    stripped if present.

Sidecar: a .txt file with the same stem as the receipt (for example
2026-01-15_home-depot_84.20.txt next to 2026-01-15_home-depot_84.20.jpg),
with key=value lines. Recognized keys: date, vendor, amount, category.
A sidecar value wins over the filename on any field it provides, and a
sidecar can rescue a file whose filename is unparseable.

Category: from the sidecar category= line if present, else the vendor
itself. Totals are kept per vendor and per category.

A file with no readable date, vendor, or amount lands in the UNPARSED
section with the reason and is never included in any total. Nothing is
guessed.

Recognized receipt extensions: jpg, jpeg, png, pdf, heic, webp
(case-insensitive). Other files are ignored, except sidecar .txt files,
which are never counted as receipts themselves.

Usage: python3 receipt_roll.py FOLDER [--recursive]
"""

import argparse
import re
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

RECEIPT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf", ".heic", ".webp"}
CENT = Decimal("0.01")
ZERO = Decimal("0")


def parse_date_token(token):
    """Return a date for YYYY-MM-DD or YYYYMMDD, else None."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", token):
        fmt = "%Y-%m-%d"
    elif re.fullmatch(r"\d{8}", token):
        fmt = "%Y%m%d"
    else:
        return None
    try:
        return datetime.strptime(token, fmt).date()
    except ValueError:
        return None


def parse_amount_token(token):
    """Return a Decimal for a plain decimal token (optional leading $,
    commas stripped), else None."""
    text = token.strip()
    if text.startswith("$"):
        text = text[1:]
    text = text.replace(",", "")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    return value


def read_sidecar(path):
    """Read key=value lines from a sidecar .txt file. Returns a dict of
    the recognized keys it provides (date, vendor, amount, category)."""
    fields = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return fields
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().lower()
        value = value.strip()
        if key in ("date", "vendor", "amount", "category") and value:
            fields[key] = value
    return fields


def parse_filename(stem):
    """Split a filename stem into (date_token, vendor, amount_token).
    The date is the first underscore-separated token, the amount is the
    last, and the vendor is everything in between. A stem with a single
    token provides none of the three."""
    tokens = stem.split("_")
    if len(tokens) < 2:
        return None, None, None
    date_token = tokens[0]
    amount_token = tokens[-1]
    vendor = "_".join(tokens[1:-1]) if len(tokens) >= 3 else None
    if vendor is not None and not vendor.strip():
        vendor = None
    return date_token, vendor, amount_token


def extract_record(path):
    """Extract (record, reasons) for one receipt file. record is a dict
    with date, vendor, amount, category when every required field was
    readable; otherwise record is None and reasons lists why."""
    sidecar_path = path.parent / (path.stem + ".txt")
    has_sidecar = sidecar_path.is_file()
    sidecar = read_sidecar(sidecar_path) if has_sidecar else {}
    date_token, file_vendor, amount_token = parse_filename(path.stem)

    reasons = []

    # Date: sidecar wins when it provides one.
    date_value = None
    if "date" in sidecar:
        date_value = parse_date_token(sidecar["date"])
        if date_value is None:
            reasons.append(
                "sidecar date '%s' is not a valid date "
                "(expected YYYY-MM-DD or YYYYMMDD)" % sidecar["date"]
            )
    elif date_token is not None:
        date_value = parse_date_token(date_token)
        if date_value is None:
            reasons.append(
                "date token '%s' is not a valid date "
                "(expected YYYY-MM-DD or YYYYMMDD)" % date_token
            )
    elif has_sidecar:
        reasons.append("no date in filename or sidecar")
    else:
        reasons.append("no date in filename and no sidecar")

    # Amount: sidecar wins when it provides one.
    amount_value = None
    if "amount" in sidecar:
        amount_value = parse_amount_token(sidecar["amount"])
        if amount_value is None:
            reasons.append("sidecar amount '%s' is not a number" % sidecar["amount"])
    elif amount_token is not None:
        amount_value = parse_amount_token(amount_token)
        if amount_value is None:
            reasons.append("amount token '%s' is not a number" % amount_token)
    elif has_sidecar:
        reasons.append("no amount in filename or sidecar")
    else:
        reasons.append("no amount in filename and no sidecar")

    # Vendor: sidecar wins when it provides one.
    vendor_value = None
    if "vendor" in sidecar:
        vendor_value = sidecar["vendor"]
    elif file_vendor is not None:
        vendor_value = file_vendor
    elif has_sidecar:
        reasons.append("no vendor in filename or sidecar")
    else:
        reasons.append("no vendor in filename and no sidecar")

    if reasons:
        return None, reasons

    category = sidecar.get("category", vendor_value)
    record = {
        "date": date_value,
        "vendor": vendor_value,
        "amount": amount_value,
        "category": category,
    }
    return record, []


def scan(folder, recursive):
    """Return (records, unparsed) where unparsed is a list of
    (display_name, reasons)."""
    if recursive:
        candidates = sorted(p for p in folder.rglob("*") if p.is_file())
    else:
        candidates = sorted(p for p in folder.iterdir() if p.is_file())

    records = []
    unparsed = []
    for path in candidates:
        if path.suffix.lower() not in RECEIPT_EXTENSIONS:
            continue
        record, reasons = extract_record(path)
        if record is None:
            try:
                display = str(path.relative_to(folder))
            except ValueError:
                display = path.name
            unparsed.append((display, reasons))
        else:
            records.append(record)
    return records, unparsed


def money(value):
    return "$" + format(value.quantize(CENT), ",.2f")


def build_report(folder, recursive, records, unparsed):
    monthly = {}
    by_vendor = {}
    by_category = {}
    grand = ZERO
    for record in records:
        month = record["date"].strftime("%Y-%m")
        monthly[month] = monthly.get(month, ZERO) + record["amount"]
        by_vendor[record["vendor"]] = by_vendor.get(record["vendor"], ZERO) + record["amount"]
        by_category[record["category"]] = (
            by_category.get(record["category"], ZERO) + record["amount"]
        )
        grand += record["amount"]

    lines = []
    lines.append("ReceiptRoll Report")
    lines.append("Folder: %s" % folder)
    lines.append(
        "Note: ReceiptRoll does not read receipt contents. It never opens "
        "image or PDF files and does no OCR; every total below comes from "
        "filenames and optional sidecar .txt files only."
    )
    lines.append("")
    lines.append("Extraction rules:")
    lines.append(
        "  - Receipt files: extensions .jpg, .jpeg, .png, .pdf, .heic, .webp "
        "(case-insensitive). Other files are ignored; .txt files are "
        "sidecars and are never counted as receipts."
    )
    lines.append(
        "  - Filename format: date_vendor_amount.ext. The date is the first "
        "underscore-separated token, the amount is the last token, and the "
        "vendor is everything in between (vendors may contain hyphens)."
    )
    lines.append(
        "  - Dates accepted: YYYY-MM-DD or YYYYMMDD only. Anything else is "
        "unparseable."
    )
    lines.append(
        "  - Amounts: a plain decimal, with an optional leading $ and "
        "commas stripped if present."
    )
    lines.append(
        "  - Sidecar: a .txt file with the same stem as the receipt, holding "
        "key=value lines (date, vendor, amount, category). A sidecar value "
        "wins over the filename on any field it provides, and a sidecar can "
        "rescue a file whose filename is unparseable."
    )
    lines.append(
        "  - Category: from the sidecar category= line if present, else the "
        "vendor itself."
    )
    lines.append(
        "  - A file with no readable date, vendor, or amount is listed under "
        "UNPARSED with the reason and is never included in any total. "
        "Nothing is guessed."
    )
    lines.append("")

    lines.append("Monthly totals:")
    if monthly:
        for month in sorted(monthly):
            lines.append("  %s: %s" % (month, money(monthly[month])))
    else:
        lines.append("  none")
    lines.append("")

    lines.append("Vendor totals:")
    if by_vendor:
        for vendor in sorted(by_vendor):
            lines.append("  %s: %s" % (vendor, money(by_vendor[vendor])))
    else:
        lines.append("  none")
    lines.append("")

    lines.append("Category totals:")
    if by_category:
        for category in sorted(by_category):
            lines.append("  %s: %s" % (category, money(by_category[category])))
    else:
        lines.append("  none")
    lines.append("")

    lines.append("Grand total: %s" % money(grand))
    lines.append("")
    lines.append("Receipts counted: %d" % len(records))
    lines.append("UNPARSED files: %d" % len(unparsed))
    lines.append("")
    lines.append("UNPARSED (excluded from all totals):")
    if unparsed:
        for name, reasons in unparsed:
            lines.append("  %s: %s" % (name, "; ".join(reasons)))
    else:
        lines.append("  none")

    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a monthly expense roll from receipt filenames "
        "and sidecar .txt files. Receipt contents are never read."
    )
    parser.add_argument("folder", help="folder of receipt files to scan")
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="also scan subfolders (default: top folder only)",
    )
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.is_dir():
        print("error: '%s' is not a folder" % args.folder, file=sys.stderr)
        return 2

    records, unparsed = scan(folder, args.recursive)
    sys.stdout.write(build_report(folder, args.recursive, records, unparsed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
