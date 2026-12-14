#!/usr/bin/env python3
"""SubCancel: list subscription renewals landing in a stated window.

Reads a simple CSV plan (see README.md), computes the next renewal for
each row on or after the window start, and prints the renewals that
land inside the window, sorted by date, with a Decimal window total
and a cancel-by date where a lead time is known.

The list itself can be maintained with the add, remove, edit, and
list subcommands, so the CSV never has to be hand authored:

    python3 sub_cancel.py add subs.csv --name NoteApp --amount 3.99 \
        --cycle monthly --last-charged 2027-01-15 --cancel-lead-days 2
    python3 sub_cancel.py edit subs.csv --name NoteApp --amount 4.49
    python3 sub_cancel.py remove subs.csv --name NoteApp
    python3 sub_cancel.py list subs.csv

Standard library only. All money is decimal.Decimal, printed to the cent.
"""

import argparse
import calendar
import csv
import os
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

CYCLES = ("weekly", "monthly", "yearly")


def parse_date(text, field, row_num):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"row {row_num}: bad {field} date {text!r} (want YYYY-MM-DD)")


def parse_amount(text, row_num):
    raw = (text or "").strip().replace("$", "").replace(",", "")
    if not raw:
        raise ValueError(f"row {row_num}: missing amount")
    try:
        return Decimal(raw)
    except InvalidOperation:
        raise ValueError(f"row {row_num}: bad amount {text!r}")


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


def next_cycle_renewal(cycle, last_charged, window_start):
    """First renewal strictly after last_charged that is on/after window_start."""
    if cycle == "weekly":
        if last_charged >= window_start:
            return last_charged + timedelta(days=7)
        gap = (window_start - last_charged).days
        steps = (gap + 6) // 7
        if steps < 1:
            steps = 1
        return last_charged + timedelta(days=7 * steps)
    if cycle == "monthly":
        steps = 1
        while True:
            candidate = add_months(last_charged, steps)
            if candidate >= window_start:
                return candidate
            steps += 1
    if cycle == "yearly":
        steps = 1
        while True:
            candidate = add_years(last_charged, steps)
            if candidate >= window_start:
                return candidate
            steps += 1
    raise ValueError(f"unknown cycle {cycle!r}")


def load_rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header row")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}

        def get(row, name):
            key = headers.get(name)
            return row.get(key, "") if key else ""

        rows = []
        for idx, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            name = get(row, "name").strip()
            if not name:
                raise ValueError(f"row {idx}: missing name")
            amount = parse_amount(get(row, "amount"), idx)
            renewal_date = parse_date(get(row, "renewal_date"), "renewal_date", idx)
            last_charged = parse_date(get(row, "last_charged"), "last_charged", idx)
            cycle = get(row, "cycle").strip().lower()
            lead_raw = get(row, "cancel_lead_days").strip()
            lead = None
            if lead_raw:
                try:
                    lead = int(lead_raw)
                except ValueError:
                    raise ValueError(f"row {idx}: bad cancel_lead_days {lead_raw!r}")
                if lead < 0:
                    raise ValueError(f"row {idx}: cancel_lead_days must be 0 or more")
            if cycle:
                if cycle not in CYCLES:
                    raise ValueError(f"row {idx}: cycle must be one of {', '.join(CYCLES)}")
                if last_charged is None:
                    raise ValueError(f"row {idx}: cycle rows need a last_charged date")
            elif renewal_date is None:
                raise ValueError(
                    f"row {idx}: give either renewal_date or cycle plus last_charged"
                )
            rows.append(
                {
                    "name": name,
                    "amount": amount,
                    "renewal_date": renewal_date,
                    "cycle": cycle or None,
                    "last_charged": last_charged,
                    "cancel_lead_days": lead,
                }
            )
    return rows


HEADER = ["name", "amount", "renewal_date", "cycle", "last_charged",
          "cancel_lead_days"]
EDIT_COMMANDS = ("add", "remove", "edit", "list")


def read_raw_rows(path):
    """Read the CSV as raw string dicts in HEADER order.

    Returns (rows, existed). Used by the edit commands so untouched
    rows keep their exact original field text.
    """
    if not os.path.exists(path):
        return [], False
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("CSV has no header row")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        rows = []
        for row in reader:
            if not any((v or "").strip() for v in row.values()):
                continue
            rows.append({name: (row.get(headers[name]) or "")
                         if name in headers else "" for name in HEADER})
    return rows, True


