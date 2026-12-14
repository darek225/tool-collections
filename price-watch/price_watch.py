#!/usr/bin/env python3
"""PriceWatch Local: a manual supply-price log tool.

Works only from a CSV log the user keeps themselves.
No scraping, no network access.
Money is handled with decimal.Decimal throughout, never float.
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

HEADER = ["date", "item", "store", "price", "unit"]


class LogError(Exception):
    """A clean, user-facing error (no traceback)."""


def parse_date(text, where="date"):
    text = (text or "").strip()
    # Strict YYYY-MM-DD shape check, then real calendar validation.
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        raise LogError(f"Error: {where}: invalid date '{text}' (expected YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise LogError(f"Error: {where}: invalid date '{text}' (expected YYYY-MM-DD)")


def parse_price(text, where="price"):
    text = (text or "").strip()
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        raise LogError(f"Error: {where}: invalid price '{text}'")
    if not value.is_finite():
        raise LogError(f"Error: {where}: invalid price '{text}'")
    if value < 0:
        raise LogError(f"Error: {where}: price must not be negative ('{text}')")
    return value


def fmt_money(value):
    """Format a Decimal as dollars with two decimal places."""
    return f"${value.quantize(Decimal('0.01'))}"


def fmt_change(value):
    sign = "+" if value >= 0 else "-"
    return f"{sign}${abs(value).quantize(Decimal('0.01'))}"


def load_log(path):
    """Return a list of row dicts. Raise LogError on any malformed row."""
    p = Path(path)
    if not p.exists():
        raise LogError(f"Error: log file not found: {path}")
    rows = []
    with p.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise LogError("Error: line 1: log file is empty (missing header)")
        if [h.strip() for h in header] != HEADER:
            raise LogError(
                "Error: line 1: header must be 'date,item,store,price,unit'"
            )
        for lineno, fields in enumerate(reader, start=2):
            if not fields or all(not f.strip() for f in fields):
                continue
            if len(fields) != 5:
                raise LogError(
                    f"Error: line {lineno}: expected 5 fields, got {len(fields)}"
                )
            raw_date, item, store, raw_price, unit = fields
            try:
                parsed_date = parse_date(raw_date, where=f"line {lineno}")
            except LogError:
                raise
            try:
                parsed_price = parse_price(raw_price, where=f"line {lineno}")
            except LogError:
                raise
            if not item.strip():
                raise LogError(f"Error: line {lineno}: item must not be empty")
            if not store.strip():
                raise LogError(f"Error: line {lineno}: store must not be empty")
            rows.append(
                {
                    "date": parsed_date,
                    "date_text": raw_date.strip(),
                    "item": item.strip(),
                    "store": store.strip(),
                    "price": parsed_price,
                    "unit": unit.strip(),
                }
            )
    return rows


def cmd_add(args):
    # Validate before touching the file.
    parsed_date = parse_date(args.date)
    parsed_price = parse_price(args.price)
    if not args.item.strip():
        raise LogError("Error: item must not be empty")
    if not args.store.strip():
        raise LogError("Error: store must not be empty")
    unit = (args.unit or "").strip()

    p = Path(args.file)
    needs_header = True
    if p.exists() and p.stat().st_size > 0:
        needs_header = False
        # Validate the existing header so we do not append to a bad file.
        with p.open(newline="", encoding="utf-8") as fh:
            first = fh.readline().strip()
            if first != ",".join(HEADER):
                raise LogError(
                    "Error: line 1: existing file header must be "
                    "'date,item,store,price,unit'"
                )
    with p.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        if needs_header:
            writer.writerow(HEADER)
        writer.writerow(
            [
                parsed_date.isoformat(),
                args.item.strip(),
                args.store.strip(),
                str(parsed_price),
                unit,
            ]
        )
    print(
        f"Added: {parsed_date.isoformat()}, {args.item.strip()}, "
        f"{args.store.strip()}, {fmt_money(parsed_price)}"
        + (f" per {unit}" if unit else "")
    )
    return 0


def build_report(rows, item_filter=None):
    lines = []
    lines.append("PriceWatch Local Report")
    lines.append(
        "Source: your own manually kept price log only. "
        "No scraping, no network."
    )
    lines.append("")

    items = sorted({r["item"] for r in rows})
    if item_filter:
        items = [i for i in items if i == item_filter]
        if not items:
            lines.append(f"No entries found for item: {item_filter}")
            return "\n".join(lines) + "\n"

    for idx, item in enumerate(items):
        if idx:
            lines.append("")
        item_rows = [r for r in rows if r["item"] == item]
        lines.append(f"Item: {item}")

        units = sorted({r["unit"] for r in item_rows})
        lines.append(
            "Unit comparison: prices are only compared within the same unit. "
            "No conversion between different units."
        )
        if len(units) > 1:
            shown = ", ".join(u if u else "(no unit)" for u in units)
            lines.append(
                f"Note: units differ for this item ({shown}); "
                "cheapest is reported per unit below."
            )

        # Latest price per store: most recent date per store.
        # If a store has two rows on the same latest date, the later row
        # in the file wins.
        latest = {}
        for r in item_rows:
            cur = latest.get(r["store"])
            if cur is None or r["date"] >= cur["date"]:
                latest[r["store"]] = r

        lines.append("Latest price per store:")
        for store in sorted(latest):
            r = latest[store]
            unit_part = f" per {r['unit']}" if r["unit"] else ""
            lines.append(
                f"  {store}: {fmt_money(r['price'])}{unit_part} "
                f"on {r['date_text']}"
            )

        # Cheapest store, grouped by unit (implemented approach).
        lines.append("Cheapest store by unit:")
        by_unit = defaultdict(list)
        for r in latest.values():
            by_unit[r["unit"]].append(r)
        for unit in sorted(by_unit):
            candidates = sorted(
                by_unit[unit], key=lambda r: (r["price"], r["store"])
            )
            best = candidates[0]
            unit_part = f" per {unit}" if unit else ""
            unit_label = unit if unit else "(no unit)"
            lines.append(
                f"  unit '{unit_label}': {best['store']} at "
                f"{fmt_money(best['price'])}{unit_part} on {best['date_text']}"
            )

        # Price-change history per item+store, chronological.
        lines.append("Price-change history:")
        by_store = defaultdict(list)
        for r in item_rows:
            by_store[r["store"]].append(r)
        for store in sorted(by_store):
            lines.append(f"  {store}:")
            history = sorted(by_store[store], key=lambda r: r["date"])
            prev = None
            for r in history:
                if prev is None:
                    lines.append(
                        f"    {r['date_text']}: {fmt_money(r['price'])} "
                        "(first entry)"
                    )
                else:
                    change = r["price"] - prev["price"]
                    if change > 0:
                        flag = "UP INCREASE"
                    elif change < 0:
                        flag = "DOWN"
                    else:
                        flag = "UNCHANGED"
                    lines.append(
                        f"    {r['date_text']}: {fmt_money(r['price'])} "
                        f"(change {fmt_change(change)}) {flag}"
                    )
                prev = r
    return "\n".join(lines) + "\n"


def cmd_report(args):
    rows = load_log(args.file)
    sys.stdout.write(build_report(rows, item_filter=args.item))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="price_watch.py",
        description=(
            "PriceWatch Local: track supply prices from a log you keep "
            "yourself. No scraping, no network."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="Append one price entry to the log")
    p_add.add_argument("--file", required=True, help="Path to the CSV log")
    p_add.add_argument("--date", required=True, help="Date, YYYY-MM-DD")
    p_add.add_argument("--item", required=True, help="Item name")
    p_add.add_argument("--store", required=True, help="Store name")
    p_add.add_argument("--price", required=True, help="Price in dollars, e.g. 12.34")
    p_add.add_argument("--unit", default="", help="Unit, e.g. each, lb, bag, gal")
    p_add.set_defaults(func=cmd_add)

    p_rep = sub.add_parser("report", help="Print a report from the log")
    p_rep.add_argument("--file", required=True, help="Path to the CSV log")
    p_rep.add_argument("--item", default=None, help="Only report this item")
    p_rep.set_defaults(func=cmd_report)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except LogError as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
