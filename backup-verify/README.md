# BackupVerify

BackupVerify checks a folder of backup archives and reports, for each archive, whether it actually opens and, where a checksum exists, whether it matches that checksum. A backup that cannot be opened, or whose bytes no longer match the checksum recorded for it, is not a backup you can rely on, and this tool says so per archive instead of leaving you to find out during a restore.

It is a single Python 3 file, `backup_verify.py`, standard library only, with no dependencies to install. It is read-only: it extracts nothing to disk and modifies nothing. Test-opening reads member data in chunks and discards it, and hashing streams each archive in chunks, so whole archives are never loaded into memory.

Supported archives: `.zip`, `.tar.gz`, `.tgz`, `.tar`. Anything else in the folder is ignored and counted as skipped in the summary.

## How to run

```
python3 backup_verify.py <folder>
python3 backup_verify.py <folder> --today YYYY-MM-DD
python3 smoke_test.py
```

- `<folder>` is the folder to scan. The scan is not recursive; only files directly in the folder are considered.
- `--today YYYY-MM-DD` overrides the run date printed in the header. Without it, the header uses today's date. Nothing else in the output depends on the date.
- A folder with no archives is a successful run reporting zero archives (exit 0). A missing folder is exit 2 with a clean error message and no traceback.

Each archive is reported on one line with its name, size in bytes, member count (file members only, not directories, and only when it opens), checksum state, verdict, and reason. The run ends with a summary line giving the count per verdict and the number of skipped non-archive files. Checksum entries that name a file which is not a present archive (orphan entries) are listed in a short Notes section and are not treated as archives.

## Checksum discovery

Two sources are checked, in this order:

1. A sidecar file named `<archive filename>.sha256` next to the archive, for example `good.zip.sha256`. Its content is either a bare 64-hex hash or sha256sum format (`<hash>  <filename>` or `<hash> *<filename>`). If a sidecar exists but no valid 64-hex hash can be parsed from it, the checksum state is malformed.
2. A checksums file in the folder named `checksums.sha256` or `SHA256SUMS`, in sha256sum format, one file per line. Entries match archives by basename.

A sidecar takes precedence over the checksums file if both exist for the same archive.

Checksum files themselves, sidecars and the checksums file, are not counted as skipped files.

## Test-open

- `.zip`: the archive is opened with `zipfile` and a full CRC pass runs over every member (`testzip`). File members are counted.
- `.tar`, `.tar.gz`, `.tgz`: the archive is opened with `tarfile` and every file member's data is read fully in chunks and discarded. File members are counted.
- A truncated or corrupt stream surfaces as a per-archive failure with the reason recorded. It never crashes the run.

## Verdict rules

Per archive the tool determines whether it opens (test-open pass or fail, with a reason) and its checksum state (match, mismatch, none, or malformed). The verdict is:

- Checksum mismatch: CORRUPT.
- Test-open fails: CORRUPT, with the reason from the failure.
- Checksum match and it opens: OK.
- No checksum and it opens: UNVERIFIABLE, reason "no checksum to check against".
- Malformed checksum and it opens: UNVERIFIABLE, reason "checksum present but unreadable".

## Exit codes

- 0: no archive is CORRUPT.
- 1: at least one archive is CORRUPT.
- 2: usage or input errors, such as a missing folder.

UNVERIFIABLE does not fail the run.

## The plain limit

A checksum made after corruption proves nothing. If an archive was already damaged when its checksum was generated, the checksum will match the damaged bytes and this tool will report OK. The tool verifies against whatever checksum exists, and it says UNVERIFIABLE when none exists. It cannot tell you a checksum was trustworthy when it was made.

## Real demo run

The `demo-backups/` folder in this directory holds three real archives copied from the batch 19 dist folder, each with a `.sha256` sidecar. Two sidecars hold the correct hash. The sidecar for `trail-mix-v0.1.0.zip` was deliberately made wrong (all zeros). The captured output is in `demo-report.txt`:

```
form-letter-v0.1.0.zip | size=4423 | members=2 | checksum=match | verdict=OK | reason=checksum matches and archive opens
sleep-shift-v0.1.0.zip | size=5022 | members=2 | checksum=match | verdict=OK | reason=checksum matches and archive opens
trail-mix-v0.1.0.zip | size=5764 | members=2 | checksum=mismatch | verdict=CORRUPT | reason=checksum mismatch

Summary: OK=2 CORRUPT=1 UNVERIFIABLE=0 skipped=0
```

That run exits 1 because one archive is CORRUPT.

## Run on the batch 19 dist folder as-is

Running the tool on `~/workspace/overnight-tools/batch19/dist` as-is, with no checksums added, gives UNVERIFIABLE for each of its three zips, because no checksums exist there. The PackCheck `.manifest.txt` files next to the zips are not sha256 sidecars, so they are ignored as checksums and counted as skipped. The captured output is in `batch19-report.txt`:

```
form-letter-v0.1.0.zip | size=4423 | members=2 | checksum=none | verdict=UNVERIFIABLE | reason=no checksum to check against
sleep-shift-v0.1.0.zip | size=5022 | members=2 | checksum=none | verdict=UNVERIFIABLE | reason=no checksum to check against
trail-mix-v0.1.0.zip | size=5764 | members=2 | checksum=none | verdict=UNVERIFIABLE | reason=no checksum to check against

Summary: OK=0 CORRUPT=0 UNVERIFIABLE=3 skipped=3
```

That run exits 0, because UNVERIFIABLE does not fail a run. As an independent spot check, `unzip -t` on `form-letter-v0.1.0.zip` from that folder reports both members OK and "No errors detected in compressed data", which agrees with BackupVerify's test-open result for that archive (2 members, opens).

## Smoke test

```
python3 smoke_test.py
```

The smoke test builds its fixtures programmatically in a temp folder: a good zip with a correct sidecar, a stored (uncompressed) zip with one byte flipped inside a member's stored data so its CRC check must fail, a tar.gz with a wrong but well-formed sidecar hash, a plain zip with no checksum anywhere, and a zip whose sidecar contains garbage text. It asserts all five verdicts, the exact summary counts (OK 1, CORRUPT 2, UNVERIFIABLE 2), the exit code 1 for that folder, exit code 0 for a clean folder holding only the good and plain fixtures, exit code 2 for a missing folder, exit code 0 for an empty folder, and that the tool created or modified no files in the fixture folder. Current result: PASS, 30 assertions.
