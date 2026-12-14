# OwedBoard

OwedBoard turns a CSV of invoices into a one-page board of who owes what, grouped by how overdue each invoice is, plus one plain text reminder draft per overdue invoice.

This tool never sends anything. Reminder drafts are files you copy and send yourself. No accounts, no services, nothing leaves your machine.

Single Python 3 file, standard library only. All money math uses Decimal, so totals are exact to the cent.

## Input format

A CSV file (or plain text with comma separation) with this header row:

```text
client,amount,due_date,status
```

One row per invoice:

```text
Thompson Family,"$2,400.00",2026-11-28,open
Nguyen Residence,600.00,2026-11-20,paid
```

- `client`: name as you want it on the board and in the draft.
- `amount`: dollars. A leading `$` and commas are accepted. Parsed as Decimal, never float.
- `due_date`: `YYYY-MM-DD`.
- `status`: `open` or `paid`, case-insensitive. Paid invoices are excluded from the board and drafts but counted in the summary line.

Malformed rows (bad amount, bad date, missing field, unknown status) are collected and reported with row number and reason. By default the tool exits nonzero and writes no board. With `--skip-bad` it proceeds, lists the skipped rows in the console output, and lists them in the board footer.

## Run it

```bash
python3 owed_board.py <invoices.csv> [--out board.html] [--drafts-dir drafts] [--today YYYY-MM-DD] [--skip-bad] [--tone friendly|firm|final] [--also other.csv ...]
```

- `--out` defaults to `board.html`.
- `--drafts-dir` defaults to `drafts`.
- `--today` overrides today's date. Useful for demos and tests. Default is the real current date.
- `--skip-bad` skips malformed rows instead of failing.
- `--tone` picks the reminder draft tone (see below). Default `friendly`, the original draft text.
- `--also` merges another invoice list into the same board (see the combined workflow below). Repeatable.

## Buckets

Days overdue is today minus due date, in plain calendar days.

- Current: due today or in the future (days overdue 0 or less)
- 1-30: 1 to 30 days overdue
- 31-60: 31 to 60 days overdue
- 60+: 61 or more days overdue

The board lists buckets in that order. Inside each bucket, invoices are sorted by due date, oldest first. The header shows total outstanding, open invoice count, and paid count. Each bucket section shows its own total.

Reminder drafts are written only for overdue open invoices, not for current ones. File names look like `reminder-thompson-family-2026-11-28.txt`. Each draft names the client, amount, due date, and days overdue, and leaves a blank line for the sender's name. Drafts add no late fees and make no threats.

## Reminder tones

`--tone` selects one of three draft templates. All three carry the same facts (client, amount, due date, days overdue) and the same sign-off block; only the ask changes, and none of them adds late fees or threats.

- `friendly` (default): "This is a friendly reminder that $2,400.00 was due on 2026-11-28 and is now 14 days overdue. Please let me know if you have any questions or if payment is already on its way." This is the original draft text, byte for byte.
- `firm`: "This is a follow-up reminder that ... I have not heard back yet, so I am checking in directly. Please send payment this week, or reply with the date it will be sent, so I can keep this account current."
- `final`: "This is a final reminder that ... The balance is still open and I need to close it out. Please send payment right away, or contact me today so we can settle this."

The tone applies to every draft in the run, and the console notes it (`Reminder tone: firm`) whenever it is not the default. Pick the tone per run: friendly for the first nudge on the whole board, firm or final when you rerun the board for the oldest bucket only.

## Combined workflow with InvoiceAge

OwedBoard and InvoiceAge (batch29) read exactly the same CSV format (`client,amount,due_date,status`), so one invoice list feeds both: InvoiceAge ages it per customer, OwedBoard boards it and drafts the reminders. Keep one list and run both:

```bash
python3 ../batch29/invoice-age/invoice_age.py sample-invoices.csv --as-of 2026-12-12
python3 owed_board.py sample-invoices.csv --out board.html --drafts-dir drafts --today 2026-12-12
```

On the sample list both agree exactly: 8 open invoices, 2 paid, $8,401.50 open. InvoiceAge splits the tail into 61-90 and 90+ where OwedBoard uses one 60+ bucket; that is the only difference in how the same rows are grouped.

If receivables live in two lists (say one you keep for InvoiceAge and one for OwedBoard), `--also` folds them into one board:

```bash
python3 owed_board.py sample-invoices.csv --also ../batch29/invoice-age/sample-invoices.csv --out merged-board.html --drafts-dir merged-drafts --today 2026-12-12
```

Real output of that run on the two bundled samples:

```text
OwedBoard as of 2026-12-12
Total outstanding: $8,941.50
Open invoices: 9
Paid invoices: 2 (excluded from totals)
  Current: $1,700.75 (2 invoices)
  1-30 days overdue: $3,075.50 (2 invoices)
  31-60 days overdue: $1,210.25 (2 invoices)
  60+ days overdue: $2,955.00 (3 invoices)
Merged 2 invoice list(s): sample-invoices.csv, ../batch29/invoice-age/sample-invoices.csv
Duplicate rows merged (same client, amount, due date): 7
```

Nine of the rows are the same invoices in both lists; seven open ones merge (the two paid ones merge too, so the paid count stays 2). The one genuinely different row is Brookside Condos: the OwedBoard sample carries it due 2026-10-05 and the InvoiceAge sample carries a $540.00 Brookside Condos invoice due 2026-08-15, so both appear and the merged board has 9 open invoices and $8,941.50 outstanding. A row only merges when client, amount, and due date all match; anything else is treated as a separate invoice, never silently dropped.

## Example

The sample file in this folder is a small landscaping set: lawn aeration, leaf cleanup, paver patio, and mulch install clients, written as residences and properties. It has 8 open invoices and 2 paid invoices. Real run on this machine, pinned to 2026-12-12:

```text
$ python3 owed_board.py sample-invoices.csv --out sample-board.html --drafts-dir sample-drafts --today 2026-12-12
OwedBoard as of 2026-12-12
Total outstanding: $8,401.50
Open invoices: 8
Paid invoices: 2 (excluded from totals)
  Current: $1,700.75 (2 invoices)
  1-30 days overdue: $3,075.50 (2 invoices)
  31-60 days overdue: $1,210.25 (2 invoices)
  60+ days overdue: $2,415.00 (2 invoices)
Board written to sample-board.html
Drafts written to sample-drafts (6 drafts)
This tool never sends anything. Reminder drafts are files you copy and send yourself.
```

The board is `sample-board.html`, generated from `sample-invoices.csv`. The 6 drafts in `sample-drafts/` cover the 6 overdue invoices. The 2 current invoices get no draft.

## Limits

Drafts are starting points. Check the client, amount, and tone before you send one yourself. Dates are plain calendar math: no business days, no holidays, no time zones. The tool reads one CSV at a time and does not track payments, partial payments, or invoice history.

## Smoke test

```bash
python3 smoke_test.py
```

Builds fixtures in a temp folder, pinned to 2026-12-12, with one invoice in each bucket. Checks each bucket total exactly in the HTML, checks a draft exists for the oldest overdue invoice with its client and amount and that no draft exists for the current invoice, checks a paid invoice is excluded from totals but counted, and checks a malformed row exits nonzero with a clean error, no traceback, and no board. Prints PASS or FAIL per check.
