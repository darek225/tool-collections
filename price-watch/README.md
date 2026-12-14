# PriceWatch Local

PriceWatch Local is a manual supply-price log. You record prices yourself in a simple CSV file, and the tool reports on that log: the latest price per store for each item, the cheapest store within each unit, and the price-change history with increases flagged.

It is for anyone who buys the same supplies repeatedly, for example a landscaping business watching mulch, pine straw, and fertilizer prices across stores, and wants to know which store is cheapest right now and what has gone up. Manual entry only: no network, no scraping, no accounts. The tool works only from your own log, and it says so at the top of every report it prints. Single file, Python 3, standard library only. Money is handled with decimal.Decimal throughout, never float.

## One price tracking habit, two tools

PriceWatch Local and PriceHikeLog (batch44) are one product entry with two halves, not two separate tools to learn:

- **Log prices here, in PriceWatch.** Every price you record goes into the one CSV log with `add`. The `report` command answers the shopping questions: latest price per store, cheapest store per unit, and the change history per item and store.
- **Review creep in PriceHikeLog.** When you want the long view on one item at one store (how much has it crept in total, what was the single biggest jump, what is the per-year pace), PriceHikeLog reads a small history file and reports steps, total change, and percent per year.

The habit is: keep the log in PriceWatch as prices change, and pull a series across to PriceHikeLog when a price feels like it has been creeping. The combined worked example below runs the same prices through both halves.

Worked example, reporting on the sample log in this folder:

```
$ python3 price_watch.py report --file sample-prices.csv
PriceWatch Local Report
Source: your own manually kept price log only. No scraping, no network.

Item: PVC pipe
Unit comparison: prices are only compared within the same unit. No conversion between different units.
Latest price per store:
  Home Depot: $6.48 per each on 2026-11-15
  Lowes: $5.95 per each on 2026-12-01
  SiteOne Landscape Supply: $6.20 per each on 2026-12-01
Cheapest store by unit:
  unit 'each': Lowes at $5.95 per each on 2026-12-01
```

The full report on the sample log, covering every item, is saved in `sample-report.txt`.

## CSV format

Header (required, exactly this):

```
date,item,store,price,unit
```

- `date`: YYYY-MM-DD
- `item`: free text, e.g. mulch
- `store`: free text, e.g. Home Depot
- `price`: decimal dollars, e.g. 12.34
- `unit`: free text like each, lb, bag, or gal. May be empty.

## Commands

### add

Append one row to the log. The file is created with the header if it does not exist yet. An invalid date or price prints a clean error to stderr and exits nonzero, with no traceback, and nothing is appended.

Real example, using a row from the sample log (`sample-prices.csv`):

```
python3 price_watch.py add --file sample-prices.csv --date 2026-11-15 --item mulch --store "Home Depot" --price 4.48 --unit bag
```

Actual output:

```
Added: 2026-11-15, mulch, Home Depot, $4.48 per bag
```

### report

Print a plain-text report for every item in the log, or for one item with `--item`.

```
python3 price_watch.py report --file sample-prices.csv --item mulch
```

Actual output for that command on the sample log:

```
PriceWatch Local Report
Source: your own manually kept price log only. No scraping, no network.

Item: mulch
Unit comparison: prices are only compared within the same unit. No conversion between different units.
Latest price per store:
  Home Depot: $4.48 per bag on 2026-12-01
  Lowes: $3.98 per bag on 2026-12-01
  SiteOne Landscape Supply: $3.90 per bag on 2026-12-01
Cheapest store by unit:
  unit 'bag': SiteOne Landscape Supply at $3.90 per bag on 2026-12-01
Price-change history:
  Home Depot:
    2026-11-01: $3.98 (first entry)
    2026-11-15: $4.48 (change +$0.50) UP INCREASE
    2026-12-01: $4.48 (change +$0.00) UNCHANGED
  Lowes:
    2026-11-01: $4.28 (first entry)
    2026-11-15: $4.28 (change +$0.00) UNCHANGED
    2026-12-01: $3.98 (change -$0.30) DOWN
  SiteOne Landscape Supply:
    2026-11-01: $3.75 (first entry)
    2026-11-15: $3.90 (change +$0.15) UP INCREASE
    2026-12-01: $3.90 (change +$0.00) UNCHANGED
```

