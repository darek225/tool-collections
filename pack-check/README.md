# PackCheck

PackCheck is a pre-publish zip verifier. It checks a zip file against a manifest before the zip is published, and reports a clear PASS or FAIL: expected files missing from the zip, unexpected files in the zip, and size mismatches are all named.

It is for anyone shipping zip downloads who wants the published file checked against what was meant to ship, instead of finding out from a user. It is a single Python 3 file and uses only the standard library (zipfile, hashlib, json, argparse). It is read-only: it reads the zip central directory only and never extracts anything to disk.

Worked example, using the sample package and manifest in this folder:

```
$ python3 pack_check.py sample-package.zip --manifest sample-manifest.tsv
Zip: sample-package.zip
Manifest: sample-manifest.tsv (text)
PASS
```

## How to run

```
python3 pack_check.py <zipfile> --manifest <manifest>
```

Options:

- `--manifest <path>`: required. Path to a text manifest or a ReleaseKit manifest.json.
- `--allow-strays`: optional. Downgrades stray entries from failures to warnings.

Run the smoke test with:

```
python3 smoke_test.py
```

## What it checks

In text manifest mode:

- MISSING: expected paths that are not in the zip.
- UNEXPECTED: files in the zip that are not in the expected list.
- SIZE MISMATCH: an expected size that does not match the actual uncompressed size in the zip.

In ReleaseKit manifest mode:

- The zip SHA-256 must equal the manifest sha256 field.
- The zip byte size must equal the manifest size_bytes field.
- The zip filename should equal the manifest asset field. A mismatch is a warning only, not a failure.
- Per-file checks are skipped in this mode. The format carries no per-file list, and the report says so plainly.

In both modes:

- STRAY: stray entries fail the check by default. With `--allow-strays` they are reported as warnings and do not fail the check.
- Directory entries in the zip are not treated as files.

Missing files, a missing manifest, a missing zip, an invalid zip, and bad JSON are reported as clean errors with no traceback.

## Manifest format 1: plain text

One expected path per line. Blank lines and lines starting with `#` are ignored.

A line may optionally carry an expected uncompressed size, either after a tab or after a space, as a trailing integer. If a size is present, it is checked.

Example:

```
# expected files
secret_sweep.py	8266
README.md 4543
notes.txt
```

## Manifest format 2: ReleaseKit manifest.json

A JSON object with these fields: name, version, asset, sha256, size_bytes, built_from, notes_file.

Example:

```json
{
  "name": "secret-sweep",
  "version": "0.1.0",
  "asset": "secret-sweep-v0.1.0.zip",
  "sha256": "<sha256 of the zip file>",
  "size_bytes": 5187,
  "built_from": "<source reference>",
  "notes_file": "RELEASE_NOTES.md"
}
```

PackCheck treats a manifest as ReleaseKit mode when the filename ends in .json or the content starts with `{`.

## Stray list

An entry is a stray if it matches any of these:

- `.env` or `.env.*`, except `.env.example`
- Anything under `.git/`
- Anything under `__pycache__/` or any `*.pyc` file
- `.DS_Store`
- Editor backups: `*~`, `*.swp`, `*.bak`
- Anything under `.idea/` or `.vscode/`

## Exit codes

- 0: PASS. The zip matches the manifest.
- 1: FAIL. A check failed, or a user error occurred (missing zip, missing manifest, bad JSON, invalid zip).

## Real example

Verified the batch4 Secret Sweep release zip against a text manifest built from the actual zip listing. The zip contains two files: secret_sweep.py (8266 bytes) and README.md (4543 bytes). Note that the source folder also contains RELEASE_NOTES.md, X_POST.md, and smoke_test.py, but those files are not in the zip, so they are not in the manifest.

Manifest file (/tmp/secret-sweep-manifest.txt):

```
secret_sweep.py	8266
README.md	4543
```

Command:

```
python3 pack_check.py ~/workspace/overnight-tools/batch4/dist/secret-sweep-v0.1.0.zip --manifest /tmp/secret-sweep-manifest.txt
```

Output:

```
Zip: /home/hatch/workspace/overnight-tools/batch4/dist/secret-sweep-v0.1.0.zip
Manifest: /tmp/secret-sweep-manifest.txt (text)
PASS
```

Exit code: 0.
