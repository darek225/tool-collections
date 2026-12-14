# RepoBloat

RepoBloat reports the largest blobs in a git repo's history. Not the working tree, the history. A file you deleted six months ago still lives in the repo, and RepoBloat finds it, sizes it, and names the commit that introduced it.

Single file, Python 3 standard library only. No dependencies.

## Usage

```
python3 repo_bloat.py <repo>
python3 repo_bloat.py <repo> --top 5
```

`<repo>` is a path to a git repository. Bare repo paths work too. `--top N` sets how many blobs are reported; the default is 20.

A nonexistent path or a directory that is not a git repo exits nonzero with a plain error message and no traceback.

## Output

Header first: repo path, refs scope, total objects enumerated, total blobs, and the sum of all blob sizes.

Then a ranked table, largest first. Each row shows:

- Size in bytes and in human readable form
- Path the blob was reported at. If a blob appears under multiple paths, the first path is shown and the Paths column counts all of them.
- The commit that introduced the blob, as a short hash, or `-` if it could not be determined cheaply.
- The full blob hash.

## Method

1. `git rev-list --objects --all` enumerates every object reachable from all refs, with paths. Scope is `--all` refs only, so objects that are unreachable from any ref are not counted.
2. Object ids stream in chunks of 1024 to `git cat-file --batch-check` with the format `%(objectname) %(objecttype) %(objectsize)`. Blobs are kept; trees, commits, and tags are dropped as they stream past. Nothing is loaded into memory beyond the blob table.
3. Blobs are ranked by size, descending.
4. For each top blob, the introducing commit is found with `git log --all --find-object=<blob>`. That command lists commits where the object's occurrence count changed. The earliest commit it reports, the last line in log order, is shown as the introducing commit. If it returns nothing, the tool prints `-` instead of guessing.

## Size caveat

Sizes are as git reports them. The size column is the uncompressed object size returned by `git cat-file`, not the size the object takes inside a packfile and not a compressed size. Use it to compare blobs against each other and to find what is worth removing from history. Do not read it as exact disk usage.

## Read-only guarantee

RepoBloat never modifies the repo. It runs only git read commands: `rev-parse`, `rev-list`, `cat-file`, and `log`, all via subprocess in list form. No gc, no repack, no prune, no network access, no writes.

## Verified real example

Run against `~/workspace/backseat-dev` (a repo with an 11M `.git`) on 2026-12-12:

- Total objects enumerated: 596
- Total blobs: 244
- Sum of blob sizes: 14,095,019 bytes (13.4 MiB)
- Top blob: `3aef476e042339091e00831fed97960adb821f19`, path `dist/backseat-0.9.14.vsix`, 1,704,785 bytes (1.6 MiB), introduced in commit `1377284`

That top blob was verified by hand with independent git commands before it was quoted here:

- `git cat-file -s 3aef476e042339091e00831fed97960adb821f19` returned `1704785`
- `git cat-file -t` on the same hash returned `blob`
- `git log --all --oneline --find-object=3aef476e042339091e00831fed97960adb821f19` returned only commit `1377284`
- `git rev-list --objects --all` lists that hash at `dist/backseat-0.9.14.vsix`

All four agree with the tool's output.

A second run was attempted against `~/workspace/animal-versus-shorts`, which has a 7.1G `.git`, under a hard `timeout 120`. It finished in about 3 seconds with exit code 0: 1,876 objects enumerated, 831 blobs, sum of blob sizes 17,543,348 bytes (16.7 MiB). Top blob there: `48ab6b0033258146b76ab33315e5d0ff4d38805a`, path `channel/banner.png`, 3,799,285 bytes (3.6 MiB), introduced in commit `a0b47f4`. Its size was also confirmed with `git cat-file -s`. The gap between the 7.1G `.git` and the 16.7 MiB reachable blob total is the scope limit above in action: most of that repo's size sits in objects no ref reaches, and this tool does not count them.

## Smoke test

```
python3 smoke_test.py
```

Builds a fixture repo in a temp dir: a small file, a large file of exactly 300,000 bytes, a change, then a commit that deletes the large file. It asserts the deleted blob is still rank 1 at exactly 300,000 bytes, the small blob is present at its exact size, the introducing commit matches the commit that added the large file, and bad paths fail cleanly. Prints a PASS count: 17 assertions.

## Files

- `repo_bloat.py`: the tool
- `smoke_test.py`: the fixture test
- `README.md`: this file
- `RELEASE_NOTES.md`: release notes draft
- `X_POST.md`: post draft
