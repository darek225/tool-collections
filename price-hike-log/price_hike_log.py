#!/usr/bin/env python3
"""PriceHikeLog: summarize price history CSV files.

Input CSV header: service,date,price
Dates are ISO YYYY-MM-DD. Prices are parsed as Decimal.
All money and percent math uses Decimal.
Rounding: money 2dp, percent 2dp, ROUND_HALF_UP.
"""

import argparse
import csv
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MONEY_Q = Decimal("0.01")
PERCENT_Q = Decimal("0.01")
DAYS_PER_YEAR = Decimal("365.25")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def quantize_money(value):
    result = value.quantize(MONEY_Q, rounding=ROUND_HALF_UP)
    if result == 0:
        result = abs(result)
    return result


def quantize_percent(value):
    result = value.quantize(PERCENT_Q, rounding=ROUND_HALF_UP)
    if result == 0:
        result = abs(result)
    return result


def format_money(value):
    q = quantize_money(value)
    if q < 0:
        return "-$" + format(abs(q), ".2f")
    return "$" + format(q, ".2f")


def format_signed_money(value):
    q = quantize_money(value)
    if q < 0:
        return "-$" + format(abs(q), ".2f")
    return "+$" + format(q, ".2f")


def format_signed_percent(value):
    if value is None:
        return "not applicable"
    q = quantize_percent(value)
    if q < 0:
        return "-" + format(abs(q), ".2f") + "%"
    return "+" + format(q, ".2f") + "%"


