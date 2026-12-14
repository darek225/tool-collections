# LicenseLineup

LicenseLineup builds an offline dependency license picture for a project. It reads only local files, never queries a registry or the network. It collects the dependencies a project declares in its manifest files, looks up each dependency's license in local package metadata already on disk, and groups the results into permissive, copyleft, and unknown buckets with a coverage line.

## Usage

```
python3 license_lineup.py <project_dir>
python3 license_lineup.py <project_dir> --site-packages PATH
```

- `<project_dir>` is the project root that holds the manifest files.
- `--site-packages PATH` points the pip license lookup at one extra site-packages directory.
- Exit 0 means a successful scan. Exit 2 is a usage error: bad arguments, a missing project directory, or no supported manifest found in the project directory. Errors are one plain line on stderr, with no traceback.

## Supported manifests

Properly supported:

- `package.json` (npm): dependencies and devDependencies, with the version spec as written.
- `package-lock.json` (npm): `packages` entries that resolve to a package name, with the exact version. A lock entry can add a dependency that package.json does not list, such as a transitive dependency, and it upgrades a ranged spec to the exact locked version.
- `requirements.txt` (pip): one requirement per line, with the version spec as written. Comment lines and option lines (such as `-r` or `--index-url`) are skipped. Editable installs (`-e` or `--editable`) are listed as undetermined, because their version and license cannot be settled from the line alone.
- `Pipfile` (pip): the `[packages]` section, parsed with simple line parsing.
- `Pipfile.lock` (pip): the `default` and `develop` sections, parsed as JSON, with exact versions.
- `pyproject.toml` (pip): parsed as real TOML (standard library `tomllib`). The PEP 621 `[project]` `dependencies` list and every `[project.optional-dependencies]` group are read like requirements lines, and the Poetry `[tool.poetry.dependencies]` and `[tool.poetry.dev-dependencies]` tables are read with their version specs (the `python` interpreter constraint is skipped: it is not a package).
- `yarn.lock` (npm): yarn classic (v1) entry headers, including quoted and scoped names and entries shared by several ranges, with the exact locked `version`. Yarn Berry (v2+) headers and `version:` lines are read the same way.
- `pnpm-lock.yaml` (npm): the `packages:` section keys (with or without the leading slash, peer-dependency suffixes stripped), with the exact version. The `snapshots:` section repeats the same packages and is not recounted.

Best-effort, and labeled as best-effort in the report:

- `Cargo.toml` (cargo): the `[dependencies]`, `[dev-dependencies]`, and `[build-dependencies]` sections, parsed with simple line parsing.
- `go.mod` (go): `require` lines, single and block form.
- `composer.json` (composer): the `require` and `require-dev` tables, parsed as JSON. Platform requirements (`php`, `hhvm`, `ext-*`, `lib-*`) are skipped: they are not packages.
- `Gemfile` (ruby): `gem "name", "spec"` lines, parsed with simple line parsing.

## Where it looks for license metadata

Local metadata only. A license is never guessed from a package name.

- npm: `<project_dir>/node_modules/<name>/package.json`, using its `license` field (a string, a `{type: ...}` object, or a `licenses` list). LICENSE, LICENCE, and COPYING files in that package directory are noted as present, but classification uses the license field first.
- pip: dist-info METADATA files in local site-packages directories. The tool searches any `site-packages` directory found under the project (which covers `.venv` and `venv` layouts) plus the directory given with `--site-packages`. For each dependency it reads the matching `<name>-*.dist-info/METADATA` file and uses, in order, the `License-Expression` field, the `License` field, and then classifier lines of the form `License :: OSI Approved :: X License` as a fallback.
- Cargo, Go, Composer, and Ruby dependencies have no local license lookup in this version, so they land in the unknown bucket with that reason stated. npm dependencies declared only in yarn.lock or pnpm-lock.yaml use the same node_modules lookup as package.json dependencies, and pip dependencies declared in pyproject.toml use the same dist-info lookup as requirements.txt dependencies.

If no local metadata exists for a dependency, it lands in the unknown bucket.

## Bucket rules

These rules are stated verbatim in the tool's own output as well.

