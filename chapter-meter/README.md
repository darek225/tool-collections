# ChapterMeter

ChapterMeter reports word counts for a folder of manuscript files. For each
file it shows the word count, the target if one applies, a 20 character
progress bar, and a percent. After the table it prints total words, the
total target and overall percent if a target was set, and the estimated
reading time. It is a single Python 3 file and uses only the standard
library.

## Usage

```
python3 chapter_meter.py <folder> [--target N] [--chapter-target N] [--wpm N]
```

- `<folder>`: folder holding the manuscript files.
- `--target N`: total-book word target. The totals line reports progress
  against it.
- `--chapter-target N`: word target applied to every chapter.
- `--wpm N`: reading speed in words per minute for the reading time
  estimate. Default 200.

If the folder does not exist, or it holds no manuscript files, the tool
prints a plain error message and exits nonzero. No traceback.

## Counting rules

These are the rules exactly as implemented.

- Only `.md` and `.txt` files in the folder are processed. Subfolders are
  not entered; processing is non-recursive. Files are processed sorted by
  filename.
- YAML frontmatter is excluded: if a file starts with a `---` line,
  everything up to the next `---` line is skipped before counting.
- For Markdown files, before counting:
  - Fenced code blocks (lines between ``` fences) are removed entirely.
  - Image syntax `![alt](url)` is removed entirely and counts zero.
  - Link syntax `[text](url)` is replaced by just the text, so the link
    text counts and the URL does not.
  - HTML tags are stripped.
  - Leading heading markers (`#`) are stripped.
  - Emphasis and inline code markers (`*`, `_`, backtick) are stripped.
- For `.txt` files, no markup stripping is done.
- A word is a whitespace-separated token that contains at least one
  alphanumeric character. Tokens like `---`, `***`, or `#` on their own
  are not words.

## Targets and precedence

- If a `targets.txt` file exists in the folder, each line has the form
  `filename: N` and sets the target for that one file.
- Precedence per file: a `targets.txt` entry wins over `--chapter-target`.
  `--chapter-target` applies to any file with no `targets.txt` entry.
- `--target` is separate: it sets the total-book target used in the
  totals line only.
- Fallback rule: if no target applies to a chapter, its bar and percent
  show that chapter's share of the total words instead of progress
  toward a target.

## Progress bar and reading time

- The bar is 20 characters wide, built from `#` for the filled part and
  `-` for the empty part, plain ASCII only. Percent is printed to one
  decimal place.
- Reading time is total words divided by `--wpm`, rounded to the nearest
  minute, printed as hours and minutes, for example `12h 13m`.

## Real example: the book workspace

Run against `~/workspace/book-edit` on 2026-12-12, with
`--target 80000`. That folder holds the book manuscript plus working
notes, and the tool treats every `.md` file in it as a chapter, which is
fine for a progress snapshot:

```
file                                words  target  bar                   percent
STATE.md                             5335       -  #-------------------  3.6%
audit.md                             7672       -  #-------------------  5.2%
conventions.md                        329       -  --------------------  0.2%
cut-inventory.md                     8116       -  #-------------------  5.5%
manifesto.md                          486       -  --------------------  0.3%
manuscript-original.md              21679       -  ###-----------------  14.8%
manuscript-v2.bak-pre-flow-pass.md  26513       -  ####----------------  18.1%
manuscript-v2.bak-pre-opening.md    26386       -  ####----------------  18.0%
manuscript-v2.md                    26786       -  ####----------------  18.3%
manuscript.md                       20972       -  ###-----------------  14.3%
outline.md                            528       -  --------------------  0.4%
proposals.md                          436       -  --------------------  0.3%
role-4-acquiring-editor.md            362       -  --------------------  0.2%
style-guide.md                        977       -  --------------------  0.7%
total words: 146577 | total target: 80000 | overall: 183.2% | reading time: 12h 13m
```

Totals: 14 files, 146,577 words, 183.2% of an 80,000 word target, and a
reading time of 12h 13m at the default 200 wpm. No file had a chapter
target in this run, so each bar shows share of total, per the fallback
rule above.

### Spot check against wc -w

For `manifesto.md` in that folder:

- `wc -w` reports 511.
- ChapterMeter reports 486.
- Difference: 25 words.

The difference is exactly the counting rules. The file contains 25
whitespace-separated tokens with no alphanumeric character in them:
heading markers (`#`, `##`), bullet dashes (`-`), and arrows (`->`).
`wc -w` counts every whitespace-separated token; ChapterMeter counts
only tokens with at least one alphanumeric character. So ChapterMeter
comes in at or below `wc -w` on Markdown files, and the gap is the
markup-only tokens (plus, on other files, anything removed by code block,
image, and frontmatter exclusion).

## Smoke test

```
python3 smoke_test.py
```

Builds fixture chapters with hand-counted word counts (markup cases
included: a fenced code block, a link, an image, frontmatter, non-word
tokens, a `.txt` file) and asserts exact per-file counts, the exact
total, exact percent against a target, reading time, `targets.txt`
precedence over `--chapter-target`, and the no-target bar fallback.
Prints a PASS count when all assertions hold.
