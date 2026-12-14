# ReceiptRoll

ReceiptRoll builds a monthly expense roll from a folder of receipt files without reading the receipts themselves. It does not OCR anything and never opens image or PDF contents. The only inputs it uses are each receipt's filename and an optional sidecar text file sitting next to it. From those it prints per-month totals, per-vendor totals, per-category totals, and a grand total, plus an UNPARSED section listing every file it could not read a date, vendor, or amount from, with the reason for each one.

## Run it

No install. You need Python 3. Run it from this folder:

```
python3 receipt_roll.py sample-receipts
```

The report goes to stdout. To save it:

```
python3 receipt_roll.py my-receipts > report.txt
```

## Example

The sample folder in this folder, `sample-receipts/`, holds empty placeholder files named like a landscaping contractor's receipts for January to March 2026: fuel at Shell, materials at Home Depot and Lowes, a supply house, and one tool rental whose filename carries no data at all and is rescued by its sidecar. One photo, `misc-photo.jpg`, follows no convention and has no sidecar, so it lands in UNPARSED.

Running `python3 receipt_roll.py sample-receipts` prints:

```
ReceiptRoll Report
Folder: sample-receipts
Note: ReceiptRoll does not read receipt contents. It never opens image or PDF files and does no OCR; every total below comes from filenames and optional sidecar .txt files only.

Extraction rules:
  - Receipt files: extensions .jpg, .jpeg, .png, .pdf, .heic, .webp (case-insensitive). Other files are ignored; .txt files are sidecars and are never counted as receipts.
  - Filename format: date_vendor_amount.ext. The date is the first underscore-separated token, the amount is the last token, and the vendor is everything in between (vendors may contain hyphens).
  - Dates accepted: YYYY-MM-DD or YYYYMMDD only. Anything else is unparseable.
  - Amounts: a plain decimal, with an optional leading $ and commas stripped if present.
  - Sidecar: a .txt file with the same stem as the receipt, holding key=value lines (date, vendor, amount, category). A sidecar value wins over the filename on any field it provides, and a sidecar can rescue a file whose filename is unparseable.
  - Category: from the sidecar category= line if present, else the vendor itself.
  - A file with no readable date, vendor, or amount is listed under UNPARSED with the reason and is never included in any total. Nothing is guessed.

Monthly totals:
  2026-01: $360.35
  2026-02: $302.83
  2026-03: $311.24

Vendor totals:
  carolina-supply-house: $310.35
  home-depot: $144.19
  lowes: $146.33
  shell: $193.55
  sunbelt-rentals: $180.00

Category totals:
  carolina-supply-house: $310.35
  equipment-rental: $180.00
  fuel: $193.55
  home-depot: $144.19
  lowes: $146.33

Grand total: $974.42

Receipts counted: 9
UNPARSED files: 1

UNPARSED (excluded from all totals):
  misc-photo.jpg: no date in filename and no sidecar; no amount in filename and no sidecar; no vendor in filename and no sidecar
```

The full captured output is also saved in this folder as `sample-report.txt`.

## Requirements

- Python 3
- Standard library only. Nothing to install, no network use.

## Input format

One folder of receipt files. The scan is non-recursive unless you pass `--recursive`.

Recognized receipt extensions: jpg, jpeg, png, pdf, heic, webp (case-insensitive). Any other file is ignored, except sidecar .txt files, which are never counted as receipts themselves.

### Filename convention

`date_vendor_amount.ext`, for example `2026-01-15_home-depot_84.20.jpg`.

- The date is the first underscore-separated token.
- The amount is the last underscore-separated token.
- The vendor is everything in between. The vendor may contain hyphens, and any extra underscores stay part of the vendor.
- Dates accepted: `YYYY-MM-DD` or `YYYYMMDD`. Those two only; anything else is unparseable.
- The amount is a plain decimal. A leading `$` is allowed and commas are stripped if present, so `$1,240.00` reads as 1240.00.

### Sidecar files

A sidecar is a .txt file with the same stem as the receipt: `2026-01-15_home-depot_84.20.txt` next to `2026-01-15_home-depot_84.20.jpg`. It holds `key=value` lines, one per line. Recognized keys: `date`, `vendor`, `amount`, `category`. Blank lines, lines starting with `#`, and unknown keys are ignored.

The sidecar wins over the filename on any field it provides. If the filename says 50.00 and the sidecar says `amount=55.25`, the roll uses 55.25. A sidecar can also rescue a file whose filename is unparseable: give it `date=`, `vendor=`, and `amount=` lines and the receipt counts. A sidecar value is held to the same rules as a filename value, so a sidecar date that is not YYYY-MM-DD or YYYYMMDD makes the file unparseable, with the reason naming the sidecar.

### Category

Category is optional. It comes from the sidecar `category=` line if present, otherwise it defaults to the vendor itself. The report totals by vendor and by category; no categories are invented.

## Rules

- Money math uses Decimal, and totals are exact to the cent on the values as written.
- Nothing is guessed. A file with no readable date, vendor, or amount lands in the UNPARSED section with the reason per file and is never included in any total.
- The report prints its extraction rules in the header, so any total can be traced back to the files that produced it.
- Months are bucketed as YYYY-MM from the receipt date. Vendors and categories are grouped exactly as written, case-sensitive.
- Receipt file contents are never opened. The tool reads filenames, directory listings, and sidecar .txt files only.

## Flags

- `--recursive`: also scan subfolders. Display names in the UNPARSED section are then shown relative to the scanned folder. Default is the top folder only.

## Exit codes

- 0: the report was produced, including runs with UNPARSED files.
- 2: unusable input, meaning the path given is not a folder.

## Files

- `receipt_roll.py`: the tool
- `smoke_test.py`: subprocess test with exact expected totals and UNPARSED reasons, run it with `python3 smoke_test.py`
- `sample-receipts/`: the demo receipt folder used in the example above (empty placeholder files plus sidecars)
- `sample-report.txt`: captured output of the example run