- permissive = license string matches any of MIT, Apache-2.0 / Apache License 2.0, BSD (any BSD-* variant), ISC, Python Software Foundation, Unlicense, CC0. MPL-2.0 is NOT permissive (see copyleft).
- copyleft = license string matches any of GPL (any), LGPL, AGPL, MPL, EPL, EUPL, CDDL.
- unknown = no local license found, or a string matching neither list (including "SEE LICENSE IN ..." and proprietary strings, which are labeled as found-but-unclassified with the raw string shown).
- Matching is case-insensitive substring matching on a normalized string. Copyleft patterns are checked before permissive patterns.
- Risk watch: the strong copyleft subset of the copyleft bucket (the AGPL and GPL family; LGPL and the weaker copyleft licenses such as MPL, EPL, EUPL, and CDDL are not in it) is grouped explicitly in its own report section. A license counts as strong copyleft when the normalized string contains "agpl", the spelled-out "gnu general public license", or "gpl" not preceded by a letter (so "gpl-3.0" and "gplv3" count, "lgpl" does not).

## Output

The report prints an offline statement in its header, the manifests found, the declared dependency count, the bucket rules, and a coverage line of the form "X of Y declared dependencies have a locally found license." It then lists each dependency under its bucket with its name, version where known, ecosystem, and the license string exactly as found. Between the Copyleft and Unknown sections sits the "Strong copyleft (risk watch)" section, which repeats the strong copyleft dependencies from the Copyleft section so they are not buried in the wider bucket; it prints "(none)" when there are none. The unknown section gives a reason for each entry: no local metadata found, metadata found but no license field, an editable install, or a license string that was found but matches neither bucket list.

The bundled sample (`sample-project` with `--site-packages sample-site-packages`) shows the risk watch in action: beta-lib is GPL-3.0, so `sample-report.txt` lists it both under Copyleft and under Strong copyleft (risk watch).

## Real run

Run on 2026-12-12 against the npm project in `~/workspace/backseat-dev/vscode-bridge` (the package.json and node_modules live in that subdirectory of backseat-dev):

- Manifests found: package.json, package-lock.json
- Declared dependencies: 4 (@types/node, @types/vscode, typescript, undici-types; undici-types comes from package-lock.json only)
- Coverage: 4 of 4 declared dependencies have a locally found license
- Buckets: permissive 4, copyleft 0, unknown 0
- Licenses found: @types/node MIT, @types/vscode MIT, typescript Apache-2.0, undici-types MIT, all from the `license` field of each package's own package.json inside node_modules, with exact versions taken from package-lock.json

Three of these were hand-checked against the files on disk: `node_modules/@types/node/package.json` carries `"license": "MIT"`, `node_modules/@types/vscode/package.json` carries `"license": "MIT"`, and `node_modules/typescript/package.json` carries `"license": "Apache-2.0"`. All three match the tool output.

## Known limits

- Only the project directory given on the command line is scanned for manifests. A manifest in a subdirectory is not picked up; point the tool at that subdirectory instead.
- npm license lookup requires a populated node_modules directory. Without one, every npm dependency lands in unknown.
- pip license lookup requires installed packages with dist-info metadata in a local site-packages directory. A bare requirements.txt with no environment lands in unknown.
- Cargo, Go, Composer, and Ruby support is best-effort manifest parsing only, with no license lookup, so those dependencies land in unknown.
- pyproject.toml needs Python 3.11 or later for the standard library TOML parser; on an older Python the file is skipped. The yarn.lock and pnpm-lock.yaml readers are line parsers tuned to the mainstream lockfile shapes; exotic formatting (multi-line YAML values, yarn patch: or file: resolutions) can be missed, and a missed entry simply never appears.
- The bucket rules are substring rules, not legal analysis. A combined string such as "MIT OR GPL-3.0" is classified copyleft because copyleft patterns are checked first. License strings that fall outside the two lists, including "Apache Software License" and "SEE LICENSE IN ..." strings, land in unknown as found-but-unclassified, with the raw string shown.
- Pipfile parsing is simple line parsing of the `[packages]` section; unusual TOML formatting in that section can be missed. Pipfile.lock is read as JSON when present.
- This tool reports what local files say. It is not legal advice and it does not verify that a package's stated license matches the license text shipped with it.

## Files

- `license_lineup.py`: the tool, a single Python 3 file, standard library only.
- `smoke_test.py`: fixture-based smoke test, run with `python3 smoke_test.py`.
- `README.md`: this file.
- `RELEASE_NOTES.md`: release notes for v0.1.0.
- `X_POST.md`: a short post draft.
