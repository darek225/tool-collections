#!/usr/bin/env python3
"""PackCheck: a pre-publish zip verifier.

Single file, Python 3, standard library only.
Read-only: reads the zip central directory only, never extracts to disk.
"""
import argparse
import hashlib
import json
import os
import sys
import zipfile


def is_stray(name):
    """Return a reason string if name is a stray entry, else None."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        return None
    base = parts[-1]
    # .env or .env.* but not .env.example
    if base == ".env" or (base.startswith(".env.") and base != ".env.example"):
        return "env file"
    if ".git" in parts:
        return "git internals"
    if "__pycache__" in parts:
        return "pycache directory"
    if base.endswith(".pyc"):
        return "compiled python file"
    if base == ".DS_Store":
        return "macOS metadata"
    if base.endswith("~") or base.endswith(".swp") or base.endswith(".bak"):
        return "editor backup"
    if ".idea" in parts or ".vscode" in parts:
        return "editor internals"
    return None


def parse_text_manifest(text):
    """Return dict path -> size or None. Raise ValueError on a bad size."""
    expected = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        path = line
        size = None
        if "\t" in line:
            left, _, right = line.rpartition("\t")
            right = right.strip()
            if right.isdigit():
                path = left.strip()
                size = int(right)
            # if the tab suffix is not an integer, treat the whole line as path
        else:
            parts = line.rsplit(None, 1)
            if len(parts) == 2 and parts[1].isdigit():
                path = parts[0].strip()
                size = int(parts[1])
        if path:
            expected[path] = size
    return expected


def load_manifest(path):
    """Return (mode, data). mode is 'text' or 'releasekit'.

    Raises ValueError with a clean message on user mistakes.
    """
    if not os.path.isfile(path):
        raise ValueError(f"manifest not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise ValueError(f"cannot read manifest {path}: {exc.strerror or exc}")
    stripped = text.strip()
    looks_json = path.lower().endswith(".json") or stripped.startswith("{")
    if looks_json:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"bad JSON in manifest {path}: {exc}")
        if not isinstance(data, dict):
            raise ValueError(f"manifest {path}: JSON top level must be an object")
        return "releasekit", data
    return "text", parse_text_manifest(text)


def sha256_of_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="pack_check.py",
        description="Pre-publish zip verifier: check a zip file against a manifest and print PASS or FAIL. The manifest is a text file with one expected path per line, optionally followed by a tab and the expected uncompressed size in bytes, or a ReleaseKit manifest.json.",
        epilog="Example: python3 pack_check.py sample-package.zip --manifest sample-manifest.tsv",
    )
    parser.add_argument("zipfile", help="path to the zip file to verify, for example sample-package.zip")
    parser.add_argument("--manifest", required=True, help="path to the manifest file: one expected path per line, optionally with a tab and expected size, or a ReleaseKit manifest.json")
    parser.add_argument(
        "--allow-strays",
        action="store_true",
        help="downgrade stray entries from failures to warnings",
    )
    args = parser.parse_args(argv)

    zip_path = args.zipfile
    if not os.path.isfile(zip_path):
        print(f"ERROR: zip file not found: {zip_path}")
        return 1
    try:
        mode, manifest = load_manifest(args.manifest)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1

    try:
        with zipfile.ZipFile(zip_path) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
    except zipfile.BadZipFile:
        print(f"ERROR: not a valid zip file: {zip_path}")
        return 1
    except OSError as exc:
        print(f"ERROR: cannot read zip file {zip_path}: {exc.strerror or exc}")
        return 1

    actual = {i.filename: i.file_size for i in infos}

    missing = []
    unexpected = []
    size_mismatches = []  # (path, expected, actual)
    failures = []  # extra failure lines for ReleaseKit mode
    warnings = []

    # Stray detection runs in both modes.
    strays = []
    for name in actual:
        reason = is_stray(name)
        if reason:
            strays.append((name, reason))

    if mode == "releasekit":
        print(f"Zip: {zip_path}")
        print(f"Manifest: {args.manifest} (ReleaseKit manifest.json)")
        for field in ("name", "version", "asset", "sha256", "size_bytes", "built_from", "notes_file"):
            if field in manifest:
                print(f"  {field}: {manifest[field]}")
        print("Per-file checks skipped: the ReleaseKit manifest format carries no per-file list.")
        # Zip level checks.
        actual_sha = sha256_of_file(zip_path)
        expected_sha = manifest.get("sha256")
        if expected_sha is None:
            failures.append("manifest is missing the sha256 field")
        elif str(expected_sha).lower() != actual_sha.lower():
            failures.append(f"SHA256 MISMATCH: expected {expected_sha}, actual {actual_sha}")
        else:
            print(f"SHA256: OK ({actual_sha})")
        actual_size = os.path.getsize(zip_path)
        expected_size = manifest.get("size_bytes")
        if expected_size is None:
            failures.append("manifest is missing the size_bytes field")
        else:
            try:
                expected_size_int = int(expected_size)
            except (TypeError, ValueError):
                failures.append(f"manifest size_bytes is not an integer: {expected_size!r}")
            else:
                if expected_size_int != actual_size:
                    failures.append(f"ZIP SIZE MISMATCH: expected {expected_size_int} bytes, actual {actual_size} bytes")
                else:
                    print(f"Zip size: OK ({actual_size} bytes)")
        asset = manifest.get("asset")
        if asset is not None and os.path.basename(zip_path) != str(asset):
            warnings.append(f"zip filename '{os.path.basename(zip_path)}' does not match manifest asset '{asset}'")
    else:
        print(f"Zip: {zip_path}")
        print(f"Manifest: {args.manifest} (text)")
        expected = manifest
        for path in expected:
            if path not in actual:
                missing.append(path)
            elif expected[path] is not None and expected[path] != actual[path]:
                size_mismatches.append((path, expected[path], actual[path]))
        for path in actual:
            if path not in expected:
                unexpected.append(path)

    # Report sections.
    if missing:
        print("MISSING:")
        for path in sorted(missing):
            print(f"  {path}")
    if unexpected:
        print("UNEXPECTED:")
        for path in sorted(unexpected):
            print(f"  {path}")
    if size_mismatches:
        print("SIZE MISMATCH:")
        for path, exp, act in sorted(size_mismatches):
            print(f"  {path}: expected {exp} bytes, actual {act} bytes")
    if failures:
        print("FAILURES:")
        for line in failures:
            print(f"  {line}")
    if strays:
        label = "STRAY (warning, allowed by --allow-strays):" if args.allow_strays else "STRAY:"
        print(label)
        for name, reason in sorted(strays):
            print(f"  {name} ({reason})")
    for w in warnings:
        print(f"WARNING: {w}")

    failed = bool(missing or unexpected or size_mismatches or failures)
    if strays and not args.allow_strays:
        failed = True

    if failed:
        print("FAIL")
        return 1
    if strays and args.allow_strays:
        print("PASS (with stray warnings)")
    else:
        print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
