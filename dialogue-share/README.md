# DialogueShare

DialogueShare reports, per chapter of a manuscript, how much of the text is dialogue (words inside quotation marks) versus narration. It is a single-file Python 3 tool using only the standard library.

## Usage

```
python3 dialogue_share.py <file-or-folder>
```

The report goes to stdout. Errors print one line starting with "error:" to stderr and exit with code 2, with no traceback.

Input can be:

- A single manuscript file (`.md` or `.txt`). It is split into chapters on H1 headings. Lines before the first H1, if they contain any words, form a chapter named "Preface". If there are no H1 headings, the whole file is one chapter named by the file stem.
- A folder of chapter files. The `.md` and `.txt` files in the folder are taken in file name order, with a numeric prefix sorted first when present, and each file is one chapter named by its file name.

## How counting works

- Total words per chapter use the same counting rules as the rest of the book tools: YAML frontmatter is excluded, fenced code blocks are removed, Markdown markup is stripped, and a word is a whitespace-separated token that contains at least one alphanumeric character. The counting and splitting functions are copied verbatim from ChapterSplit (batch30), and the smoke test checks that with an AST parity check.
- Dialogue words are counted by scanning the same normalized text the counter sees, that is the text after frontmatter removal and Markdown stripping, character by character and collecting the spans inside double quotation marks.

## Quote convention

- Straight double quotes (") toggle dialogue open and closed.
- Curly double quotes (U+201C) open dialogue and (U+201D) close it.
- Single quotes are NEVER dialogue delimiters, because they are too ambiguous with apostrophes. A word like "don't" in narration does not open dialogue, and a single-quoted phrase in narration does not count as dialogue. Single quotes inside a double-quoted span are just part of the dialogue.

## Narration and percents

- Narration words are derived as total words minus dialogue words, so the report ties out exactly by construction.
- Dialogue percent is dialogue divided by total, times 100, printed with one decimal.
- A chapter with 0 total words prints its percent as "-" and is excluded from the highest and lowest picks.
- The report names the highest-dialogue and lowest-dialogue chapters by percent, among chapters with words, with ties broken by chapter order (first wins). If only one chapter has words, the report says so instead.

## Unbalanced quotes

If a scan ends still inside dialogue, the chapter is flagged. The report names the line number of the opening quote that never closed and marks that chapter's counts APPROXIMATE. The line number is counted in the normalized text, that is after frontmatter and fenced-code removal. The flagged chapter's numbers still count toward the book total, and the TOTAL line notes when any chapter is approximate.

## Example

The demo manuscript in `sample-chapters/` has three short chapters with deliberately different dialogue shares: a dialogue-heavy argument, a narration-only crossing, and a mixed decision scene.

Command, run from this folder:

```
python3 dialogue_share.py sample-chapters
```

Actual output (also saved verbatim in `sample-report.txt`):

```
DialogueShare report
Input: sample-chapters
Quote convention: double quotes counted (straight double quotes toggle dialogue open and closed; curly double quotes U+201C opens and U+201D closes); single quotes are not dialogue delimiters.
Narration: narration words are derived as total words minus dialogue words, so each chapter ties out exactly.

01-the-argument.md: total 108 words, dialogue 96 words, narration 12 words, dialogue 88.9%
02-the-crossing.md: total 157 words, dialogue 0 words, narration 157 words, dialogue 0.0%
03-the-decision.md: total 156 words, dialogue 25 words, narration 131 words, dialogue 16.0%
TOTAL: total 421 words, dialogue 121 words, narration 300 words, dialogue 28.7%
Highest dialogue share: 01-the-argument.md (88.9%); lowest dialogue share: 02-the-crossing.md (0.0%)
```

## Smoke test

```
python3 smoke_test.py
```

It checks hand-counted fixtures (straight quotes, curly quotes, an apostrophe in narration, a single-quoted phrase in narration, and a single-quoted word inside dialogue), the unbalanced-quote flag and line number, folder mode and both single-file modes, a zero-word chapter, the error path, and the AST parity of the copied functions against ChapterSplit.
