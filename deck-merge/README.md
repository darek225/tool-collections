# DeckMerge

DeckMerge merges two flashcard decks in the audit format into one
deck file, plus a report on stdout. Deck A is the base deck. Deck B
is merged into it.

## Deck format

One card per line: front, a TAB, then back. In a .csv file the
format is front,back, read with the csv module, and extra commas
belong to the back. Blank lines are skipped. A line with no
separator is malformed: it is counted and listed by line number in
the report, and it is not a card. Fronts and backs are stripped of
surrounding whitespace.

Two more input shapes are supported:

- Plain CSV with a header row: a .csv file whose first row is
  `front,back` (any case) has that row treated as a header and
  skipped. It is not a card and not malformed. A headerless CSV
  works exactly as before.
- Anki export (.txt): an Anki plain text export starts with header
  lines such as `#separator:tab`, `#html:false`, and
  `#columns:Front<TAB>Back<TAB>Tags`. Those `#` lines are metadata:
  skipped, never cards, never malformed. The `#separator:` header
  (tab, comma, or pipe) picks how card lines are split. A card line
  then has the front in field 1 and the back in field 2; any
  further fields (the Tags column and anything after it) are
  ignored, so a card whose Anki back matches deck A's back counts
  as a duplicate even though the export line carries tags. A card
  line with fewer than two fields is malformed, counted and listed
  by line number like any other malformed line. Without a
  `#separator:` header, a .txt file is read with the family rules
  above, unchanged.

The loader is shared with FlashCardAudit on purpose: `parse_deck`
in `deck_merge.py` is copied verbatim from FlashCardAudit's
`flash_card_audit.py`, including its docstring, and the smoke test
proves the copy by comparing the function's source AST against the
original file's. The two tools can never disagree about what a
card is.

## Merge rules

Matching is on the exact front string after the loader's
stripping. The rules are:

- Same front in both decks, same back: one copy in the merged
  deck, counted as a duplicate.
- Same front in both decks, different backs: a conflict. The
  merged deck keeps deck A's version. Deck A wins conflicts.
  The conflict is always listed in the report's conflicts section
  with the front and both backs quoted verbatim, deck A's back
  labeled deck A and deck B's back labeled deck B. Deck B's
  version is never silently dropped; it lives in the conflicts
  list.
- Fronts only in deck B: added to the merged deck, counted as
  added.
- Fronts only in deck A: kept, part of the kept from A count.
- Within one deck, if the same front appears more than once, the
  first occurrence is that deck's version. Later occurrences are
  counted and reported as within-deck repeats.
- Near-duplicates (case or punctuation variants of a front) are
  NOT merged. They are different fronts under the exact matching
  rule.

## Output

The merged deck is canonical front<TAB>back lines: deck A's cards
in A's order first, then deck B's added cards in B's order.

- `--out FILE` is where the merged deck goes.
- Without `--out`, the merged deck is written to `merged-deck.txt`
  in the current directory, and the report says so.

The report on stdout gives: deck A card count, deck B card count,
malformed line counts per deck (with line numbers), merged total,
and the counts kept from A, added from B, duplicates, conflicts,
and within-deck repeats, followed by the conflicts section.

A missing input file is a clean error: one line, nonzero exit,
no traceback.

## Usage

    python3 deck_merge.py deck-a.txt deck-b.txt --out merged.txt
    python3 deck_merge.py deck-a.txt deck-b.txt

## Demo

Deck A is FlashCardAudit's sample deck, referenced by path and
not copied:

    ~/workspace/overnight-tools/batch25/flash-card-audit/sample-deck.txt

Deck B is `sample-deck-b.txt` in this folder: 6 cards that plant,
against the sample deck, one exact duplicate (`Strain`, same
back), one conflict (`Hooke's law`, a different back), and four
new cards (Poisson's ratio, Bulk modulus, Thermal expansion,
Creep). Run the demo with:

    python3 deck_merge.py ~/workspace/overnight-tools/batch25/flash-card-audit/sample-deck.txt sample-deck-b.txt --out sample-merged.txt > sample-report.txt

The merged deck is kept as `sample-merged.txt` and the report as
`sample-report.txt`. The demo's real counts:

- Deck A cards: 20
- Deck B cards: 6
- Malformed lines: 0 in deck A, 0 in deck B
- Kept from A: 19 (the sample deck has 20 cards, but `Stress`
  appears twice in it, so its second occurrence is a within-deck
  repeat and only the first occurrence is deck A's version)
- Added from B: 4
- Duplicates: 1 (`Strain`)
- Conflicts: 1 (`Hooke's law`; deck A's back is in the merged
  deck, deck B's back is quoted in the report's conflicts section)
- Within-deck repeats: 1 in deck A (`Stress`, line 16), 0 in deck B
- Merged total: 23

## Anki and CSV demo

Two extra sample deck B files ship in this folder:

- `sample-deck-anki-b.txt`: an Anki export with the standard `#`
  header lines and a Tags third field. Merging it against the
  sample deck A:

      python3 deck_merge.py ~/workspace/overnight-tools/batch25/flash-card-audit/sample-deck.txt sample-deck-anki-b.txt --out merged-anki.txt

  reports Deck B cards: 2 and Malformed lines: 0 (the headers are
  skipped), Duplicates: 1 (`Strain`, matched even though its export
  line carries a tags field), Added from B: 1 (`New Anki card`,
  whose merged line is `New Anki card<TAB>A card that only exists
  in the Anki export.` with no tags text in the back).

- `sample-deck-csv-b.csv`: a plain CSV deck with a `front,back`
  header row and one quoted back containing a comma. The same
  merge with this file as deck B reports Deck B cards: 2 (the
  header is not a card), Duplicates: 1 (`Strain`), Added from B: 1
  (`Csv only card`, back read whole: `A card with a comma, inside
  its back`).

## Smoke test

    python3 smoke_test.py

The fixture decks plant exactly one exact duplicate, one
conflict, one B-only card, one A-only card, one within-B repeat,
and one malformed line in deck B (line 6). The test asserts the
merged deck contents line by line (deck A's conflict version
present, deck B's conflict version absent from the deck), the
counts (added, duplicates, conflicts, repeats, malformed), that
the conflicts section contains both backs verbatim, and that the
AST verbatim-loader check passes. A CSV fixture pair also
exercises the csv path with a comma inside a back, and the
missing-file and default-out cases are covered. It prints PASS
and the assertion count on success, and exits nonzero on failure.

## Requirements

Python 3, standard library only. No install step.
