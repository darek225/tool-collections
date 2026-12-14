#!/usr/bin/env python3
"""DuesList: list charges landing in the next 30 days.

Reads a CSV in SubCancel's format with columns name, amount, cycle,
last_charged. Computes every landing in the window (today, today+30 days]
and prints them in date order with a running total, the 30-day total,
and the largest single charge in the window.

Standard library only. All money is decimal.Decimal, printed to the cent.
Month arithmetic (add_months / add_years) is copied verbatim from
sub_cancel.py in batch33/sub-cancel.
"""

import argparse
import calendar
import csv
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

CYCLES = ("weekly", "monthly", "yearly")
REQUIRED = ("name", "amount", "cycle", "last_charged")


def add_months(anchor, months):
    """Add `months` months to `anchor`, clamping the day to month end.

    The anchor day is preserved where possible: Jan 31 plus one month
    is Feb 28 (or Feb 29 in a leap year), and Jan 31 plus two months
    is Mar 31, not Mar 28.
    """
    total = (anchor.year * 12 + (anchor.month - 1)) + months
    year, month_zero = divmod(total, 12)
    month = month_zero + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def add_years(anchor, years):
    """Add `years` years to `anchor`, clamping Feb 29 to Feb 28."""
    try:
        return anchor.replace(year=anchor.year + years)
    except ValueError:
        # Feb 29 in a non-leap target year.
        return anchor.replace(year=anchor.year + years, day=28)


def advance(last_charged, cycle, steps):
    """The landing `steps` cycles after last_charged (steps >= 1)."""
    if cycle == "weekly":
        return last_charged + timedelta(days=7 * steps)
    if cycle == "monthly":
        return add_months(last_charged, steps)
    if cycle == "yearly":
        return add_years(last_charged, steps)
    raise ValueError(f"unknown cycle {cycle!r}")


def landings_in_window(row, window_start, window_end):
    """All landings for one row in (window_start, window_end].

    window_start is today (exclusive), window_end is today+30 (inclusive).
    Successive landings are computed from the original last_charged
    anchor, so the monthly anchor day is kept (Jan 31 -> Feb 28 -> Mar 31).
    """
    results = []
    steps = 1
    while True:
        candidate = advance(row["last_charged"], row["cycle"], steps)
        if candidate > window_end:
            break
        if candidate > window_start:
            results.append(candidate)
        steps += 1
    return results


def parse_amount(text, row_num):
    raw = (text or "").strip().replace("$", "").replace(",", "")
    if not raw:
        raise ValueError(f"row {row_num}: missing amount")
    try:
        return Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"row {row_num}: bad amount {text!r}")


def parse_date(text, field, row_num):
    text = (text or "").strip()
    if not text:
        raise ValueError(f"row {row_num}: missing {field} date")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"row {row_num}: bad {field} date {text!r} (want YYYY-MM-DD)")


def load_rows(path):
    """Return (rows, warnings). Malformed rows are warned about and skipped.

    A missing file or a bad header raises ValueError/OSError, which the
    caller turns into a hard error (exit 2).
    """
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header row")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        missing = [name for name in REQUIRED if name not in headers]
        if missing:
            raise ValueError(
                f"bad header: missing column(s) {', '.join(missing)} "
                f"(want {', '.join(REQUIRED)})"
            )

        def get(row, name):
            key = headers.get(name)
            return row.get(key, "") if key else ""

        rows = []
        warnings = []
        for idx, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            try:
                name = get(row, "name").strip()
                if not name:
                    raise ValueError(f"row {idx}: missing name")
                amount = parse_amount(get(row, "amount"), idx)
                cycle = get(row, "cycle").strip().lower()
                if cycle not in CYCLES:
                    raise ValueError(
                        f"row {idx}: cycle must be one of {', '.join(CYCLES)}"
                    )
                last_charged = parse_date(get(row, "last_charged"), "last_charged", idx)
            except ValueError as exc:
                warnings.append(str(exc))
                continue
            rows.append(
                {
                    "name": name,
                    "amount": amount,
                    "cycle": cycle,
                    "last_charged": last_charged,
                    "line": idx,
                }
            )
    return rows, warnings


def collect(rows, today):
    window_start = today
    window_end = today + timedelta(days=30)
    entries = []
    outside = 0
    for row in rows:
        landings = landings_in_window(row, window_start, window_end)
        if not landings:
            outside += 1
        for landing in landings:
            entries.append(
                {"name": row["name"], "date": landing, "amount": row["amount"]}
            )
    entries.sort(key=lambda r: (r["date"], r["name"].lower(), r["name"]))
    return entries, outside, window_start, window_end


def money(value):
    return f"${value.quantize(Decimal('0.01'))}"


def render(entries, outside, today, window_start, window_end):
    lines = []
    lines.append("DuesList report")
    lines.append(f"Today: {today.isoformat()}")
    lines.append(
        f"Window: ({window_start.isoformat()}, {window_end.isoformat()}] "
        f"(next 30 days: starting tomorrow {window_start + timedelta(days=1)} "
        f"through day 30 {window_end.isoformat()} inclusive)"
    )
    lines.append("")
    running = Decimal("0")
    if entries:
        for entry in entries:
            running += entry["amount"]
            lines.append(
                f"{entry['date'].isoformat()}  {entry['name']}  "
                f"{money(entry['amount'])}  running total {money(running)}"
            )
    else:
        lines.append("No charges in window.")
    total = running
    lines.append("")
    lines.append(f"Charges in window: {len(entries)}")
    lines.append(f"30-day total: {money(total)}")
    if entries:
        # Deterministic tie-break: earliest date, then name, among max amount.
        top = max(r["amount"] for r in entries)
        candidates = [r for r in entries if r["amount"] == top]
        candidates.sort(key=lambda r: (r["date"], r["name"].lower(), r["name"]))
        largest = candidates[0]
        lines.append(
            f"Largest single charge: {largest['name']} "
            f"({money(largest['amount'])} on {largest['date'].isoformat()})"
        )
    else:
        lines.append("Largest single charge: none")
    lines.append(f"{outside} charges land outside the window")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="List charges landing in the next 30 days."
    )
    parser.add_argument("csv_path", help="charges CSV (name,amount,cycle,last_charged)")
    parser.add_argument("--today", type=date.fromisoformat, default=None,
                        help="today's date, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    today = args.today if args.today else date.today()
    try:
        rows, warnings = load_rows(args.csv_path)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    entries, outside, window_start, window_end = collect(rows, today)
    sys.stdout.write(render(entries, outside, today, window_start, window_end))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