Run without `--item` to report on all items. The full output on the sample log is saved in `sample-report.txt`.

For each item the report shows:

- Latest price per store: the most recent dated entry for that item at each store, with its date.
- Cheapest store: see the unit rules below.
- Price-change history: a chronological list per item and store, with the change versus the previous entry for that same item and store, flagged UP or DOWN. Any increase is also flagged with the word INCREASE.

## Unit-comparison rules (as implemented)

- Prices are only compared within the same stated unit. There is no conversion between different units, so there is no lb-to-each math.
- The latest-per-store table is the unit-cost comparison: entries for the same item with the same unit are directly comparable there.
- Cheapest store is reported per unit: latest prices are grouped by unit, and the cheapest store is named inside each unit group.
- If units differ across stores for the same item, the report prints a note that units differ for that item and that cheapest is reported per unit.

## Malformed rows

If the log has a row with the wrong field count, an unparseable date, or an unparseable price, `report` does not crash. It prints a clean error naming the line number to stderr and exits nonzero, for example:

```
Error: line 3: invalid price 'not-a-price'
```

## Combined worked example: the same log through both tools

Start with the PriceWatch half on the bundled sample log. The mulch section of `python3 price_watch.py report --file sample-prices.csv` (full output in `sample-report.txt`) shows Home Depot mulch going $3.98 to $4.48 a bag during November 2026, flagged UP INCREASE, while SiteOne ends cheapest at $3.90.

That answers where to buy. To review the creep itself, take one series out of the same log into PriceHikeLog's format. The mapping is mechanical: one series is one item at one store, the service name is the item and store joined with " at ", and the date and price columns carry across. Two series pulled from `sample-prices.csv` ship in this folder as `sample-hike-history.csv`:

```
service,date,price
mulch at Home Depot,2026-11-01,3.98
mulch at Home Depot,2026-11-15,4.48
mulch at Home Depot,2026-12-01,4.48
fertilizer at Lowes,2026-11-01,39.98
fertilizer at Lowes,2026-11-15,39.98
fertilizer at Lowes,2026-12-01,41.98
```

Run it through the other half:

```
python3 ../../batch44/price-hike-log/price_hike_log.py sample-hike-history.csv
```

The report's findings on those same prices:

- mulch at Home Depot: total change +$0.50 (+12.56%) over 30 days, largest single jump 2026-11-15 (+$0.50, +12.56%). That is the same +$0.50 step PriceWatch flags as UP INCREASE, now stated as a total and a percent.
- fertilizer at Lowes: total change +$2.00 (+5.00%) over 30 days, largest single jump 2026-12-01 (+$2.00, +5.00%).

One caution the numbers make concrete: PriceHikeLog's percent per year annualizes whatever span you feed it, so on a 30 day span it prints +152.95% per year for the mulch series. That figure is a comparison shortcut over a very short span, not a prediction; PriceHikeLog's own Honest limits section says the same. The per-year pace becomes meaningful on histories of a year or more, like the subscription histories in PriceHikeLog's own sample. For short spans, read the total change and the largest jump, which are exact.

## Files

- `price_watch.py`: the tool.
- `sample-prices.csv`: a landscaping-supplies demo log (mulch, pine straw, fertilizer, PVC pipe) across 3 stores and several dates, including price increases.
- `sample-hike-history.csv`: two series pulled from the sample log in PriceHikeLog's format, for the combined worked example above.
- `sample-report.txt`: the actual captured output of running `report` on the sample log.
- `smoke_test.py`: builds a fixture log with one item at 3 stores across 4 dates and checks the cheapest store, the latest price per store, and the change history. Run it with `python3 smoke_test.py`.
