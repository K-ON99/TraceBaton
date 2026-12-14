#!/usr/bin/env python3
"""Private inventory and claim impact analysis. Never imports project code."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from collections import Counter
from fnmatch import fnmatchcase
from pathlib import Path

VERSION = 1
SKIP = {"node_modules", "__pycache__", "venv", "vendor", "coverage",
        "build", "dist", "target", "out", "install", "log", "logs"}
SENSITIVE = re.compile(
    r"@|(?:^|[._ -])(?:secrets?|private|credentials?|passwords?|passwd|tokens?|"
    r"api[_-]?key|id_rsa|id_ed25519|keystore|auth|patients?|participants?|"
    r"personal|pii|contacts?)(?:[._ -]|$)|\.(?:pem|key|pfx|p12|jks|kdbx|env|"
    r"sqlite3?|db|log|bak|tfstate)$", re.I)
MARKERS = {
    "pyproject.toml": "python", "requirements.txt": "python",
    "package.json": "node", "tsconfig.json": "typescript",
    "platformio.ini": "embedded", "sdkconfig": "embedded",
    "cmakelists.txt": "cmake", "package.xml": "ros-candidate",
    "cargo.toml": "rust", "go.mod": "go", "dockerfile": "container",
    "makefile": "make", "bom.csv": "bom", "readme.md": "documentation",
}
EXTENSIONS = {ext: role for role, group in {
    "python": "py pyi", "javascript": "js mjs cjs jsx",
    "typescript": "ts tsx", "c-cpp": "h hpp c cc cpp cxx",
    "embedded": "ino", "robot-model": "urdf xacro sdf",
    "cad": "step stp iges igs stl sldprt sldasm slddrw dxf dwg fcstd",
    "electronics": "kicad_sch kicad_pcb sch brd",
    "notebook": "ipynb", "data": "csv tsv xlsx parquet mat npy npz h5 hdf5 bag db3",
    "document": "md rst txt tex pdf docx", "config": "toml yaml yml ini json xml",
    "lock": "lock", "image": "png jpg tiff svg",
}.items() for ext in group.split()}


class Invalid(Exception):
    """A controlled diagnostic, safe to display without filenames."""


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def fingerprint(path, before, limit):
    """Avoid unbounded reads. Fail closed if an ordinary file changes mid-scan."""
    digest = None
    if before.st_size <= limit:
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if not os.path.samestat(before, opened) or not stat.S_ISREG(opened.st_mode):
                raise Invalid("File changed during scan. Retry on a stable tree.")
            remaining = before.st_size
            while remaining:
                block = stream.read(min(remaining, 256 * 1024))
                if not block:
                    raise Invalid("Short read. Retry on a stable tree.")
                hasher.update(block)
                remaining -= len(block)
        digest = hasher.hexdigest()
    after = path.lstat()
    if not os.path.samestat(before, after) or any(
        getattr(before, key) != getattr(after, key)
        for key in ("st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    ):
        raise Invalid("File changed during scan. Retry on a stable tree.")
    name = path.name.lower()
    return {"role": MARKERS.get(name, EXTENSIONS.get(path.suffix.lower()[1:], "other")),
            "size": before.st_size, "mode": stat.S_IMODE(before.st_mode), "sha256": digest}


def inventory(root, excludes, limit):
    files, skipped, unsafe = {}, Counter(), set()
    stack = [root]
    while stack:
        directory = stack.pop()
        for path in directory.iterdir():
            rel, name = path.relative_to(root).as_posix(), path.name.lower()
            if (name.startswith(".") and name != ".github") or SENSITIVE.search(name):
                skipped["private_or_hidden"] += 1
                continue
            if name in SKIP or any(fnmatchcase(rel, pat) for pat in excludes):
                skipped["excluded"] += 1
                continue
            info = path.lstat()
            if linked(info) or (stat.S_ISDIR(info.st_mode) and os.path.ismount(path)):
                skipped["link_or_mount"] += 1
                unsafe.add(rel)
            elif stat.S_ISDIR(info.st_mode):
                stack.append(path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                files[rel] = fingerprint(path, info, limit)
            else:
                skipped["special_or_shared"] += 1
                unsafe.add(rel)
    return files, skipped, unsafe


def changes(old, files, unsafe):
    new = files.keys() - old.keys()
    gone = old.keys() - files.keys()
    both = files.keys() & old.keys()
    unavailable = {p for p in gone if p in unsafe or any(
        parent.as_posix() in unsafe for parent in Path(p).parents)}
    return {
        "added": sorted(new),
        "modified": sorted(p for p in both if old[p] != files[p]),
        "deleted": sorted(gone - unavailable),
        "unavailable": sorted(unavailable),
        "unverified": sorted(p for p in files if files[p]["sha256"] is None),
    }


def validate_claims(claims):
    if not isinstance(claims, dict):
        raise Invalid("Expected a JSON object of claim IDs.")
    for key, item in claims.items():
        if (not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}", key)
                or not isinstance(item, dict) or not any(item.values())
                or set(item) - {"sources", "depends_on", "watch"}
                or any(not isinstance(v, list) or any(
                    not isinstance(s, str) or not s.strip() for s in v)
                       for v in item.values())
                or set(item.get("depends_on", [])) - claims.keys()):
            raise Invalid("Invalid claim, source list or dependency reference.")
    # Every dependency chain needs an evidence anchor, even in a cycle.
    anchored = {k for k, v in claims.items() if v.get("sources") or v.get("watch")}
    if propagate(claims, anchored) != claims.keys():
        raise Invalid("Unanchored claim dependency chain.")


def propagate(claims, seeds):
    reverse = {}
    for key, item in claims.items():
        for parent in item.get("depends_on", []):
            reverse.setdefault(parent, set()).add(key)
    affected, pending = set(seeds), list(seeds)
    while pending:
        for child in reverse.get(pending.pop(), ()):
            if child not in affected:
                affected.add(child)
                pending.append(child)
    return affected


def impact(claims, delta, files):
    validate_claims(claims)
    touched = set().union(*delta.values())
    direct, covered, missing = set(), set(), set()
    for key, claim in claims.items():
        sources = set(claim.get("sources", []))
        hits = touched & sources
        for pattern in claim.get("watch", []):
            hits.update(p for p in touched if fnmatchcase(p, pattern))
        if sources - files.keys():
            missing.add(key)
        if hits or key in missing:
            direct.add(key)
        covered.update(hits)
    return {"direct": sorted(direct), "downstream": sorted(propagate(claims, direct) - direct),
            "missing_sources": sorted(missing), "unmapped": sorted(touched - covered)}


def external(path, root):
    if path.is_symlink():
        raise Invalid("Use a regular external state file.")
    target = path.resolve()
    if target == root or root in target.parents:
        raise Invalid("Keep all state outside the analyzed tree.")
    if os.name == "nt":
        reserved = os.path.isreserved(target) if hasattr(os.path, "isreserved") else target.is_reserved()
        if ":" in target.name or reserved:
            raise Invalid("Use a regular external state file.")
    return target


def read_state(path):
    info = path.lstat()
    if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Invalid("State must be an unshared regular file.")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def baseline(path, scope):
    prev = read_state(path)
    if (not isinstance(prev, dict) or prev.get("version") != VERSION
            or prev.get("scope") != scope or not isinstance(prev.get("files"), dict)):
        raise Invalid("Incompatible baseline. Check root, filters, size limit and version.")
    for key, record in prev["files"].items():
        if (not key or not isinstance(record, dict)
                or set(record) != {"sha256", "role", "size", "mode"}
                or (record["sha256"] is not None and
                    not re.fullmatch("[0-9a-f]{64}", str(record["sha256"])))):
            raise Invalid("Invalid baseline file record.")
    return prev["files"]


def run(args):
    if args.max_bytes < 0 or (args.claims and not args.previous):
        raise Invalid("Use a nonnegative size limit. Claims require --previous.")
    if linked(args.root.lstat()) or not args.root.is_dir():
        raise Invalid("Choose a real project directory.")
    root = args.root.resolve(strict=True)
    out = external(args.out, root)
    if out.exists():
        raise Invalid("Choose a new output file. Overwriting is disabled.")
    options = [os.path.normcase(str(root)), sorted(set(args.exclude)), args.max_bytes]
    scope = hashlib.sha256(json.dumps(options).encode()).hexdigest()
    old = baseline(external(args.previous, root), scope) if args.previous else None
    claims = read_state(external(args.claims, root)) if args.claims else {}
    files, skipped, unsafe = inventory(root, args.exclude, args.max_bytes)
    summary = {"counts": Counter(v["role"] for v in files.values()), "skipped": skipped,
               "unhashed": sum(v["sha256"] is None for v in files.values())}
    snapshot = {"version": VERSION, "scope": scope, "files": files, "summary": summary}
    if old is not None:
        delta = changes(old, files, unsafe)
        snapshot["changes"] = delta
        snapshot["review"] = impact(claims, delta, files)
        summary["changes"] = {k: len(v) for k, v in delta.items()}
        summary["review"] = {k: len(v) for k, v in snapshot["review"].items()}
    payload = json.dumps(snapshot, indent=2, sort_keys=True) + "\n"
    fd = os.open(out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)
    print(json.dumps(summary, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="authorized project or subtree")
    parser.add_argument("--out", required=True, type=Path, help="new private JSON outside root")
    parser.add_argument("--previous", type=Path, help="earlier private JSON for this scope")
    parser.add_argument("--claims", type=Path, help="claim map for incremental review")
    parser.add_argument("--exclude", action="append", default=[], help="relative glob, repeatable")
    parser.add_argument("--max-bytes", type=int, default=8388608, help="per-file hash limit")
    try:
        run(parser.parse_args())
    except Invalid as exc:
        parser.error(str(exc))
    except (OSError, ValueError, RecursionError, RuntimeError):
        parser.error("Scan failed. Check permissions, stable files and external JSON paths.")


if __name__ == "__main__":
    main()
