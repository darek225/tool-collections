# DraftDelta

DraftDelta compares two drafts and reports the change in numbers,
never a prose diff. Give it two files, or two folders of Markdown
files, and it prints words before, words after, and the signed
delta per file and in total, the files added and removed, and the
biggest gainer and biggest shrinker. The report header carries the
honesty line from the pitch: DraftDelta counts change, never
quality. A draft can grow by 400 words and get worse; the numbers
only say how much changed.

It is a single Python 3 file and uses only the standard library.

## Usage

```
python3 draft_delta.py <old> <new> [--pattern GLOB] [--recursive]
```

- Both arguments are files, or both are folders. A file against a
  folder is a clean error with a nonzero exit, never a traceback.
- Folder mode matches files by relative path. The default pattern
  is `*.md`; `--pattern GLOB` changes it and `--recursive` recurses
  into subfolders, mirroring DraftGauge's file listing behavior.
- A file only in the new folder is ADDED. A file only in the old
  folder is REMOVED. A file in both gets a delta row, unless its
  delta is zero (see the unchanged rule below).
- A file that cannot be decoded as UTF-8 in folder mode is skipped
  with a note on stderr and excluded from every category. In file
  mode it is a clean error.

## Counting rules and parity with DraftGauge

The counting functions in `draft_delta.py` (`strip_frontmatter`,
`strip_fenced_code_blocks`, `strip_markdown`, `count_words`,
`heading_levels`, `analyze_text`, and `list_draft_files`) are
copied verbatim from DraftGauge (`batch23/draft-gauge`), so the
two tools can never disagree about what a word is. The smoke test
proves the copy two ways: an AST source comparison of each copied
function against DraftGauge's file, and an output comparison where
both tools' counters run on one shared fixture text and must
produce the same count.

The rules, exactly as implemented:

- YAML frontmatter is excluded: if a file starts with a `---`
  line, everything up to the next `---` line is skipped.
- Fenced code blocks (lines between ``` fences) are removed
  entirely, so editing code alone moves the count by zero.
- Image syntax `![alt](url)` is removed entirely and counts zero.
- Link syntax `[text](url)` is replaced by just the text, so the
  link text counts and the URL does not. Changing a URL alone
  moves the count by zero.
- HTML tags are stripped. Leading heading markers are stripped.
  Emphasis and inline code markers are stripped.
- A word is a whitespace-separated token that contains at least
  one alphanumeric character.

## Report format

- Header: the old and new paths, the mode, the pattern and
  recursive flag in folder mode, the honesty line, and the
  counting rules in one line.
- A per-file table: file, before, after, delta. Deltas always
  carry a sign (`+4`, `-3`, `+0`). Rows are sorted by file name.
- A totals row. Totals cover every file on each side: matched
  files, added files on the after side, removed files on the
  before side, and unchanged files on both sides. The totals
  delta is the true net change between the two drafts.
- A summary line: matched, added, removed, and unchanged counts.
- Biggest gainer: the matched file with the largest positive
  delta. Biggest shrinker: the matched file with the largest
  negative delta. Added and removed files do not compete; they
  are listed separately. Ties go to the first file in sorted
  order. If no matched file grew, the gainer line says so, and
  likewise for the shrinker.
- The added list (with each file's word count) and the removed
  list (with each file's word count before removal).

## The unchanged rule

A matched file with a zero word delta gets no table row. All
zero-delta matched files are collapsed into one line at the end
of the report: `unchanged files: N (name1, name2)`. Their words
still count in the totals row, on both sides equally. Note that
zero delta means the word count is unchanged under the counting
rules, not that the file is byte-identical: a code-only edit, a
URL-only edit, and a frontmatter-only edit all land here, by
design.

## Real example: the demo pair in this folder

`draft-v1.md` and `draft-v2.md` are a short original chapter
excerpt and its revision: the first paragraph grows, the supplies
paragraph is cut, the fenced notes block gains a word (which
counts zero), and the last paragraph grows. Run:

```
python3 draft_delta.py draft-v1.md draft-v2.md > sample-report.txt
```

The kept report, `sample-report.txt`:

```
DraftDelta report
old: draft-v1.md
new: draft-v2.md
mode: files
honesty: DraftDelta counts change, never quality. A draft can grow by 400 words and get worse; these numbers only say how much changed.
counting rules: fenced code blocks removed; link text counts, URLs do not; images count zero; YAML frontmatter excluded; a word is a token containing at least one alphanumeric character

file         before  after  delta
draft-v2.md      73    103    +30
totals           73    103    +30

matched files: 1 | added: 0 | removed: 0 | unchanged: 0
biggest gainer: draft-v2.md (+30 words)
biggest shrinker: none (no matched file shrank)
added files (0): none
removed files (0): none
unchanged files: 0
```

Totals: 73 words before, 103 after, delta +30. The +30 is prose
only: the first paragraph gained 9 words, the supplies paragraph
lost 4, and the last paragraph gained 25, while the added word in
the fenced notes block counted zero, exactly as the rules say.

## Smoke test

```
python3 smoke_test.py
```

Builds fixtures in a temp dir with hand-counted expectations:
a prose edit with a known +2 delta; a fenced-code-only change, a
link URL change, an added image, and a frontmatter-only change,
each asserted at exactly zero delta; a folder pair with one file
added, one removed, one gainer (+3), one shrinker (-3), and one
unchanged file, with exact totals (14 before, 14 after, +0), the
gainer and shrinker names, and the added and removed lists
asserted exactly; the mismatched file-versus-folder error; and
the counting parity checks against DraftGauge described above.
Prints a PASS count when all assertions hold and exits nonzero
on any failure.
