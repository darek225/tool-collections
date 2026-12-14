# NameDrift

NameDrift scans a manuscript for likely name inconsistencies: pairs of
capitalized words that look like two spellings of the same name, where
both forms actually appear in the text. For each candidate pair it
reports both forms, the count for each form, and the chapters and line
numbers where each form appears.

Input is either a single text or markdown file, or a folder of chapter
files (the `.md` and `.txt` files in the folder, sorted by file name),
such as a folder of chapters produced by a chapter splitting tool.

## Usage

```
python3 name_drift.py <file-or-folder> [--min N] [--ignore FORM ...]
```

- `--min N`: both forms of a pair must appear at least N times to be
  reported. Default is 2.
- `--ignore FORM`: exclude a named form. The flag is repeatable, and a
  single value may be a comma-separated list, for example
  `--ignore Marrin,Elina`.

The report goes to standard output, so it can be saved with a redirect.

## Example

The `sample-chapters/` folder in this directory holds three short
chapters with one planted drift: the character is spelled Sorin in
chapters 1 and 3 and Sorinn in chapter 2. Running:

```
python3 name_drift.py sample-chapters > sample-report.txt
```

produces `sample-report.txt`, whose contents are:

```
NameDrift report
Input: sample-chapters
Minimum occurrences per form: 2
Candidate pairs found: 1

Pair 1: Sorin / Sorinn [doubled-letter difference (edit distance 1)]
  Sorin: 3 occurrence(s)
    01-arrival.md: line(s) 3, 5
    03-departure.md: line(s) 3
  Sorinn: 2 occurrence(s)
    02-letter.md: line(s) 3, 4
```

## What counts as a candidate

Tokenization: a candidate is a word of length 3 or more whose first
letter is an uppercase letter. Words are runs of letters, optionally
with an internal apostrophe. Sentence-initial words are counted like
any other capitalized word, with no special handling. That makes them
a known noise source; `--min` and `--ignore` are the controls for it.

Variant classes checked:

- Edit distance 1: one insertion, deletion, or substitution
  (Levenshtein distance exactly 1), implemented directly in the
  script.
- Pure case difference: forms that are identical when lowercased but
  differ in capitalization, for example Maren and MAREN. This is
  checked separately because several case changes at once can put two
  forms at edit distance greater than 1.
- Doubled-letter difference: the single edit is the insertion or
  deletion of a letter that repeats a neighbouring letter, for
  example Sorin and Sorinn. This is a subset of edit distance 1,
  labelled separately because it is a common typo.
- Doubled-letter difference plus one edit: forms that come within
  edit distance 1 after collapsing one doubled letter in the longer
  form, for example Maren and Marrin (collapsing the doubled r gives
  Marin, one substitution from Maren). These pairs sit at raw edit
  distance 2 and are labelled as their own class in the report.

To stay fast on book-length input, candidate words are grouped by
length and only pairs whose lengths differ by at most 1 are compared.

## False positives are expected

This tool surfaces candidates; it does not decide anything. False
positives among common words and among legitimately distinct similar
names are the known cost of the method. Two different characters named
Elena and Elina will be reported, and so will ordinary capitalized
words that happen to sit one edit apart. The writer judges each pair.
`--min` cuts one-off noise by requiring both forms to recur, and
`--ignore` removes forms you have already checked and cleared.

## Tuning examples

Two worked examples ship in `tuning-examples/`. They are the two
situations tuning exists for: a real drift the defaults miss, and a
legitimate pair the defaults flag. The two knobs are not
interchangeable; each example shows which knob fits and why.

### A true variant the defaults miss: lower `--min`

`tuning-examples/caught/` is a three-chapter manuscript about
Tomas, a market seller. In chapter 2 his name is spelled Tommas
once: a doubled-letter typo, exactly the drift this tool hunts.

```
python3 name_drift.py tuning-examples/caught
```

At the default `--min 2` the report finds 0 candidate pairs
(`caught-report-default.txt`). Tommas appears only once, and
`--min` requires both forms to recur, so the pair is filtered out
before it is ever compared. The fix is to lower the floor:

```
python3 name_drift.py tuning-examples/caught --min 1
```

Now the pair is reported (`caught-report-min1.txt`): Tomas, 6
occurrences, against Tommas, 1 occurrence at 02-storm.md line 3,
labelled doubled-letter difference. The cost of `--min 1` is noise:
every one-off capitalized word becomes eligible, so run it as a
second pass over a manuscript you have already cleaned at the
default, not as your only pass.

### A legitimate pair the defaults flag: `--ignore` the cleared form

`tuning-examples/not-flagged/` is about two sisters, Elena and
Elina, who are different characters on purpose. Both names are one
edit apart, so the default run reports them
(`not-flagged-report-default.txt`): Elena 5 occurrences, Elina 5.

Raising `--min` is the wrong knob here. Both forms are frequent,
so the pair survives any floor up to 5 (verified: `--min 3` still
reports it), and a floor of 6 would also hide a real drift pair
whose counts were, say, 6 and 5. The right knob is `--ignore`,
which removes a form you have read and cleared:

```
python3 name_drift.py tuning-examples/not-flagged --ignore Elina
```

The report now finds 0 candidate pairs
(`not-flagged-report-ignored.txt`), and any genuine third form
near either name would still surface. Rule of thumb: `--min` is
for frequency (how often must a form recur before it is worth a
look), `--ignore` is for verdicts (forms you have already judged
legitimate). Keep a note of your ignore list with the manuscript;
it is part of the book's style sheet.

### Defaults stay

These examples do not justify changing the defaults. `--min 2`
keeps a first pass readable on a book-length manuscript, and the
misses it causes are one-off typos, recoverable with a `--min 1`
second pass. Lowering the shipped default to 1 would trade that
readability for noise on every run.

## Files

- `name_drift.py`: the tool. Single file, Python standard library only.
- `smoke_test.py`: self-test with a planted fixture manuscript. Run
  `python3 smoke_test.py`; it exits nonzero on failure.
- `sample-chapters/`: the three-chapter demo manuscript above.
- `sample-report.txt`: the output of the example command above.
- `tuning-examples/`: the two worked tuning manuscripts above,
  with their default and tuned reports saved next to them.

## Requirements

Python 3. No third-party packages.
