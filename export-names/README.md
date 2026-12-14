# ExportNames

ExportNames audits a folder of exported files for naming consistency. It infers the naming pattern the folder mostly follows, then reports which files conform, which episode numbers are duplicated, which numbers are missing from the sequence, and exactly why each non-conforming file breaks the pattern.

## Read-only promise

ExportNames never renames, moves, deletes, or writes anything in the audited folder. It only reads filenames. The one file it can create is the optional --output report, at the path you name.

## What it does

- Scope: regular files directly in the given folder. Subdirectories are ignored and the scan is not recursive. Files whose name starts with "." are skipped; if any were skipped, the report prints "Skipped hidden files: N".
- With no --pattern, it infers the modal (most common) naming pattern from the filenames themselves, using the exact rule below.
- It prints the modal pattern in a readable form, the conforming count, and the number range, then three sections: DUPLICATES, GAPS, and BREAKS. Each section prints "none" when it is empty.
- Duplicates and gaps are computed over conforming files only: a duplicate is a number used by 2 or more conforming files (listed with their filenames), and gaps are the integers between the conforming minimum and maximum with no conforming file.
- Every break lists the filename and the reason it does not conform.

## Pattern inference rule

With no --pattern, the pattern is inferred by exactly this rule:

1. Split each filename into stem and extension (extension = the last "." suffix including the dot, "" if none; comparison is case-sensitive).
2. The file's separator is "-" if the stem contains "-", else "_" if it contains "_", else " " if it contains " ", else none.
3. Components = stem split on the separator ([stem] if none).
4. The number component is the FIRST component matching ^([A-Za-z]*)(\d+)$ (a possibly empty letter prefix plus at least one digit). A file with no such component is a break with reason "missing number" and does not vote on the pattern.
5. A file's shape = (extension, separator, index of the number component, the number component's letter prefix, the tuple of components before the number component, the count of components after it). Components after the number component are free text (the slug): counted, never compared literally.
6. The modal shape is the shape held by the most files; ties break to the shape whose alphabetically smallest filename is smallest. The modal number width is the most common digit width among modal-shape files; ties break to the width of the alphabetically first file among the tied widths.
7. A file conforms if its shape equals the modal shape AND its number width equals the modal width. A modal-shape file with a different width is a break: "number width N, modal is M".
8. For other non-conforming files with a number, the break reason is the first differing aspect in this check order: extension ("different extension: X, modal is Y"), separator ("wrong separator: uses 'X', modal is 'Y'"), number component index or letter prefix ("number component differs"), components before ("leading components differ"), components after count: more is "extra suffix component(s)", fewer is "missing suffix component(s)".
9. Duplicates and gaps are computed over CONFORMING files only: a duplicate is a number used by 2+ conforming files (listed with their filenames); gaps are the integers between the conforming minimum and maximum with no conforming file.

The modal pattern is rendered readably in the report: leading components joined by the separator, then the letter prefix and one "#" per modal width digit, then one "<part>" per trailing component position, then the extension. Example: show-ep##-<part>.mp4.

## The --pattern form

    python3 export_names.py FOLDER --pattern REGEX

The regex is a Python re pattern that must fullmatch the whole filename, and it must contain exactly one capture group, which holds the sequence number. Matched files are the audited set; non-matching files are breaks with reason "does not match --pattern". If a matched file's group is not all digits it is a break with reason "pattern group is not a number" and is excluded from sequence math. Duplicates and gaps are computed over the matched numbers. The report header prints the pattern used instead of an inferred one.

## Usage

    python3 export_names.py FOLDER [--pattern REGEX] [--output FILE]

- FOLDER: the folder of exported files to audit.
- --pattern REGEX: audit against this regex instead of inferring a pattern.
- --output FILE: write the report to FILE instead of stdout.

Exit codes: 0 on a completed audit, even when breaks are found. 2 for a missing folder, a bad regex, a --pattern without exactly one capture group, or argument errors, with one clean error line and no traceback.

## Real example

Actual demo command, run from this folder:

    python3 export_names.py sample-exports

Actual output (also stored in sample-report.txt, byte-identical to a fresh run):

    ExportNames Report
    Folder: sample-exports
    Files audited: 14
    Modal pattern: show-ep##-<part>.mp4
    Basis: Pattern inferred from the most common filename shape: same extension, separator, number component position, number letter prefix, leading components, and suffix component count. The modal number width is the most common digit width among files with the modal shape.
    Conforming: 13
    Number range: 1 to 13

    DUPLICATES
    5: show-ep05-bonus.mp4, show-ep05-pricing.mp4

    GAPS
    8

    BREAKS
    show_ep14_teaser.mp4: wrong separator: uses '_', modal is '-'

The sample-exports folder holds 14 empty files forming a podcast export set in the show-ep##-slug.mp4 style, with episode 8 missing (the gap), episode 5 exported twice (the duplicate), and one underscore-named file (the break).

## Smoke test

    python3 smoke_test.py

The test builds a fixture folder of empty files in a temp dir: show-ep01-intro.mp4 through show-ep05-finale.mp4 forming the modal pattern, a duplicate episode 5, a gap at 4, an underscore file, an extra-suffix file, a numberless file, a width-1 file, and one hidden .DS_Store. It asserts the inferred run exactly (modal pattern show-ep##-<part>.mp4, 5 conforming, duplicate 5 with both filenames, gap 4, and all four break reasons), then a --pattern run with "show-ep(\d+)-.*\.mp4" (matched numbers 1,2,3,5,5,7,8, duplicate 5, gaps 4 and 6, two does-not-match breaks), the --output path, and the clean error paths for a missing folder, a two-capture-group pattern, and a bad regex. It prints a pass count and exits nonzero on failure.

Single file Python 3, standard library only.
