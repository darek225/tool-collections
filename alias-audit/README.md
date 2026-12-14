# AliasAudit

AliasAudit reads shell startup files and reports on the alias definitions in them: the full list, aliases that shadow real commands, duplicate definitions, and aliases that point at commands that do not exist.

Read-only guarantee, up front: AliasAudit parses text only. It never sources, executes, or shells out to evaluate the files it reads. The files are opened and read as plain text, line by line. The only lookup it performs against the system is `shutil.which()`, which checks whether a name exists as an executable on PATH. That guarantee is also printed in the header of every run.

## Usage

```
python3 alias_audit.py [file ...]
python3 smoke_test.py
```

- With no arguments, it reads the default files (see Input rules).
- With file arguments, it reads exactly those files, in the order given.
- Exit code is 0 on a successful scan, even when the scan finds shadows, duplicates, or dead targets. Findings are not errors.
- Exit code is nonzero only for usage errors: an explicit file that does not exist, or no input files at all. Usage errors print one plain line to stderr, with no traceback.

## Input rules

- Explicit files: every file named on the command line must exist. If one does not, the tool prints `error: file not found: <path>` to stderr and exits nonzero without scanning anything.
- Default files: with no arguments, the tool reads whichever of these exist, in this order:
  - `~/.bashrc`
  - `~/.zshrc`
  - `~/.bash_aliases`
  - `~/.zsh_aliases`
  - `~/.profile`
  - `~/.bash_profile`
- If none of the default files exist, the tool prints a plain error line to stderr and exits nonzero.
- Read order matters for duplicates: files are read in the order they were given on the command line, or in the default order listed above. That order is printed at the top of every report.

## What the report contains

In this order:

1. ALIASES: every alias defined, with name, body, file, and line number.
2. SHADOWS: aliases whose name matches a real executable on PATH (checked with `shutil.which`). The path being shadowed is shown.
3. DUPLICATES: names defined more than once across all files read. Every definition is shown with file, line, and body, and the winning definition is marked. The winner is the last definition in read order.
4. DEAD TARGETS: aliases whose body's first command token does not resolve. A token resolves if it is on PATH (`shutil.which`), is a shell builtin (list below), or is another alias defined in the same scan.
5. SUMMARY: counts of files read, aliases found, shadows, duplicates (duplicate names, not definitions), dead targets, and unparsed alias lines.

## Parser limits, stated honestly

- Recognized forms, with optional leading whitespace:
  - `alias name='body'`
  - `alias name="body"`
  - `alias name=body` (unquoted, a single token with no spaces)
- Lines that mention the word `alias` but match none of these forms are not guessed at. They are counted as unparsed alias lines and that count appears in the summary. Blank lines and comment lines (starting with `#`) are ignored.
- Quoted bodies that contain the same quote character inside them, multi-line definitions, `alias -g` style flags, and other shell-specific forms are not parsed; they fall into the unparsed count if they mention `alias`.
- Functions are out of scope. This tool does not parse shell functions and does not claim to.
- A trailing comment after a complete definition, such as `alias ll='ls -la' # long list`, is accepted.

## Dead target rules

- The first command token of the body is found by tokenizing the body, then repeatedly dropping leading tokens that are either an env assignment (such as `FOO=bar`) or the word `sudo`. Example: the body `FOO=bar sudo ls -la` has first command token `ls`.
- Builtin list used for the check: `.` `:` `[` alias, bg, bind, break, builtin, caller, cd, command, compgen, complete, compopt, continue, declare, dirs, disown, echo, enable, eval, exec, exit, export, false, fc, fg, getopts, hash, help, history, jobs, kill, let, local, logout, mapfile, popd, printf, pushd, pwd, read, readarray, readonly, return, set, shift, shopt, source, suspend, test, times, trap, true, type, typeset, ulimit, umask, unalias, unset, wait.
- This is a static check against the PATH of the machine running the tool. An alias can be reported dead here and still work in a shell that has a different PATH, and the reverse is also possible.

## Example: a real run

Run on this machine on 2026-12-12 against the user account's own shell files, with no arguments:

```
$ python3 alias_audit.py
AliasAudit
Text-only scan: this tool never sources, executes, or shells out to evaluate the files it reads.
Read order (files were read in this order; for duplicates, the last definition in this order wins):
  1. /home/hatch/.profile

ALIASES
  (none)

SHADOWS
  (none)

DUPLICATES
  (none)

DEAD TARGETS
  (none)

SUMMARY
  Files read: 1
  Aliases found: 0
  Shadows: 0
  Duplicates: 0
  Dead targets: 0
  Unparsed alias lines: 0
```

That is the real result, not a trimmed one: of the six default files, only `/home/hatch/.profile` exists on this machine, and it contains no alias definitions (it only adjusts PATH and sources env files, which this tool does not follow). So the real headline numbers are 1 file read and 0 aliases found.

Shadow verification note: the real run made no shadow claims, so there was no real-run shadow claim to verify. The shadow behavior is exercised by the smoke test, which uses an alias named `ls`. That claim was hand-verified on this machine before being relied on:

```
$ which ls
/usr/bin/ls
$ type ls
ls is /usr/bin/ls
```

So an alias named `ls` does shadow a real executable at `/usr/bin/ls` on this machine, which is what the tool reports for the smoke test fixture.

## Smoke test

`smoke_test.py` creates its own fixture files in a temporary directory, runs the tool as a subprocess, and asserts on the output. The problem fixture contains an alias shadowing `ls`, a name defined twice with different bodies, an alias pointing at `definitely-not-a-real-cmd-xyz`, a normal alias to a real command, and one unparsed alias line. A second, clean fixture contains only healthy aliases, including bodies with a leading env assignment and a leading `sudo`, and must produce zero shadows, duplicates, and dead targets. The test also checks that a missing explicit file is a clean nonzero error with no traceback. It prints PASS or FAIL per assertion and exits nonzero on any failure.

Current result on this machine: 32 of 32 assertions passed.

## Requirements

Python 3, standard library only. No installation, no network, no configuration.
