# CrewDay Sheet

CrewDay Sheet turns a plain text list of the day's jobs into a one-page HTML day sheet a field crew can run from: jobs in time order with addresses and crews, a materials checklist on each job, and one consolidated list at the bottom for loading the truck.

It is for crew leads and small field-service or landscaping businesses who plan the day on paper or in a notes app and want one printable sheet instead. One HTML file comes out, styled for print: open it in a browser and print it or save it as PDF. Single Python 3 file, standard library only. No accounts, no services, nothing leaves your machine. No money anywhere in it: no prices, no totals, just the day.

Worked example, using the sample day in this folder (an aeration and overseed job, a paver patio check, and a leaf cleanup):

```
$ python3 crew_day_sheet.py sample-day.txt -o sample-day-sheet.html
Wrote sample-day-sheet.html (3 jobs, first at 8:00 AM)
```

The sheet lists the three jobs in time order with a checkbox next to every material, and the consolidated load list dedupes materials shared by more than one job.

## Input format

Optional `Business` and `Date` headers, then one block per job. Jobs can be typed in any order; the sheet sorts them by start time.

```text
Business: Andola Lawn Care
Date: Saturday, December 13, 2026

Job: Core aeration and overseed
Address: 1204 Providence Rd, Indian Trail NC
Time: 8:00 AM - 10:30 AM
Crew: Darek, Keegan
Materials: Core aerator; Fescue seed, 50 lb bag; Starter fertilizer; Fuel can
```

Per job: `Job`, `Address`, and `Time` are required. `Crew` and `Materials` are optional. Materials are separated by semicolons. Times can be `8:00 AM - 10:30 AM`, `8:00 to 10:30`, or 24-hour `08:00 - 10:30`.

The parser is conservative on purpose. A line it does not understand, a job missing its address or time, or a time window that ends before it starts is an error with a line number, and no sheet is written. It never guesses.

## Run it

```bash
python3 crew_day_sheet.py day.txt [-o sheet.html]
```

Without `-o` the output is named after the input, for example `day-sheet.html`.

## Example

The sample day in this folder is a landscaping day: an aeration and overseed job, a paver patio check, and a leaf cleanup. Real run on this machine:

```text
$ python3 crew_day_sheet.py sample-day.txt -o sample-day-sheet.html
Wrote sample-day-sheet.html (3 jobs, first at 8:00 AM)
```

The sheet (`sample-day-sheet.html`, generated from `sample-day.txt`) lists the three jobs in time order with a checkbox next to every material, and the consolidated list at the bottom has 11 items: the fuel can appears on two jobs but only once in the load list, which is the point.

## Smoke test

```bash
python3 smoke_test.py
```

Builds a three-job day entered out of order and checks the HTML comes out sorted by start time, checks the consolidated list dedupes a material shared by two jobs, checks that HTML planted in a job name is escaped, and checks that a line with no field and a nonsense time both exit 1 with a clean error and no traceback. Prints PASS when all of it holds.
