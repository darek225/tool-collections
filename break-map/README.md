# BreakMap

BreakMap draws, for each chapter of a manuscript, where the scene breaks fall: one line per chapter with the chapter word count, each break position as a percent of the chapter, and the word counts of the segments between breaks. It is a single-file Python 3 tool using only the standard library.

## Usage

```
python3 break_map.py <file-or-folder>
```

The report goes to stdout. Errors print one line starting with "error:" to stderr and exit with code 2, with no traceback.

Input can be:

- A single manuscript file (`.md` or `.txt`). It is split into chapters on H1 headings. Lines before the first H1, if they contain any words, form a chapter named "Preface". If there are no H1 headings, the whole file is one chapter named by the file stem.
- A folder of chapter files. The `.md` and `.txt` files in the folder are taken in file name order, with a numeric prefix sorted first when present, and each file is one chapter named by its file name.

## Scene break convention

There is exactly one scene break convention, the same one SceneLedger uses:

- Within a chapter body, after frontmatter and fenced-code removal, a line whose entire content, ignoring spaces, is either three or more asterisks (so "***" and "* * *" both count) or the hash marker "###" (or "# # #") is a scene break.
- A break marker inside a fenced code block never counts, because fenced code blocks are removed before splitting.

## Positions and segments

- A break position is a percent of word count, not page position: words before the break divided by total chapter words times 100, shown with one decimal, rounded half up (ROUND_HALF_UP via Decimal).
- Segment lengths are the word counts of the text runs between consecutive breaks, including the run before the first break and the run after the last break.
- Segment rule: 0-word segments are included in the list (for example between consecutive breaks, or before a break at the very start of a chapter), so the segment lengths sum exactly to the chapter total.
- A chapter with no breaks prints "no breaks" and its full length as the single segment.
- A chapter with 0 words prints its line with 0 words and no breaks, with 0 as the single segment.
- The last line is the book summary: chapter count, total words, and total breaks.

Word counting matches the rest of the book tools: YAML frontmatter is excluded, fenced code blocks are removed, Markdown markup is stripped, and a word is a whitespace-separated token that contains at least one alphanumeric character. The counting, scene break, and chapter loading functions are copied verbatim from SceneLedger (batch38), and the smoke test checks that with an AST parity check against scene_ledger.py.

## How it differs from its siblings

- SceneLedger prints per-scene counts: how many scenes each chapter has and how many words each scene contains, dropping 0-word segments.
- SceneBreaks finds the longest unbroken run in the book.
- BreakMap draws each chapter's breaks as positions on one line: where the breaks sit as percents of the chapter, plus every segment length including 0-word segments, so the lengths tie back to the chapter total exactly.

## Example

The demo manuscript in `sample-chapters/` has three short chapters: one with several breaks, one with a single early break at 4.0 percent, and one with no breaks.

Command, run from this folder:

```
python3 break_map.py sample-chapters
```

Actual output (also saved verbatim in `sample-report.txt`):

```
BreakMap report
Input: sample-chapters
Scene break convention: a line whose entire content, ignoring spaces, is three or more asterisks (*** or * * *) or the hash marker ### (or # # #) marks a scene break.
Positions are percents of word count, not page position: words before the break divided by total chapter words times 100, one decimal, rounded half up.
Segment rule: segment lengths are the word counts of the text runs between consecutive breaks, including the run before the first break and after the last break; 0-word segments are listed, so segment lengths sum exactly to the chapter total.

01-the-harbor.md: 101 words | breaks at 24.8%, 53.5%, 81.2% | segments: 25, 29, 28, 19
02-the-letter.md: 100 words | breaks at 4.0% | segments: 4, 96
03-the-orchard.md: 47 words | no breaks | segments: 47
TOTAL: 3 chapters, 248 words, 4 breaks
```

## Smoke test

```
python3 smoke_test.py
```

It checks hand-computed fixtures (a 100-word chapter with breaks at 4.0 and 60.0 percent and segments 4, 56, 40; a no-break chapter; consecutive breaks with a listed 0-word segment; a leading break; spaced break forms; half-up rounding; a break marker inside a fenced code block not counted; a 0-word chapter), folder mode and both single-file modes, the error paths, the AST parity of the copied functions against SceneLedger, and the demo output against sample-report.txt byte for byte.
