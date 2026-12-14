# PriceHikeLog

PriceHikeLog reads a price history CSV and prints a report showing how each service's price has changed over time: every dated step, the jump at each step, the total change, the change per year, and the largest single jump.

## One price tracking habit, two tools

PriceHikeLog and PriceWatch Local (batch9) are one product entry with two halves. PriceWatch is where prices get logged day to day (one CSV, latest price per store, cheapest store per unit, change history). PriceHikeLog, this tool, is the review half: pull one series out of that log when a price feels like it has been creeping, and this report gives the steps, the total change, the largest single jump, and the per-year pace. The full combined worked example, which runs the same mulch and fertilizer prices through both tools, lives in PriceWatch's README (`batch9/price-watch/README.md`, section "Combined worked example"); the history file it uses, `sample-hike-history.csv`, ships in the price-watch folder and runs here unchanged:

    python3 price_hike_log.py ../../batch9/price-watch/sample-hike-history.csv

On those supply prices it reports mulch at Home Depot up +$0.50 (+12.56%) in total with the whole jump on 2026-11-15, and fertilizer at Lowes up +$2.00 (+5.00%) with the jump on 2026-12-01. This tool also stands alone for histories that never lived in PriceWatch, like the subscription prices in `sample-history.csv` below.

## Usage

Run it with one argument, the path to a price history CSV:

    python3 price_hike_log.py sample-history.csv

That is the real demo command. Running it in this folder prints the same report stored in sample-report.txt. The report goes to stdout, so redirect it to save a copy:

    python3 price_hike_log.py sample-history.csv > my-report.txt

Exit codes: 0 on success, 1 for a missing or unreadable file or a file with no valid rows (one clean error line to stderr, no traceback), 2 for argument errors.

## Input format

The CSV needs a header row exactly like this:

    service,date,price

- Multiple services are allowed and rows may be in any order.
- Dates are ISO format, YYYY-MM-DD.
- Prices are parsed as Decimal. All money and percent math uses Decimal, with money rounded to 2dp and percent rounded to 2dp, ROUND_HALF_UP.

## Rules the report follows

- Name matching: service name matching is exact after normalization (trim surrounding whitespace and casefold). A renamed service reads as two services, because the old and new names never match.
- Sorting: services are sorted by total percent change descending, ties by service name. A service with exactly one entry reports "no history yet", has no change lines, and is listed last by name.
- Percent per year: percent-per-year = total percent change / (days between first and last date / 365.25). If all entries for a service share one date, the span is 0 days and the per-year line prints as not applicable instead of dividing by zero.
- Largest single jump: the step with the greatest absolute percent change versus the previous step, with the earliest step winning a tie. It is named with its date, dollar amount, and percent.
- Malformed rows: rows with a bad date, a bad price, or missing fields are counted and listed by line number at the end of the report. They are never silently dropped.

## Files

- price_hike_log.py: the tool, a single Python 3 file using only the standard library.
- smoke_test.py: builds fixture CSVs in a temp dir, runs the real CLI, and checks hand-computed values.
- sample-history.csv: demo input with five services, including a decrease and a single-entry service.
- sample-report.txt: the output of running the demo command on sample-history.csv.

## Honest limits

- The history is only as complete as the records kept. If a price change was never written down, this tool cannot see it, and the steps, span, and per-year figures all assume the recorded rows are the full story.
- Percent per year spreads the total change evenly across the span. Real price changes happen in steps on specific dates, not smoothly, so treat the per-year figure as a comparison shortcut, not a description of what happened in any single year.
- The tool compares prices as recorded. It does not adjust for inflation, plan changes, taxes, fees, or differences in what a service included at each price.
