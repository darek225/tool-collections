# SubCancel

SubCancel reads a subscription list and a stated window, and lists the renewals landing in the window, with the window total and a cancel-by date for each renewal where a lead time is known.

Positioning: SubTally (batch5) reads bank statements to find subscriptions; SubCancel reads the plan to watch the dates SubTally cannot see.

Privacy: SubCancel reads only the local CSV file you give it. It makes no network calls.

## How to run

```
python3 sub_cancel.py <subscriptions.csv> --from YYYY-MM-DD --to YYYY-MM-DD
python3 sub_cancel.py <subscriptions.csv> --days N [--today YYYY-MM-DD]
```

With `--days N`, the window starts at `--today` (or the current date if `--today` is omitted) and runs for N days including the start date. For example, `--days 28 --today 2027-02-01` covers 2027-02-01 to 2027-02-28.

Python 3, standard library only. All money is handled in decimal.Decimal and printed to the cent.

## Maintaining the list

The list is the product, not a file you have to hand author. Four subcommands maintain it in place:

```
python3 sub_cancel.py add <subscriptions.csv> --name NAME --amount A (--renewal-date D | --cycle C --last-charged D) [--cancel-lead-days N]
python3 sub_cancel.py edit <subscriptions.csv> --name NAME [--new-name NAME] [--amount A] [--renewal-date D | --clear-renewal-date] [--cycle C | --clear-cycle] [--last-charged D] [--cancel-lead-days N | --clear-lead]
python3 sub_cancel.py remove <subscriptions.csv> --name NAME
python3 sub_cancel.py list <subscriptions.csv>
```

- `add` creates the CSV with the standard header if it does not exist yet, and appends one entry. Names are matched case-insensitively, and adding a name that is already listed is an error (use `edit` instead).
- `edit` changes only the fields you name on the entry you name. The edited row is revalidated against the same rules the report enforces (a cycle needs a last-charged date, a row needs either a fixed date or a cycle, amounts and dates must parse). An edit that would break the rules is rejected and the file is left byte for byte unchanged.
- `remove` deletes the named entry; removing a name that is not listed is an error.
- `list` prints the maintained list in file order, one line per subscription with its amount, its renewal rule, and its cancel lead, ending with the count.
- Untouched rows keep their exact original field text through every edit. Errors print one `error:` line and exit 2, the same discipline as the report path.

Worked example, starting from the bundled sample list (a copy, so the sample stays untouched):

```
$ python3 sub_cancel.py add my-subs.csv --name NoteApp --amount 3.99 --cycle monthly --last-charged 2027-01-15 --cancel-lead-days 2
Added NoteApp to my-subs.csv (12 subscription(s) listed)
$ python3 sub_cancel.py edit my-subs.csv --name NoteApp --amount 4.49
Updated NoteApp in my-subs.csv
$ python3 sub_cancel.py list my-subs.csv
...
NoteApp  $4.49  monthly, last charged 2027-01-15, cancel lead 2d
12 subscription(s) listed
```

The February report on that maintained list then includes `2027-02-15  NoteApp  $4.49  cancel by 2027-02-13` and a window total of $147.94. Removing NoteApp again returns the report to the sample output exactly.

## Input format

A CSV file with this header row:

```
name,amount,renewal_date,cycle,last_charged,cancel_lead_days
```

Columns:

- `name` (required): the subscription name.
- `amount` (required): the charge amount, for example `15.99`. A leading `$` and thousands commas are accepted.
- `renewal_date`: a fixed next renewal date in `YYYY-MM-DD`. Use this column on its own, with no cycle.
- `cycle`: one of `weekly`, `monthly`, or `yearly`. Use together with `last_charged` instead of `renewal_date`.
- `last_charged`: the most recent charge date in `YYYY-MM-DD`. Required when `cycle` is set.
- `cancel_lead_days` (optional): whole days before the renewal by which you must cancel. The report prints the cancel-by date as the renewal date minus this many days. Leave blank if unknown, and no cancel-by date is printed for that row.

Each row uses either a fixed `renewal_date` or a `cycle` plus `last_charged`, never both.

## How renewals are computed

- Fixed rows use their `renewal_date` as given.
- Cycle rows advance the cycle from `last_charged` until the first renewal date lands on or after the window start. If that date also lands on or before the window end, the renewal is listed. Only that first renewal per row is considered, so each subscription appears at most once per report.
- Results are sorted by renewal date, then by name.
- The window total is the sum of the listed amounts only.

Month-end rule: monthly and yearly arithmetic clamps to month end while keeping the anchor day where possible. A monthly subscription last charged on Jan 31 renews on Feb 28 (Feb 29 in a leap year), then on Mar 31, not Mar 28. A yearly subscription last charged on Feb 29 renews on Feb 28 in non-leap years and on Feb 29 again in the next leap year.

## Example

The included `sample-subscriptions.csv` holds 11 subscriptions: streaming, music, cloud storage, software, a gym, news, podcasts, photos, a VPN, a meal planner, and a language tutor.

Command:

```
python3 sub_cancel.py sample-subscriptions.csv --from 2027-02-01 --to 2027-02-28
```

Output (also saved as `sample-report.txt`):

```
SubCancel report
Window: 2027-02-01 to 2027-02-28

2027-02-05  LanguageTutor  $25.00
2027-02-05  MusicPlus  $10.99  cancel by 2027-02-03
2027-02-05  PodcastApp  $4.99  cancel by 2027-02-04
2027-02-10  StreamFlix  $15.99  cancel by 2027-02-07
2027-02-14  CodeEditor Pro  $20.00  cancel by 2027-01-31
2027-02-15  PhotoStorage  $2.99  cancel by 2027-02-12
2027-02-20  CloudDrive  $9.99  cancel by 2027-02-13
2027-02-20  MealPlanner  $8.50  cancel by 2027-02-15
2027-02-28  GymFit  $45.00  cancel by 2027-02-18

Renewals in window: 9
WINDOW TOTAL: $143.45
```

Two sample rows land outside the February window and are not listed: NewsDaily (fixed date 2027-03-01) and VPN Shield (yearly, next renewal 2027-03-10). GymFit shows the month-end rule: last charged Jan 31 monthly, renewing Feb 28.

## Scope

- Dates are `YYYY-MM-DD` only.
- One renewal per subscription per report (the first one on or after the window start).
- Bad rows (missing name or amount, bad date, cycle without a last-charged date, unknown cycle) stop the run with an error naming the row. Nothing is silently dropped.
- SubCancel lists dates from the plan you give it. It does not connect to any provider and cannot cancel anything for you.
