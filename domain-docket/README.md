# DomainDocket

DomainDocket reads your own text list of domains and prints a renewal report: what renews when, what is overdue or due soon, and what the portfolio costs per year.

It is for anyone who owns a handful of domains across different registrars and wants one sorted renewal list instead of logging in everywhere. It is a single Python 3 file and uses only the standard library. It is local only: it never queries DNS, registrars, or any network, and the report header says so plainly.

Worked example, using the sample list in this folder, pinned to 2026-12-12:

```
$ python3 domain_docket.py sample-domains.txt --today 2026-12-12 --out sample-report.txt
DomainDocket renewal report
As of: 2026-12-12
No lookups were performed: this report is based only on the local list file. No DNS, registrar, or network queries were made.

Domains (sorted by renewal date):
2026-11-30 | andola.example.com | Name.com | $13.99 | OVERDUE
2026-12-12 | musepc.example.com | Name.com | $12.99 | DUE IN 30 DAYS
2026-12-20 | bookvera.app | Cloudflare | $14.50 | DUE IN 30 DAYS
```

The full report on the sample list, with the summary counts and yearly burn, is saved in `sample-report.txt`.

## How to run

```
python3 domain_docket.py <listfile> [--today YYYY-MM-DD] [--out PATH]
```

Options:

- `<listfile>`: required. Path to your domain list (format below).
- `--today YYYY-MM-DD`: optional. Sets the as-of date for the report. Defaults to the real current date. Use it to test or to reproduce a report.
- `--out PATH`: optional. Also writes the report to this file. The report always goes to stdout as well.

Run the smoke test with:

```
python3 smoke_test.py
```

## Input format

One domain per line. Fields are separated by `|` (pipe). Blank lines and lines starting with `#` are ignored.

```
domain | registrar | renewal-date | yearly-price
```

- `domain` is required and must contain a dot.
- `registrar` may be any text.
- `renewal-date` is `YYYY-MM-DD`.
- `yearly-price` is optional. If present it may look like `12.99` or `$12.99`. Prices are parsed with Decimal, never float. A line with only three fields has no price.

Example:

```
darekanderson.me | Name.com | 2027-03-14 | $12.99
```

Malformed lines are skipped, counted, and listed in the report with line number and text. A line is malformed if it has the wrong field count, a bad date, a bad price, or a domain without a dot. A malformed line never crashes the tool.

## Report

The report is plain text. It has a header with the as-of date and the no-lookups statement, then all valid domains sorted by renewal date ascending. Each line shows the renewal date, domain, registrar, yearly price (or `price not listed`), and a flag when one applies.

Flag rules (a domain gets at most one flag, overdue takes precedence):

- `OVERDUE`: renewal date is before today.
- `DUE IN 30 DAYS`: 0 to 30 days remaining, inclusive. A domain renewing today counts, and exactly 30 days counts as DUE IN 30 DAYS.
- `DUE IN 90 DAYS`: 31 to 90 days remaining, inclusive. Exactly 90 days counts as DUE IN 90 DAYS.
- No flag: more than 90 days remaining.

The summary shows: total domains, count overdue, count due in 30 days, count due in 90 days, total yearly burn across domains with a listed price (formatted to the cent), and the count of domains with no price listed.

The malformed section shows the count plus each malformed line. If there are none, it says `0 malformed lines`.

## Exit codes

- 0: success. The report was printed.
- 1: a clean error with no traceback, for example a missing list file, a bad `--today` date, or a file with zero valid domains.

## Real example

The sample list `sample-domains.txt` has 10 domains across Name.com, Cloudflare, and Porkbun, with one domain that has no price listed. The report below was generated with a stated as-of date of 2026-12-12. The same output is saved in `sample-report.txt`.

Command:

```
python3 domain_docket.py sample-domains.txt --today 2026-12-12 --out sample-report.txt
```

Output:

```
DomainDocket renewal report
As of: 2026-12-12
No lookups were performed: this report is based only on the local list file. No DNS, registrar, or network queries were made.

Domains (sorted by renewal date):
2026-11-30 | andola.example.com | Name.com | $13.99 | OVERDUE
2026-12-12 | musepc.example.com | Name.com | $12.99 | DUE IN 30 DAYS
2026-12-20 | bookvera.app | Cloudflare | $14.50 | DUE IN 30 DAYS
2027-01-11 | carolinatradesites.com | Porkbun | $11.25 | DUE IN 30 DAYS
2027-01-25 | portfolio.example.com | Porkbun | $9.99 | DUE IN 90 DAYS
2027-02-15 | dowser.example.com | Porkbun | price not listed | DUE IN 90 DAYS
2027-03-12 | wildclash.example.com | Cloudflare | $10.75 | DUE IN 90 DAYS
2027-03-14 | darekanderson.me | Name.com | $12.99
2027-05-19 | dealsnipers.example.com | Cloudflare | $13.49
2027-08-04 | backseat.example.com | Name.com | $12.99

Summary:
Total domains: 10
Overdue: 1
Due in 30 days: 3
Due in 90 days: 3
Total yearly burn: $112.94
Domains with no price listed: 1

Malformed lines:
0 malformed lines
```