def percent_change(new_value, old_value):
    if old_value == 0:
        return None
    return (new_value - old_value) / old_value * Decimal("100")


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="price_hike_log.py",
        description="Summarize a price history CSV by service.",
    )
    parser.add_argument("input", help="Path to the price history CSV file.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    try:
        handle = open(args.input, "r", newline="", encoding="utf-8")
    except OSError:
        print("Error: cannot read file: " + args.input, file=sys.stderr)
        return 1

    services = {}
    malformed = []

    with handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            print("Error: no valid rows found in file: " + args.input, file=sys.stderr)
            return 1
        except (csv.Error, UnicodeDecodeError):
            print("Error: cannot read file: " + args.input, file=sys.stderr)
            return 1

        normalized_header = [field.strip().casefold() for field in header]
        if normalized_header != ["service", "date", "price"]:
            print(
                "Error: expected header service,date,price in file: " + args.input,
                file=sys.stderr,
            )
            return 1

        try:
            for row in reader:
                line_number = reader.line_num
                if not row or all(field.strip() == "" for field in row):
                    continue
                if len(row) != 3:
                    malformed.append((line_number, "wrong number of fields"))
                    continue
                raw_service, raw_date, raw_price = row
                service_trimmed = raw_service.strip()
                date_text = raw_date.strip()
                price_text = raw_price.strip()
                if service_trimmed == "" or date_text == "" or price_text == "":
                    malformed.append((line_number, "missing fields"))
                    continue
                if not DATE_RE.match(date_text):
                    malformed.append((line_number, "bad date"))
                    continue
                try:
                    parsed_date = date.fromisoformat(date_text)
                except ValueError:
                    malformed.append((line_number, "bad date"))
                    continue
                try:
                    price = Decimal(price_text)
                except InvalidOperation:
                    malformed.append((line_number, "bad price"))
                    continue
                if not price.is_finite():
                    malformed.append((line_number, "bad price"))
                    continue
                key = service_trimmed.casefold()
                entry = {
                    "date": parsed_date,
                    "price": price,
                    "line": line_number,
                    "display": service_trimmed,
                }
                if key not in services:
                    services[key] = []
                services[key].append(entry)
        except (csv.Error, UnicodeDecodeError):
            print("Error: cannot read file: " + args.input, file=sys.stderr)
            return 1

    if not services:
        print("Error: no valid rows found in file: " + args.input, file=sys.stderr)
        return 1

    # Build per-service summaries.
    summaries = []
    for key, entries in services.items():
        ordered = sorted(entries, key=lambda e: (e["date"], e["line"]))
        display = ordered[0]["display"]
        summary = {
            "key": key,
            "display": display,
            "entries": ordered,
            "has_history": len(ordered) >= 2,
        }
        if summary["has_history"]:
            first = ordered[0]
            latest = ordered[-1]
            summary["first"] = first
            summary["latest"] = latest
            summary["total_dollars"] = latest["price"] - first["price"]
            summary["total_percent"] = percent_change(latest["price"], first["price"])
            summary["span_days"] = (latest["date"] - first["date"]).days
            # Steps after the first, with jumps versus the previous step.
            steps = []
            for index in range(1, len(ordered)):
                prev = ordered[index - 1]
                current = ordered[index]
                dollars = current["price"] - prev["price"]
                percent = percent_change(current["price"], prev["price"])
                steps.append(
                    {
                        "entry": current,
                        "dollars": dollars,
                        "percent": percent,
                    }
                )
            summary["steps"] = steps
            # Largest single jump: greatest absolute percent change,
            # earliest step wins a tie.
            largest = None
            for step in steps:
                if step["percent"] is None:
                    continue
                if largest is None or abs(step["percent"]) > abs(largest["percent"]):
                    largest = step
            summary["largest"] = largest
        summaries.append(summary)

    # Separate ordering: history services first by total percent descending
    # (ties by service name), then single-entry services by name.
    with_history = [s for s in summaries if s["has_history"]]
    without_history = [s for s in summaries if not s["has_history"]]
    with_history.sort(key=lambda s: (s["total_percent"] is None, -(s["total_percent"] or Decimal("0")), s["key"]))
    without_history.sort(key=lambda s: s["key"])
    ordered_summaries = with_history + without_history

    lines = []
    lines.append("Price Hike Log Report")
    lines.append("=====================")
    lines.append("Source file: " + args.input)
    lines.append("")
    lines.append("How to read this report:")
    lines.append("Service name matching is exact after normalization (trim surrounding whitespace and casefold).")
    lines.append("A renamed service reads as two services.")
    lines.append("Rounding: money 2dp, percent 2dp, ROUND_HALF_UP. All money and percent math uses Decimal.")
    lines.append("Percent per year formula: percent-per-year = total percent change / (days between first and last date / 365.25).")
    lines.append("Largest single jump is the step with the greatest absolute percent change versus the previous step; the earliest step wins a tie.")
    lines.append("Services are sorted by total percent change descending, ties by service name.")
    lines.append("Services with exactly one entry are listed last by name and have no total percent change.")
    lines.append("")

    for position, summary in enumerate(ordered_summaries):
        if position > 0:
            lines.append("")
        ordered = summary["entries"]
        lines.append("Service: " + summary["display"])
        lines.append("Entries: " + str(len(ordered)))
        lines.append("Steps:")
        for index, entry in enumerate(ordered):
            step_line = "  " + entry["date"].isoformat() + ": " + format_money(entry["price"])
            if summary["has_history"] and index > 0:
                step = summary["steps"][index - 1]
                if step["percent"] is None:
                    step_line += " (" + format_signed_money(step["dollars"]) + ", percent not applicable)"
                else:
                    step_line += " (" + format_signed_money(step["dollars"]) + ", " + format_signed_percent(step["percent"]) + ")"
            lines.append(step_line)
        if not summary["has_history"]:
            lines.append("Status: no history yet")
            continue
        first = summary["first"]
        latest = summary["latest"]
        lines.append("First: " + format_money(first["price"]) + " on " + first["date"].isoformat())
        lines.append("Latest: " + format_money(latest["price"]) + " on " + latest["date"].isoformat())
        if summary["total_percent"] is None:
            lines.append("Total change: " + format_signed_money(summary["total_dollars"]) + " (percent not applicable)")
        else:
            lines.append(
                "Total change: "
                + format_signed_money(summary["total_dollars"])
                + " ("
                + format_signed_percent(summary["total_percent"])
                + ")"
            )
        lines.append("Span days: " + str(summary["span_days"]))
        if summary["span_days"] == 0:
            lines.append("Percent per year: not applicable (span is 0 days)")
        elif summary["total_percent"] is None:
            lines.append("Percent per year: not applicable")
        else:
            per_year = summary["total_percent"] / (Decimal(summary["span_days"]) / DAYS_PER_YEAR)
            lines.append("Percent per year: " + format_signed_percent(per_year) + " per year")
        largest = summary["largest"]
        if largest is None:
            lines.append("Largest single jump: not applicable")
        else:
            lines.append(
                "Largest single jump: "
                + largest["entry"]["date"].isoformat()
                + " ("
                + format_signed_money(largest["dollars"])
                + ", "
                + format_signed_percent(largest["percent"])
                + ")"
            )

    lines.append("")
    lines.append("Malformed rows: " + str(len(malformed)))
    for line_number, reason in malformed:
        lines.append("  Line " + str(line_number) + ": " + reason)

    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
