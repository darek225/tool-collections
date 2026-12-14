# MailPile Triage

MailPile Triage gives you a quick inventory of a folder of saved email files (.eml) without reading or printing any message body. It reads headers only: From, To, Subject, Date, and Message-ID, plus attachment presence and size taken from the MIME structure. The report totals the messages, groups them by sender domain and by month, lists the largest attachments, and flags duplicate messages. An optional CSV index gives one row per message.

Who it is for: anyone clearing out an exported mailbox folder, an old mail archive, or a pile of saved .eml files who needs to know what is in there, who sent the bulk of it, and where the duplicates and big attachments are, before deleting or filing anything. It runs fully offline, in a single Python file, using only the standard library. Bodies are never printed, stored, or included in the report, the CSV, or error messages.

## Worked example

The sample folder `sample-mail/` in this directory holds 8 readable messages (a duplicate pair sharing one Message-ID, a duplicate pair sharing subject, date, and sender, and one message with a 5000 byte attachment) plus one empty file. Run:

```bash
python3 mailpile_triage.py sample-mail --csv sample-mail-index.csv
```

Output:

```text
MailPile Triage
Folder: sample-mail

Totals:
  Messages parsed: 8
  Unparseable: 1
  Unparseable file: empty.eml
  Date range: 2026-01-05T10:00:00+00:00 to 2026-02-14T10:00:00+00:00
  Total attachment bytes: 5000 (decoded size computed from base64 length)

By sender domain:
  example.com: 4
  sample.net: 4

By month:
  2026-01: 4
  2026-02: 4

Largest attachments (top 10):
  big.bin | 5000 bytes | Big File | frank@sample.net | 2026-02-14T10:00:00+00:00 | attach.eml

Duplicates:
  Duplicate groups: 2
  Group 1: rule=message-id | count=2 | files: dup_mid_1.eml, dup_mid_2.eml
  Group 2: rule=subject+date+sender | count=2 | files: dup_subj_1.eml, dup_subj_2.eml
```

The CSV index lands in `sample-mail-index.csv` with one row per parsed message.

## What it does

Point it at a folder of exported .eml files and it prints a triage report for the pile:

1. Totals: messages parsed, unparseable count (with the unparseable file names listed), the date range covered, and total attachment bytes. Attachment sizes for base64 parts are the decoded size computed from base64 length: decoded size = 3 * (b64_chars // 4) - padding_count, worked out from the raw payload string length. The payload itself is never decoded into output and get_content() is never called. Only attachment parts (Content-Disposition: attachment, or a part with a filename) have their payload string measured at all; text/plain and text/html part payloads are never accessed for output.
2. By sender domain: message count per domain of the From address, lowercased, sorted by count descending. A missing From counts as "(none)".
3. By month: message count per YYYY-MM, taken from the Date header. A missing or unparseable date counts as "unknown".
4. Largest attachments: the top N rows (default 10), each with attachment filename, size, message subject, sender, date, and the .eml file name.
5. Duplicates: groups of 2 or more messages that look like copies of each other, under the rules below.

With --csv PATH it also writes a CSV index with one row per parsed message: file, date (ISO), from, domain, subject, message_id, attachments (count), attachment_bytes. Subjects and addresses are headers, so they are allowed in the index. No body-derived fields exist.

## Usage

```
python3 mailpile_triage.py FOLDER [--csv PATH] [--top N]
```

- FOLDER is scanned non-recursively: only .eml files directly inside it are read (the extension is matched case-insensitively). Subfolders are not entered.
- --csv PATH writes the CSV index to PATH.
- --top N sets how many rows the largest attachments list shows (default 10).
- Exit codes: 0 on success, 2 for bad input (for example a missing folder), with a clean error message and no traceback.

Each file is parsed with the standard library email parser (BytesParser, policy=default). A file counts as unparseable when the parser raises on it or the file is empty. Unparseable files are counted and listed by filename in the report, never silently dropped. The parser is tolerant, so some malformed files still parse and are counted as parsed.

## Duplicate rules

Two rules, stated plainly:

- Message-ID rule: two or more messages with the same Message-ID are a duplicate group.
- Subject, date, and sender rule: two or more messages with the same normalized subject, the same date, and the same sender address are a duplicate group. This rule catches copies whose Message-IDs are missing or differ.

A normalized subject has Re:, Fwd:, and Fw: prefixes stripped repeatedly, whitespace collapsed to single spaces, and letter case folded. A pair of messages that matches both rules is reported once, in one group, not twice. Each group is reported with the rule that matched, its message count, and its file names.

## Limits

- Non-recursive scan only. Exported mail in nested subfolders must be flattened or triaged one folder at a time.
- Headers and attachment metadata only, by design. Nothing in the output can tell you what a message says.
- Attachment size for base64 parts is exact for canonical base64, computed from the payload length. A non-base64 attachment part is sized from its raw payload string length instead.
- Duplicate detection is a heuristic over headers. Two different messages can share a subject, date, and sender, and a copied message with an edited subject will not be caught. The report shows the files in each group so you can judge before deleting anything.
- The tool only reports. It deletes nothing and modifies nothing in the scanned folder.

## Example

Fixture example (labeled: generated fixture messages, not real mail). A folder with 10 generated .eml files: 9 parseable messages from 2 sender domains across 2 months, one duplicate pair sharing a Message-ID, one duplicate pair sharing subject, date, and sender with different Message-IDs, one message with a 300000 byte attachment named big.bin, and one empty file. Actual output:

```
$ python3 mailpile_triage.py /tmp/mailpile-example --csv /tmp/mailpile-example-index.csv
MailPile Triage
Folder: /tmp/mailpile-example

Totals:
  Messages parsed: 9
  Unparseable: 1
  Unparseable file: empty.eml
  Date range: 2026-01-05T10:00:00+00:00 to 2026-02-14T10:00:00+00:00
  Total attachment bytes: 300000 (decoded size computed from base64 length)

By sender domain:
  example.com: 5
  sample.net: 4

By month:
  2026-01: 5
  2026-02: 4

Largest attachments (top 10):
  big.bin | 300000 bytes | Big File | frank@sample.net | 2026-02-14T10:00:00+00:00 | attach.eml

Duplicates:
  Duplicate groups: 2
  Group 1: rule=message-id | count=2 | files: dup_mid_1.eml, dup_mid_2.eml
  Group 2: rule=subject+date+sender | count=2 | files: dup_subj_1.eml, dup_subj_2.eml
```

## Real run

No real .eml files were found on this machine for a real run: a bounded search of ~/workspace (to depth 4) and of ~/.config and the usual mail directories turned up no .eml files. The example above and the smoke test are therefore fixture-only, and the counts shown are from the generated fixtures, verified by the smoke test.
