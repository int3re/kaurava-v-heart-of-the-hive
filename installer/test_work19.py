"""Exercise the launcher and installer with a tiny local ZIP and no real game."""
import _winapi
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import sys
import os
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "updater"))
import channel
import rotation19 as rot
import setup_core as api

ROOT = None


def quiet(*_):
    pass


@unittest.skipUnless(ROOT or __name__ == "__main__", "specify a local scratch parent")
class Work(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        td = self.stack.enter_context(tempfile.TemporaryDirectory(prefix="work19-", dir=ROOT))
        self.base = Path(td)
        self.profile = self.base / "sandbox" / api.PROFILE
        self.work = self.base / "отдельная временная папка"
        self.work.mkdir()
        self.profile.mkdir(parents=True)
        for name in ("K5-Unpack-private", "K5-Download-private"):
            (self.work / name).mkdir()
            (self.work / name / "keep").write_bytes(b"untouched")
        self.stack.enter_context(patch.dict(os.environ, {"K5_WORK_ROOT": str(self.work)}))

    def test_explicit_and_fallback(self):
        self.assertEqual(api.work_root(self.profile), api.long_path(self.work))
        with patch.dict(os.environ, {"K5_WORK_ROOT": "", "TEMP": str(self.work)}):
            self.assertEqual(api.work_root(self.profile), api.long_path(self.work))
        with patch.dict(os.environ, dict.fromkeys(("K5_WORK_ROOT", "TEMP", "TMP", "TMPDIR"), "")):
            self.assertEqual(api.work_root(self.profile), api.long_path(self.profile))

    def test_invalid_explicit_never_falls_back(self):
        junction = self.base / "junction"
        _winapi.CreateJunction(str(self.work), str(junction))
        for bad in (Path("relative"), self.base / "absent", self.profile, self.base.anchor,
                    self.profile / "Mods", junction, junction / "K5-Unpack-private",
                    self.base / ".." / self.base.name):
            with patch.dict(os.environ, {"K5_WORK_ROOT": str(bad)}), self.assertRaises(ValueError):
                api.work_root(self.profile)

    def test_separate_budgets_and_shared_volume(self):
        index = {"files": [{"size": 200}]}
        mib = 1024**2
        # The campaign and 96 MiB reserve live beside Mods, 3 MiB on scratch.
        levels = {self.profile: 96*mib+200, self.work: 3*mib}
        with patch.object(api.shutil, "disk_usage", side_effect=lambda p: SimpleNamespace(free=levels[p])), \
                patch.object(api, "same_volume", return_value=False) as same:
            check = lambda: api.check_space(self.profile, self.work, index, [], download=3*mib)
            check()
            levels[self.work] -= 1
            self.assertRaisesRegex(OSError, "временных", check)
            levels[self.work] += 1
            levels[self.profile] -= 1
            self.assertRaisesRegex(OSError, "профиля", check)
            levels[self.profile] += 1
            same.return_value = True
            self.assertRaisesRegex(OSError, "профиля", check)
            levels[self.profile] += 3*mib
            check()

    def install(self, abort=False):
        data = b"tiny package"
        binary = b"tiny module"
        version = api.bundle.VERSION
        archive = self.base / channel.archive(version)
        with zipfile.ZipFile(archive, "x") as f:
            f.writestr(api.bundle.PACK, data)
        descriptor = dict(
            marker=version, sources={}, size=archive.stat().st_size,
            sha256=sha256(archive.read_bytes()).hexdigest(),
            index=dict(version=version, bytes=len(data), payload=sha256(data).hexdigest(),
                       files=[dict(file="unit.txt", size=len(binary), sha=sha256(binary).hexdigest())]))
        work = api.long_path(self.work)
        profile = api.long_path(self.profile)
        observed = []

        def cache(missing, temp, *_):
            self.assertEqual(temp.parent, work)
            self.assertTrue(temp.name.startswith("K5-Download-"))
            source = temp / "sources"
            source.mkdir()
            (source / "freeui.bin").write_bytes(b"cache")
            observed.append("download")
            return source

        def prepare(missing, stage, temp, source, report):
            self.assertEqual(stage.parent.parent, profile)
            self.assertTrue(stage.parent.name.startswith("K5-stage-"))
            self.assertEqual(temp.parent.parent, work)
            self.assertTrue(temp.parent.name.startswith("K5-Unpack-"))
            self.assertFalse(any(temp.iterdir()))
            self.assertEqual((source / "freeui.bin").read_bytes(), b"cache")
            (temp / "de-01234567").mkdir()
            (temp / "de-01234567/freeui.bin").write_bytes(b"test")
            observed.append("unpack")
            if abort:
                raise RuntimeError("interrupted")
            for name in missing:
                (stage / name).mkdir()

        def restore(index, package, game, trees, fresh, report):
            self.assertEqual(package.read_bytes(), data)
            self.assertEqual(package.parent.parent, work)
            self.assertEqual(fresh.parent.parent.parent, profile)
            fresh.mkdir()
            (fresh / "unit.txt").write_bytes(binary)
            observed.append("stage")

        self.stack.enter_context(patch.object(api, "valid", return_value=True))
        self.stack.enter_context(patch.object(channel, "cache_for", side_effect=cache))
        self.stack.enter_context(patch.object(api.deps16, "prepare", side_effect=prepare))
        self.stack.enter_context(patch.object(api.bundle, "restore", side_effect=restore))
        self.stack.enter_context(patch.object(api, "dependencies", return_value=["FreeUI"]))
        self.stack.enter_context(patch.object(api.shutil, "disk_usage", return_value=SimpleNamespace(free=2**31)))

        def run():
            channel.run(descriptor, "install", self.base, self.profile, "", quiet, stop=quiet, base=self.base,
                        get=lambda _: self.fail("unexpected network"))

        dest = self.profile / "Mods" / api.MOD
        if abort:
            self.assertRaisesRegex(RuntimeError, "interrupted", run)
            self.assertFalse(dest.exists())
            self.assertEqual(observed, ["download", "unpack"])
        else:
            run()
            self.assertEqual((dest / "unit.txt").read_bytes(), binary)
            self.assertEqual(observed, ["download", "unpack", "stage"])
        self.assertFalse(list(self.profile.glob("K5-*")))
        self.assertEqual(len(list(self.work.iterdir())), 2)
        for folder in self.work.iterdir():
            self.assertEqual((folder / "keep").read_bytes(), b"untouched")

    def test_zip_and_unpack_on_scratch(self):
        self.install()

    def test_aborted_unpack_only_cleans_own_dirs(self):
        self.install(abort=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass one existing scratch directory")
    ROOT = Path(sys.argv.pop())
    rot.directory(ROOT)
    if api.PROFILE.parts == ROOT.parts[-2:] or "KauravaV-Backups" in ROOT.parts:
        raise SystemExit("Use a separate test directory")
    unittest.main(verbosity=2)
