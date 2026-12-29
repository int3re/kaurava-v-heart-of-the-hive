"""Tiny tests with deliberate process death. Only operates inside a QA work slot."""
from contextlib import ExitStack
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import disabled19
import jobs19
import setup_core as api

ROOT = None


def noop(*args):
    pass


@unittest.skipUnless(ROOT or __name__ == "__main__", "requires a managed scratch folder")
class TestJobs(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=ROOT)))
        self.profile = self.root / api.PROFILE
        self.mod = self.profile / "Mods" / api.MOD
        self.mod.parent.mkdir(parents=True)
        self.backups = self.profile / "KauravaV-Backups"

    def test_after_exception_and_interrupt(self):
        for exc in (RuntimeError, KeyboardInterrupt, SystemExit):
            with self.assertRaises(exc):
                with jobs19.session(self.profile, "stage") as slot:
                    (slot / "modules/FreeUI").mkdir(parents=True)
                    (slot / "modules/FreeUI/FreeUI.module").write_bytes(b"partial")
                    raise exc
            self.assertFalse(slot.exists())

    def test_hard_exit(self):
        code = ("import jobs19, os, sys\n"
                "with jobs19.session(sys.argv[1], sys.argv[2]) as p:\n"
                "    f = p / sys.argv[3]\n"
                "    f.parent.mkdir(parents=True, exist_ok=True)\n"
                "    f.write_bytes(b'partial')\n"
                "    os._exit(47)\n")
        for kind, name in (("stage", "modules/FreeUI/FreeUI.module"),
                           ("Unpack", "de-sources/de-01234567/tyr.bin"),
                           ("Download", "release.zip"), ("Update", "candidate/launcher.part")):
            child = subprocess.run([sys.executable, "-B", "-c", code, str(self.root), kind, name],
                                   cwd=Path(jobs19.__file__).parent, check=False)
            self.assertEqual(child.returncode, 47)
            with jobs19.session(self.root, kind) as slot:
                self.assertEqual([x.name for x in slot.iterdir()], [jobs19.STAMP])
            self.assertFalse(slot.exists())

    def test_in_use(self):
        with jobs19.session(self.root, "Update") as slot:
            part = slot / "candidate/launcher.part"
            part.parent.mkdir()
            part.write_bytes(b"alive")
            with self.assertRaises(OSError):
                with jobs19.session(self.root, "Update"):
                    self.fail("overlapping ownership")
            self.assertEqual(part.read_bytes(), b"alive")

    def test_foreign_data(self):
        root = self.root / "K5-stage-job19"
        root.mkdir()
        (root / jobs19.STAMP).write_bytes(b"foreign")
        (root / "modules").write_bytes(b"untouched")
        with self.assertRaises(ValueError):
            with jobs19.session(self.root, "stage"):
                self.fail("foreign marker")
        self.assertEqual((root / "modules").read_bytes(), b"untouched")

    def test_saves_and_extra_files(self):
        for name in ("progress.sav", "battle.cmp", "Local.ini", "original.rec"):
            with tempfile.TemporaryDirectory(dir=self.root) as parent:
                with self.assertRaises(ValueError):
                    with jobs19.session(parent, "stage") as slot:
                        data = slot / "modules"
                        data.mkdir()
                        (data / name).write_bytes(b"untouched")
                self.assertEqual((data / name).read_bytes(), b"untouched")
        with self.assertRaises(ValueError):
            with jobs19.session(self.root, 'Download') as slot:
                (slot / 'unknown.png').write_bytes(b"photo")
        self.assertEqual((slot / "unknown.png").read_bytes(), b"photo")

    def test_no_hardlinks(self):
        external = self.root / "keep"
        external.write_bytes(b"user")
        with self.assertRaises(ValueError):
            with jobs19.session(self.root, 'Download') as slot:
                (slot / 'sources').mkdir()
                (slot / 'sources/release.zip').hardlink_to(external)
        self.assertEqual(external.read_bytes(), b"user")
        self.assertTrue((slot / 'sources/release.zip').exists())

    def test_selected_cache_and_foreign_archives_protected(self):
        for kind, name in (("stage", "modules/KauravaNative/notes.txt"),
                           ("Unpack", "de-personal.zip"), ("Unpack", "de-sources/photos.zip"),
                           ("Download", "sources/notes.txt"), ("Update", "candidate/notes.txt")):
            with tempfile.TemporaryDirectory(dir=self.root) as base:
                with self.assertRaises(ValueError):
                    with jobs19.session(base, kind) as slot:
                        selected = slot / name
                        selected.parent.mkdir(parents=True, exist_ok=True)
                        selected.write_bytes(b"never remove")
                with self.assertRaises(ValueError):
                    jobs19.protect(api.long_path(Path(base)), kind, selected.parent)
                self.assertEqual(selected.read_bytes(), b"never remove")

    def make_mod(self):
        self.mod.mkdir()
        f = self.mod / 'tiny.txt'
        f.write_bytes(b"fixture")
        self.index = {"files": [dict(file=f.name, size=7, sha=api.deps16.checksum(f).lower())]}
        self.check = lambda p: api.verify_files(self.index, p, noop)

    def pause(self):
        api.archive(self.profile, self.index, self.mod, noop, noop)
        wrapper, = self.backups.iterdir()
        return wrapper / api.MOD

    def resume(self, verify=None):
        return disabled19.resume(self.profile, self.mod, api.VERSION, self.index, verify or self.check, noop)

    def test_roundtrip(self):
        self.make_mod()
        initial = self.mod.lstat()
        for _ in range(4):
            self.pause()
            self.assertTrue(self.resume())
            self.assertEqual(list(self.backups.iterdir()), [])
            self.assertTrue(os.path.samestat(self.mod.lstat(), initial))

    def test_repair_keeps_disabled_bytes_without_another_copy(self):
        self.make_mod()
        payload = self.root / 'payload'
        payload.write_bytes(b'checked')
        self.index.update(bytes=7, payload=api.deps16.checksum(payload).lower())
        original = self.mod.lstat()
        def needs(profile, report, partial=False):
            return [] if (profile / "Mods/FreeUI").is_dir() else ["FreeUI"]
        def dependency(missing, stage, tmp, cache, report):
            (stage / 'FreeUI').mkdir()
            (stage / 'FreeUI/FreeUI.module').write_bytes(b"fresh")
        with patch.dict(os.environ, {"K5_WORK_ROOT":str(self.root)}), \
                patch.object(api, "valid", return_value=True), \
                patch.object(api, "dependencies", needs), \
                patch.object(api.deps16, "prepare", dependency), \
                patch.object(api.bundle, "restore", side_effect=AssertionError("duplicate")):
            for _ in range(2):
                self.pause()
                api.operate('install', self.root, None, noop, self.profile, self.index, payload, noop)
                self.assertEqual(list(self.backups.iterdir()), [])
                self.assertTrue(os.path.samestat(original, self.mod.lstat()))
                self.assertTrue((self.mod.parent / "FreeUI/FreeUI.module").exists())

    def test_pause_resume_abort(self):
        self.make_mod()
        archived = self.pause()
        def verify(p):
            if p == self.mod:
                raise KeyboardInterrupt
            self.check(p)
        with self.assertRaises(KeyboardInterrupt):
            self.resume(verify)
        self.check(archived)
        self.assertFalse(self.mod.exists())
        self.assertTrue(self.resume())

    def test_no_automatic_resume_after_edits(self):
        self.make_mod()
        archived = self.pause()
        (archived / 'tiny.txt').write_bytes(b"changed")
        self.assertFalse(self.resume())
        self.assertFalse(self.mod.exists())
        self.assertEqual((archived / 'tiny.txt').read_bytes(), b"changed")

    def test_retract_only_original_staged_bytes(self):
        for changed in (False, True):
            with jobs19.session(self.profile, "stage", index={"files":[{"file":"new"}]}) as slot:
                staged = slot / 'modules' / api.MOD
                staged.mkdir(parents=True)
                (staged / 'new').write_bytes(b'new')
                def abort():
                    if changed:
                        (self.mod / 'new').write_bytes(b"modified")
                    raise KeyboardInterrupt
                with self.assertRaises(KeyboardInterrupt):
                    api.publish(self.profile, [staged], abort)
            self.assertFalse(slot.exists())
            self.assertFalse(self.mod.exists())
            extra = list(self.profile.glob("K5-rollback-*"))
            self.assertEqual(len(extra), int(changed))
            if changed:
                self.assertEqual((extra[0] / api.MOD / 'new').read_bytes(), b"modified")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass a K5 QA slot")
    ROOT = Path(sys.argv.pop())
    if (ROOT.name != "files" or ROOT.parent.parent.name != "temp" or
            not (ROOT.parent / ".session").is_file() or ROOT.resolve() != ROOT):
        raise SystemExit("Pass the files directory of a K5 QA slot")
    unittest.main(verbosity=2)
