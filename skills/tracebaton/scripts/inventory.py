#!/usr/bin/env python3
"""Private inventory and claim impact analysis. Never imports project code."""

import argparse
import ast
import hashlib
import json
import os
import posixpath
import re
import stat
import warnings
from collections import Counter, deque
from fnmatch import fnmatchcase
from pathlib import Path

VERSION = 2
TRACE_LIMIT = 256 * 1024
PYTHON = {".py", ".pyi"}
WEB = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
NATIVE = {".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".ino"}
WEB_IMPORT = re.compile(
    r"""^\s*(?:import\s*|(?:import|export)\b[^'";]*?\bfrom\s*)"""
    r"""['"](\.\.?/[^'"]+)['"]""")
INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"]+)"')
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


def references(rel, data):
    """Yield only static hints. Nothing here opens or resolves a referenced path."""
    text = data.decode("utf-8-sig")
    ext = posixpath.splitext(rel)[1].lower()
    folder = posixpath.dirname(rel)
    if ext not in PYTHON:
        kind, pattern = ("include", INCLUDE) if ext in NATIVE else ("web-import", WEB_IMPORT)
        for number, line in enumerate(text.splitlines(), 1):
            match = pattern.match(line)
            if match:
                yield number, kind, posixpath.join(folder, match.group(1))
        return

    # Avoid diagnostics quoting input. Never import or execute the inspected module.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                yield node.lineno, "py-import", name.name.replace(".", "/")
        elif isinstance(node, ast.ImportFrom):
            base = ""
            if node.level:
                if node.level > len(folder.split("/")) or not folder:
                    continue
                base = posixpath.join(folder, "../" * (node.level - 1))
            if node.module:
                yield node.lineno, "py-import", posixpath.join(base, node.module.replace(".", "/"))
            else:
                for name in node.names:
                    yield node.lineno, "py-import", posixpath.join(base, name.name)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id in ("open", "Path") and node.args
              and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            yield node.lineno, "path-literal", node.args[0].value


def resolve_links(hints, files):
    """Keep only unique matches in the inventory. Discard all raw input strings."""
    links = []
    ambiguous = 0
    for source in sorted(hints):
        for line, kind, raw in hints[source]:
            name = posixpath.normpath(raw)
            if (name.startswith(("/", "../")) or name in (".", "..")
                    or "\\" in name or ":" in name):
                continue
            candidates = {name}
            if kind == "py-import":
                candidates = {name + ".py", name + "/__init__.py"}
            elif kind == "web-import" and not posixpath.splitext(name)[1]:
                candidates.update(name + base + suffix for base in ("", "/index") for suffix in WEB)
            matches = candidates & files.keys()
            if len(matches) == 1:
                target = matches.pop()
                if source != target:
                    links.append({"source": source, "target": target, "kind": kind, "line": line})
            elif matches:
                ambiguous += 1
    return links, ambiguous


def trace_effects(delta, current, previous):
    """Find one shortest explanation per affected consumer, including deleted links."""
    reverse = {}
    for when, edges in (("current", current), ("previous", previous)):
        for edge in edges:
            reverse.setdefault(edge["target"], []).append((when, edge))
    reached = set().union(*delta.values())
    queue = deque(sorted(reached))
    affected = {}
    while queue:
        target = queue.popleft()
        for when, edge in reverse.get(target, ()):
            source = edge["source"]
            if source not in reached:
                reached.add(source)
                queue.append(source)
                affected[source] = {"via": target, "snapshot": when,
                                    "line": edge["line"], "kind": edge["kind"]}
    return affected


def fingerprint(path, before, limit, source=None):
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
                if source is not None:
                    source.extend(block)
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


def inventory(root, excludes, limit, trace):
    files, skipped, unsafe = {}, Counter(), set()
    hints, gaps = {}, {}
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
                code = trace and path.suffix.lower() in PYTHON | WEB | NATIVE
                data = None
                if code:
                    if info.st_size <= min(limit, TRACE_LIMIT):
                        data = bytearray()
                    else:
                        gaps[rel] = "size"
                files[rel] = fingerprint(path, info, limit, data)
                if data is not None:
                    try:
                        hints[rel] = list(references(rel, data))
                    except (SyntaxError, UnicodeError, ValueError, RecursionError):
                        gaps[rel] = "parse"
            else:
                skipped["special_or_shared"] += 1
                unsafe.add(rel)
    edges, ambiguous = resolve_links(hints, files)
    return files, skipped, unsafe, {"links": edges, "gaps": gaps, "ambiguous": ambiguous}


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


def impact(claims, delta, files, affected=(), changed=()):
    touched = set().union(*delta.values())
    candidates = touched.union(affected)
    direct, covered, missing = set(changed), set(), set()
    for key, claim in claims.items():
        sources = set(claim.get("sources", []))
        hits = candidates & sources
        for pattern in claim.get("watch", []):
            hits.update(p for p in candidates if fnmatchcase(p, pattern))
        if sources - files.keys():
            missing.add(key)
        if hits or key in missing:
            direct.add(key)
        covered.update(hits)
    return {"direct": sorted(direct), "downstream": sorted(propagate(claims, direct) - direct),
            "missing_sources": sorted(missing), "unmapped": sorted(touched - covered)}


def checkpoint(previous, claims, reviewed, delta, files, affected):
    """Separate new impact from pending work that spans multiple sessions."""
    prior = previous.get("checkpoint", {})
    if not isinstance(prior, dict) or not isinstance(prior.get("definitions", {}), dict):
        raise Invalid("Invalid checkpoint.")
    definitions = prior.get("definitions", {})
    pending = prior.get("pending", [])
    if previous.get("version") == 1 and "review" in previous:
        legacy = previous["review"]
        pending = legacy["direct"] + legacy["downstream"]
    if (not isinstance(pending, list) or any(not isinstance(x, str) for x in pending)
            or any(not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", x)
                   for x in set(pending).union(definitions))):
        raise Invalid("Invalid checkpoint IDs.")
    if claims is None and (definitions or pending):
        raise Invalid("Supply --claims to continue the previous review.")
    if claims is None:
        claims = {}
    hashes = {}
    for key, claim in claims.items():
        normalized = {k: sorted(set(v)) for k, v in claim.items() if v}
        hashes[key] = hashlib.sha256(json.dumps(normalized, sort_keys=True).encode()).hexdigest()
    changed = {key for key in hashes if definitions and hashes[key] != definitions.get(key)}
    review = impact(claims, delta, files, affected, changed)
    fresh = set(review["direct"] + review["downstream"])
    carried = set(pending) & claims.keys()
    if not reviewed <= carried or reviewed & fresh:
        raise Invalid("Only previously pending claims without new impact can be cleared.")
    remaining = (carried | fresh) - reviewed
    if reviewed & propagate(claims, remaining):
        raise Invalid("Resolve pending dependencies first or review them together.")
    return review, {"definitions": hashes, "pending": sorted(remaining),
                    "carried": sorted(remaining - fresh), "reviewed": sorted(reviewed),
                    "changed": sorted(changed),
                    "retired": sorted((definitions.keys() | set(pending)) - claims.keys())}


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


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Invalid("Duplicate field in state JSON.")
    return result


def read_state(path):
    info = path.lstat()
    if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Invalid("State must be an unshared regular file.")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)


