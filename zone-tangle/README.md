# ZoneTangle

DST danger-date finder for a recurring event. Single-file Python 3 tool, standard library only, using `zoneinfo` for all timezone math.

You have a weekly call at the same wall-clock time at home. When daylight saving time starts or ends in your zone or in a participant zone, the converted local time elsewhere shifts by an hour. ZoneTangle lists the next occurrences and flags exactly the dates where a target zone's converted time changes from the previous week. Those are the dates to warn people about.

## Requirements

- Python 3.9 or newer (for `zoneinfo`)
- An IANA tz database on the system, or the `tzdata` package

## Usage

```
python3 zone_tangle.py --weekday mon --time 09:00 --zone America/New_York --to America/Chicago,Europe/London,Australia/Sydney --count 8 --from 2026-02-23
```

Flags:

- `--weekday` - weekday of the recurring event: `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, or `sun`
- `--time` - local wall time in the home zone, `HH:MM`
- `--zone` - home IANA zone name, for example `America/New_York`
- `--to` - comma-separated target IANA zone names
- `--count` - number of occurrences to list (default 8)
- `--from` - start date `YYYY-MM-DD` (default today). The first occurrence is the first date on or after the start date matching the weekday.
- `--html FILE` - also write a standalone HTML version of the table, with flagged rows highlighted
- `--json` - write machine-readable JSON to stdout. `--json FILE` writes JSON to a file and still prints the text table.

Bad zone names or bad flags produce a clean error, a nonzero exit code, and no traceback.

## How flagging works

The first occurrence is the baseline and is never flagged. For each later occurrence, each target zone's converted local time is compared with the previous occurrence's converted local time in that same zone. If it differs, the row is flagged and the flag names the zone or zones that shifted.

## Real example

Command run on 2026-12-12, crossing US spring forward (Mar 8, 2026), London BST start (Mar 29, 2026), and Sydney fall back (Apr 5, 2026):

```
python3 zone_tangle.py --weekday mon --time 09:00 --zone America/New_York --to America/Chicago,Europe/London,Australia/Sydney --count 8 --from 2026-02-23
```

Real output:

```
ZoneTangle: weekly mon 09:00 in America/New_York
Date       | Home America/New_York     | America/Chicago           | Europe/London             | Australia/Sydney          | Flag
-----------+---------------------------+---------------------------+---------------------------+---------------------------+---------------------------------------
2026-02-23 | 2026-02-23 09:00 (-05:00) | 2026-02-23 08:00 (-06:00) | 2026-02-23 14:00 (+00:00) | 2026-02-24 01:00 (+11:00) |
2026-03-02 | 2026-03-02 09:00 (-05:00) | 2026-03-02 08:00 (-06:00) | 2026-03-02 14:00 (+00:00) | 2026-03-03 01:00 (+11:00) |
2026-03-09 | 2026-03-09 09:00 (-04:00) | 2026-03-09 08:00 (-05:00) | 2026-03-09 13:00 (+00:00) | 2026-03-10 00:00 (+11:00) | SHIFT: Europe/London, Australia/Sydney
2026-03-16 | 2026-03-16 09:00 (-04:00) | 2026-03-16 08:00 (-05:00) | 2026-03-16 13:00 (+00:00) | 2026-03-17 00:00 (+11:00) |
2026-03-23 | 2026-03-23 09:00 (-04:00) | 2026-03-23 08:00 (-05:00) | 2026-03-23 13:00 (+00:00) | 2026-03-24 00:00 (+11:00) |
2026-03-30 | 2026-03-30 09:00 (-04:00) | 2026-03-30 08:00 (-05:00) | 2026-03-30 14:00 (+01:00) | 2026-03-31 00:00 (+11:00) | SHIFT: Europe/London
2026-04-06 | 2026-04-06 09:00 (-04:00) | 2026-04-06 08:00 (-05:00) | 2026-04-06 14:00 (+01:00) | 2026-04-06 23:00 (+10:00) | SHIFT: Australia/Sydney
2026-04-13 | 2026-04-13 09:00 (-04:00) | 2026-04-13 08:00 (-05:00) | 2026-04-13 14:00 (+01:00) | 2026-04-13 23:00 (+10:00) |

tz database version: 2026e (system tz database)
```

Reading it: on 2026-03-09 New York springs forward, so London drops from 14:00 to 13:00 and Sydney drops from 01:00 to 00:00. Chicago does not shift because Chicago springs forward on the same date as New York. On 2026-03-30 London starts BST and returns to 14:00. On 2026-04-06 Sydney falls back and moves from 00:00 to 23:00 the previous day.

The footer prints the tz database version when it can be determined (from the `tzdata` package or the system tz database files); otherwise it states that the system tz database is in use.

## HTML output

```
python3 zone_tangle.py --weekday mon --time 09:00 --zone America/New_York --to Europe/London --html report.html
```

The HTML file is standalone (inline CSS, no external assets). Flagged rows carry `class="flagged"` and are highlighted in yellow.

## JSON output

`--json` prints a list of occurrences. Each item has the occurrence date, home local time and UTC offset, a per-zone map with local date, local time, full ISO datetime and UTC offset, plus `shifted_zones` and `flagged`.

## Testing

```
python3 smoke_test.py
```

The smoke test computes every expectation independently with `zoneinfo` (it does not import the tool), covers a spring case starting 2026-02-23 and a fall case starting 2026-10-19, checks the text table, the HTML highlight, and clean errors for bad zones. Exit code 0 means all assertions passed.

## License

MIT
