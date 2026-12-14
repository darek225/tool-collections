# SceneLedger

SceneLedger reports, per chapter of a manuscript, how many scenes the chapter has and how many words each scene contains. It is a single-file Python 3 tool using only the standard library.

## Usage

```
python3 scene_ledger.py <file-or-folder>
```

The report goes to stdout. Errors print one line starting with "error:" to stderr and exit with code 2, with no traceback.

Input can be:

- A single manuscript file (`.md` or `.txt`). It is split into chapters on H1 headings. Lines before the first H1, if they contain any words, form a chapter named "Preface". If there are no H1 headings, the whole file is one chapter named by the file stem.
- A folder of chapter files. The `.md` and `.txt` files in the folder are taken in file name order, with a numeric prefix sorted first when present, and each file is one chapter named by its file name.

## Scene break convention

There is exactly one scene break convention:

- Within a chapter's body (after frontmatter and fenced-code removal), a scene-break line is a line whose entire content, ignoring spaces, is either three or more asterisks (so "***" and "* * *" both count) or the hash marker written as "# # #" or "###".
- Scenes are the segments between break lines.
- A break marker inside a fenced code block never splits a scene, because fenced code blocks are removed before splitting.

## Counting rules

- Word counts per chapter use the same counting rules as the rest of the book tools: YAML frontmatter is excluded, fenced code blocks are removed, Markdown markup is stripped, and a word is a whitespace-separated token that contains at least one alphanumeric character. The counting and splitting functions are copied verbatim from ChapterSplit (batch30), and the smoke test checks that with an AST parity check.
- Each scene is counted with the same rules. Break lines count as 0 words, so the scene counts in a chapter sum to the chapter word count exactly, by construction.
- The TOTAL line gives the book's scene count, word count, and average scene length (total words divided by total scenes, one decimal). If there are 0 scenes, the average prints as "-".
- The longest scene is named with its chapter and scene number. Ties are broken by chapter order, then scene order (first wins). If there are no scenes at all, the longest line is omitted.

## Empty segments and wordless chapters

- A segment with 0 words is dropped and never counted as a scene. This covers consecutive break lines, a break line at the very start or end of a chapter, and segments that hold only markup or punctuation.
- Scenes counted are segments containing at least one word; a wordless chapter reports 0 scenes.
- A chapter with words and no break line is exactly 1 scene.

## Example

The demo manuscript in `sample-chapters/` has three short chapters: one with several scenes of varied length, one with no break at all (1 scene), and one with two breaks where the middle scene is the longest in the book.

Command, run from this folder:

```
python3 scene_ledger.py sample-chapters
```

Actual output (also saved verbatim in `sample-report.txt`):

```
SceneLedger report
Input: sample-chapters
Scene break convention: a line whose entire content, ignoring spaces, is three or more asterisks (*** or * * *) or the hash marker ### (or # # #) marks a scene break; scenes are the segments between break lines, and only segments with at least one word are counted.

01-the-arrival.md: 3 scenes, 20 words
  scene 1: 9 words
  scene 2: 6 words
  scene 3: 5 words
02-the-crossing.md: 1 scenes, 22 words
  scene 1: 22 words
03-the-decision.md: 3 scenes, 51 words
  scene 1: 5 words
  scene 2: 39 words
  scene 3: 7 words
TOTAL: 7 scenes, 93 words, average scene 13.3 words
Longest scene: 03-the-decision.md scene 2 (39 words)
```

## Smoke test

```
python3 smoke_test.py
```

It checks the AST parity of the copied functions against ChapterSplit, hand-counted fixtures (plain and spaced asterisk breaks, plain and spaced hash breaks, a no-break chapter, consecutive breaks with the empty segment dropped, and a break marker inside a fenced code block), scene counts summing to chapter totals on every fixture, the longest-scene pick and its tie rule, the wordless-chapter rule, folder mode and both single-file modes, the error path, and the demo output against sample-report.txt byte for byte.
