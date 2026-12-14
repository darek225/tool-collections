# CronCensus

CronCensus is a read-only inventory of scheduled automation on a machine. It reads cron and systemd timer sources and prints one table of everything it finds: schedule, command, and source. It runs nothing it finds and changes nothing. For any source it cannot read, it prints a per-source note saying so instead of guessing or staying silent.

## Usage

```
python3 cron_census.py
python3 cron_census.py --root DIR
```

No arguments are required for a live census. Python 3, standard library only.

## Sources

Each of these is attempted on every run, and each is reported in the summary, with either an entry count or a note explaining that it was absent or unreadable:

- The current user's crontab, read with the `crontab -l` command. If the `crontab` command is not installed, or the user has no crontab, that is noted.
- `/etc/crontab`, read as a file. Absent or unreadable is noted.
- `/etc/cron.d/*`, each readable file. An absent directory or an unreadable file is noted.
- systemd timers, read with `systemctl list-timers --all --no-pager --no-legend`. If `systemctl` is missing or errors (for example in a container not booted with systemd), that is noted.

Parsing rules for crontab-format files: blank lines and comments are skipped, environment assignments (`NAME=value`) are skipped, `@daily` / `@hourly` / `@reboot` style lines keep their keyword as the schedule, and standard 5-field schedules are kept as-is textually. Cron expressions are not expanded into prose.

`/etc/crontab` and `cron.d` files carry an extra user field between the schedule and the command. CronCensus shows that user as a `(user)` prefix in the COMMAND column.

For systemd timers, the SCHEDULE column shows the timer unit, plus the next elapse when it can be parsed from the listing, and the COMMAND column shows the service the timer activates.

## Output format

A plain text table with aligned columns:

```
SCHEDULE | COMMAND | SOURCE
```

Commands are truncated to about 60 characters. After the table comes a summary line with the total entry count, then a per-source list with the count for each source, or the absent or unreadable note for that source.

## Snapshot mode: --root

`--root DIR` redirects every file source to a snapshot directory, which is the way to census a snapshot or another machine's copied files:

- `DIR/crontab.txt` stands in for the user crontab (a plain file instead of running `crontab -l`)
- `DIR/etc-crontab` stands in for `/etc/crontab`
- `DIR/cron.d/` stands in for `/etc/cron.d/`
- `DIR/timers.txt` is a saved `systemctl list-timers` output, used instead of calling `systemctl`

This is also how the smoke test points the tool at fixtures.

## This machine's run

On this machine (the run saved in `demo-report.txt`), CronCensus found 23 entries in total. systemd timers accounted for 21 entries, including the Andola and WildClash watchdog, backup, and factory timers, plus stock timers such as `fstrim.timer` and `apt-daily.timer`. `/etc/cron.d` accounted for 2 entries, both from the `e2scrub_all` file. Two sources produced notes instead of entries: the user crontab could not be read because the `crontab` command is not installed on this machine, and `/etc/crontab` is absent.

## Honest limits

CronCensus reads files and runs two read-only list commands (`crontab -l` and `systemctl list-timers`). That is all it sees. It does not inspect the Muse scheduler or any app-internal scheduling that does not live in cron or systemd files, so automation managed inside an application will not appear here. It does not follow includes, expand cron expressions, read per-user crontabs for other users, or check whether a listed job actually ran. Timer parsing is loose by design: it takes the timer unit and the unit it activates from the listing and does not parse the full calendar expression behind a timer.

## Files

- `cron_census.py`: the tool, a single Python 3 file, standard library only.
- `smoke_test.py`: builds fixture files in a temp dir, runs the tool with `--root`, and asserts the expected entries, schedules, source labels, and total count. Prints PASS/FAIL counts and exits nonzero on failure.
- `demo-report.txt`: the captured output of a real run with no `--root` on this machine.
