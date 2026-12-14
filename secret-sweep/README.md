# SecretSweep

SecretSweep walks a folder tree and reports lines that match the shape of a known kind of secret: cloud keys, service tokens, private key blocks, high-entropy assigned values, and .env files that git is not ignoring. It is read-only: it never writes, modifies, or deletes anything in the scanned tree. The report is the whole product.

Single Python 3 file, standard library only. No accounts, no services, nothing leaves your machine.

## Redaction guarantee

The full matched value is never printed, logged, or written anywhere. A finding shows the file path, the line number, the rule name, and for key-type matches at most the first 4 characters of the value. Private key blocks show nothing of the value at all. That is enough to find the line and check it, and not enough to use the secret.

## Rules

- `aws-access-key`: AKIA followed by 16 uppercase or digit characters.
- `github-token`: ghp_, gho_, ghu_, ghs_, or ghr_ followed by 36 or more token characters, or the github_pat_ fine-grained prefix.
- `slack-token`: xox[baprs]- followed by token characters.
- `private-key-block`: a line containing the PRIVATE KEY begin marker.
- `generic-secret-assignment`: a variable whose name contains key, secret, token, password, or passwd, assigned a quoted string of 16 or more characters with Shannon entropy of at least 4.0 bits per character. Short or low-entropy values like "changeme" do not flag.
- `env-not-ignored`: a file named .env or .env.* (except .env.example, .env.sample, and .env.template) that the project root .gitignore does not cover. If there is no root .gitignore, every such file flags. The matcher handles exact names, simple globs, and directory patterns.

Binary files (detected by a NUL byte or a failed UTF-8 decode) and files over 2 MB are skipped and counted. Unreadable files are counted, not fatal. The .git directory is skipped.

## Run it

```bash
python3 secret_sweep.py <path> [--top N]
```

- `--top N` shows only the first N findings. The total at the end always covers every finding.
- Exit code is 0 when the scan completes. Findings are not a failure. A nonzero exit means a usage error, such as a missing path.

## Example

Real run on this machine, over the overnight-tools tree that holds this tool and the earlier Tool Factory batches (70 text files scanned, 15 binary files skipped, mostly release zips; .git directories are skipped):

```text
$ python3 secret_sweep.py ~/workspace/overnight-tools
SecretSweep report for /home/hatch/workspace/overnight-tools
Read-only scan: nothing was written, modified, or deleted.
Findings are shapes to check, not verdicts. A flagged line needs a human to look at it before anything is done about it.
Values are redacted: at most the first 4 characters are shown, and private key blocks show nothing.
Files scanned: 70 (binary skipped 15, over 2 MB skipped 0, unreadable 0)

batch4/secret-sweep/secret_sweep.py:122: private-key-block
batch4/secret-sweep/smoke_test.py:24: aws-access-key (AKIA...)
batch4/secret-sweep/smoke_test.py:25: github-token (ghp_...)
batch4/secret-sweep/smoke_test.py:26: github-token (gith...)
batch4/secret-sweep/smoke_test.py:27: slack-token (xoxb...)
batch4/secret-sweep/smoke_test.py:28: private-key-block
batch4/secret-sweep/smoke_test.py:65: private-key-block

Total: 7 findings.
```

Every finding was checked by hand. All 7 are in SecretSweep's own files, and none is a real secret: line 122 of secret_sweep.py is the detector's own pattern string, lines 24 to 28 of smoke_test.py are the planted fake values the test exists to catch, and line 65 is the fake key footer string the fixture writes. No other tool in the tree flagged. The scan took under a second.

## Limits

Pattern matching has false positives, as the example shows: code that talks about secrets can look like one. Findings are shapes to check, not verdicts. The generic rule only catches quoted assignments, so secrets built by concatenation, stored unquoted, or kept in binary files will not flag. The .gitignore check reads only the project root .gitignore, not nested ones.

## Smoke test

```bash
python3 smoke_test.py
```

Builds two fixture project roots: one planting a fake secret of each shape plus a .env covered by its .gitignore, and one with an unignored .env. Checks that each shape flags with the right rule, that the covered .env stays quiet and the unignored one flags, that a low-entropy password assignment does not flag, and that no full planted value appears anywhere in the output. Prints PASS when all of it holds.
