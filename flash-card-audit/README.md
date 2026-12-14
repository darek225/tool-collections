# FlashCardAudit

FlashCardAudit reads flashcard deck files and reports structural
defects: duplicated fronts, empty sides, oversized sides, and lines
that do not parse as cards at all. Single Python file, standard
library only.

It checks structure, never content quality. It does not judge whether
a card is correct, well written, or worth studying, and the report
says so at the top.

## Input format

One card per line:

```
front<TAB>back
```

- In a `.csv` file, cards are parsed with the csv module as
  `front,back`.
- In any other file, lines are split on the first tab. If a line has
  no tab but has a comma, the first comma is the separator.
- A line with no separator at all is a malformed line. It is counted
  and listed by line number, and it is not counted as a card.
- Blank lines are skipped and are not counted as cards.
- Front and back are stripped of surrounding whitespace before the
  checks run.
- Plain CSV with a header row: a `.csv` file whose first row is
  `front,back` (any case) has that row treated as a header and
  skipped. It is not a card and not malformed. Headerless CSV works
  exactly as before.
- Anki export (`.txt`): an Anki plain text export starts with
  header lines such as `#separator:tab`, `#html:false`, and
  `#columns:Front<TAB>Back<TAB>Tags`. Those `#` lines are metadata:
  skipped, never cards, never malformed, so an export copied
  straight out of Anki audits cleanly. The `#separator:` header
  (tab, comma, or pipe) picks how card lines are split. A card line
  then has the front in field 1 and the back in field 2; any
  further fields (the Tags column and anything after it) are
  ignored, so two export lines that differ only in tags are still
  exact duplicates of each other. A card line with fewer than two
  fields is malformed, counted and listed by line number like any
  other malformed line. Without a `#separator:` header, a `.txt`
  file is read with the family rules above, unchanged. The loader
  is shared verbatim with DeckMerge, so both tools read every
  format the same way.

The input path can be a single deck file, or a folder. In folder
mode every `.txt`, `.tsv`, and `.csv` file in the folder is audited
as one deck, in file name order, and the report ends with totals
across all decks.

A missing input path prints a one-line error and exits nonzero, with
no traceback.

## The checks

1. Duplicate fronts: the exact same front text (after stripping
   whitespace) on 2 or more cards. Each duplicated front is listed
   with its count.
2. Near-duplicate fronts: fronts that match after normalization
   (lowercase, internal whitespace collapsed, trailing punctuation
   from the set . , ; : ! ? stripped) but are not exact duplicates.
   An exact-duplicate group is not also reported here.
3. Empty backs: front present, back empty or whitespace only.
4. Empty fronts: back present, front empty. The card still counts
   toward the card total.
5. Long fronts: front longer than `--max-front-chars` characters
   (default 120), flagged as a paragraph on a card front.
6. Back repeats front: back text equals front text after stripping,
   compared case-insensitively. A card that teaches nothing.
7. Long backs: back longer than `--max-back-chars` characters
   (default 400), counted against a stated limit, flagged not judged.

Each check is reported with a count and the offending fronts listed,
up to 10 examples per check per deck, with the rest counted in a
summary line. A clean deck prints its counts as zero, stated plainly.

## How to run

```
python3 flash_card_audit.py sample-deck.txt
python3 flash_card_audit.py path/to/deck-folder
python3 flash_card_audit.py deck.txt --max-front-chars 80 --max-back-chars 300
```

## Sample run

`sample-report.txt` is the real output of running the tool on the
bundled sample deck:

```
python3 flash_card_audit.py sample-deck.txt
```

The sample deck has 20 cards on statics, materials, thermodynamics
basics, and machining. The audit found 1 duplicate front ("Stress",
on 2 cards) and 1 empty back ("Fatigue limit", line 20). Every other
check came back zero, and there were 0 malformed lines.

## Anki sample

`sample-deck-anki.txt` is a small Anki export with the standard
`#` header lines and a Tags third field:

```
python3 flash_card_audit.py sample-deck-anki.txt
```

It audits as 4 cards and 0 malformed lines (the three header lines
are skipped): 1 duplicate front (`Normal stress` twice, differing
only in the tags field) and 1 empty back (`Fatigue limit`, line 7
of the file, counting the header lines).

## Files

- `flash_card_audit.py`: the tool.
- `smoke_test.py`: builds fixture decks in a temp dir planting exactly
  one of each defect, checks every count exactly, and checks folder
  mode totals. Run it with `python3 smoke_test.py`.
- `sample-deck.txt`: sample study deck, 20 cards, tab-separated.
- `sample-report.txt`: the output of running the tool on the sample.
- `sample-deck-anki.txt`: small Anki export sample with header
  lines and a tags field.

## Requirements

Python 3. Standard library only. No dependencies to install.