def write_raw_rows(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def find_row(rows, name):
    for idx, row in enumerate(rows):
        if row["name"].strip().lower() == name.strip().lower():
            return idx
    return None


def validate_file(path):
    """Re-run the report loader over the file; raises ValueError."""
    load_rows(path)


def edit_add(args):
    rows, existed = read_raw_rows(args.csv_path)
    if find_row(rows, args.name) is not None:
        raise ValueError(f"already in the list: {args.name!r} (use edit to change it)")
    new_row_num = len(rows) + 2
    amount = parse_amount(args.amount, new_row_num)
    renewal = parse_date(args.renewal_date, "renewal_date", new_row_num)
    last = parse_date(args.last_charged, "last_charged", new_row_num)
    cycle = (args.cycle or "").strip().lower()
    if cycle:
        if cycle not in CYCLES:
            raise ValueError(f"cycle must be one of {', '.join(CYCLES)}")
        if last is None:
            raise ValueError("cycle rows need a --last-charged date")
        if renewal is not None:
            raise ValueError("give either --renewal-date or --cycle plus --last-charged, not both")
    elif renewal is None:
        raise ValueError("give either --renewal-date or --cycle plus --last-charged")
    lead = ""
    if args.cancel_lead_days is not None:
        if args.cancel_lead_days < 0:
            raise ValueError("cancel_lead_days must be 0 or more")
        lead = str(args.cancel_lead_days)
    rows.append({
        "name": args.name.strip(),
        "amount": str(amount.quantize(Decimal("0.01"))),
        "renewal_date": renewal.isoformat() if renewal else "",
        "cycle": cycle,
        "last_charged": last.isoformat() if last else "",
        "cancel_lead_days": lead,
    })
    write_raw_rows(args.csv_path, rows)
    validate_file(args.csv_path)
    print(f"Added {args.name.strip()} to {args.csv_path} ({len(rows)} subscription(s) listed)")
    return 0


def edit_remove(args):
    rows, existed = read_raw_rows(args.csv_path)
    if not existed:
        raise ValueError(f"no such file: {args.csv_path}")
    idx = find_row(rows, args.name)
    if idx is None:
        raise ValueError(f"not in the list: {args.name!r}")
    removed = rows.pop(idx)
    write_raw_rows(args.csv_path, rows)
    print(f"Removed {removed['name']} from {args.csv_path} ({len(rows)} subscription(s) listed)")
    return 0


def edit_edit(args):
    rows, existed = read_raw_rows(args.csv_path)
    if not existed:
        raise ValueError(f"no such file: {args.csv_path}")
    idx = find_row(rows, args.name)
    if idx is None:
        raise ValueError(f"not in the list: {args.name!r}")
    with open(args.csv_path, encoding="utf-8") as fh:
        original = fh.read()
    row = dict(rows[idx])
    if args.new_name is not None:
        other = find_row(rows, args.new_name)
        if other is not None and other != idx:
            raise ValueError(f"already in the list: {args.new_name!r}")
        row["name"] = args.new_name.strip()
    if args.amount is not None:
        row["amount"] = str(parse_amount(args.amount, idx + 2).quantize(Decimal("0.01")))
    if args.renewal_date is not None:
        parsed = parse_date(args.renewal_date, "renewal_date", idx + 2)
        row["renewal_date"] = parsed.isoformat() if parsed else ""
    if args.clear_renewal_date:
        row["renewal_date"] = ""
    if args.cycle is not None:
        row["cycle"] = args.cycle.strip().lower()
    if args.clear_cycle:
        row["cycle"] = ""
        row["last_charged"] = ""
    if args.last_charged is not None:
        parsed = parse_date(args.last_charged, "last_charged", idx + 2)
        row["last_charged"] = parsed.isoformat() if parsed else ""
    if args.cancel_lead_days is not None:
        if args.cancel_lead_days < 0:
            raise ValueError("cancel_lead_days must be 0 or more")
        row["cancel_lead_days"] = str(args.cancel_lead_days)
    if args.clear_lead:
        row["cancel_lead_days"] = ""
    rows[idx] = row
    write_raw_rows(args.csv_path, rows)
    try:
        validate_file(args.csv_path)
    except ValueError:
        with open(args.csv_path, "w", encoding="utf-8") as fh:
            fh.write(original)
        raise
    print(f"Updated {row['name']} in {args.csv_path}")
    return 0


def edit_list(args):
    rows = load_rows(args.csv_path)
    if not rows:
        print("The list is empty.")
        return 0
    for row in rows:
        if row["cycle"]:
            when = f"{row['cycle']}, last charged {row['last_charged'].isoformat()}"
        else:
            when = f"renews {row['renewal_date'].isoformat()}"
        lead = ""
        if row["cancel_lead_days"] is not None:
            lead = f", cancel lead {row['cancel_lead_days']}d"
        print(f"{row['name']}  {money(row['amount'])}  {when}{lead}")
    print(f"{len(rows)} subscription(s) listed")
    return 0


def run_edit_command(argv):
    parser = argparse.ArgumentParser(
        description="Maintain a SubCancel subscription list."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p_add = sub.add_parser("add", help="add a subscription to the list")
    p_add.add_argument("csv_path")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--amount", required=True)
    p_add.add_argument("--renewal-date", default=None)
    p_add.add_argument("--cycle", default=None, choices=CYCLES)
    p_add.add_argument("--last-charged", default=None)
    p_add.add_argument("--cancel-lead-days", type=int, default=None)
    p_remove = sub.add_parser("remove", help="remove a subscription by name")
    p_remove.add_argument("csv_path")
    p_remove.add_argument("--name", required=True)
    p_edit = sub.add_parser("edit", help="change fields of one subscription")
    p_edit.add_argument("csv_path")
    p_edit.add_argument("--name", required=True, help="current name of the entry")
    p_edit.add_argument("--new-name", default=None)
    p_edit.add_argument("--amount", default=None)
    p_edit.add_argument("--renewal-date", default=None)
    p_edit.add_argument("--clear-renewal-date", action="store_true")
    p_edit.add_argument("--cycle", default=None, choices=CYCLES)
    p_edit.add_argument("--clear-cycle", action="store_true",
                        help="drop the cycle and last-charged date")
    p_edit.add_argument("--last-charged", default=None)
    p_edit.add_argument("--cancel-lead-days", type=int, default=None)
    p_edit.add_argument("--clear-lead", action="store_true")
    p_list = sub.add_parser("list", help="print the list as maintained")
    p_list.add_argument("csv_path")
    args = parser.parse_args(argv)
    handler = {"add": edit_add, "remove": edit_remove,
               "edit": edit_edit, "list": edit_list}[args.command]
    try:
        return handler(args)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def renewals_in_window(rows, window_start, window_end):
    results = []
    for row in rows:
        if row["cycle"]:
            renewal = next_cycle_renewal(row["cycle"], row["last_charged"], window_start)
        else:
            renewal = row["renewal_date"]
        if window_start <= renewal <= window_end:
            cancel_by = None
            if row["cancel_lead_days"] is not None:
                cancel_by = renewal - timedelta(days=row["cancel_lead_days"])
            results.append(
                {
                    "name": row["name"],
                    "date": renewal,
                    "amount": row["amount"],
                    "cancel_by": cancel_by,
                }
            )
    results.sort(key=lambda r: (r["date"], r["name"].lower()))
    return results


def money(value):
    return f"${value.quantize(Decimal('0.01'))}"


def render(results, window_start, window_end):
    lines = []
    lines.append("SubCancel report")
    lines.append(f"Window: {window_start.isoformat()} to {window_end.isoformat()}")
    lines.append("")
    if results:
        for r in results:
            line = f"{r['date'].isoformat()}  {r['name']}  {money(r['amount'])}"
            if r["cancel_by"] is not None:
                line += f"  cancel by {r['cancel_by'].isoformat()}"
            lines.append(line)
    else:
        lines.append("No renewals in window.")
    total = sum((r["amount"] for r in results), Decimal("0"))
    lines.append("")
    lines.append(f"Renewals in window: {len(results)}")
    lines.append(f"WINDOW TOTAL: {money(total)}")
    return "\n".join(lines) + "\n"


def resolve_window(args):
    if args.days is not None:
        if args.from_date or args.to_date:
            raise ValueError("use either --from/--to or --days, not both")
        if args.days < 1:
            raise ValueError("--days must be 1 or more")
        start = args.today if args.today else date.today()
        end = start + timedelta(days=args.days - 1)
        return start, end
    if args.today:
        raise ValueError("--today is only used with --days")
    if not args.from_date or not args.to_date:
        raise ValueError("give --from and --to, or --days N")
    if args.to_date < args.from_date:
        raise ValueError("--to must be on or after --from")
    return args.from_date, args.to_date


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in EDIT_COMMANDS:
        return run_edit_command(argv)
    parser = argparse.ArgumentParser(
        description="List subscription renewals landing in a window."
    )
    parser.add_argument("csv_path", help="subscription list CSV")
    parser.add_argument("--from", dest="from_date", type=date.fromisoformat,
                        help="window start, YYYY-MM-DD")
    parser.add_argument("--to", dest="to_date", type=date.fromisoformat,
                        help="window end, YYYY-MM-DD")
    parser.add_argument("--days", type=int, default=None,
                        help="window length in days, starting at --today")
    parser.add_argument("--today", type=date.fromisoformat, default=None,
                        help="start date for --days, YYYY-MM-DD (default: today)")
    args = parser.parse_args(argv)
    try:
        window_start, window_end = resolve_window(args)
        rows = load_rows(args.csv_path)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    results = renewals_in_window(rows, window_start, window_end)
    sys.stdout.write(render(results, window_start, window_end))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
