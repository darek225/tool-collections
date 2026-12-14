# ChapterOrder

Check the numbering of a folder of chapter files: list the chapters in order and report gaps, duplicates, unnumbered files, and title/filename mismatches.

ChapterOrder is the checker counterpart to ChapterSplit (batch30), which writes chapter files named `NN-slug.md`: a zero-padded two-digit number, a hyphen, then a slug, for example `00-preface.md` and `01-the-gate-at-dawn.md`. ChapterOrder reads a folder written that way (by ChapterSplit or by hand) and tells you whether the sequence is clean before you assemble, publish, or hand the manuscript on.

## Usage

```
python3 chapter_order.py CHAPTER_FOLDER
```

- `CHAPTER_FOLDER`: the folder to check. Only regular files whose names end in `.md` or `.txt` (case-insensitive) are considered; subfolders and all other files are ignored.

## Numbering rules

- A file's number is the integer value of the leading digits at the start of its filename. Zero padding is ignored, so `1`, `01` and `001` are all the number 1, and `07a-first-seven.md` is number 7.
- Files are sorted by (number, filename), so ties between files with the same number are broken by name.
- A file with no leading digits is unnumbered. Unnumbered files are listed last, under their own heading, and are also listed as a problem.
- Gaps are the numbers missing between the lowest and highest numbered files. A sequence that starts at 0 (a preface) or at 1 are both fine; only holes inside the range count.
- A title number comes from the file's first H1 line (the first line starting with `# `), when that H1 itself carries a number. Recognised patterns: `# 3. Title`, `# 3 Title`, `# 3`, `# Chapter 3: Title` and `# Chapter 3`. If the title number disagrees with the filename number, that is a title/filename mismatch, and the report shows both numbers. An H1 with no number is normal (ChapterSplit's own H1s carry no numbers) and is never a finding.

## Report

The report has three parts:

1. The ordered list as found: number and filename for each numbered file, sorted by (number, filename), then the unnumbered files under their own heading.
2. A PROBLEMS section listing, in order: gaps (the missing numbers), duplicates (the number and every file carrying it), unnumbered files, and title/filename mismatches (filename number and title number both shown).
3. If there are no problems, the PROBLEMS section prints one line instead: `sequence complete: N chapters, no gaps, no duplicates`, with N the numbered count.

The numbering rules are also stated in the report header.

## Example

Demo: `demo-chapters/` is a copy of ChapterSplit's sample output folder (6 files, `00-preface.md` to `05-the-far-side.md`). Its H1s carry no numbers, `00-preface.md` has no H1 at all, and `02-what-the-ledger-says.md` has a later line `# not a chapter` that is not its first H1, so none of those are findings.

```
$ python3 chapter_order.py demo-chapters
```

Output (also saved as `sample-report.txt`):

```
ChapterOrder Report
===================
Folder: demo-chapters
Files considered: regular files ending in .md or .txt (case-insensitive); all other files ignored.
Numbering rules: a file's number is the leading digits at the start of its filename; zero padding is ignored (1, 01 and 001 are all 1); files are sorted by (number, filename), so ties are broken by name; files with no leading digits are unnumbered.

Ordered chapters:
0: 00-preface.md
1: 01-the-gate-at-dawn.md
2: 02-what-the-ledger-says.md
3: 03-the-well-at-kestrel.md
4: 04-salt-weather.md
5: 05-the-far-side.md

Unnumbered files:
(none)

PROBLEMS
--------
sequence complete: 6 chapters, no gaps, no duplicates
```

Exit code 0.

A second demo, `demo-problem/` (files numbered 1, 2, 4, 4, 5), shows the problem output; its report is saved as `sample-report-problem.txt`:

```
PROBLEMS
--------
gaps: missing number(s): 3
duplicate number 4: 04-fourth-a.md, 04-fourth-b.md
```

Exit code 1.

## Exit codes

- 0: no problems found.
- 1: problems found (gaps, duplicates, unnumbered files, or title/filename mismatches).
- 2: usage or IO error, for example a missing folder or a path that is not a folder. A one-line error goes to stderr, never a traceback.

## Limits

- The tool judges filenames and H1 numbers only, never prose contents. It does not read chapter text beyond scanning for the first H1 line, and a file that is not valid UTF-8 is judged by its filename only.
- A deliberately unnumbered interlude is a finding for the writer to dismiss, not an error the tool can judge. The same goes for a deliberate gap or a front-matter piece numbered 0: the tool reports the sequence as it finds it.
- Only the first H1 line is checked for a title number. Numbered H2 headings, numbers later in the H1 (for example `# The 3rd Gate`), and numbers in frontmatter are not title numbers.
- Files that are not `.md` or `.txt` are ignored completely, so a stray `03-notes.docx` neither fills a gap nor counts as a duplicate.

## Files

- `chapter_order.py`: the tool, single file, Python standard library only.
- `smoke_test.py`: assertion suite covering a clean 01 to 05 folder, a gap at 3 with a duplicate at 7, an unnumbered file plus a title/filename mismatch, and a missing folder (exit 2, no traceback).
- `demo-chapters/`: copy of ChapterSplit's sample output, used in the example above.
- `demo-problem/`: small fixture folder with a gap and a duplicate.
- `sample-report.txt`, `sample-report-problem.txt`: the two demo reports.

Run the tests with `python3 smoke_test.py`.
