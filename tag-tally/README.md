# TagTally

TagTally counts dialogue tags per character in a manuscript. For
every extracted name that appears at least a set number of times,
it reports how many dialogue tags that name has, which speech
verbs those tags use, and the per-chapter tag counts. A final
UNTAGGED section reports dialogue lines that carry no counted
tag, per chapter and in total.

Input is either a single text or markdown file, or a folder of
chapter files (the `.md` and `.txt` files in the folder, sorted
by file name with a numeric prefix first when present). Name
extraction is copied from CastList: a candidate is a word of
length 3 or more whose first letter is an uppercase letter.
Words are runs of letters, optionally with an internal
apostrophe.

## Usage

```
python3 tag_tally.py <file-or-folder> [--min N] [--verbs-file FILE]
```

- `--min N`: a name needs at least N total mentions to appear in
  the tag list. Default is 3. Values below 1 are rejected. Names
  that meet the minimum are listed even when they have zero tags.
- `--verbs-file FILE`: a file of extra speech verbs to add to the
  default verb list. Format: one verb per line, or
  comma-separated, or a mix of both. Verbs are lowercased and
  duplicates are dropped. A missing file, or a file with no verbs
  in it, is a one-line error and exit 1.

The report goes to standard output, so it can be saved with a
redirect. With no manuscript files found, the tool prints a
one-line error to stderr and exits 1, with no traceback.

## The dialogue tag rule

This rule is a heuristic, not a reliable parse of the prose. It
is stated here exactly as it appears in the report header:

Dialogue tag rule (heuristic): Work line by line, same line only. A tag is counted when a closing quote character (straight " or curly ”) is followed, after only whitespace and closing punctuation such as ,;: , by either (a) NAME + VERB or (b) VERB + NAME, where NAME is an extracted name and VERB is in the verb list. The tag phrase must begin within at most 12 characters after the closing quote before the tag phrase begins. Each closing quote can produce at most one tag count. A name mentioned in narration (no qualifying closing-quote tag pattern) is never counted. This rule is a heuristic, not a reliable parse of the prose.

Notes on the rule:

- The window is 12: at most 12 characters can sit between the
  closing quote and the start of the tag phrase, and those
  characters can only be whitespace or the closing punctuation
  characters `,`, `;`, and `:`.
- The default verb list is exactly: said, asked, replied,
  whispered, shouted, murmured, answered, cried.
- Straight double quotes are paired in order on a line, so the
  second, fourth, and later even-numbered quotes are the closing
  quotes. A curly right double quote (”) is always a closing
  quote.
- A name in narration is never counted, even next to a speech
  verb. `Mara crossed the room and said nothing.` counts zero
  tags, because no closing quote precedes the verb on that line.

## Untagged dialogue lines

A line containing at least one paired quote segment (straight
`"..."` or curly `“...”`) with no counted tag anywhere on the
line counts as exactly one untagged dialogue line. The count is
per line, not per quote segment: a line with two quoted segments
and one tag is a tagged line, and a line with two quoted segments
and no tag is one untagged line, not two.

## Sort order

Names are sorted by tag count descending, then total mentions
descending, then name ascending. The report header states this
sort, the window size, and the verb list used.

## Example

The `sample-chapters/` folder in this directory holds two short
chapters with two named characters. Mara speaks with a mixed set
of verbs, Joren leans on said, and one quoted line in chapter 1
has no tag at all. Running:

```
python3 tag_tally.py sample-chapters > sample-report.txt
```

produces `sample-report.txt`, whose contents are:

```
TagTally report
Input: sample-chapters
Minimum mentions for the tag list: 3
Files scanned: 2
Distinct names found: 9
Extraction is heuristic: candidates are capitalized words (length 3 or more, first letter uppercase). Places and capitalized common words can appear. The sheet is a reference to prune, never a verdict.
Dialogue tag rule (heuristic): Work line by line, same line only. A tag is counted when a closing quote character (straight " or curly ”) is followed, after only whitespace and closing punctuation such as ,;: , by either (a) NAME + VERB or (b) VERB + NAME, where NAME is an extracted name and VERB is in the verb list. The tag phrase must begin within at most 12 characters after the closing quote before the tag phrase begins. Each closing quote can produce at most one tag count. A name mentioned in narration (no qualifying closing-quote tag pattern) is never counted. This rule is a heuristic, not a reliable parse of the prose.
Window: at most 12 characters after the closing quote before the tag phrase begins.
Verb list used: said, asked, replied, whispered, shouted, murmured, answered, cried
Sort: tag count descending, then total mentions descending, then name ascending.

TAGS (mentions >= 3)
Names in tag list: 2
1. Mara: 5 tag(s), 7 mention(s)
   verbs: asked: 1; murmured: 1; replied: 1; said: 2
   chapters: 01-arrival.md: 2; 02-the-road.md: 3
2. Joren: 4 tag(s), 6 mention(s)
   verbs: replied: 1; said: 2; whispered: 1
   chapters: 01-arrival.md: 2; 02-the-road.md: 2

UNTAGGED DIALOGUE LINES
01-arrival.md: 1
02-the-road.md: 0
Total untagged dialogue lines: 1
```

Headline numbers from the demo: Mara has 5 tags across 7
mentions (said twice, plus asked, murmured, and replied once
each), Joren has 4 tags across 6 mentions, and there is 1
untagged dialogue line, in chapter 1.

## Limits

- The tag rule is a heuristic. Tags split across lines, tags
  separated from the quote by more than the 12 character window,
  and tags using verbs outside the verb list are missed. Quote
  marks used for other purposes can produce false tags.
- Name extraction is heuristic too. Places and capitalized common
  words can appear alongside real character names, and
  sentence-initial words add noise. The sheet is a reference to
  prune, never a verdict.
- Only words of length 3 or more starting with an uppercase
  letter are candidates, so short names and lowercase spellings
  are missed.
- Pronoun tags (`"Go," she said.`) are never counted, because a
  pronoun is not an extracted name.

## Files

- `tag_tally.py`: the tool. Single file, Python standard library
  only.
- `smoke_test.py`: self-test with planted fixture chapters,
  covering the name-first and verb-first tag forms, a whispered
  tag for a second character, the narration exclusion, untagged
  line counting, the two-segment tagged line, exact verb and
  per-chapter counts, sort order, error handling, and an AST
  parity check that WORD_RE, collect_files, scan, and
  chapter_counts match CastList. Run `python3 smoke_test.py`; it
  exits nonzero on failure.
- `sample-chapters/`: the two-chapter demo manuscript above.
- `sample-report.txt`: the output of the example command above.

## Requirements

Python 3. No third-party packages.
