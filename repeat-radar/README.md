# RepeatRadar

RepeatRadar reads a manuscript and finds the most repeated content words and two-word phrases in it, ranked by repetition density per chapter: count per 1,000 words. A crutch word used ten times in a short chapter stands out here even when its book-wide count looks harmless.

## What it does

- Input is one manuscript file, or a chapter folder (all regular files in the folder, sorted by name, read as chapters in order; chapter name is the filename).
- The header names the input, the file list, the total word count, which exclusion list applied and how many distinct words it excluded, the tie rules, and a screenshot line: the single densest repetition, computed over per-chapter word entries only.
- Each chapter gets a Top words list and a Top bigrams list, ranked by density.
- A book-wide section aggregates counts across all chapters for words and for bigrams.
- A chapter with 0 words is listed with 0 words and no rankings.

## The density rule

Density is count x 1000 / chapter words, printed to 2 decimals. Per-chapter lists rank by density descending; ties break by higher count, then alphabetically. The densest repetition header line breaks density ties by higher count, then word, then chapter name.

The book-wide section ranks by aggregate count descending, ties alphabetically (the WordHoard convention), and prints each entry's rate per 1,000 words against total words as the denominator.

## The bigram rule

Bigrams are consecutive pairs in the chapter's raw token stream, before any exclusion. A pair is counted only when both tokens are content words (neither token is in the exclusion set). Bigram density uses the same denominator as word density: the chapter's word count. Book-wide bigrams aggregate the per-chapter counts.

## Words, tokens, and exclusions

Tokenization is copied verbatim from WordHoard: YAML frontmatter is removed, Markdown is stripped, the result is split on whitespace, and a token counts only if it contains at least one alphanumeric character. Tokens are lowercased. A chapter's word count is the copied counter total, which equals the number of tokens.

Content words are tokens not in the exclusion set: the built-in stopword list (the same STOPWORDS tuple as WordHoard), unless --no-stopwords is given, plus any words from a --ignore FILE (one word per line, case-insensitive). This is exactly WordHoard's exclusion semantics.

## Sibling split with WordHoard

WordHoard (batch39) ranks raw frequency book-wide: one list for the whole manuscript, sorted by count. RepeatRadar ranks by per-chapter density, so repetition concentrated in one short chapter rises to the top even when the book-wide count is small, and it adds bigram tracking per chapter. If you want the book-wide raw counts, WordHoard is the tool; its book-wide convention is also kept here as the closing section. If you want to know where a manuscript leans on a word hardest, chapter by chapter, that is RepeatRadar.

## Usage

    python3 repeat_radar.py <input> [--top N] [--no-stopwords] [--ignore FILE] [--output FILE]

- --top N: how many entries to list in each ranked list (default 10).
- --no-stopwords: do not exclude the built-in stopword list.
- --ignore FILE: extra words to exclude, one per line, case-insensitive.
- --output FILE: write the report to a file instead of stdout.

Exit codes: 0 on success, 2 on any input or argument error (missing input, empty folder, undecodable file, missing ignore file, bad --top). Errors are one clean line to stderr, no traceback.

## Real example

Actual demo command, run from this folder:

    python3 repeat_radar.py sample-chapters/

