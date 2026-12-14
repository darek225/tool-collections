# PatchNotePress

PatchNotePress generates user-facing patch notes from a messy git commit
history: a repo whose commits do not use conventional prefixes, or use
them only sometimes. It reads `git log` between two refs, drops merges,
noise and duplicates, groups what is left into four sections, and prints
Markdown.

Every output line traces to a real commit subject. The tool never
invents categories or content, and it never rewords a subject beyond the
light cleaning described below.

## How to run

```
python3 patch_note_press.py REPO FROM_REF TO_REF
python3 patch_note_press.py REPO FROM_REF          # TO_REF defaults to HEAD
python3 patch_note_press.py REPO FROM_REF TO_REF -o notes.md
```

`FROM_REF` is excluded and `TO_REF` is included, matching
`git log FROM_REF..TO_REF`. Output is Markdown to stdout, or to a file
with `-o`. A path that is not a git repository and a bad ref both print a
short `error: ...` message to stderr and exit with code 2. There are no
tracebacks.

Output shape: a `# Patch Notes` title, then one `##` section per
non-empty section in the order New, Improved, Fixed, Other, with one
`- ` bullet per commit, in git log order (newest first) inside each
section. Empty sections are omitted.

## Processing rules

Commits are processed in git log order (newest first).

### Dropped: merge commits

Any commit with more than one parent is dropped.

### Dropped: noise commits

A commit is dropped when its raw subject matches any of these patterns
(case-insensitive). These are the exact rules the code implements:

1. Work in progress: the subject starts with `WIP`, followed by a colon,
   whitespace, or the end of the subject.
2. Version bumps, in any of these forms:
   - The subject starts with `bump version` or `version bump`
     (optionally after `chore:`) and names a version number such as
     `1.2` or `1.2.3` later in the subject.
   - The subject starts with `release` (optionally after `chore:`)
     followed by a version number such as `v1.2.3`.
   - The whole subject is a bare version number: `1.2.3` or `v1.2.3`.
3. Typo-only fixes: the subject starts with `fix typo`, `fixed typo`,
   `fix typos`, `fixed typos`, or `typo fix`, or the whole subject is
   just `typo` or `typos`.

Anything that does not match these patterns is kept, even if it looks
like noise to a human. The list is deliberately short and exact.

### Dropped: exact duplicates

If the exact same raw subject appears more than once in the range, only
the first occurrence in git log order is kept.

### Light cleaning (the only changes ever made to a subject)

1. A conventional prefix is stripped if present: a leading word,
   optional `(scope)`, optional `!`, then a colon, such as `feat:`,
   `fix(scope):`, or `chore!:`.
2. Ticket references are stripped: tokens matching `ABC-123` (two or
   more capital letters, a dash, digits) or `#123`.
3. The first letter is capitalised.
4. One trailing period is removed.

Nothing else is changed. Wording, spelling and punctuation inside the
subject are kept as written.

### Grouping: keyword heuristics

The cleaned subject is checked against the keyword lists below.
Matching is whole-word and case-insensitive. Sections are checked in
the order Fixed, New, Improved, and the first section with a matching
keyword wins. A subject that matches no keyword lands in Other.

Fixed: fix, fixes, fixed, bug, crash, broken, repair, resolve,
resolves, resolved, patch, correct, corrects, prevents

New: add, adds, added, new, introduce, introduces, introduced, create,
creates, created, launch, launches, implement, implements, implemented

Improved: improve, improves, improved, update, updates, updated,
upgrade, upgrades, enhance, enhances, enhanced, faster, optimize,
optimizes, optimise, refactor, refactors, polish, polishes, speed

## Limits, stated honestly

- The grouping is keyword matching on the subject line only. It does
  not read the commit body or the diff, and it does not understand what
  a commit actually did.
- A keyword in the wrong context misfiles the commit. Real example from
  the run below's wider history: a pool top-up commit landed in Fixed
  because its subject contains the word "broken" (about a broken API
  path), not because it fixed anything.
- A commit whose subject matches no keyword lands in Other, however
  important it was. In the example below, most of the range lands in
  Other, because that repo's subjects describe content production, not
  software changes.
