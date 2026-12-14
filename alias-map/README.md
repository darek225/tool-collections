# AliasMap

AliasMap verifies a manuscript rename. After you rename a character
(or a place, or any name) from an old form to a new form, it counts
the occurrences of the old form that still remain, per chapter, with
the line numbers where each one still appears, so you can check the
fix landed everywhere. It also counts the new form per chapter, for
contrast, and gives book totals for both forms. If the old form's
total is zero, the report prints the plain line `rename complete`.

Sibling context: NameDrift (batch33) finds the variant pairs, the
spellings in a manuscript that look like drifted versions of one
name. AliasMap is the follow-up step: once you have picked the rename
and applied it, AliasMap verifies the fix by counting what is left
of the old form.

Input is either a single manuscript file, or a folder of chapter
files (the `.md` and `.txt` files in the folder, collected in name
order), such as a folder of chapters produced by a chapter splitting
tool.

## Scope

The backlog pitch described a mapping file of variant pairs. This
release does not do that. The shipped interface is one flag pair,
`--old` and `--new`, for one rename at a time. Run the tool once per
rename.

## Usage

```
python3 alias_map.py <file-or-folder> --old "OldForm" --new "NewForm" [--ignore-case]
```

- `--old "OldForm"`: the old name form to look for. Required.
- `--new "NewForm"`: the new name form, counted for contrast.
  Required.
- `--ignore-case`: match case-insensitively. Matching is
  case-sensitive by default, so a differently cased occurrence is
  not counted unless this flag is given.

Both forms must each be a single token (one word, no spaces). The
report goes to standard output, so it can be saved with a redirect.

## Example

The `sample-chapters/` folder in this directory holds four short
chapters of a sample manuscript. The character was renamed from
Kellan to Kellin. Chapters 1 and 3 use only the new form, chapter 4
has one leftover, and chapter 2 still uses the old form throughout.
Running:

```
python3 alias_map.py sample-chapters --old Kellan --new Kellin > sample-report.txt
```

produces `sample-report.txt`, whose contents are:

```
AliasMap report
Input: sample-chapters
Old form: Kellan
New form: Kellin
Matching: case-sensitive
Matching rule: whole-word tokens are whitespace-separated tokens; punctuation is not stripped, so a token with attached punctuation does not match; multiple occurrences on one line each count

01-arrival.md:
  Kellan: 0 occurrence(s)
  Kellin: 2 occurrence(s)
02-market.md:
  Kellan: 7 occurrence(s), line(s) 3, 4, 5, 6, 7
  Kellin: 0 occurrence(s)
03-letter.md:
  Kellan: 0 occurrence(s)
  Kellin: 3 occurrence(s)
04-departure.md:
  Kellan: 1 occurrence(s), line(s) 4
  Kellin: 2 occurrence(s)

Totals:
  Kellan: 8 occurrence(s)
  Kellin: 7 occurrence(s)
```

## Matching rule

Whole-word token matching, under the book set's counter rule. The
tokenization and counting functions are copied verbatim from
ChapterSplit (batch30) and the file-collection function is copied
verbatim from NameDrift (batch33); the smoke test checks that parity
by comparing the abstract syntax trees of the copied functions
against the originals.

The rule, stated in full:

- A token is a whitespace-separated token, the split used by the
  book set's counter (`count_words` in ChapterSplit).
- Punctuation is not stripped from tokens. A token with punctuation
  attached is a different token, so a sentence-final `Kellan.` and
  a comma form `Kellan,` do not match the old form `Kellan`. This
  is the inherited book set rule, documented here rather than
  silently changed: a leftover that only ever appears with
  punctuation attached will not be counted, so check the line
  numbers the report does give and keep the rule in mind when a
  count looks lower than expected.
- Matching is case-sensitive by default. With `--ignore-case`,
  tokens and forms are compared lowercased.
- Multiple occurrences on one line each count. A line with at
  least one old-form occurrence is listed once in that chapter's
  line numbers.

## Counted is not judged

A variant that is also a real word is counted as found and left to
the writer's judgment, never auto-judged. The same applies if the
old form legitimately names a different character or place in some
chapters: every bare-token occurrence of the old form is reported
with its line numbers, and the writer decides which ones are true
leftovers.

## Exit codes

- `0`: the report was produced. A report with old-form leftovers is
  still exit 0; the counts are the result.
- `2`: a clean input error, printed as one error line on standard
  error with no traceback: a missing input path, a missing `--old`
  or `--new` flag, a form that is not a single token, an empty
  folder (no `.md` or `.txt` files), or a file that cannot be read
  or decoded as UTF-8.

## Files

- `alias_map.py`: the tool. Single file, Python standard library
  only.
- `smoke_test.py`: self-test with planted fixture chapters. Run
  `python3 smoke_test.py`; it exits nonzero on failure and prints
  its assertion count on success.
- `sample-chapters/`: the four-chapter demo manuscript above.
- `sample-report.txt`: the output of the example command above.

## Requirements

Python 3. No third-party packages.
