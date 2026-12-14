# CastList

CastList builds a cast list from a manuscript: every extracted name
that appears at least a set number of times, with total mentions,
per-chapter counts, and its first appearance. A second section,
VANISHES, lists names that appear only once or twice and whose last
appearance falls in the first half of the book: characters who walk
on early and never come back.

Input is either a single text or markdown file, or a folder of
chapter files (the `.md` and `.txt` files in the folder, sorted by
file name with a numeric prefix first when present).

## Usage

```
python3 cast_list.py <file-or-folder> [--min N]
```

- `--min N`: a name needs at least N mentions to appear in the cast
  list. Default is 3. Values below 1 are rejected. The VANISHES
  section does not use `--min`; it always covers names with exactly
  1 or 2 mentions.

The report goes to standard output, so it can be saved with a
redirect.

## Example

The `sample-chapters/` folder in this directory holds four short
chapters with a planted cast: Mara is the major name, Elena is a mid
name, and Tomas appears exactly twice in chapter 1 and never again.
Running:

```
python3 cast_list.py sample-chapters > sample-report.txt
```

produces `sample-report.txt`, whose contents are:

```
CastList report
Input: sample-chapters
Minimum mentions for cast list: 3
Files scanned: 4
Distinct names found: 3
Extraction is heuristic: candidates are capitalized words (length 3 or more, first letter uppercase). Places and capitalized common words can appear. The sheet is a reference to prune, never a verdict.
First-half rule: for folder input, chapters are taken in collect_files order and the first half is the chapters at positions 1..floor(n/2) when n >= 2; for single-file input, the first half is the first floor(total_lines/2) lines.

CAST LIST (mentions >= 3)
Names in cast list: 2
1. Mara: 8 mention(s)
   chapters: 01-arrival.md: 2; 02-market.md: 2; 03-river.md: 2; 04-return.md: 2
   first appearance: 01-arrival.md line 1
   last appearance: 04-return.md line 2
2. Elena: 4 mention(s)
   chapters: 01-arrival.md: 1; 02-market.md: 2; 03-river.md: 1
   first appearance: 01-arrival.md line 4
   last appearance: 03-river.md line 1

VANISHES (1 or 2 mentions, last appearance in the first half)
Names in vanishes: 1
1. Tomas: 2 mention(s)
   chapters: 01-arrival.md: 2
   first appearance: 01-arrival.md line 2
   last appearance: 01-arrival.md line 3
```

Headline numbers from the demo: Mara has 8 mentions across all four
chapters, Elena has 4 mentions across three chapters, and Tomas is
the one vanishing name, with 2 mentions in chapter 1 and none after.

## What counts as a name

The extraction rule is copied from NameDrift. A candidate is a word
of length 3 or more whose first letter is an uppercase letter. Words
are runs of letters, optionally with an internal apostrophe.
Occurrences are recorded as (chapter name, line number).
Sentence-initial words are counted like any other capitalized word,
with no special handling.

## The first-half rule

- Folder input: chapters are taken in collect_files order. When
  there are n chapters and n is at least 2, the first half is the
  chapters at positions 1..floor(n/2). For n = 4 that is chapters 1
  and 2. A name vanishes if its last appearance is in one of those
  chapters and it appears in no later chapter.
- Single-file input: the first half is the first
  floor(total_lines/2) lines. A name vanishes if its last appearance
  is on one of those lines.

If no name qualifies, the VANISHES section says so.

## Limits

- The extraction is heuristic. Places and capitalized common words
  can appear alongside real character names, and sentence-initial
  words add noise. The sheet is a reference to prune, never a
  verdict.
- Only words of length 3 or more starting with an uppercase letter
  are candidates, so short names and lowercase spellings are missed.
- A name that changes spelling mid-book is counted as two separate
  names.
- The tool counts mentions only. It cannot tell a speaking character
  from a name mentioned in passing.

## Files

- `cast_list.py`: the tool. Single file, Python standard library
  only.
- `smoke_test.py`: self-test with planted fixture manuscripts,
  covering exact counts, per-chapter counts, first appearances, sort
  order, the vanishes cases, single-file mode, error handling, and
  an AST parity check that the copied extraction code matches
  NameDrift. Run `python3 smoke_test.py`; it exits nonzero on
  failure.
- `sample-chapters/`: the four-chapter demo manuscript above.
- `sample-report.txt`: the output of the example command above.

## Requirements

Python 3. No third-party packages.