- Only exact duplicate subjects are removed. Two commits saying nearly
  the same thing in different words both appear.
- The noise list is short by design. Noise that does not match the
  three stated rules (for example a subject like "misc cleanup") is
  kept and usually lands in Other.
- Long subjects stay long. The tool does not summarise.

## Real example

Run against a real local repo with messy history,
`~/workspace/animal-versus-shorts`, over the range `HEAD~15..HEAD`
(from `7d26095e3130e9f1aad166140df0980467db9f6f` excluded to
`a06de6857ee5af3affd20301b3965af35b840885` included):

```
python3 patch_note_press.py ~/workspace/animal-versus-shorts HEAD~15 HEAD
```

Output:

```markdown
# Patch Notes

## Fixed
- Fix JIT vision timeout that killed 2026-12-07 PM slot

## Other
- Muse-written scripts: 100 mantis shrimp vs 1 rat, 100 mantis shrimp vs 1 spotted hyena, 100 plains zebras vs 1 puma
- Muse-written scripts: 100 jaguars vs 1 white rhino, 100 mantis shrimp vs 1 plains zebra, 100 mantis shrimp vs 1 puma
- Muse-written scripts: 100 jaguars vs 1 puma, 100 jaguars vs 1 rat, 100 jaguars vs 1 spotted hyena
- Muse-written scripts: 100 cheetahs vs 1 white rhino, 100 jaguars vs 1 mantis shrimp, 100 jaguars vs 1 plains zebra
- Muse-written scripts: 100 cheetahs vs 1 mantis shrimp, 100 cheetahs vs 1 puma, 100 cheetahs vs 1 rat
- Format v3: broadcast look + close-fight shift tests (15 checks)
- Format v3: bite_force_psi for lion (650) and spotted hyena (1100) dossiers, from their own weapon_desc prose
- Format v3: queue_topup generates close-first count shapes (max 50, no mega)
- Format v3: close-fight queue mix pass (supply diagnosis + producible reorder; snapshots live queue)
- Weekly review 2026-12-07: 80 subs, 65,847 views, escapes 0, reconciliation exact
- Muse-written scripts: 100 cape buffalo vs 1 puma, 100 cape buffalo vs 1 rat, 100 cheetahs vs 1 jaguar
- Weekly footage vet 2026-12-06: wolf duplicate rejected (captive, fence visible); all other roster UNREVIEWED rows already decided
- Muse-written scripts: 100 cape buffalo vs jaguar, mantis shrimp, plains zebra
- Muse-written scripts: 100 barracudas vs 1 spotted hyena, 100 barracudas vs 1 white rhino, 100 cape buffalos vs 1 cheetah
```

Three of those lines traced back to their commits by hand with
`git log --grep` in that repo and range:

1. `- Fix JIT vision timeout that killed 2026-12-07 PM slot`
   traces to commit `cb0c8fdc920e0f22fbd8902895be6d3067908e05`,
   subject `Fix JIT vision timeout that killed 2026-12-07 PM slot`.
   Filed under Fixed on the keyword "fix".
2. `- Format v3: bite_force_psi for lion (650) and spotted hyena (1100) dossiers, from their own weapon_desc prose`
   traces to commit `c45fd966b0607f6916584bc0fd45b6658b734e53`,
   subject `Format v3: bite_force_psi for lion (650) and spotted hyena (1100) dossiers, from their own weapon_desc prose`.
   No keyword matched, so it landed in Other, unchanged.
3. `- Weekly review 2026-12-07: 80 subs, 65,847 views, escapes 0, reconciliation exact`
   traces to commit `322d2241b973590233610c432456895e57b9be9f`,
   subject `Weekly review 2026-12-07: 80 subs, 65,847 views, escapes 0, reconciliation exact`.
   No keyword matched, so it landed in Other, unchanged.

## Tests

```
python3 smoke_test.py
```

The smoke test builds a fixture git repo with messy subjects (mixed
conventional prefixes, a WIP commit, a version bump, a typo fix, a merge
commit, an exact duplicate, ticket references, and one subject matching
no keyword), runs the tool, and asserts the output lines one by one,
plus the `-o` file path and the clean-error paths.