def baseline(path, scope, trace):
    prev = read_state(path)
    if (not isinstance(prev, dict) or prev.get("version") not in (1, VERSION)
            or prev.get("scope") != scope or not isinstance(prev.get("files"), dict)):
        raise Invalid("Incompatible baseline. Check root, filters, size limit and version.")
    if trace != ("trace" in prev):
        raise Invalid("Keep the same --trace setting or start a new baseline.")
    for key, record in prev["files"].items():
        if (not key or key.startswith("/") or ".." in key.split("/") or not isinstance(record, dict)
                or set(record) != {"sha256", "role", "size", "mode"}
                or not isinstance(record["role"], str)
                or any(type(record[k]) is not int or record[k] < 0 for k in ("size", "mode"))
                or (record["sha256"] is not None and
                    (not isinstance(record["sha256"], str) or
                     not re.fullmatch("[0-9a-f]{64}", record["sha256"])))):
            raise Invalid("Invalid baseline file record.")
    if trace:
        links = prev["trace"]["links"]
        if not isinstance(links, list) or any(
            not isinstance(edge, dict) or edge.get("source") not in prev["files"]
            or edge.get("target") not in prev["files"]
            or edge.get("kind") not in ("py-import", "path-literal", "web-import", "include")
            or type(edge.get("line")) is not int or edge["line"] < 1
            for edge in links
        ):
            raise Invalid("Invalid baseline links.")
    return prev


def run(args):
    if args.max_bytes < 0 or (args.reviewed and not (args.claims and args.previous)):
        raise Invalid("Use a nonnegative limit. --reviewed needs --previous and --claims.")
    if linked(args.root.lstat()) or not args.root.is_dir():
        raise Invalid("Choose a real project directory.")
    root = args.root.resolve(strict=True)
    out = external(args.out, root)
    if out.exists():
        raise Invalid("Choose a new output file. Overwriting is disabled.")
    options = [os.path.normcase(str(root)), sorted(set(args.exclude)), args.max_bytes]
    scope = hashlib.sha256(json.dumps(options).encode()).hexdigest()
    old = baseline(external(args.previous, root), scope, args.trace) if args.previous else {}
    claims = read_state(external(args.claims, root)) if args.claims else None
    if args.claims:
        validate_claims(claims)
    files, skipped, unsafe, trace = inventory(root, args.exclude, args.max_bytes, args.trace)
    summary = {"counts": Counter(v["role"] for v in files.values()), "skipped": skipped,
               "unhashed": sum(v["sha256"] is None for v in files.values())}
    snapshot = {"version": VERSION, "scope": scope, "files": files, "summary": summary}
    delta = changes(old.get("files", files), files, unsafe)
    affected = {}
    if args.trace:
        affected = trace_effects(delta, trace["links"], old.get("trace", {}).get("links", []))
        trace["affected"] = affected
        snapshot["trace"] = trace
        summary["trace"] = {key: len(trace[key]) for key in ("links", "affected", "gaps")}
        summary["trace"]["ambiguous"] = trace["ambiguous"]
    if old or args.claims:
        review, state = checkpoint(old, claims, set(args.reviewed), delta, files, affected)
        snapshot["changes"] = delta
        snapshot["review"] = review
        snapshot["checkpoint"] = state
        summary["pending"] = len(state["pending"])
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
    parser.add_argument("--trace", action="store_true", help="infer local static links from source")
    parser.add_argument("--reviewed", action="append", default=[], metavar="ID",
                        help="clear a previously verified pending claim, repeatable")
    parser.add_argument("--exclude", action="append", default=[], help="relative glob, repeatable")
    parser.add_argument("--max-bytes", type=int, default=8388608, help="per-file hash limit")
    try:
        run(parser.parse_args())
    except Invalid as exc:
        parser.error(str(exc))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError):
        parser.error("Scan failed. Check permissions, stable files and external JSON paths.")


if __name__ == "__main__":
    main()
