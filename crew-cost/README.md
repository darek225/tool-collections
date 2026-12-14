# CrewCost

CrewCost reads a schedule CSV plus a rates CSV and prints the whole-schedule labor cost: what each person, each role, and each day cost, the single most expensive day, and a grand total. Persons with no rate are listed as unrated instead of being dropped.

## What it does

- The header names the most expensive day with its cost.
- The PER PERSON table shows hours, rate, and cost per person, sorted by cost descending, ties by name ascending.
- The PER ROLE table shows hours and cost per role, same sort. An empty role prints as "(no role)".
- The PER DAY table shows hours and cost per date, sorted by date ascending.
- The grand total line gives total hours and total cost. The per-person, per-role, and per-day cost totals all agree.
- Rows that fail to parse are counted and listed by line number with reasons in the header. They are never silently dropped.
- Persons in the schedule with no rate in the rates file appear in the UNRATED section with their hours, priced at $0.00. Their hours count in the hour totals but contribute $0 to the cost totals. If there are none, the section prints "Unrated: none".

## Cost rule

Every hour is charged at the person's straight rate. There is no overtime rule in this tool: ShiftPay owns overtime. Shift cost is hours times rate, summed unrounded; rounding happens only when money is printed (to the cent, half up). All money math uses Decimal. A shift whose end is at or before its start crosses midnight and ends on the next day, and its hours are charged to the start date.

## CSV formats

Schedule CSV, header row:

    person,date,start,end,role

- person: the crew member's name. Must match a name in the rates file to be priced.
- date: YYYY-MM-DD, the shift start date.
- start, end: HH:MM in 24h form.
- role: optional. An empty role prints as "(no role)".

Rates CSV, header row:

    name,rate

- The rates file is keyed by person: one hourly rate per name. This is the rate source for the whole report.
- A bad rates row (missing name or rate, a rate that is not a number, a negative rate, or a duplicate name) is a clean error, exit 2.

## Usage

    python3 crew_cost.py SCHEDULE.csv --rates RATES.csv [--output FILE]
    python3 crew_cost.py --enter SCHEDULE.csv [--rates RATES.csv] [--output FILE]

Entry mode (`--enter`) builds the schedule for you, so nobody has to hand author the exact CSV. It writes a normal schedule CSV (header plus one row per shift) at the path you name, and that file then works with the plain CSV path like any other schedule.

- On a terminal it prompts field by field: Person, Date, Start, End, Role, repeating until you leave Person blank.
- Piped or pasted, it reads one shift per line in the schedule CSV's own field order, without the header: `person,date,start,end,role` (role may be left off). Blank lines are skipped and a line reading `done` ends entry. For example:

        Dale Mercer,2027-03-01,07:00,17:00,crew lead
        Rosa Lima,2027-03-01,07:00,16:00,operator
        done

- With `--rates` named, entry mode goes on to print the cost report for the schedule it just built. Without `--rates` it only writes the CSV and reports how many shifts were entered.
- A line with the wrong number of fields is a clean error naming the entry line, exit 2, and no file is written. The entered rows go through the same loader as any schedule CSV, so a bad time or date is reported by line number in the report header exactly as with a hand written file.

Because entry mode writes the identical CSV format and the report runs through the identical code, the costing is the same by construction. It is also proven: entering all 48 sample shifts line by line produces a file byte-identical to `sample-schedule.csv`, and its report matches the CSV path's report line for line (apart from the schedule file name in the header).

The report goes to stdout unless --output names a file, so redirect it to save a copy:

    python3 crew_cost.py sample-schedule.csv --rates sample-rates.csv > my-report.txt

Exit codes: 0 on success, 2 for a missing or unreadable schedule or rates file, a bad rates row, or an argument error such as a missing --rates. Errors print one clean "error: ..." line to stderr, with no traceback.

## Real example

Actual demo command, run from this folder:

    python3 crew_cost.py sample-schedule.csv --rates sample-rates.csv

The demo is a two-week landscaping schedule: 10 workdays, 5 crew, 48 shifts, including an overnight irrigation repair on 2027-03-04 (21:00 to 05:00) and a 12-hour storm cleanup shift on 2027-03-05. Actual output (also stored in sample-report.txt, byte-identical to a fresh run):

    CrewCost Report
    ===============
    Schedule file: sample-schedule.csv
    Rates file: sample-rates.csv
    Cost rule: every hour at the person's straight rate; no overtime rule (ShiftPay owns overtime).
    Valid shifts: 48
    Malformed rows: 0
    Most expensive day: 2027-03-10 ($1,057.50)

    Per person
    ----------
    Person                  Hours       Rate         Cost
    Dale Mercer                96     $30.00    $2,880.00
    Rosa Lima                89.5     $24.50    $2,192.75
    Jay Ortiz                  90     $19.00    $1,710.00
    Sam Whitaker               77     $22.00    $1,694.00
    Tom Beck                   76     $21.00    $1,596.00

    Per role
    --------
    Role                    Hours         Cost
    crew lead                  96    $2,880.00
    operator                 89.5    $2,192.75
    laborer                    90    $1,710.00
    driver                     77    $1,694.00
    irrigation tech            76    $1,596.00

    Per day
    -------
    Date                    Hours         Cost
    2027-03-01                 45    $1,057.00
    2027-03-02               43.5    $1,015.00
    2027-03-03               36.5      $871.00
    2027-03-04               43.5    $1,019.25
    2027-03-05               42.5    $1,026.00
    2027-03-08               44.5    $1,042.00
    2027-03-09               44.5    $1,033.25
    2027-03-10                 45    $1,057.50
    2027-03-11                 44    $1,030.75
    2027-03-12               39.5      $921.00

    Grand total: 428.5 hours, $10,072.75

    Unrated
    -------
    Unrated: none

## Smoke test

    python3 smoke_test.py

The test uses a hand-computed fixture: three rated crew and one deliberately unrated person, an overnight shift crossing midnight, and one malformed row (bad time) that must be listed by line number. It asserts every per-person, per-role, and per-day figure exactly, the most expensive day, the grand total, and that all three cost totals agree at $624.00. It also AST-checks parse_date, parse_time, fmt_hours, fmt_money, load_schedule, and load_rates against ShiftPay's shift_pay.py (they are copied verbatim), checks the "Unrated: none" and "(no role)" cases, and checks the clean error paths for a missing schedule file, a missing rates file, a bad rates row, and a missing --rates argument. It prints a pass count and exits nonzero on failure.

Single file Python 3, standard library only.
