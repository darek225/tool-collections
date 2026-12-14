# LockfileLens

LockfileLens reads an npm `package-lock.json` and prints the physical picture of the project: how many packages are actually installed, how many are direct versus transitive, which ones are pinned at more than one version, and how deep the dependency chains run. It is for anyone reviewing a JavaScript project who wants the real shape of its dependency tree without installing anything or reading thousands of lines of JSON by hand.

The lockfile is read only and parsed as data with the Python `json` module. Nothing is installed, fetched, or executed. Single file, Python 3 standard library only.

## Worked example

`sample-package-lock.json` in this folder is a small lockfileVersion 3 lockfile for a fictional sample-project, with one package (`dup`) pinned at three versions and a four-package chain. Run:

```
python3 lockfile_lens.py sample-package-lock.json
```

The full output is in `sample-report.txt`:

```
LockfileLens report: sample-package-lock.json
Project: sample-project 1.0.0
Lockfile format: lockfileVersion 3, "packages" map (lockfileVersion 2/3 style)
Total packages: 10
Direct packages: 4
Transitive packages: 6
Duplicate packages: 1 package name(s) pinned at more than one version
  dup: 1.0.0 x1, 2.0.0 x1, 3.0.0 x1
Deepest dependency chain: 4 packages
  Example chain: chain-a -> chain-b -> chain-c -> chain-d
  Cycles: none found.
Sizes: this lockfile carries no size data, so this report covers counts and versions only.
```

Ten packages install in total, only 4 of them direct, and `dup` is the one name pinned at more than one version. The report also states plainly that the lockfile carries no size data, rather than inventing sizes.

## What it reports

- Lockfile format: the `lockfileVersion` and whether the report came
  from the `"packages"` map (v2/v3) or the `"dependencies"` tree (v1).
- Total packages, excluding the root `""` entry in the packages map.
- Direct vs transitive counts where the format supports it. Direct is
  the root entry's declared dependencies (`dependencies`,
  `devDependencies`, `peerDependencies`, `optionalDependencies`) that
  are installed; transitive is the rest. The v1 tree records installed
  packages, not the project's declared dependencies, so for v1 the
  report says the split is not supported instead of guessing.
- Duplicate packages: every package name pinned at more than one
  distinct version, listed with every version and how many copies of
  each. Names come from the install path's final `node_modules`
  segment, so scoped names (`@scope/pkg`) and nested copies
  (`node_modules/a/node_modules/b`) are handled.
- Deepest dependency chain, computed from the lockfile's own structure:
  each entry's declared dependencies (`dependencies`,
  `optionalDependencies`, `peerDependencies`) resolved to the nearest
  installed copy, walking up the `node_modules` scopes (for v1, the
  nested tree itself). The report gives the maximum chain length in
  packages and prints one example chain by name. A visited set keeps
  cycles from hanging the tool; a cycle is noted in the report when
  one is found.

## Honesty rules

- npm lockfiles normally carry no size data. LockfileLens checks for
  size-bearing fields; when none exist, the report states plainly that
  the lockfile carries no size data and reports counts and versions
  only. Sizes are never invented. If some entries do carry a size
  field, the total and the largest entries are reported from those,
  labeled as partial.
- An unrecognized lockfile shape is reported as unrecognized with a
  nonzero exit, never as an empty project.
- Missing file, invalid JSON, and unrecognized shape each produce a
  clean one-line error on stderr, no traceback.

## Usage

```
python3 lockfile_lens.py <path-to-package-lock.json>
```

Demo run against the acuity project lockfile:

```
python3 lockfile_lens.py ~/workspace/acuity/package-lock.json
```

Full output of that run is in `sample-report.txt`.

## Real-run facts (acuity, lockfileVersion 3)

- Total packages: 595
- Direct packages: 28
- Transitive packages: 567
- Duplicate packages: 27 package names pinned at more than one
  version. The top ones: ansi-regex (5.0.1 x5, 6.4.0 x1), emoji-regex
  (8.0.0 x4, 9.2.2 x1), strip-ansi (6.0.1 x4, 7.2.0 x1), string-width
  (4.2.3 x3, 5.1.2 x1).
- Deepest dependency chain: 13 packages (inngest ->
  @opentelemetry/auto-instrumentations-node ->
  @opentelemetry/resource-detector-gcp -> gcp-metadata -> gaxios ->
  rimraf -> glob -> jackspeak -> @isaacs/cliui -> wrap-ansi ->
  string-width -> strip-ansi -> ansi-regex). A cycle was detected in
  the graph and noted, not followed.
- Sizes: the acuity lockfile carries no size data, so the report
  covers counts and versions only.

## Smoke test

```
python3 smoke_test.py
```

Builds hand-written fixture lockfiles with planted facts and asserts
the tool reports exactly those facts: a v3 packages-map fixture (14
packages, one package at exactly 3 versions, one at 2 versions, a
deepest chain of 4, direct 4 / transitive 10, the no-size-data
statement present), a v1 dependencies-tree fixture (3 packages, split
not supported), and bad-JSON, missing-file, and unrecognized-shape
inputs asserted to exit nonzero with clean one-line errors. 32
assertions, all passing.
