# PantryPar

PantryPar reads a pantry or kitchen stock count from a CSV file and prints a shopping shortfall list: only the items that are below their par level, how much is needed, how much to order after pack rounding, and what it will cost at the prices in the file.

## Install and run

No install. It is one Python file and uses only the standard library.

```
python3 pantry_par.py sample-stock.csv
```

That prints the report to the terminal. To save it to a file:

```
python3 pantry_par.py sample-stock.csv -o report.txt
```

The sample stock list (`sample-stock.csv`) and its captured output (`sample-report.txt`) are in this folder.

## Example

Running the command above on the sample cafe stock list gives:

```
PantryPar shortfall report
Source: sample-stock.csv
Count date (as_of): 2026-12-10

[Beverage]
Coffee beans: par 12 - on hand 5 = need 7 lb, packs of 4, order 8 lb, est. cost $76.00
Vanilla syrup: par 4 - on hand 1.5 = need 2.5 bottle, order 2.5 bottle, est. cost $19.98

[Dairy]
Whole milk: par 8 - on hand 3 = need 5 gal, packs of 2, order 6 gal, est. cost $25.50

[Service]
Paper cups 12oz: par 300 - on hand 140 = need 160 ct, packs of 100, order 200 ct, est. cost $16.00

[Pantry]
Sugar: par 10 - on hand 8 = need 2 lb, packs of 5, order 5 lb, est. cost $4.50

[Kitchen]
Eggs: par 36 - on hand 18 = need 18 ct, packs of 12, order 24 ct, est. cost $7.20

[Cleaning]
Dish soap: par 3 - on hand 1 = need 2 bottle, order 2 bottle, est. cost -
Paper towels: par 12 - on hand 4 = need 8 roll, packs of 6, order 12 roll, est. cost $13.20
Hand soap refill: par 2 - on hand 0.5 = need 1.5 L, order 1.5 L, est. cost $9.60

[Uncategorized]
Wooden stir sticks: par 200 - on hand 80 = need 120 ct, packs of 100, order 200 ct, est. cost $10.00

10 items below par listed.
3 items at or above par, not listed.
Total estimated cost: $181.98 (1 item with no price, excluded from total)
Malformed rows: 0
```

## Requirements

- Python 3
- Standard library only, nothing to install

## Input format

A CSV file with a header row. Columns:

| Column | Required | Meaning |
| --- | --- | --- |
| item | yes | Item name. A row with no item name is malformed. |
| on_hand | yes | Quantity counted on hand. Decimal, so 2.5 is fine. |
| par | yes | Par level, the quantity to stock up to. Decimal. |
| unit | yes | Unit label, such as lb, gal, ct, bottle. Printed as typed. |
| pack_size | no | Pack size for ordering. Blank means order the exact need. |
| category | no | Group name, such as Dairy or Cleaning. Blank means Uncategorized. |
| unit_price | no | Price per unit. Blank means the cost is unknown. |
| as_of | no | The count date, printed in the report header as typed. |

## Rules

- Only items with on_hand below par are listed. Items at par or above par are excluded and counted in the summary line.
- Need is par minus on_hand, and each line shows that math.
- If pack_size is present, the order quantity is the need rounded up to whole packs. If pack_size is blank, the order quantity is the need itself.
- If unit_price is present, the estimated cost is the order quantity times the unit price. Costs are computed in Decimal and shown to the cent.
- If unit_price is blank for an item, its cost shows as a dash, it is left out of the total, and the total line states how many items had no price.
- Items are grouped by category. Groups appear in the order their category first appears in the file, and items keep input order within a group. Items with no category go in the Uncategorized group.
- If the as_of column has values, the count date is printed in the report header so a stale count is visible. The tool trusts the count and the date as typed; it does not verify either one.
- A malformed row (missing item name, or a non-numeric quantity, pack size, or price) does not stop the run. Malformed rows are counted at the end of the report and listed by their line number in the CSV file.
- Exit code is 0 on a clean run, including runs with malformed rows. It is nonzero only when the input is unusable: the file cannot be opened, the header or a required column is missing, or every row is malformed.

## Test

```
python3 smoke_test.py
```

It builds a fixture stock list, runs the tool as a subprocess, and checks the need math, the at-par and above-par exclusions, pack rounding, costs, grouping, and malformed row reporting. It prints PASS and FAIL counts and exits 0 only when all checks pass.
