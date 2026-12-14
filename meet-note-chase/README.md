# MeetNoteChase

MeetNoteChase scans a folder of meeting notes and pulls every open action item into one chase page, sorted so the oldest due dates come first and overdue items are flagged. A line counts as an action item when it carries a TODO marker, an `action:` or `action item` marker, an @name mention, or an unchecked checkbox; checked checkbox lines are treated as done and excluded. The due date is the first parseable date on the line, and the owner is the first @name.

Who it is for: anyone who takes notes in plain Markdown or text files and loses track of who promised what by when. Point it at the notes folder and you get one page to work from in a follow-up or standup. It is a single Python 3 file, standard library only, with no dependencies to install, and it never edits the notes it scans.

## Worked example

The sample folder `sample-notes/` in this directory holds two note files with four open items between them: one overdue, two dated, and one with no date. Run, with the reference date pinned so the overdue flags are reproducible:

```bash
python3 meet_note_chase.py sample-notes --today 2026-12-12
```

The head of the output:

```text
# MeetNoteChase

- Notes folder: sample-notes
- Today: 2026-12-12
- Total items: 4
- Dated items: 3
- No date items: 1
- Overdue items: 1

```

Below the counts, the full page lists the dated items in a table (due date, OVERDUE flag, owner, source file, line number, item text), then a second table for the items with no date. Add `-o chase.md` to write the page to a file instead of stdout.

## Usage

```
python3 meet_note_chase.py <folder>
python3 meet_note_chase.py <folder> --today 2026-12-12
python3 meet_note_chase.py <folder> --today 2026-12-12 -o chase.md
```

- `<folder>` is the folder of notes to scan.
- `--today YYYY-MM-DD` is the reference date for overdue flags and for resolving yearless dates. It defaults to the real current date.
- `-o out.md` writes the chase page to a file. Without `-o`, the page goes to stdout.
- A nonexistent folder exits nonzero with a plain error message and no traceback. An invalid `--today` value does the same.

The tool is read-only. It never edits, moves, or deletes the notes it scans.

## Scan rule

The scan is non-recursive. Only files directly inside the given folder with a `.md` or `.txt` extension are read. Subfolders are ignored.

## Extraction rules (exactly as implemented)

A line is an action item candidate if it contains at least one of:

- the word TODO, case-insensitive, as a whole word
- the marker `action:` or the phrase `action item`, case-insensitive
- an @name mention (an `@` followed by a name starting with a letter)
- an unchecked checkbox, `- [ ]` or `* [ ]`, at the start of the line

Additional rules:

- A checked checkbox line, `- [x]` or `* [x]`, never counts. It is treated as done and is excluded even if the line also contains another marker.
- A bare date on its own is not an item. A line must carry one of the markers or an @name above; the date alone never qualifies a line.
- Owner: the first @name on the line, if any. Rows with no @name show `-` as the owner.
- Item text: the line verbatim, trimmed of leading and trailing whitespace, with the markdown checkbox stripped. Nothing else is rewritten.

## Date rules (exactly as implemented)

The first parseable date on the line is the due date. Forms are tried in this order:

1. ISO: `2026-12-05` (YYYY-MM-DD)
2. Slash with year: `12/25/2026` (M/D/YYYY)
3. Slash yearless: `12/25` (M/D)
4. Written month name: `Dec 12`, `December 12`, `Dec 12, 2026`, `December 12, 2026`. Full month names and the standard abbreviations (Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Sept, Oct, Nov, Dec) are supported, with an optional trailing period on the abbreviation.

Yearless forms (`Dec 12`, `12/25`) resolve to the next occurrence on or after `--today`. So with `--today 2026-12-12`, `Dec 20` means 2026-12-20 and `1/15` means 2027-01-15. Dates with an explicit year are used as written, even when they are in the past.

Invalid calendar dates (for example `2026-13-40`) are ignored, not treated as due dates.

## Output and sort rules

The chase page is Markdown with:

- A header showing the notes folder, the `--today` value used, the total item count, and the counts by section (dated items, no date items, overdue items).
- A "Dated items" section: every item with a parsed due date, sorted oldest-due first. Ties break by source file name, then line number. Each row shows the due date, an OVERDUE flag when the due date is before `--today` (blank otherwise), the owner or `-`, the source file, the line number, and the item text.
- A "No date" section at the end: every item with no parsed date, ordered by source file name, then line number. These rows show `no date` in the due column and never carry an OVERDUE flag.

## Real run

Run on a real local notes folder on 2026-12-12:

```
python3 meet_note_chase.py ~/workspace/research_notes/wiki --today 2026-12-12
```

Result: 13 total items, 5 dated items, 8 no date items, 5 overdue items. A sample of extracted items was hand-checked against the source lines with grep (file, line number, owner, and date all matched), including deal-hunting.md line 16, video-production.md line 11, palette-and-color-design.md line 24, agent-memory.md line 14, and social-growth.md line 8.

Excerpt from that run:

```
# MeetNoteChase

- Notes folder: /home/hatch/workspace/research_notes/wiki
- Today: 2026-12-12
- Total items: 13
- Dated items: 5
- No date items: 8
- Overdue items: 5

## Dated items

| Due | Flag | Owner | Source | Line | Item |
| --- | --- | --- | --- | --- | --- |
| 2026-09-30 | OVERDUE | dealsnipers | deal-hunting.md | 16 | - Pinterest @dealsnipers (Trial access PENDING review since 2026-09-30) |
| 2026-10-19 | OVERDUE | noahelhadedy | palette-and-color-design.md | 24 | ## Free font sources (via @noahelhadedy, 2026-10-19) |
```

One honest note on that run: the wiki folder is research notes, not meeting notes, and the extraction rules are literal, so an @handle inside a link or a credit line counts as an @name mention and can pull in lines that are not really tasks. That is the rule working as stated, not a silent filter. On real meeting notes written with TODO, action:, @name, and checkbox markers, the same rules produce the chase list directly.

## Smoke test

```
python3 smoke_test.py
```

The smoke test builds fixture notes in a temp folder with planted items (an overdue TODO with an ISO date, an @name item with a written-form date, an unchecked checkbox with a date, a checked checkbox that must not appear, a bare-date line that must not appear, and no-date items), asserts the exact item texts, counts, parsed dates, owners, source lines, overdue flags, and sort order, and also checks that a folder with no items produces an empty but valid page. It prints a PASS count when all assertions hold.
