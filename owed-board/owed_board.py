#!/usr/bin/env python3
"""OwedBoard: turn an invoice CSV into an overdue board and reminder drafts.

Input is a CSV file with header: client,amount,due_date,status
Output is a single HTML board grouped by how overdue each open invoice is,
plus one plain text reminder draft per overdue open invoice.

This tool never sends anything. Reminder drafts are files the user copies
and sends themselves.

Usage:
    python3 owed_board.py <invoices.csv> [--out board.html]
        [--drafts-dir drafts] [--today YYYY-MM-DD] [--skip-bad]
        [--tone friendly|firm|final] [--also other.csv ...]

--tone picks the reminder draft template (friendly is the original
text). --also merges another invoice list (the format InvoiceAge
reads and writes nothing to) into the same board; rows identical in
client, amount, and due date are merged and counted once.
"""

import argparse
import csv
import html
import os
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
BUCKET_ORDER = ["current", "1-30", "31-60", "60+"]
BUCKET_LABELS = {
    "current": "Current",
    "1-30": "1-30 days overdue",
    "31-60": "31-60 days overdue",
    "60+": "60+ days overdue",
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def format_money(amount):
    return "$%s" % format(amount.quantize(CENT), ",.2f")


def slugify(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "client"


def parse_amount(raw):
    cleaned = raw.strip().replace("$", "").replace(",", "").strip()
    if not cleaned:
        raise ValueError("missing amount")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError("bad amount %r" % raw.strip())
    if not value.is_finite():
        raise ValueError("bad amount %r" % raw.strip())
    if value <= 0:
        raise ValueError("amount must be positive, got %r" % raw.strip())
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_date(raw, label):
    text = raw.strip()
    if not DATE_RE.match(text):
        raise ValueError("bad %s %r (expected YYYY-MM-DD)" % (label, text))
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError("bad %s %r (expected YYYY-MM-DD)" % (label, text))


def bucket_for(days_overdue):
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "1-30"
    if days_overdue <= 60:
        return "31-60"
    return "60+"


def load_invoices(path, today):
    """Return (invoices, paid_count, errors).

    invoices are open invoices with computed days_overdue and bucket.
    errors is a list of strings, one per malformed row.
    Raises ValueError for file level problems (missing header, empty file).
    """
    invoices, paid_count, errors, _paid_keys = _load(path, today)
    return invoices, paid_count, errors


def _load(path, today):
    """load_invoices plus the dedupe keys of the paid rows."""
    invoices = []
    errors = []
    paid_count = 0
    paid_keys = set()
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError("file is empty, no header row found")
        normalized = [h.strip().lower() for h in header]
        expected = ["client", "amount", "due_date", "status"]
        if normalized[:4] != expected:
            raise ValueError(
                "bad header row: expected client,amount,due_date,status, "
                "got %s" % ",".join(header))
        for row_num, row in enumerate(reader, start=2):
            if not row or all(not cell.strip() for cell in row):
                continue
            if len(row) < 4:
                errors.append(
                    "row %d: missing field (expected 4 columns, got %d)"
                    % (row_num, len(row)))
                continue
            client_raw, amount_raw, due_raw, status_raw = (
                row[0], row[1], row[2], row[3])
            client = client_raw.strip()
            if not client:
                errors.append("row %d: missing client" % row_num)
                continue
            if not amount_raw.strip():
                errors.append("row %d: missing amount" % row_num)
                continue
            try:
                amount = parse_amount(amount_raw)
            except ValueError as exc:
                errors.append("row %d: %s" % (row_num, exc))
                continue
            if not due_raw.strip():
                errors.append("row %d: missing due_date" % row_num)
                continue
            try:
                due = parse_date(due_raw, "due_date")
            except ValueError as exc:
                errors.append("row %d: %s" % (row_num, exc))
                continue
            status = status_raw.strip().lower()
            if not status:
                errors.append("row %d: missing status" % row_num)
                continue
            if status not in ("open", "paid"):
                errors.append(
                    "row %d: unknown status %r (expected open or paid)"
                    % (row_num, status_raw.strip()))
                continue
            if status == "paid":
                paid_count += 1
                paid_keys.add((client.lower(), amount, due))
                continue
            days = (today - due).days
            invoices.append({
                "client": client,
                "amount": amount,
                "due_date": due,
                "status": status,
                "days_overdue": days,
                "bucket": bucket_for(days),
            })
    return invoices, paid_count, errors, paid_keys


def invoice_key(inv):
    return (inv["client"].lower(), inv["amount"], inv["due_date"])


def load_merged(paths, today):
    """Load several invoice lists as one receivables list.

    Returns (invoices, paid_count, errors, duplicates_merged).
    A row that appears in more than one list with the same client,
    amount, and due date is the same invoice recorded twice (for
    example once in an InvoiceAge list and once in an OwedBoard
    list): it is merged, counted once, and reported in
    duplicates_merged. Paid rows dedupe the same way. Malformed row
    messages are prefixed with the file they came from.
    """
    invoices = []
    seen = set()
    paid_keys = set()
    paid_count = 0
    errors = []
    duplicates = 0
    for path in paths:
        file_invoices, file_paid, file_errors, file_paid_keys = _load(path, today)
        for line in file_errors:
            errors.append("%s: %s" % (os.path.basename(path), line))
        for inv in file_invoices:
            key = invoice_key(inv)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            invoices.append(inv)
        for key in file_paid_keys:
            if key not in paid_keys:
                paid_keys.add(key)
                paid_count += 1
    return invoices, paid_count, errors, duplicates


def bucket_totals(invoices):
    totals = {name: Decimal("0.00") for name in BUCKET_ORDER}
    counts = {name: 0 for name in BUCKET_ORDER}
    for inv in invoices:
        totals[inv["bucket"]] += inv["amount"]
        counts[inv["bucket"]] += 1
    return totals, counts


def render_html(invoices, paid_count, today, skipped):
    esc = html.escape
    totals, counts = bucket_totals(invoices)
    total_outstanding = sum(totals.values(), Decimal("0.00"))
    grouped = {name: [] for name in BUCKET_ORDER}
    for inv in invoices:
        grouped[inv["bucket"]].append(inv)
    for name in BUCKET_ORDER:
        grouped[name].sort(key=lambda i: (i["due_date"], i["client"].lower()))

    parts = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="en"><head><meta charset="utf-8">')
    parts.append("<title>OwedBoard</title>")
    parts.append("""<style>
  * { box-sizing: border-box; }
  body { font-family: Arial, Helvetica, sans-serif; color: #111;
         margin: 24px; max-width: 900px; }
  h1 { font-size: 24px; margin: 0 0 4px 0; }
  .summary { font-size: 14px; color: #333; margin-bottom: 20px; }
  .summary strong { color: #111; }
  h2 { font-size: 17px; margin: 22px 0 4px 0; }
  .bucket-total { font-size: 14px; color: #333; margin-bottom: 8px; }
  table { border-collapse: collapse; width: 100%; margin-bottom: 8px; }
  th, td { border: 1px solid #bbb; padding: 6px 10px; font-size: 14px;
           text-align: left; }
  th { background: #f0f0f0; }
  td.amount, th.amount { text-align: right; }
  .empty { font-size: 14px; color: #555; }
  footer { margin-top: 28px; border-top: 1px solid #bbb; padding-top: 10px;
           font-size: 13px; color: #444; }
  @page { margin: 12mm; }
  @media print { body { margin: 0; } }
</style>""")
    parts.append("</head><body>")
    parts.append("<h1>OwedBoard</h1>")
    parts.append(
        '<div class="summary">As of %s. '
        "Total outstanding: <strong>%s</strong>. "
        "Open invoices: <strong>%d</strong>. "
        "Paid invoices: <strong>%d</strong> (excluded from totals).</div>"
        % (esc(today.isoformat()), esc(format_money(total_outstanding)),
           len(invoices), paid_count))
    for name in BUCKET_ORDER:
        label = BUCKET_LABELS[name]
        parts.append("<h2>%s</h2>" % esc(label))
        parts.append(
            '<div class="bucket-total">Bucket total: %s (%d invoices)</div>'
            % (esc(format_money(totals[name])), counts[name]))
        rows = grouped[name]
        if not rows:
            parts.append('<div class="empty">No invoices in this bucket.</div>')
            continue
        parts.append("<table>")
        parts.append(
            "<tr><th>Client</th><th>Due date</th>"
            '<th class="amount">Amount</th><th>Days overdue</th></tr>')
        for inv in rows:
            days_text = str(inv["days_overdue"]) if inv["days_overdue"] > 0 else "0"
            parts.append(
                "<tr><td>%s</td><td>%s</td>"
                '<td class="amount">%s</td><td>%s</td></tr>'
                % (esc(inv["client"]), esc(inv["due_date"].isoformat()),
                   esc(format_money(inv["amount"])), esc(days_text)))
        parts.append("</table>")
    parts.append("<footer>")
    parts.append(
        "<p>Reminder drafts are files you copy and send yourself. "
        "This tool never sends anything.</p>")
    if skipped:
        parts.append("<p>Skipped rows:</p><ul>")
        for line in skipped:
            parts.append("<li>%s</li>" % esc(line))
        parts.append("</ul>")
    parts.append("</footer>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


TONES = ("friendly", "firm", "final")


def draft_text(inv, tone="friendly"):
    """One reminder draft in the chosen tone.

    The friendly tone is the original draft text, unchanged. The
    firm and final tones keep the same facts (client, amount, due
    date, days overdue) and the same sign-off block; only the ask
    changes. No tone adds late fees or threats.
    """
    amount = format_money(inv["amount"])
    due = inv["due_date"].isoformat()
    days = inv["days_overdue"]
    lines = []
    lines.append("Hi %s," % inv["client"])
    lines.append("")
    if tone == "firm":
        lines.append(
            "This is a follow-up reminder that %s was due on %s and is "
            "now %d days overdue. I have not heard back yet, so I am "
            "checking in directly." % (amount, due, days))
        lines.append(
            "Please send payment this week, or reply with the date it "
            "will be sent, so I can keep this account current.")
    elif tone == "final":
        lines.append(
            "This is a final reminder that %s was due on %s and is now "
            "%d days overdue. The balance is still open and I need to "
            "close it out." % (amount, due, days))
        lines.append(
            "Please send payment right away, or contact me today so we "
            "can settle this. If payment is already on its way, please "
            "let me know when it was sent.")
    else:
        lines.append(
            "This is a friendly reminder that %s was due on %s and is now "
            "%d days overdue."
            % (amount, due, days))
        lines.append(
            "Please let me know if you have any questions or if payment is "
            "already on its way.")
    lines.append("")
    lines.append("Thank you,")
    lines.append("")
    lines.append("____________________")
    lines.append("")
    return "\n".join(lines)


def write_drafts(invoices, drafts_dir, tone="friendly"):
    os.makedirs(drafts_dir, exist_ok=True)
    written = []
    overdue = [i for i in invoices if i["days_overdue"] > 0]
    overdue.sort(key=lambda i: (i["due_date"], i["client"].lower()))
    for inv in overdue:
        name = "reminder-%s-%s.txt" % (
            slugify(inv["client"]), inv["due_date"].isoformat())
        path = os.path.join(drafts_dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(draft_text(inv, tone))
        written.append(path)
    return written


def build_parser():
    parser = argparse.ArgumentParser(
        prog="owed_board.py",
        description="Build an overdue invoice board and reminder drafts. "
                    "This tool never sends anything.")
    parser.add_argument("input", help="invoice CSV file")
    parser.add_argument("--out", default="board.html",
                        help="output HTML file (default: board.html)")
    parser.add_argument("--drafts-dir", default="drafts",
                        help="folder for reminder drafts (default: drafts)")
    parser.add_argument("--today", default=None,
                        help="override today's date, YYYY-MM-DD")
    parser.add_argument("--skip-bad", action="store_true",
                        help="skip malformed rows instead of failing")
    parser.add_argument("--tone", choices=TONES, default="friendly",
                        help="reminder draft tone (default: friendly)")
    parser.add_argument("--also", action="append", default=[],
                        metavar="CSV",
                        help="merge another invoice list into this "
                             "board; repeatable. Use it to fold an "
                             "InvoiceAge list (same CSV format) into "
                             "the same board. Rows identical in "
                             "client, amount, and due date are merged "
                             "and counted once.")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.today:
        try:
            today = parse_date(args.today, "today")
        except ValueError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 1
    else:
        today = date.today()

    duplicates_merged = 0
    try:
        if args.also:
            invoices, paid_count, errors, duplicates_merged = load_merged(
                [args.input] + list(args.also), today)
        else:
            invoices, paid_count, errors = load_invoices(args.input, today)
    except OSError as exc:
        print("error: cannot read %s: %s"
              % (args.input, exc.strerror or exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1

    if errors and not args.skip_bad:
        print("error: found %d malformed row(s):" % len(errors),
              file=sys.stderr)
        for line in errors:
            print("  %s" % line, file=sys.stderr)
        print("No board was written. Fix the rows or rerun with "
              "--skip-bad to skip them.", file=sys.stderr)
        return 1

    skipped = errors if args.skip_bad else []

    try:
        page = render_html(invoices, paid_count, today, skipped)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(page)
        drafts = write_drafts(invoices, args.drafts_dir, args.tone)
    except OSError as exc:
        print("error: cannot write output: %s" % (exc.strerror or exc),
              file=sys.stderr)
        return 1

    totals, counts = bucket_totals(invoices)
    total_outstanding = sum(totals.values(), Decimal("0.00"))
    print("OwedBoard as of %s" % today.isoformat())
    print("Total outstanding: %s" % format_money(total_outstanding))
    print("Open invoices: %d" % len(invoices))
    print("Paid invoices: %d (excluded from totals)" % paid_count)
    for name in BUCKET_ORDER:
        print("  %s: %s (%d invoices)"
              % (BUCKET_LABELS[name], format_money(totals[name]),
                 counts[name]))
    if skipped:
        print("Skipped %d malformed row(s):" % len(skipped))
        for line in skipped:
            print("  %s" % line)
    if args.also:
        print("Merged %d invoice list(s): %s"
              % (1 + len(args.also), ", ".join([args.input] + list(args.also))))
        print("Duplicate rows merged (same client, amount, due date): %d"
              % duplicates_merged)
    if args.tone != "friendly":
        print("Reminder tone: %s" % args.tone)
    print("Board written to %s" % args.out)
    print("Drafts written to %s (%d drafts)" % (args.drafts_dir, len(drafts)))
    print("This tool never sends anything. Reminder drafts are files "
          "you copy and send yourself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