The sample chapters are three short lighthouse fiction chapters. The crutch word "lantern" is planted heavily in the first chapter, which is also the shortest. Actual output (also stored in sample-report.txt, byte-identical to a fresh run):

    RepeatRadar report
    Input: sample-chapters/
    Files: 3 (01-arrival.txt, 02-the-keeper.txt, 03-the-storm.txt)
    Total words: 724
    Stopwords: excluded (60 distinct words excluded by the exclusion list)
    Density: repetitions per 1,000 words (count x 1000 / chapter words); book-wide rates use total words as the denominator
    Bigrams: consecutive pairs in the raw token stream (before exclusion), counted only when both tokens are content words; bigram density uses the same chapter words denominator
    Ties: per-chapter lists break density ties by higher count, then alphabetically; book-wide lists break count ties alphabetically; the densest repetition line breaks density ties by higher count, then word, then chapter name
    Densest repetition: lantern in 01-arrival.txt at 43.67 per 1,000 words (10 times in 229 words)

    Chapter: 01-arrival.txt (229 words)
    Top words:
    1. lantern: 10 (43.67 per 1,000 words)
    2. lit: 3 (13.10 per 1,000 words)
    3. glass: 2 (8.73 per 1,000 words)
    4. great: 2 (8.73 per 1,000 words)
    5. lamp: 2 (8.73 per 1,000 words)
    6. settled: 2 (8.73 per 1,000 words)
    7. tower: 2 (8.73 per 1,000 words)
    8. village: 2 (8.73 per 1,000 words)
    9. way: 2 (8.73 per 1,000 words)
    10. across: 1 (4.37 per 1,000 words)
    Top bigrams:
    1. always had.: 1 (4.37 per 1,000 words)
    2. came alive: 1 (4.37 per 1,000 words)
    3. every night: 1 (4.37 per 1,000 words)
    4. father's lantern: 1 (4.37 per 1,000 words)
    5. first lantern: 1 (4.37 per 1,000 words)
    6. flame burned: 1 (4.37 per 1,000 words)
    7. floor. below,: 1 (4.37 per 1,000 words)
    8. forty years: 1 (4.37 per 1,000 words)
    9. gallery rail.: 1 (4.37 per 1,000 words)
    10. glass smoked: 1 (4.37 per 1,000 words)

    Chapter: 02-the-keeper.txt (242 words)
    Top words:
    1. oil: 4 (16.53 per 1,000 words)
    2. morning: 3 (12.40 per 1,000 words)
    3. one: 3 (12.40 per 1,000 words)
    4. wrapped: 3 (12.40 per 1,000 words)
    5. it.: 2 (8.26 per 1,000 words)
    6. kept: 2 (8.26 per 1,000 words)
    7. lamp,: 2 (8.26 per 1,000 words)
    8. logbook,: 2 (8.26 per 1,000 words)
    9. said.: 2 (8.26 per 1,000 words)
    10. small: 2 (8.26 per 1,000 words)
    Top bigrams:
    1. advice wrapped: 1 (4.13 per 1,000 words)
    2. bread wrapped: 1 (4.13 per 1,000 words)
    3. brig standing: 1 (4.13 per 1,000 words)
    4. dried mid: 1 (4.13 per 1,000 words)
    5. every morning: 1 (4.13 per 1,000 words)
    6. extra measure: 1 (4.13 per 1,000 words)
    7. find it.: 1 (4.13 per 1,000 words)
    8. forty years: 1 (4.13 per 1,000 words)
    9. great lamp,: 1 (4.13 per 1,000 words)
    10. habit lamp.: 1 (4.13 per 1,000 words)

    Chapter: 03-the-storm.txt (253 words)
    Top words:
    1. lamp: 6 (23.72 per 1,000 words)
    2. mara: 3 (11.86 per 1,000 words)
    3. room: 3 (11.86 per 1,000 words)
    4. brig: 2 (7.91 per 1,000 words)
    5. door: 2 (7.91 per 1,000 words)
    6. every: 2 (7.91 per 1,000 words)
    7. great: 2 (7.91 per 1,000 words)
    8. lights: 2 (7.91 per 1,000 words)
    9. like: 2 (7.91 per 1,000 words)
    10. logbook: 2 (7.91 per 1,000 words)
    Top bigrams:
    1. lamp room: 3 (11.86 per 1,000 words)
    2. great lamp: 2 (7.91 per 1,000 words)
    3. sounding like: 2 (7.91 per 1,000 words)
    4. arm gave: 1 (3.95 per 1,000 words)
    5. away toward: 1 (3.95 per 1,000 words)
    6. blew open: 1 (3.95 per 1,000 words)
    7. brig answered: 1 (3.95 per 1,000 words)
    8. brig's lights: 1 (3.95 per 1,000 words)
    9. climbed twice: 1 (3.95 per 1,000 words)
    10. climbing steadied: 1 (3.95 per 1,000 words)

    Book-wide (724 words)
    Top words:
    1. lantern: 10 (13.81 per 1,000 words)
    2. lamp: 9 (12.43 per 1,000 words)
    3. oil: 6 (8.29 per 1,000 words)
    4. great: 5 (6.91 per 1,000 words)
    5. mara: 5 (6.91 per 1,000 words)
    6. every: 4 (5.52 per 1,000 words)
    7. room: 4 (5.52 per 1,000 words)
    8. brig: 3 (4.14 per 1,000 words)
    9. door: 3 (4.14 per 1,000 words)
    10. glass: 3 (4.14 per 1,000 words)
    Top bigrams:
    1. lamp room: 4 (5.52 per 1,000 words)
    2. great lamp: 3 (4.14 per 1,000 words)
    3. forty years: 2 (2.76 per 1,000 words)
    4. great lamp,: 2 (2.76 per 1,000 words)
    5. sounding like: 2 (2.76 per 1,000 words)
    6. advice wrapped: 1 (1.38 per 1,000 words)
    7. always had.: 1 (1.38 per 1,000 words)
    8. arm gave: 1 (1.38 per 1,000 words)
    9. away toward: 1 (1.38 per 1,000 words)
    10. blew open: 1 (1.38 per 1,000 words)

Note the split the tool exists for: book-wide, "lantern" at 10 uses is only just ahead of "lamp" at 9. Per chapter, its density in the shortest chapter is 43.67 per 1,000 words, nearly double the next densest word anywhere in the sample.

## Smoke test

    python3 smoke_test.py

The test builds two fixture chapters with exact token counts by construction: a 40-token chapter where "lantern" appears exactly 4 times (density exactly 100.00) and the bigram "brass lantern" exactly 2 times (density exactly 50.00), and a 400-token chapter where "sword" appears exactly 10 times (density exactly 25.00). It asserts the densest repetition header, the per-chapter densities, the bigram density, the book-wide count ranking (sword 10 above lantern 4), AST parity of the six copied functions against word_hoard.py, STOPWORDS equality by import, the --ignore behavior, the 0-word chapter case, --output, and the exit 2 error paths. It prints a pass count and exits nonzero on failure.

Single file Python 3, standard library only.
