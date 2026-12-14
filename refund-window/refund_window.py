#!/usr/bin/env python3
"""RefundWindow: list which purchases are still inside their return window.

Reads a CSV of purchases (item, purchase_date, price, window_days) and a
"today" date, and reports which items are still returnable (OPEN) and which
have missed their window (CLOSED). All money is decimal.Decimal.

An item is OPEN when days_left >= 0, where
    close_date = purchase_date + window_days days
    days_left  = (close_date - today).days
So an item closing today has 0 days left and is OPEN.
"""

import argparse
import csv
import re
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PRICE_RE = re.compile(r"^\d+(\.\d+)?$")
WINDOW_RE = re.compile(r"^\d+$")
CENT = Decimal("0.01")
EXPECTED_HEADER = ["item", "purchase_date", "price", "window_days"]


class ToolError(Exception):
    """An error to report as one 'error:' line on stderr, exit code 2."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ToolError(message)


def parse_date(text, what):
    if not DATE_RE.match(text):
        raise ToolError("%s must be YYYY-MM-DD, got %r" % (what, text))
    try:
        return date(int(text[0:4]), int(text[5:7]), int(text[8:10]))
    except ValueError:
        raise ToolError("%s is not a real date: %r" % (what, text))


def parse_args(argv):
    parser = Parser(prog="refund_window.py",
                    description="Report which purchases are still returnable.")
    parser.add_argument("csv_file", help="purchases CSV file")
    parser.add_argument("--today", default=None,
                        help="today's date, YYYY-MM-DD (default: current date)")
    parser.add_argument("--default-window", default=None,
                        help="window in days for rows with a blank window_days")
    args = parser.parse_args(argv)

    if args.today is None:
        today = date.today()
    else:
        today = parse_date(args.today.strip(), "--today")

    default_window = None
    if args.default_window is not None:
        text = args.default_window.strip()
        if not WINDOW_RE.match(text):
            raise ToolError("--default-window must be a non-negative whole "
                            "number of days, got %r" % args.default_window)
        default_window = int(text)
    return args.csv_file, today, default_window


def load_purchases(path, default_window):
    try:
        handle = open(path, newline="", encoding="utf-8")
    except OSError as exc:
        raise ToolError("cannot open %s: %s" % (path, exc.strerror or exc))
    items = []
    with handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise ToolError("line 1: file is empty, header row required")
        if [cell.strip() for cell in header] != EXPECTED_HEADER:
            raise ToolError("line 1: header must be "
                            "item,purchase_date,price,window_days")
        for row in reader:
            line = reader.line_num
            if not row or all(cell.strip() == "" for cell in row):
                continue
            if len(row) != 4:
                raise ToolError("line %d: expected 4 columns, got %d"
                                % (line, len(row)))
            item, date_text, price_text, window_text = (
                cell.strip() for cell in row)
            if item == "":
                raise ToolError("line %d: item is blank" % line)
            try:
                purchase_date = parse_date(date_text, "purchase_date")
            except ToolError as exc:
                raise ToolError("line %d: %s" % (line, exc))
            if not PRICE_RE.match(price_text):
                raise ToolError("line %d: bad price %r" % (line, price_text))
            try:
                price = Decimal(price_text)
            except InvalidOperation:
                raise ToolError("line %d: bad price %r" % (line, price_text))
            if window_text == "":
                if default_window is None:
                    raise ToolError("line %d: window_days is blank and no "
                                    "--default-window was given" % line)
                window_days = default_window
            else:
                if not WINDOW_RE.match(window_text):
                    raise ToolError("line %d: window_days must be a "
                                    "non-negative whole number, got %r"
                                    % (line, window_text))
                window_days = int(window_text)
            items.append({
                "item": item,
                "purchase_date": purchase_date,
                "price": price,
                "close_date": purchase_date + timedelta(days=window_days),
            })
    return items


def money(value):
    return "$%s" % value.quantize(CENT)


def build_report(csv_label, today, default_window, items):
    open_items = []
    closed_items = []
    for entry in items:
        days_left = (entry["close_date"] - today).days
        entry = dict(entry, days_left=days_left)
        if days_left >= 0:
            open_items.append(entry)
        else:
            closed_items.append(entry)
    open_items.sort(key=lambda e: (e["days_left"], e["item"]))
    closed_items.sort(key=lambda e: (-e["close_date"].toordinal(), e["item"]))

    lines = []
    lines.append("RefundWindow report")
    lines.append("File: %s" % csv_label)
    lines.append("Today: %s" % today.isoformat())
    if default_window is not None:
        lines.append("Default window: %d days" % default_window)
    lines.append("An item closing today has 0 days left and is OPEN.")
    lines.append("Windows are the ones in the file, not the store's fine print.")
    lines.append("")
    lines.append("OPEN (still returnable):")
    if open_items:
        for entry in open_items:
            lines.append("%s: closes %s, %d days left, %s" % (
                entry["item"], entry["close_date"].isoformat(),
                entry["days_left"], money(entry["price"])))
    else:
        lines.append("(none)")
    total = sum((entry["price"] for entry in open_items), Decimal("0"))
    lines.append("TOTAL STILL RETURNABLE: %s" % money(total))
    lines.append("")
    lines.append("CLOSED:")
    if closed_items:
        for entry in closed_items:
            lines.append("%s: closed %s, %s" % (
                entry["item"], entry["close_date"].isoformat(),
                money(entry["price"])))
    else:
        lines.append("(none)")
    return "\n".join(lines) + "\n"


def main(argv):
    try:
        csv_file, today, default_window = parse_args(argv)
        items = load_purchases(csv_file, default_window)
    except ToolError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    sys.stdout.write(build_report(csv_file, today, default_window, items))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
