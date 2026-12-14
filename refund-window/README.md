# RefundWindow

RefundWindow reads a list of purchases and reports which ones are still inside their return window and which ones have missed it, with the total value still returnable.

Privacy: RefundWindow reads only the local CSV file you give it. It makes no network calls.

## How to run

```
python3 refund_window.py <purchases.csv> --today YYYY-MM-DD [--default-window DAYS]
```

`--today` is the date the report is computed against. If it is omitted, the current date is used. `--default-window` supplies a window in days for rows whose `window_days` cell is blank.

Python 3, standard library only. All money is handled in decimal.Decimal and printed to the cent.

## Input format

A CSV file with this header row:

```
item,purchase_date,price,window_days
```

Columns:

- `item` (required): the purchase name.
- `purchase_date` (required): the purchase date, `YYYY-MM-DD` only.
- `price` (required): a plain decimal like `49.99`.
- `window_days`: the return window in whole days, counted from the purchase date. May be blank only when `--default-window` is given; the default then applies to that row.

## How windows are computed

- close_date = purchase_date + window_days days.
- days_left = (close_date - today).days.
- An item is OPEN (still returnable) when days_left >= 0. An item closing today has 0 days left and is OPEN.
- An item is CLOSED when days_left < 0.
- OPEN items are sorted by days_left ascending, ties by item name ascending.
- CLOSED items are sorted by close_date descending (most recently closed first), ties by item name ascending.
- TOTAL STILL RETURNABLE is the sum of the OPEN items' prices only.
- Prices are printed with exactly 2 decimals.

## Errors

Bad input stops the run with one line starting `error:` on stderr and exit code 2, with no traceback. Errors name the CSV line number: a bad date, a bad price, a negative or non-integer window, a wrong column count, or a blank `window_days` on a row when no `--default-window` was given.

## Example

The included `sample-purchases.csv` holds 9 purchases: a coat, earbuds, a coffee maker, running shoes, a desk lamp, a board game, a yoga mat, a blender, and a phone case. The Running Shoes row leaves `window_days` blank, so the demo passes `--default-window 30`.

Command:

```
python3 refund_window.py sample-purchases.csv --today 2026-12-12 --default-window 30
```

Output (also saved as `sample-report.txt`):

```
RefundWindow report
File: sample-purchases.csv
Today: 2026-12-12
Default window: 30 days
An item closing today has 0 days left and is OPEN.
Windows are the ones in the file, not the store's fine print.

OPEN (still returnable):
Winter Coat: closes 2026-12-12, 0 days left, $89.99
Wireless Earbuds: closes 2026-12-13, 1 days left, $49.99
Board Game: closes 2026-12-19, 7 days left, $27.99
Desk Lamp: closes 2026-12-25, 13 days left, $34.50
Running Shoes: closes 2026-12-31, 19 days left, $119.00
Coffee Maker: closes 2027-01-04, 23 days left, $79.95
Phone Case: closes 2027-01-30, 49 days left, $19.99
TOTAL STILL RETURNABLE: $421.41

CLOSED:
Yoga Mat: closed 2026-11-19, $24.95
Blender: closed 2026-11-14, $59.99
```

The Winter Coat shows the closing-today rule: bought 2026-11-12 with a 30 day window, it closes on 2026-12-12 itself, has 0 days left, and is still OPEN.

## Scope

- Dates are `YYYY-MM-DD` only.
- Windows are the ones in the file, not the store's fine print. RefundWindow trusts the window you record per purchase; it does not look up any store's actual return policy.
- RefundWindow only reports dates. It cannot start a return or a refund for you.
