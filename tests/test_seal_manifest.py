#!/usr/bin/env python3
"""Run directly with seal_manifest.py alongside, or from a repo tests/ folder."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE if (HERE / "seal_manifest.py").is_file()
                       else HERE.parent / "tools"))
import seal_manifest as sm


class FilesystemCases(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "payload"
        self.root.mkdir()
        self.data = self.root / "data"
        self.data.write_bytes(b"original")
        self.manifest = self.base / "seal.txt"

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return sm.main(list(map(str, args)))

    def make_link(self, name, dest):
        try:
            name.symlink_to(dest)
        except (OSError, NotImplementedError, AttributeError) as error:
            self.skipTest(f"Cannot create symlinks here: {error}")

    def seal(self):
        return self.cli("seal", self.root, "--out", self.manifest)

    def test_link_to_root_and_link_in_parent(self):
        self.assertEqual(self.seal(), 0)
        self.make_link(self.base / "alias", self.root)
        self.make_link(self.base / "parent", self.base)
        for target in [self.base / "alias", self.base / "parent" / "payload"]:
            with self.subTest(target=target):
                self.assertFalse(sm.verify_manifest(self.manifest, target)[0])
                self.assertEqual(self.cli("seal", target, "--out", self.base / "other"), 1)

    def test_in_tree_directory_link_with_matching_bytes(self):
        actual = self.root / "real"
        actual.mkdir()
        self.data.rename(actual / "data")
        digest = hashlib.sha256(b"original").hexdigest()
        self.manifest.write_text(f"{digest}  real/data\n{digest}  alias/data\n", encoding="utf-8")
        self.make_link(self.root / "alias", actual)
        for strict in (True, False):
            self.assertFalse(sm.verify_manifest(self.manifest, self.root, strict=strict)[0])
        self.assertEqual(self.seal(), 1)

    def test_unlisted_links_and_loop(self):
        self.assertEqual(self.seal(), 0)
        link = self.root / "link"
        for dest in (self.data, self.root, self.base / "missing", link):
            with self.subTest(dest=dest):
                self.make_link(link, dest)
                self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
                self.assertEqual(self.seal(), 1)
                link.unlink()

    def test_manifest_and_output_symlink(self):
        self.assertEqual(self.seal(), 0)
        saved = self.base / "saved"
        self.manifest.rename(saved)
        self.make_link(self.manifest, saved)
        self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
        saved.write_bytes(b"preserve")
        self.assertEqual(self.seal(), 1)
        self.assertTrue(self.manifest.is_symlink())
        self.assertEqual(saved.read_bytes(), b"preserve")

    def test_manifest_parent_symlink(self):
        self.assertEqual(self.seal(), 0)
        self.make_link(self.base / "alias", self.base)
        alias = self.base / "alias" / self.manifest.name
        self.assertFalse(sm.verify_manifest(alias, self.root)[0])
        self.assertEqual(self.cli("seal", self.root, "--out", alias), 1)

    def test_incomplete_scan_is_a_failure(self):
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        (self.root / "hidden").mkdir()
        with patch.object(os, "listdir", side_effect=PermissionError("scan denied")):
            self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
            self.assertEqual(self.seal(), 1)

    def test_failed_publication_preserves_previous_manifest(self):
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        original = self.manifest.read_bytes()
        self.data.write_bytes(b"changed")
        with patch.object(os, "replace", side_effect=OSError("publication failed")):
            self.assertEqual(self.seal(), 1)
        self.assertEqual(self.manifest.read_bytes(), original)
        self.assertEqual(set(self.base.iterdir()), {self.root, self.manifest})

    def test_non_regular_file(self):
        import socket
        if not hasattr(socket, "AF_UNIX"):
            self.skipTest("No Unix sockets")
        self.assertEqual(self.seal(), 0)
        try:
            local = socket.socket(socket.AF_UNIX)
        except OSError as error:
            self.skipTest(f"Cannot create local socket here: {error}")
        with local as sock:
            try:
                sock.bind(str(self.root / "sock"))
            except OSError as error:
                self.skipTest(f"Cannot bind local socket here: {error}")
            self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
            self.assertEqual(self.seal(), 1)

    def test_invalid_local_name_does_not_produce_unusable_manifest(self):
        for name in ("bad\tname", "bad\nname", "bad\\name", "C:drive"):
            with self.subTest(name=name):
                path = self.root / name
                path.write_bytes(b"data")
                self.assertEqual(self.seal(), 1)
                self.assertFalse(self.manifest.exists())
                path.unlink()

    def test_reseal_custom_path_and_verify_exit_codes(self):
        self.manifest = self.root / "custom.sha256"
        self.assertEqual(self.seal(), 0)
        first = self.manifest.read_bytes()
        self.assertEqual(self.seal(), 0)
        self.assertEqual(self.manifest.read_bytes(), first)
        verify = ("verify", self.root, "--manifest", self.manifest)
        self.assertEqual(self.cli(*verify), 0)
        (self.root / "new").write_bytes(b"extra")
        self.assertEqual(self.cli(*verify), 1)
        self.assertEqual(self.cli(*verify, "--allow-extra"), 0)
        self.data.write_bytes(b"tampered")
        self.assertEqual(self.cli(*verify, "--allow-extra"), 1)

    def test_sorted_defaults_and_nested_inventory(self):
        for name in ("z", "a/b", ".git/x", "__pycache__/x", ".pytest_cache/x",
                     ".DS_Store", "a/checksums.txt"):
            f = self.root / name
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(b"x")
        (self.root / "empty").mkdir()
        self.assertEqual(self.seal(), 0)
        first = self.manifest.read_bytes()
        self.assertEqual(self.seal(), 0)
        self.assertEqual(first, self.manifest.read_bytes())
        self.assertEqual([p for _, p in sm.seal_dir(self.root)],
                         ["a/b", "a/checksums.txt", "data", "z"])
        (self.root / "a/checksums.txt").unlink()
        self.assertEqual(sm.verify_manifest(self.manifest, self.root),
                         (False, ["MISSING: a/checksums.txt"]))

    def test_hardlinked_output(self):
        os.link(self.data, self.manifest)
        self.assertEqual(self.seal(), 1)
        self.assertEqual(self.data.read_bytes(), b"original")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no FIFO support")
    def test_fifo(self):
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        os.mkfifo(self.root / "pipe")
        real = os.open
        def guard(name, *args, **kwargs):
            self.assertNotEqual(name, "pipe")
            return real(name, *args, **kwargs)
        with patch.object(os, "open", guard):
            self.assertEqual(self.seal(), 1)
            self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])

    def test_json_policy_and_determinism(self):
        args = ("seal", self.root, "--json", "--out", self.manifest, "--exclude", "*.bak")
        self.assertEqual(self.cli(*args), 0)
        first = self.manifest.read_bytes()
        self.assertEqual(self.cli(*args), 0)
        self.assertEqual(first, self.manifest.read_bytes())
        self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
        self.assertTrue(sm.verify_manifest(self.manifest, self.root, exclude=["*.bak"])[0])

    def test_simulated_socket_and_device(self):
        import stat
        from types import SimpleNamespace
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        real = sm._stat
        for mode in (stat.S_IFSOCK, stat.S_IFCHR, stat.S_IFBLK):
            def fake(fd, name):
                return SimpleNamespace(st_mode=mode) if name == "data" else real(fd, name)
            with patch.object(sm, "_stat", fake):
                self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
                self.assertEqual(self.seal(), 1)

    def test_accidental_overwrite(self):
        self.assertEqual(self.cli("seal", self.root, "--out", self.data), 1)
        self.assertEqual(self.data.read_bytes(), b"original")

    def test_empty_scope(self):
        self.data.unlink()
        self.assertEqual(self.seal(), 0)
        self.assertTrue(sm.verify_manifest(self.manifest, self.root)[0])
        self.assertFalse(sm.verify_manifest(self.manifest, self.root, strict=False)[0])
        self.data.write_bytes(b"x")
        self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])

    def test_usage(self):
        with self.assertRaises(SystemExit) as error:
            self.cli("verify")
        self.assertEqual(error.exception.code, 2)

    def test_size_limit(self):
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        with patch.object(sm, "MAX_MANIFEST", 32):
            self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
            self.assertEqual(self.seal(), 1)

    def test_swap_to_symlink_before_open(self):
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        other = self.base / "other"
        other.write_bytes(self.data.read_bytes())
        pending = self.base / "pending"
        self.make_link(pending, other)
        real = os.open
        def swap(name, flags, **kwargs):
            if name == "data":
                pending.replace(self.data)
                self.assertTrue(flags & os.O_NOFOLLOW)
            return real(name, flags, **kwargs)
        with patch.object(os, "open", swap):
            self.assertFalse(sm.verify_manifest(self.manifest, self.root)[0])
        self.assertTrue(self.data.is_symlink())

    def test_changed_during_read(self):
        from unittest.mock import patch
        self.assertEqual(self.seal(), 0)
        real = os.fdopen
        def changed(fd, *args, **kwargs):
            stream = real(fd, *args, **kwargs)
            if os.path.samestat(os.fstat(fd), self.data.stat()):
                self.data.write_bytes(b"different length")
            return stream
        with patch.object(os, "fdopen", changed):
            ok, errors = sm.verify_manifest(self.manifest, self.root)
            self.assertFalse(ok)
            self.assertIn("changed", errors[0])


class ParserCases(unittest.TestCase):
    """Keep the payload valid so parser failures cannot hide behind bad hashes."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "payload"
        self.root.mkdir()
        self.manifest = self.base / "manifest"
        self.name = "two  spaces é.bin"
        self.data = bytes(range(256)) * 513
        (self.root / self.name).write_bytes(self.data)
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.entries = [(self.digest, self.name)]
        self.doc = json.loads(sm._format_json_envelope(self.entries))

    def check_manifest(self, raw, valid=False):
        self.manifest.write_bytes(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
        ok, errors = sm.verify_manifest(self.manifest, self.root)
        self.assertEqual(ok, valid, errors)
        self.assertIsInstance(errors, list)
        self.assertEqual(bool(errors), not valid)
        self.assertFalse(any("MISMATCH:" in e or "MISSING:" in e for e in errors), errors)

    def test_roundtrip_formats_and_streamed_bytes(self):
        self.assertEqual(sm.seal_dir(self.root), self.entries)
        self.assertEqual(self.doc["schema"], "akube-custody-v1")
        self.assertIsNone(self.doc["human_signoff"])
        self.assertEqual(self.doc["result"], "SEALED")
        self.check_manifest(json.dumps(self.doc), valid=True)
        self.check_manifest(f"{self.digest}  {self.name}\n", valid=True)

    def test_envelope_metadata(self):
        for key, value in (("schema", "foreign"), ("human_signoff", "ACCEPT"),
                           ("human_signoff", False), ("result", "ACCEPT")):
            with self.subTest(key=key, value=value):
                self.check_manifest(json.dumps({**self.doc, key: value}))
        for key in ("schema", "human_signoff"):
            with self.subTest(absent=key):
                self.check_manifest(json.dumps({k: v for k, v in self.doc.items() if k != key}))

    def test_duplicate_json_keys_at_both_levels(self):
        raw = json.dumps(self.doc)
        self.check_manifest('{"files": [], ' + raw[1:])
        self.check_manifest(raw.replace('"path":', '"path":"../bad", "path":', 1))

    def test_duplicate_paths_both_formats(self):
        self.check_manifest(json.dumps({**self.doc, "files": self.doc["files"] * 2}))
        self.check_manifest(f"{self.digest}  {self.name}\n" * 2)

    def test_malformed_bytes_structure_and_depth(self):
        for raw in (b"\xff", '{"files":', '[]', '{"x":' + '[' * 2000 + ']' * 2000 + '}'):
            with self.subTest(prefix=raw[:20]):
                self.check_manifest(raw)
        for files in (None, {}, [None], [{"path": 1, "sha256": self.digest}],
                      [{"path": self.name, "sha256": [1]}]):
            with self.subTest(files=files):
                self.check_manifest(json.dumps({**self.doc, "files": files}))

    def test_invalid_digest_spelling(self):
        for bad in ("0" * 63, "g" * 64, "+" + "0" * 63, "0_" + "0" * 62, "０" * 64):
            with self.subTest(digest=bad):
                self.check_manifest(f"{bad}  {self.name}\n")
                self.check_manifest(json.dumps({**self.doc, "files": [
                    {"path": self.name, "sha256": bad}]}))

    def test_reject_unsafe_json_paths(self):
        for name in ("", "../x", "./x", "x/../y", "x//y", "/x", "C:x", "D:/x",
                     "x\\y", "x\ty", "x\x00y", "x\x7fy", "x\x85y", "x\ud800y"):
            with self.subTest(name=repr(name)):
                self.check_manifest(json.dumps({**self.doc, "files": [
                    {"path": name, "sha256": self.digest}]}))

    @unittest.skipUnless(os.name == "posix", "POSIX filenames required")
    def test_control_in_real_filename_cannot_pass(self):
        for name in ("a\tb", "a\x7fb", "a\x85b"):
            with self.subTest(name=name):
                p = self.root / name
                p.write_bytes(self.data)
                try:
                    self.check_manifest(json.dumps({**self.doc, "files": self.doc["files"] + [
                        {"path": name, "sha256": self.digest}]}))
                finally:
                    p.unlink()


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2, exit=False if sys.platform == "ios" else True)
