#!/usr/bin/env python3
"""PantryPar: build a shopping shortfall list from a pantry stock count.

Usage:
    python3 pantry_par.py stock.csv
    python3 pantry_par.py stock.csv -o report.txt

Input is a CSV with a header row. Required columns: item, on_hand, par, unit.
Optional columns: pack_size, category, unit_price, as_of.

Standard library only. All quantities are Decimal.
"""

import argparse
import csv
import sys
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP

REQUIRED_COLUMNS = ("item", "on_hand", "par", "unit")
CENT = Decimal("0.01")


def fmt_qty(value):
    """Format a Decimal quantity without trailing zeros: 12, 2.5, 0.5."""
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


def fmt_money(value):
    """Format a Decimal as dollars to the cent, rounding half up."""
    return "$" + format(value.quantize(CENT, rounding=ROUND_HALF_UP), "f")


def parse_decimal(text):
    """Return a Decimal from text, or None if the text is not numeric."""
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def order_quantity(need, pack_size):
    """Round a need up to whole packs when pack_size is given."""
    if pack_size is None:
        return need
    packs = (need / pack_size).to_integral_value(rounding=ROUND_CEILING)
    return packs * pack_size


def build_report(rows, source_name):
    """Build the report text from parsed rows.

    rows is a list of dicts with keys: item, on_hand, par, unit, pack_size,
    category, unit_price, as_of, line_no.
    Returns (report_text, stats_dict).
    """
    shortfall = []
    at_or_above = 0
    for row in rows:
        if row["on_hand"] < row["par"]:
            shortfall.append(row)
        else:
            at_or_above += 1

    # Count dates: distinct non-empty as_of values, in input order.
    dates = []
    for row in rows:
        if row["as_of"] and row["as_of"] not in dates:
            dates.append(row["as_of"])

    lines = []
    lines.append("PantryPar shortfall report")
    lines.append("Source: " + source_name)
    if dates:
        lines.append("Count date (as_of): " + ", ".join(dates))
    lines.append("")

    # Group shortfall items by category, groups in first-appearance order,
    # items in input order within a group.
    groups = {}
    group_order = []
    for row in shortfall:
        category = row["category"] or "Uncategorized"
        if category not in groups:
            groups[category] = []
            group_order.append(category)
        groups[category].append(row)

    total_cost = Decimal("0")
    any_price = False
    no_price_count = 0

    for category in group_order:
        lines.append("[" + category + "]")
        for row in groups[category]:
            need = row["par"] - row["on_hand"]
            order = order_quantity(need, row["pack_size"])
            unit = row["unit"]
            unit_part = (" " + unit) if unit else ""
            text = (
                f'{row["item"]}: par {fmt_qty(row["par"])}'
                f' - on hand {fmt_qty(row["on_hand"])}'
                f" = need {fmt_qty(need)}{unit_part}"
            )
            if row["pack_size"] is not None:
                text += f', packs of {fmt_qty(row["pack_size"])}'
            text += f", order {fmt_qty(order)}{unit_part}"
            if row["unit_price"] is not None:
                cost = order * row["unit_price"]
                total_cost += cost
                any_price = True
                text += f", est. cost {fmt_money(cost)}"
            else:
                no_price_count += 1
                text += ", est. cost -"
            lines.append(text)
        lines.append("")

    noun = "item" if len(shortfall) == 1 else "items"
    lines.append(f"{len(shortfall)} {noun} below par listed.")
    noun_above = "item" if at_or_above == 1 else "items"
    lines.append(f"{at_or_above} {noun_above} at or above par, not listed.")

    if any_price or no_price_count:
        if no_price_count:
            noun_np = "item" if no_price_count == 1 else "items"
            lines.append(
                f"Total estimated cost: {fmt_money(total_cost)} "
                f"({no_price_count} {noun_np} with no price, excluded from total)"
            )
        else:
            lines.append(f"Total estimated cost: {fmt_money(total_cost)}")

    return "\n".join(lines) + "\n", {
        "listed": len(shortfall),
        "at_or_above": at_or_above,
        "total_cost": total_cost,
        "no_price_count": no_price_count,
    }


def load_rows(path):
    """Read the CSV. Returns (rows, malformed_line_numbers).

    Raises ValueError with a plain message when the input is unusable.
    """
    try:
        handle = open(path, newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"cannot open input file: {exc}") from exc

    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("input file is empty or has no header row")
        fieldnames = [name.strip() if name else "" for name in reader.fieldnames]
        missing = [c for c in REQUIRED_COLUMNS if c not in fieldnames]
        if missing:
            raise ValueError(
                "input is missing required column(s): " + ", ".join(missing)
            )

        rows = []
        malformed = []
        # DictReader rows start at file line 2 (line 1 is the header).
        for line_no, raw in enumerate(reader, start=2):
            row = {}
            for key, value in raw.items():
                if key is None:
                    continue
                row[key.strip()] = value.strip() if isinstance(value, str) else value

            item = row.get("item") or ""
            on_hand = parse_decimal(row.get("on_hand"))
            par = parse_decimal(row.get("par"))
            if not item or on_hand is None or par is None:
                malformed.append(line_no)
                continue

            pack_size = None
            if row.get("pack_size"):
                pack_size = parse_decimal(row.get("pack_size"))
                if pack_size is None or pack_size <= 0:
                    malformed.append(line_no)
                    continue

            unit_price = None
            if row.get("unit_price"):
                unit_price = parse_decimal(row.get("unit_price"))
                if unit_price is None or unit_price < 0:
                    malformed.append(line_no)
                    continue

            rows.append(
                {
                    "item": item,
                    "on_hand": on_hand,
                    "par": par,
                    "unit": row.get("unit") or "",
                    "pack_size": pack_size,
                    "category": row.get("category") or "",
                    "unit_price": unit_price,
                    "as_of": row.get("as_of") or "",
                    "line_no": line_no,
                }
            )
    return rows, malformed


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Build a shopping shortfall list from a pantry stock count CSV."
    )
    parser.add_argument("input", help="stock list CSV file")
    parser.add_argument(
        "-o", "--output", help="write the report to this file instead of stdout"
    )
    args = parser.parse_args(argv)

    try:
        rows, malformed = load_rows(args.input)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not rows and malformed:
        print(
            "error: no usable rows in input (all rows malformed)",
            file=sys.stderr,
        )
        return 2

    report, _stats = build_report(rows, args.input)

    if malformed:
        line_list = ", ".join(str(n) for n in malformed)
        noun = "row" if len(malformed) == 1 else "rows"
        report += f"Malformed {noun}: {len(malformed)} (lines {line_list})\n"
    else:
        report += "Malformed rows: 0\n"

    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(report)
    else:
        sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
