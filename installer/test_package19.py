"""Tiny offline package and launcher lifecycle tests. No game or build tools."""
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import os
import sys
import tempfile
import shutil
import unittest
from unittest.mock import patch

import qa_package17 as qa
import qa_package16 as clean
import rotation19
from updater import build as launcher

ROOT = None


def write(folder, name, data):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class Archive:
    """Supply tiny bytes behind the same archive input and delta paths."""
    def __init__(self, path):
        self.files = {}

    def read(self, key):
        return key.encode('ascii') * 2


@unittest.skipUnless(ROOT or __name__ == '__main__', 'specify a local scratch parent')
class Package(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='package19-', dir=ROOT)))
        self.work = qa.workspace19.initialize(self.root / 'scratch')
        self.neighbor = write(self.work, 'unrelated/keep', b'unchanged')
        stack.enter_context(patch.dict(os.environ, {'K5_WORK_ROOT': str(self.work)}))
        os.environ.pop('K5_MODS_ROOT', None)
        self.game = self.root / 'inputs'
        self.stage = self.root / 'next'
        self.mods = self.root / 'modules'
        self.old = self.root / 'old'
        self.ref = self.root / 'previous.json'
        self.out = self.root / 'launcher'

    def clean(self):
        self.assertEqual(self.neighbor.read_bytes(), b'unchanged')
        self.assertFalse(list((self.work / 'temp').iterdir()))

    def inputs(self, stack):
        api, b, d, legacy = qa.api, qa.bundle, qa.deps16, qa.legacy16
        for path in ('W40k.exe', 'DXP3/DXP3Data.sga', 'W40k/W40kData.sga', *b.ARCHIVES.values()):
            write(self.game, path, b'fixture')
        for mod in d.NAMES:
            write(self.mods / mod, mod + '.module', mod.encode('ascii'))
        for source in b.NPC.values():
            write(self.mods / 'Tyranids/Tyranids/Data', source, Archive(None).read(source))
        for _,source in sorted(set(b.LIVING_ART.values())):
            write(self.mods / 'Tyranids_Art/Tyranids_Art/Data', source, Archive(None).read(source)+b' donor')
        digests = {name: d.tree_hash(self.mods / name) for name in d.NAMES}
        stack.enter_context(patch.object(d, 'expected', return_value=digests))
        stack.enter_context(patch.object(legacy, 'DEPS', digests))
        stack.enter_context(patch.object(qa.make_payload, 'SGA', Archive))
        stack.enter_context(patch.object(b, 'SGA', Archive))
        old = '0.1.1 preview'
        files = {'k5-build.txt': old.encode('ascii'), b.MOD + '.module': b'old module'}
        rows = []
        for name, value in files.items():
            write(self.old, name, value)
            rows.append(dict(file=name, size=len(value), sha=b.digest(value)))
        ref = json.dumps(dict(name=b.MOD, version=old, files=rows)).encode('ascii')
        self.ref.write_bytes(ref)
        tree = legacy.fingerprint((r['file'].lower(), r['size'], r['sha']) for r in rows)
        stack.enter_context(patch.dict(legacy.SOURCES, {old: (old, b.digest(ref), tree)}, clear=True))
        write(self.stage, 'k5-build.txt', b.VERSION.encode('ascii'))
        write(self.stage, b.MOD + '.module', b'next module')
        for name in ('scenarios/sp/kaurava.map', 'scar/winconditions/K5Brood.scar',
                     'scar/winconditions/annihilate.scar', *b.SPECIAL):
            write(self.stage / 'Mod/Data', name, Archive(None).read(name))
        self.args = (self.game, self.mods, self.old, self.ref, self.stage, None)
        self.assertTrue(api.valid(self.game))

    def test_end_to_end_and_peak(self):
        with ExitStack() as stack:
            self.inputs(stack)
            restore = qa.bundle.restore
            peaks = []
            def measure(*args):
                result = restore(*args)
                roots = list(qa.api.long_path(self.work / 'temp').rglob('k5-build.txt'))
                peaks.append(len(roots))
                return result
            stack.enter_context(patch.object(qa.bundle, 'restore', measure))
            qa.test_update(*self.args)
            # The final re-enable must reuse the disabled directory. No fourth
            # restore, and no third full campaign during any prior attempt.
            self.assertEqual(peaks, [2, 2, 2])
            self.assertEqual((self.old / 'k5-build.txt').read_bytes(), b'0.1.1 preview')
        self.clean()

    def test_interrupt_and_legacy_work_argument(self):
        with ExitStack() as stack:
            self.inputs(stack)
            stack.enter_context(patch.object(qa, 'codec'))
            stack.enter_context(patch.object(qa, '_sample', side_effect=KeyboardInterrupt))
            alt = self.root / 'other'
            marker = write(alt, 'keep', b'safe')
            with self.assertRaises(KeyboardInterrupt):
                qa.test_update(*self.args, alt)
            self.assertEqual(marker.read_bytes(), b'safe')
            self.assertFalse(list((alt / '.k5-work/temp').iterdir()))
            with self.assertRaises(ValueError):
                qa.test_update(*self.args, self.stage / 'scratch')
            self.assertFalse((self.stage / 'scratch').exists())

    def test_original_clean_profile_entrypoint(self):
        with ExitStack() as stack:
            self.inputs(stack)
            release = self.root / 'release'
            release.mkdir()
            index, payload = qa._sample(self.game, self.mods, self.stage, None, release)
            payload.rename(release / qa.bundle.PACK)
            (release / 'build.json').write_text(json.dumps(index), 'ascii')
            def unpack(missing, stage, tmp, cache, report):
                work = qa.api.long_path(self.work / 'temp/package-clean/files')
                self.assertTrue(tmp.is_relative_to(work) and stage.is_relative_to(work))
                self.assertEqual(cache, self.mods)
                for module in missing:
                    shutil.copytree(cache / module, stage / module)
            stack.enter_context(patch.object(qa.deps16, 'prepare', unpack))
            stack.enter_context(patch.object(qa.api.subprocess, 'run', side_effect=AssertionError))
            clean.main(release, self.mods, self.game)
        self.clean()

    def payload_inputs(self, stack):
        self.inputs(stack)
        mod = self.root / qa.bundle.MOD
        self.stage.rename(mod)
        write(mod, qa.bundle.MOD + '.module', ('UIName = ' + qa.bundle.TITLE).encode('ascii'))
        for name, rel in (('FreeUI', 'scar/winconditions/annihilate.scar'),
                          ('Tyranids_Art', 'scenarios/sp/kaurava.map')):
            write(self.mods / name / name / 'Data', rel, b'input')
        resources = self.work / 'resources/Mods'
        resources.parent.mkdir()
        self.mods.rename(resources)
        return mod

    def test_building_sources_and_original_material(self):
        with ExitStack() as stack:
            mod = self.payload_inputs(stack)
            b = qa.bundle
            mods = self.work/'resources/Mods'
            # An unrelated file with the same name must not displace the art
            # donor or turn an independent material into a dependency.
            for name in (b.STRUCTURES+'hq.whm', b.LIVING_RSH.replace('/k5_','/')):
                write(mods/'Tyranids/Tyranids/Data',name,b'wrong donor')
            write(mod/'Mod/Data',b.LIVING_RSH,b'Relic Chunky new material')
            dest = self.root/'release'
            qa.make_payload.build(mod,dest,self.game)
            index = qa.api.read(dest/'build.json')
            files = {r['file'].removeprefix('Mod/Data/'):r for r in index['files']}
            self.assertNotIn('input',files[b.LIVING_RSH])
            self.assertEqual(files[b.LIVING_RSH]['item'],files[b.LIVING_RSH]['sha'])
            for path,source in b.LIVING_ART.items():
                self.assertEqual(tuple(files[path]['input'][:2]),source)
            rebuilt = self.root/'restored'
            b.restore(index,dest/b.PACK,self.game,{name:mods/name for name in qa.deps16.NAMES},
                      rebuilt,lambda _:None)
            for path in (*b.LIVING_ART,b.LIVING_RSH):
                self.assertEqual((mod/'Mod/Data'/path).read_bytes(),(rebuilt/'Mod/Data'/path).read_bytes())
        self.clean()

    def test_payload_retry_and_no_replacement(self):
        with ExitStack() as stack:
            mod = self.payload_inputs(stack)
            dest = self.root / 'release'
            rejected = write(mod, 'Mod/Data/z.txt', b'K5GateQA')
            with self.assertRaisesRegex(ValueError, 'unsafe payload'):
                qa.make_payload.build(mod, dest, self.game)
            self.assertFalse(dest.exists())
            self.clean()
            rejected.write_bytes(b'changed')
            qa.make_payload.build(mod, dest, self.game)
            index = qa.api.read(dest / 'build.json')
            actual = qa.deps16.checksum(dest / qa.bundle.PACK).lower()
            self.assertEqual(index['payload'], actual)
            with self.assertRaises(FileExistsError):
                qa.make_payload.build(mod, dest, self.game)
            self.assertEqual(qa.deps16.checksum(dest / qa.bundle.PACK).lower(), actual)
            # Simulate a hard stop between renames. A matching file is reused;
            # a conflicting file must be preserved and block the second move.
            package = dest / qa.bundle.PACK
            prior = package.lstat()
            (dest / 'build.json').rename(self.root / 'saved-manifest')
            qa.make_payload.build(mod, dest, self.game)
            self.assertTrue(os.path.samestat(prior, package.lstat()))
            self.assertTrue((dest / 'build.json').exists())
            (dest / 'build.json').rename(self.root / 'saved-again')
            package.write_bytes(b'local edits')
            with self.assertRaises(FileExistsError):
                qa.make_payload.build(mod, dest, self.game)
            self.assertEqual(package.read_bytes(), b'local edits')
            self.assertFalse((dest / 'build.json').exists())
        self.clean()

    def test_payload_interrupt_between_renames(self):
        with ExitStack() as stack:
            mod = self.payload_inputs(stack)
            dest = self.root / 'release'
            keep = write(dest, 'keep', b'unrelated')
            original = Path.rename
            def cancel(path, target):
                if target == dest / 'build.json':
                    raise KeyboardInterrupt
                return original(path, target)
            with patch.object(Path, 'rename', cancel), self.assertRaises(KeyboardInterrupt):
                qa.make_payload.build(mod, dest, self.game)
            self.assertEqual(list(dest.iterdir()), [keep])
            self.clean()
            qa.make_payload.build(mod, dest, self.game)
            self.assertEqual(keep.read_bytes(), b'unrelated')
            self.assertTrue((dest / 'build.json').is_file())
        self.clean()

    def test_payload_rejects_input_and_reserved_work_directories(self):
        with ExitStack() as stack:
            mod = self.payload_inputs(stack)
            for dest in (mod / 'Mod', self.game / 'release', self.work / 'resources/Mods',
                         self.work / 'current', self.work / 'temp/payload/files'):
                with self.assertRaises(ValueError):
                    qa.make_payload.build(mod, dest, self.game)
                self.assertFalse((dest / qa.bundle.PACK).exists())

    def build(self, fail=''):
        def pretend(slot, argv, *, check, env):
            def value(key):
                return argv[argv.index(key) + 1]
            scratch = self.work / 'temp/launcher/files'
            self.assertEqual(slot, scratch)
            self.assertTrue(check)
            self.assertEqual(value('--hidden-import'), 'rotation19')
            self.assertEqual(Path(value('--distpath')), scratch / 'dist')
            for key in ('TEMP', 'TMP', 'TMPDIR', 'PYINSTALLER_CONFIG_DIR'):
                self.assertTrue(Path(env[key]).is_relative_to(scratch))
            for key in ('--workpath', '--specpath'):
                work = Path(value(key))
                self.assertTrue(work.is_relative_to(scratch))
                write(work, 'test', b'work')
            write(Path(value('--distpath')), 'Kaurava-V.exe', b'candidate')
            if fail == 'abort':
                raise KeyboardInterrupt

        from updater.test_archive19 import reader, sample
        modules = sample()
        if fail == 'missing':
            del modules['rotation19.pyc']
        if fail == 'dev':
            modules['workspace19.pyc'] = b'dev'
        if fail == 'broken':
            modules['rotation19.pyc'] = b'oops'
        # The lightweight packaging interpreter lacks the updater's crypto
        # dependency. The updater environment tests the real signed feed.
        with patch.object(launcher.child19, 'run', pretend), \
                reader(modules), patch.object(launcher,'_feed'):
            launcher.build(self.root, self.root / 'icon.ico', self.out)

    def test_launcher_failure_keeps_previous_binary(self):
        old = write(self.out, 'Kaurava-V.exe', b'old')
        old_hash = write(self.out, 'Kaurava-V.exe.sha256', b'old hash')
        for failure in ('abort', 'missing', 'broken', 'dev'):
            with self.assertRaises(KeyboardInterrupt if failure == 'abort' else ValueError):
                self.build(failure)
            self.assertEqual(old.read_bytes(), b'old')
            self.assertEqual(old_hash.read_bytes(), b'old hash')
            self.assertEqual(set(self.out.iterdir()), {old, old_hash})
            self.clean()

    def test_launcher_success_cleanup(self):
        self.build()
        original = self.out.lstat()
        self.build()
        self.assertTrue(os.path.samestat(self.out.lstat(), original))
        self.clean()
        self.assertEqual((self.out / 'Kaurava-V.exe').read_bytes(), b'candidate')
        digest = (self.out / 'Kaurava-V.exe.sha256').read_text('ascii')
        self.assertEqual(digest, sha256(b'candidate').hexdigest() + '  Kaurava-V.exe\n')
        self.assertEqual(len(list(self.out.iterdir())), 2)

    def test_launcher_never_overwrites_foreign_or_changed_pair(self):
        self.build()
        note = write(self.out, 'notes.txt', b'keep')
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual(note.read_bytes(), b'keep')
        note.rename(self.root / note.name)
        exe = write(self.out, "Kaurava-V.exe", b'manual edit')
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(exe.read_bytes(), b'manual edit')
        self.clean()

    def test_launcher_pair_recovery(self):
        old = write(self.out, "Kaurava-V.exe", b'old')
        checksum = sha256(b'old').hexdigest() + '  Kaurava-V.exe\n'
        write(self.out, 'Kaurava-V.exe.sha256', checksum.encode('ascii'))
        pending = launcher._pending(self.out)
        self.out.rename(pending)  # Simulate hard stop after moving the old pair.
        original = Path.rename
        def cancel(path, target):
            if target == self.out and path.name == 'dist':
                raise KeyboardInterrupt
            return original(path, target)
        with patch.object(Path, 'rename', cancel), self.assertRaises(KeyboardInterrupt):
            self.build()
        self.assertEqual(old.read_bytes(), b'old')
        self.assertFalse(pending.exists())
        self.build()
        self.assertEqual(old.read_bytes(), b'candidate')
        self.assertFalse(pending.exists())
        self.clean()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Pass one existing non-system scratch directory')
    ROOT = Path(sys.argv.pop())
    rotation19.directory(ROOT)
    if ROOT.drive.upper() == os.environ.get('SystemDrive', 'C:').upper():
        raise SystemExit('Use a separate test drive')
    unittest.main(verbosity=2)
