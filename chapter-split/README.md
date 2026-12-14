# ChapterSplit

ChapterSplit splits a one-file Markdown manuscript into
per-chapter files on H1 headings and prints a manifest whose
word counts tie out exactly to the whole-file count. It is
for a writer who keeps a whole draft in one file and wants
one file per chapter, with a count that can be checked
against the original instead of trusted.

## Usage

    python3 chapter_split.py <manuscript.md> [--out DIR] [--level 1|2] [--force]

- `<manuscript.md>`: the manuscript to split.
- `--out DIR`: the folder the chapter files are written to.
  Default: a folder named `chapters` next to the input file.
- `--level 1|2`: the heading level to split on. Default 1
  (H1 headings, lines starting with `# `). `--level 2`
  splits on H2 headings (`## `) instead; H1 lines then stay
  inside the text like any other line.
- `--force`: allow overwriting existing chapter files. See
  the no-overwrite rule below.

A heading inside a fenced code block is not a chapter
break. Fence state is tracked line by line while splitting,
with the same rule the counter uses.

## Output files

Chapter files are numbered in manuscript order, with a slug
taken from the heading text (lowercased, non-alphanumeric
runs replaced with hyphens, capped at 50 characters):

    01-the-gate-at-dawn.md
    02-what-the-ledger-says.md

Text before the first heading at the split level becomes
`00-preface.md` when it contains any non-whitespace text,
and it is a line in the manifest like every other file.

A file with no heading at the split level at all is not an
error: the tool writes a single `01-<name>.md` copy of the
whole input (the name comes from the input file's own name)
and the manifest says no chapters found.

## The frontmatter rule

YAML frontmatter (a `---` block at the very start of the
file) is kept verbatim at the start of chapter 1's file,
even when a preface file is also written; the preface file
does not get the frontmatter. Frontmatter is not counted in
any chapter's words: the counting rules exclude it, and the
manifest names it as a 0-word adjustment line so the
tie-out shows where it went.

## Counting rules and the tie-out

Word counting is copied from DraftGauge, so the rules are
identical: YAML frontmatter is excluded, fenced code blocks
are removed, link syntax keeps its link text (the URL is
not counted), images count zero, and a word is a
whitespace-separated token containing at least one
alphanumeric character.

A chapter's word count is the count of its own body text,
heading line included: the counter strips the `#` markers
and counts the heading text as words, exactly as it does in
the whole file. Split points are never inside a fenced code
block, so every segment starts outside a fence in both the
whole file and its own file, and the segment counts sum to
the whole-file count by construction, not by correction.

The manifest prints one line per written file with its word
count, then the tie-out block: the chapters sum, the named
adjustment lines (chapter headings 0, frontmatter 0, fenced
code 0, each with the reason it is 0), the whole-file count,
and a final line stating that the counts tie out exactly or
reporting the difference. If the difference were ever
nonzero the tool would exit nonzero rather than print a
clean manifest over a bad split.

## The no-overwrite rule

The tool never overwrites an existing file without an
explicit `--force`. All target names are checked before
anything is written: if any target file already exists and
`--force` was not given, the tool writes nothing, prints a
one-line error naming the existing file, and exits nonzero.

A missing or undecodable input file likewise prints a
one-line error and exits nonzero. There is no traceback.

## Real example: the demo manuscript

`sample-manuscript.md` in this folder is a five-chapter
sample (plus a short preface) with YAML frontmatter and one
fenced code block containing a fake `# not a chapter` line.
The demo was run with exactly this command:

    python3 chapter_split.py sample-manuscript.md --out sample-chapters > sample-manifest.txt

It wrote six files into `sample-chapters/`: `00-preface.md`
(25 words), `01-the-gate-at-dawn.md` (114),
`02-what-the-ledger-says.md` (126, the chapter holding the
fenced block; the fake heading created no chapter),
`03-the-well-at-kestrel.md` (154), `04-salt-weather.md`
(157), and `05-the-far-side.md` (131). The chapters sum is
707 words, all three adjustment lines are 0, the whole-file
count is 707 words, and the final line of
`sample-manifest.txt` states that the counts tie out
exactly. The frontmatter sits at the top of
`01-the-gate-at-dawn.md` and is counted in none of the
files.

## Smoke test

    python3 smoke_test.py

Plain asserts with a count; it exits nonzero on the first
failure and prints a total when all pass. The fixtures are
small and their word counts are hand-counted in the test
file's docstring, independently of the tool: a three-chapter
manuscript with frontmatter and a fenced fake heading, a
preface manuscript, a no-H1 manuscript, an H2 split, the
overwrite rule (fails without `--force`, succeeds with it),
and the missing-input case. 34 assertions in all.

## Scope limits

- Splitting is at one heading level only (H1 by default, H2
  behind the flag). Deeper structure stays inside its
  chapter.
- Fences are tracked with the simple line rule the counter
  uses: a line whose stripped form starts with three
  backticks toggles the fence. Tilde fences and fences
  indented inside lists are not treated specially, in the
  split or in the count, so the two stay consistent.
- A chapter heading with no slug-safe characters gets a
  generated slug (`chapter-N`). Two headings that slugify
  to the same text still get different files, because the
  number prefix differs; the second run over the same
  output folder is what the no-overwrite rule governs.
- The tool writes plain copies of the manuscript text. It
  does not renumber headings, fix links between chapters,
  or update a table of contents.

## Requirements

Python 3, standard library only (argparse, re, sys,
pathlib). No install step, no network.
