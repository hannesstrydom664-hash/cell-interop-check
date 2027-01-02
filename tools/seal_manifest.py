#!/usr/bin/env python3
"""AKUBE directory inventory. Python 3.10+, POSIX descriptor support required.

Use a quiescent, trusted filesystem and independently protected manifest.
No snapshot, authentication, metadata coverage, or human acceptance.
Paths on the CLI are relative to the working directory. Repeat --exclude
on both commands to replace defaults. Patterns match complete paths or
individual components, case sensitively. Empty directories are ignored.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import secrets
import stat
import sys
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Sequence

SCHEMA_ID = "akube-custody-v1"
TOOL_NAME = "seal_manifest.py"
CHUNK_SIZE = 65536
MAX_MANIFEST = 16 * 1024 * 1024
DEFAULT_EXCLUDES = (".git", "__pycache__", ".pytest_cache", ".DS_Store")
ERRORS = (OSError, ValueError, NotImplementedError, RecursionError, OverflowError)


def _check(path):
    if not isinstance(path, str) or any(
        part in ("", ".", "..") or ":" in part or "\\" in part
        for part in path.split("/")
    ) or any(unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") for c in path):
        raise ValueError(f"unsafe path: {path!a}")


def _patterns(exclude):
    if isinstance(exclude, str):
        raise ValueError("supply a sequence of patterns")
    return tuple(DEFAULT_EXCLUDES if exclude is None else exclude)


def _excluded(path, patterns):
    return any(fnmatch.fnmatchcase(candidate, pat)
               for candidate in (path, *path.split("/")) for pat in patterns)


def _absolute(path):
    path = Path(path)
    if ".." in path.parts or path.anchor == "//":
        raise ValueError(f"use a direct path: {path!a}")
    return path.absolute()


def _identity(s):
    return (s.st_dev, s.st_ino)


def _stamp(s):
    return (_identity(s), s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _stat(parent, name):
    return os.stat(name, dir_fd=parent, follow_symlinks=False)


@contextmanager
def _directory(path):
    if os.name != "posix" or not all(hasattr(os, k) for k in
            ("O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK")):
        raise NotImplementedError("requires POSIX no-follow directory descriptors")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    path = _absolute(path)
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _read(parent, name, *, manifest=False):
    before = _stat(parent, name)
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"UNSAFE_FILE: {name!a}")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        if _stamp(before) != _stamp(os.fstat(fd)):
            raise ValueError(f"changed before read: {name!a}")
        if manifest:
            if before.st_size > MAX_MANIFEST:
                raise ValueError("manifest exceeds 16 MiB")
            data = stream.read(before.st_size + 1)
            if len(data) != before.st_size:
                raise ValueError("manifest length changed")
            result = data.decode("utf-8")
        else:
            digest = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                chunk = stream.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    raise ValueError(f"short read: {name!a}")
                digest.update(chunk)
                remaining -= len(chunk)
            if stream.read(1):
                raise ValueError(f"unexpected data: {name!a}")
            result = digest.hexdigest()
        if (_stamp(before) != _stamp(os.fstat(fd)) or
                _stamp(before) != _stamp(_stat(parent, name))):
            raise ValueError(f"changed during read: {name!a}")
        return result


def _scan(root, patterns, skip=None, wanted=None):
    # Traverse disk names only. Never open a path constructed from manifest text.
    found = {}

    def visit(fd, prefix):
        before = os.fstat(fd)
        for name in sorted(os.listdir(fd)):
            if skip == (_identity(before), name):
                continue
            rel = prefix + name
            _check(rel)
            if _excluded(rel, patterns):
                continue
            info = _stat(fd, name)
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=fd)
                try:
                    if _identity(info) != _identity(os.fstat(child)):
                        raise ValueError(f"directory changed: {rel!a}")
                    visit(child, rel + "/")
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                found[rel] = _read(fd, name) if wanted is None or rel in wanted else None
            else:
                raise ValueError(f"UNSAFE_FILE: {rel!a}")
        if _stamp(before) != _stamp(os.fstat(fd)):
            raise ValueError(f"directory changed: {prefix!a}")

    with _directory(root) as fd:
        visit(fd, "")
    return found


def _slot(fd, name):
    return (_identity(os.fstat(fd)), name)


def seal_dir(root: Path, *, relative: bool = True,
             exclude: Sequence[str] | None = None) -> list[tuple[str, str]]:
    """Inventory all in-scope files. Use the CLI for automatic output exclusion."""
    root = _absolute(root)
    files = _scan(root, _patterns(exclude))
    return [(files[p], p if relative else (root / p).as_posix()) for p in sorted(files)]


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON key: {key!a}")
        obj[key] = value
    return obj


def _envelope(patterns):
    return dict(schema=SCHEMA_ID, tool=TOOL_NAME, result="SEALED",
                human_signoff=None, exclude=list(patterns))


def _parse(text, patterns):
    entries = {}

    def add(digest, path):
        _check(path)
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-fA-F]{64}", digest):
            raise ValueError(f"invalid sha256: {path!a}")
        if path in entries:
            raise ValueError(f"duplicate manifest entry: {path!a}")
        entries[path] = digest.lower()

    if text.lstrip().startswith("{"):
        doc = json.loads(text, object_pairs_hook=_unique)
        files = doc.pop("files", None)
        if doc != _envelope(patterns) or not isinstance(files, list):
            raise ValueError("invalid JSON envelope or different exclusions")
        for item in files:
            if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
                raise ValueError("invalid JSON file entry")
            add(item["sha256"], item["path"])
    else:
        lines = text.replace("\r\n", "\n").split("\n")
        if lines[-1] == "":
            lines.pop()
        for line in lines:
            digest, _, path = line.partition("  ")
            add(digest, path)
    return entries


def verify_manifest(manifest: Path, root: Path | None = None, *, strict: bool = True,
                    exclude: Sequence[str] | None = None) -> tuple[bool, list[str]]:
    try:
        manifest = _absolute(manifest)
        patterns = _patterns(exclude)
        with _directory(manifest.parent) as fd:
            skip = _slot(fd, manifest.name)
            start = _stamp(_stat(fd, manifest.name))
            expected = _parse(_read(fd, manifest.name, manifest=True), patterns)
            if not expected and not strict:
                raise ValueError("empty manifest with extras permitted")
            actual = _scan(manifest.parent if root is None else root, patterns, skip, expected)
            if _stamp(_stat(fd, manifest.name)) != start:
                raise ValueError("manifest changed during verification")
        errors = [f"MISSING: {p}" for p in sorted(expected.keys() - actual.keys())]
        errors.extend(f"MISMATCH: {p}" for p in sorted(expected.keys() & actual.keys())
                      if expected[p] != actual[p])
        if strict:
            errors.extend(f"EXTRA: {p}" for p in sorted(actual.keys() - expected.keys()))
        return not errors, errors
    except ERRORS as exc:
        return False, [str(exc)]


def _format_checksums(entries):
    return "".join(f"{digest}  {path}\n" for digest, path in entries)


def _format_json_envelope(entries, patterns=DEFAULT_EXCLUDES):
    return json.dumps(dict(_envelope(patterns),
                           files=[dict(path=p, sha256=h) for h, p in entries]), indent=2) + "\n"


def _destination(fd, name):
    try:
        info = _stat(fd, name)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"unsafe output: {name!a}")
    return _stamp(info)


def _seal(args):
    out = _absolute(args.out)
    patterns = _patterns(args.exclude)
    with _directory(out.parent) as fd:
        prior = _destination(fd, out.name)
        if prior is not None:
            # Never truncate unrelated content selected by a mistaken --out.
            try:
                _parse(_read(fd, out.name, manifest=True), patterns)
            except ERRORS as exc:
                raise ValueError("existing output is not a compatible manifest, use a new path") from exc
        files = _scan(args.target, patterns, _slot(fd, out.name))
        entries = [(files[p], p) for p in sorted(files)]
        content = (_format_json_envelope(entries, patterns) if args.json
                   else _format_checksums(entries)).encode("utf-8")
        if len(content) > MAX_MANIFEST:
            raise ValueError("manifest exceeds 16 MiB")
        temp = ".seal-" + secrets.token_hex(16)
        handle = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if _destination(fd, out.name) != prior:
                raise ValueError("output changed during seal")
            os.replace(temp, out.name, src_dir_fd=fd, dst_dir_fd=fd)
            try:
                os.fsync(fd)
            except OSError:
                pass
        except BaseException:
            os.unlink(temp, dir_fd=fd)
            raise
    print(f"SEALED: {len(entries)} file(s) -> {out}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="cmd", required=True)
    for op in ("seal", "verify"):
        p = commands.add_parser(op, allow_abbrev=False)
        p.add_argument("target", type=Path)
        p.add_argument("--exclude", action="append", help="replace default globs (repeatable)")
        if op == "seal":
            p.add_argument("--out", type=Path, default=Path("checksums.txt"),
                           help="manifest to create or replace")
            p.add_argument("--json", action="store_true")
        else:
            p.add_argument("--manifest", type=Path, default=Path("checksums.txt"))
            p.add_argument("--allow-extra", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "seal":
            _seal(args)
            return 0
        ok, errors = verify_manifest(args.manifest, args.target,
                                     strict=not args.allow_extra, exclude=args.exclude)
        if ok:
            print("MATCH (extras permitted)" if args.allow_extra else "MATCH")
            return 0
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
    except ERRORS as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
