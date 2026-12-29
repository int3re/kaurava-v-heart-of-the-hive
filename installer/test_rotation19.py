"""Windows-only tiny fixtures. Pass an explicit scratch parent outside the game."""
import _winapi
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import deps16
import legacy16
import rotation19 as rot
import setup_core as api

ROOT = None


def quiet(*_):
    pass


def files(folder):
    for path in folder.rglob("*"):
        if path.is_file():
            yield (path.relative_to(folder).as_posix().lower(), path.stat().st_size,
                   deps16.checksum(path).lower())


@unittest.skipUnless(ROOT or __name__ == "__main__", "specify a local scratch parent")
class Rotation(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(legacy16.SOURCES, {}, clear=True))
        td = self.stack.enter_context(tempfile.TemporaryDirectory(prefix="rotate19-", dir=ROOT))
        self.base = Path(td)
        self.profile = self.base / api.PROFILE
        self.backups = self.profile / "KauravaV-Backups"
        self.first = self.create(1)
        self.last = self.create(2)
        self.old = self.first.parent.name
        self.keep = self.last.parent.name

    def create(self, n, folder=None):
        target = api.VERSION.split("-")[0]
        if folder is None:
            folder = self.backups / f"before-{target}-from-0.1.{n}-test{n:04d}" / api.MOD
        marker = f"0.1.{n} preview"
        (folder / "Mod/Data").mkdir(parents=True)
        (folder / "k5-build.txt").write_text(marker, encoding="ascii")
        (folder / "Mod/Data/tiny.txt").write_bytes(b"abc")
        legacy16.SOURCES[marker] = (f"0.1.{n}-preview.1", "fixture", legacy16.fingerprint(files(folder)))
        return folder

    def rotate(self, dry=False, **kwargs):
        kwargs.setdefault("report", quiet)
        kwargs.setdefault("stop", quiet)
        return api.rotate_backups(self.profile, dry_run=dry, **kwargs)

    def test_default_dry_and_repeat(self):
        newest = self.create(3)
        dry = api.rotate_backups(self.profile, quiet, stop=lambda: self.fail("read-only"))
        self.assertEqual(dry["kept"], newest.parent.name)
        self.assertEqual(set(dry["eligible"]), {self.old, self.keep})
        self.assertLess(dry["eligible_bytes"], 128)
        self.assertFalse(dry["removed"])
        self.assertTrue(self.first.is_dir() and self.last.is_dir())
        result = self.rotate()
        self.assertEqual(result["removed"], dry["eligible"])
        self.assertEqual(result["removed_bytes"], dry["eligible_bytes"])
        self.assertEqual(list(self.backups.iterdir()), [newest.parent])
        self.assertFalse(self.rotate()["removed"])

    def test_siblings_markers_streams_and_links(self):
        untouched = []
        for n in range(3, 10):
            item = self.create(n)
            untouched.append(item.parent)
            file = item / "Mod/Data/tiny.txt"
            if n == 3:
                file.write_bytes(b"changed")
            if n == 4:
                (item.parent / "notes.txt").write_bytes(b"keep")
            if n == 5:
                (item / "personal").mkdir()
            if n == 6:
                os.link(file, self.base / "alias.txt")
            if n == 7:
                Path(str(file) + ":personal").write_bytes(b"extra stream")
            if n == 8:
                (item / "k5-build.txt").write_bytes(b"0.1.1 preview")
            if n == 9:
                (item / "k5-build.txt").write_bytes(b"unlisted")
        for label in ("ObjectivePoints-v1", "disabled-0.1.0", "before-arbitrary",
                      "before-9.9.9-from-0.1.1-unknown1"):
            path = self.backups / label
            path.mkdir()
            (path / "private.txt").write_bytes(b"keep")
            untouched.append(path)
        result = self.rotate(keep=self.last)
        self.assertEqual(result["removed"], [self.old])
        self.assertTrue(all(path.is_dir() for path in untouched))
        self.assertEqual((self.base / "alias.txt").read_bytes(), b"abc")
        self.assertEqual(len(result["skipped"]), 9)

    def test_reparse_ancestor_and_nested_junction(self):
        target = self.base / "private"
        target.mkdir()
        (target / "secret").write_bytes(b"unchanged")
        _winapi.CreateJunction(str(target), str(self.first / "private"))
        self.assertFalse(self.rotate()["removed"])
        link = self.base / "redirect"
        _winapi.CreateJunction(str(self.base), str(link))
        try:
            with self.assertRaises(ValueError):
                api.rotate_backups(link / api.PROFILE, quiet, dry_run=False, stop=quiet)
        finally:
            # Remove only the test junction itself. Its target is our scratch directory.
            link.rmdir()
        self.assertEqual((target / "secret").read_bytes(), b"unchanged")

    def test_bad_paths_and_ambiguous_time(self):
        for path in (Path("relative"), self.profile / ".." / self.profile.name, self.base):
            with self.assertRaises(ValueError):
                api.rotate_backups(path, quiet, dry_run=False, stop=quiet)
        for key in (self.base / "other" / api.MOD, self.first, self.last / "Mod"):
            with self.assertRaises(ValueError):
                self.rotate(keep=key)
        with self.assertRaises(ValueError):
            self.rotate(dry=None)
        with patch.object(rot.Archive, "created", 99):
            with self.assertRaises(ValueError):
                self.rotate()
            self.assertEqual(self.rotate(keep=self.last)["removed"], [self.old])

    def test_busy_or_unverified_new_copy(self):
        with (self.first / "Mod/Data/tiny.txt").open("rb"):
            result = self.rotate()
            self.assertFalse(result["removed"])
            self.assertIn(self.old, result["skipped"])
        (self.last / "Mod/Data/tiny.txt").write_bytes(b"not original")
        with self.assertRaises(ValueError):
            self.rotate(keep=self.last)
        self.assertTrue(self.first.exists() and self.last.exists())

    def test_stopped_before_mutation(self):
        def running():
            raise RuntimeError("game active")
        with self.assertRaises(RuntimeError):
            self.rotate(stop=running)
        self.assertTrue(self.first.is_dir() and self.last.is_dir())

    def test_same_size_same_mtime_swap_after_verification(self):
        victim = self.first / "Mod/Data/tiny.txt"
        before = victim.stat()
        def raced(_):
            victim.write_bytes(b"xyz")
            os.utime(victim, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertFalse(self.rotate(report=raced)["removed"])
        self.assertEqual(victim.read_bytes(), b"xyz")

    def test_concurrent_new_backup(self):
        def raced():
            if "0.1.3 preview" not in legacy16.SOURCES:
                self.create(3)
        self.assertFalse(self.rotate(stop=raced)["removed"])
        self.assertTrue(self.first.exists() and self.last.exists())

    def test_already_locked_entries_cannot_be_substituted(self):
        actual = rot._locked
        @contextmanager
        def interfere(archive, retire):
            with actual(archive, retire) as pins:
                if retire:
                    victim = self.first / "Mod/Data/tiny.txt"
                    with self.assertRaises(PermissionError):
                        victim.write_bytes(b"new")
                    with self.assertRaises(PermissionError):
                        self.last.rename(self.last.with_name("moved"))
                    (self.first.parent / "user-file").write_bytes(b"must remain")
                yield pins
        with patch.object(rot, "_locked", interfere):
            self.assertFalse(self.rotate()["removed"])
        self.assertTrue(self.first.exists() and self.last.exists())
        self.assertEqual((self.first.parent / "user-file").read_bytes(), b"must remain")

    def installation(self):
        current = self.create(3, self.profile / "Mods" / api.MOD)
        fresh = self.create(4, self.profile / "stage" / api.MOD)
        index = {"files": [dict(file=f, size=s, sha=h) for f, s, h in files(fresh)]}
        self.stack.enter_context(patch.object(api, "dependencies", return_value=[]))
        return current, fresh, index

    def test_update_then_prune(self):
        current, fresh, index = self.installation()
        result = api.upgrade(self.profile, fresh, index, quiet, quiet, "0.1.3 preview")
        self.assertEqual(legacy16.installed_marker(current), "0.1.4 preview")
        self.assertEqual(legacy16.installed_marker(result), "0.1.3 preview")
        self.assertEqual(list(self.backups.iterdir()), [result.parent])

    def test_publish_failure_never_rotates(self):
        current, fresh, index = self.installation()
        with patch.object(api, "publish", side_effect=RuntimeError("aborted")), \
                patch.object(api, "rotate_backups") as cleanup, self.assertRaises(RuntimeError):
            api.upgrade(self.profile, fresh, index, quiet, quiet, "0.1.3 preview")
        cleanup.assert_not_called()
        self.assertEqual(legacy16.installed_marker(current), "0.1.3 preview")
        self.assertTrue(self.first.exists() and self.last.exists())

    def test_ctrl_c_before_and_after_first_rename(self):
        current, fresh, index = self.installation()
        for n in (2, 3):
            events = []
            def cancel():
                events.append(True)
                if len(events) == n:
                    raise KeyboardInterrupt
            with patch.object(api, "rotate_backups") as cleanup, self.assertRaises(KeyboardInterrupt):
                api.upgrade(self.profile, fresh, index, quiet, cancel, "0.1.3 preview")
            cleanup.assert_not_called()
            self.assertEqual(legacy16.installed_marker(current), "0.1.3 preview")
            self.assertEqual(set(self.backups.iterdir()), {self.first.parent, self.last.parent})

    def test_ctrl_c_when_checking_published_files(self):
        current, fresh, index = self.installation()
        verify = api.verify_files
        def cancel(index, directory, report):
            if directory == current:
                raise KeyboardInterrupt
            return verify(index, directory, report)
        with patch.object(api, "verify_files", cancel), self.assertRaises(KeyboardInterrupt):
            api.upgrade(self.profile, fresh, index, quiet, quiet, "0.1.3 preview")
        self.assertEqual(legacy16.installed_marker(current), "0.1.3 preview")
        failed, = self.profile.glob("K5-rollback-*/KauravaNative")
        self.assertEqual(legacy16.installed_marker(failed), "0.1.4 preview")
        self.assertEqual(set(self.backups.iterdir()), {self.first.parent, self.last.parent})

    def test_archive_interrupt_restores_current_and_keeps_neighbors(self):
        current, _, _ = self.installation()
        index = {"files": [dict(file=f, size=s, sha=h) for f, s, h in files(current)]}
        verify = api.verify_files
        def cancel(index, directory, report):
            if directory != current:
                (directory.parent / "notes").write_bytes(b"keep")
                raise KeyboardInterrupt
            return verify(index, directory, report)
        with patch.object(api, "verify_files", cancel), self.assertRaises(KeyboardInterrupt):
            api.archive(self.profile, index, current, quiet, quiet)
        self.assertEqual(legacy16.installed_marker(current), "0.1.3 preview")
        note, = self.backups.glob("disabled-*/notes")
        self.assertEqual(note.read_bytes(), b"keep")

    def test_publish_does_not_move_foreign_replacement(self):
        profile = self.profile
        src = self.create(4, profile / "stage" / api.MOD)
        mods = profile / "Mods"
        mods.mkdir()
        dest = mods / api.MOD
        def replaced():
            dest.rename(profile / "moved-by-test")
            dest.mkdir()
            (dest / "keep").write_bytes(b"unrelated")
            raise RuntimeError("replaced")
        with self.assertRaisesRegex(RuntimeError, "replaced"):
            api.publish(profile, [src], replaced)
        self.assertEqual((dest / "keep").read_bytes(), b"unrelated")
        self.assertFalse(list(profile.glob("K5-rollback-*")))

    def test_cleanup_failure_cannot_undo_installation(self):
        current, fresh, index = self.installation()
        with patch.object(api, "rotate_backups", side_effect=OSError("unavailable")):
            saved = api.upgrade(self.profile, fresh, index, quiet, quiet, "0.1.3 preview")
        self.assertEqual(legacy16.installed_marker(saved), "0.1.3 preview")
        self.assertEqual(legacy16.installed_marker(current), "0.1.4 preview")
        self.assertTrue(self.first.exists() and self.last.exists())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass one existing scratch directory")
    ROOT = Path(sys.argv.pop())
    rot.directory(ROOT)
    if api.PROFILE.parts == ROOT.parts[-2:] or "KauravaV-Backups" in ROOT.parts:
        raise SystemExit("Use a separate test directory")
    unittest.main(verbosity=2)
