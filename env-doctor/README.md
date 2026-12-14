# EnvDoctor

EnvDoctor scans a project and reports which environment variables the code expects, which ones the local `.env` file is missing, and which `.env` entries nothing reads. It prints variable names only. Values are never read or shown.

Single Python 3 file, standard library only.

## Run it

```bash
python3 env_doctor.py [PROJECT_DIR] [--env PATH]
```

With no argument it scans the current directory. It reads Python, JavaScript, TypeScript, Go, Ruby, and PHP source files and recognizes the common read patterns in each: `os.environ[...]`, `os.getenv(...)`, `process.env.X`, `os.Getenv(...)`, `ENV[...]`, and similar.

A variable read with a fallback default in code is marked optional instead of missing. The exit code is 1 when a required variable is missing from `.env`, 0 otherwise, so it can gate a setup script or CI job.

## Example

Real output from running it on a local project on this machine (trimmed to the summary lines that matter):

```text
$ python3 env_doctor.py ~/workspace/backseat-dev
EnvDoctor: /home/hatch/workspace/backseat-dev
.env: /home/hatch/workspace/backseat-dev/.env (not found)

Expected by code (8):
  CLINE_DATA_DIR - MISSING from .env [vscode-bridge/src/extension.ts]
  MUSE_WATCH_DIR - MISSING from .env [muse-watch/watch.py]
  MUSE_WATCH_POLL - not in .env, has a code default (optional) [muse-watch/watch.py]
  ...

Summary: 8 expected, 0 defined, 7 missing required, 1 optional missing, 0 unused
```

That project runs off shell exports instead of a `.env` file, which is exactly the kind of thing EnvDoctor surfaces in one pass.

## Smoke test

```bash
python3 smoke_test.py
```

Builds two fixture projects: one missing a required variable (must exit 1 with every variable classified correctly and no fixture secret value anywhere in the output) and one complete (must exit 0). Prints PASS when both behave.
