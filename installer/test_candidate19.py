"""Tiny, offline tests. No PyInstaller build, game, profile, signing key or installer execution."""
from contextlib import ExitStack
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import warnings
import zipfile

import candidate19 as c
import make_payload


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(data)
    return path


def sample(folder, *, intro=b'\x1aE\xdf\xa3intro', epilogue=b'\x1aE\xdf\xa3epilogue'):
    b = c.bundle
    raw = {'k5-build.txt': c.MARKER.encode('ascii') + b'\n',
           'KauravaNative.module': ('UIName = ' + b.TITLE + '\nDllName = DXP3Mod\nModVersion = 0.21.3\n').encode(),
           'Mod/Movies/k5_intro.webm': intro,
           'Mod/Movies/k5_standard.webm': epilogue,
           'Mod/Data/'+b.LIVING_RSH: b'Relic Chunky material',
           'Mod/Data/scar/K5Coop19.scar': b'passive',
           'Mod/Data/scar/winconditions/K5Brood.scar': b'brood',
           'Mod/Data/scenarios/sp/kaurava.map': b'map'}
    maps = ('art/ui/swf/metamap.gfx', 'art/ui/swf/metamap_mainmenu.gfx')
    for rel in (b.MENU, b.REINFORCE, b.AUTORESOLVE, *maps, *b.NPC, *b.LIVING_ART,
                'art/ui/screens/gameloadscreen.screen', 'art/ui/swf/loadingscreen.gfx', *b.CAMPAIGN_PAGES):
        raw['Mod/Data/' + rel] = rel.encode()
    rows = []
    folder.mkdir()
    pack = folder / b.PACK
    with zipfile.ZipFile(pack, 'x') as out:
        for name, value in raw.items():
            rel = name.removeprefix('Mod/Data/')
            record = dict(file=name)
            block = value
            if rel in b.LIVING_ART or rel in b.CAMPAIGN_PAGES:
                donor = b.SPECIAL[rel][1].encode()
                record['input'] = [*b.SPECIAL[rel], b.digest(donor)]
                value = donor + b' NEW '+value
                block = make_payload.delta(donor, value)
            elif rel in b.SPECIAL:
                record['input'] = [*b.SPECIAL[rel], b.digest(value)]
            elif rel in maps:
                record['input'] = ['DXP3', rel, b.digest(value)]
            record.update(size=len(value),item=b.digest(block),sha=b.digest(value))
            # Different source models can share a byte-identical delta. Store
            # each block once, just as make_payload does in the full package.
            if record['item'] not in out.NameToInfo:
                out.writestr(record['item'], block)
            rows.append(record)
    meta = dict(files=rows, version=c.VERSION, name=b.MOD, format=1,
                payload=c.digest(pack), bytes=pack.stat().st_size)
    put(folder / 'build.json', json.dumps(meta).encode('ascii'))
    return meta


class FakeArchive:
    def __init__(self, resources):
        self.toc = {key.replace('/', '\\'): path.read_bytes() for key, path in resources.items()}
        for name in c.MODULES:
            self.toc[name + '.pyc'] = importlib.util.MAGIC_NUMBER
        self.toc.update({'setup_app': b'x', '_tcl_data/init.tcl': b'tcl', '_tk_data/tk.tcl': b'tk'})

    def extract(self, name):
        return self.toc[name]


class Candidate(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        job = stack.enter_context(c.work.session('test-candidate19'))
        parent = c.work.initialize(job / 'sandbox')
        self.parent = parent
        stack.enter_context(patch.dict(os.environ, K5_WORK_ROOT=str(parent)))
        self.tmp = stack.enter_context(c.work.session('qualification', base=parent))
        self.payload = self.tmp / 'release'
        self.index = sample(self.payload)
        self.output = self.tmp / 'result'
        self.assets = self.tmp / 'assets'
        put(self.assets / 'setup.ico', b'icon')
        put(self.assets / 'setup_core.py', b'never import this file')
        self.repo = self.tmp / 'repo'
        for name in c.PICTURES:
            put(self.repo / 'docs/images' / name, b'preview')
        stack.enter_context(patch.object(c, 'REPO', self.repo))
        self.resources = c.resources(self.payload, self.assets)
        self.calls = []
        stack.enter_context(patch.object(c.child19, 'run', side_effect=self.child))

    def child(self, tmp, args, *, cwd, check, env):
        self.calls.append(args)
        self.assertTrue(check)
        self.assertEqual(tmp, self.parent / 'temp' / c.JOB / 'files')
        self.assertEqual(cwd, tmp)
        for key in c.work.TEMP_VARS:
            self.assertEqual(Path(env[key]), tmp)
        self.assertTrue(Path(env['PYINSTALLER_CONFIG_DIR']).is_relative_to(tmp))
        self.assertEqual(args[:3], [sys.executable, '-B', '-I'])
        if args[3] == '-m':
            self.assertEqual(args[4], 'PyInstaller')
            self.assertEqual(Path(args[-1]), c.HERE / 'setup_app.py')
            self.assertNotIn(str(self.assets / 'setup_core.py'), args)
            self.assertIn('--debug=noarchive', args)
            for name in ('rotation19', 'disabled19', 'jobs19'):
                self.assertIn(name, args)
            for key, path in self.resources.items():
                self.assertIn(str(path) + ':' + str(Path(key).parent), args)
            put(tmp / 'dist' / c.ENTRIES[0], b'fake setup')
        else:
            self.assertEqual(args[3], '-c')
            self.assertEqual(Path(args[-3]), tmp / 'dist' / c.ENTRIES[0])
            c.check_archive(FakeArchive(self.resources), self.resources)

    def build(self):
        return c.build(self.payload, self.assets, self.output)

    def cleared(self):
        self.assertFalse((self.parent / 'temp' / c.JOB).exists())
        self.assertEqual(Path(os.environ['TEMP']), self.tmp)

    def test_roundtrip_and_existing_output(self):
        path = self.build()
        self.assertEqual(set(self.output.iterdir()), {path, self.output / (c.NAME + '.sha256')})
        receipt = (self.output / (c.NAME + '.sha256')).read_text('ascii')
        self.assertEqual(receipt, sha256(path.read_bytes()).hexdigest() + '  ' + c.NAME + '\n')
        with zipfile.ZipFile(path) as z:
            self.assertEqual(z.namelist(), list(c.ENTRIES))
            self.assertEqual(z.read(c.bundle.PACK), (self.payload / c.bundle.PACK).read_bytes())
            text = z.read('START.html').decode('utf-8-sig')
            self.assertEqual(text.count('data:image/jpeg;base64,'), 2)
            self.assertNotIn('../../docs/', text)
            for guide in (text,z.read('READ-ME.txt').decode('utf-8-sig')):
                for phrase in ('0.21.3-preview.1','0.21.2','0.21.0','0.20.5','0.20.4','0.20.0','0.19.7','0.19.6','0.19.5','0.19.4','0.19.3','0.19.2','0.19.1','0.19.0','0.18.8',
                               'Во вступлении','красное тело и чёрный панцирь',
                               '10 построек','Тиран','эпилог','«Далее»','before-0.21.3-from-0.19.7-'):
                    self.assertIn(phrase,guide)
                self.assertNotIn('В игре проверены', guide)
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(len(self.calls), 2)
        self.cleared()

    def test_ownership(self):
        for out in (self.parent / 'current', self.payload, self.tmp / 'extra/child'):
            with self.assertRaises(ValueError):
                c.build(self.payload, self.assets, out)
        with patch.dict(os.environ, TEMP=str(self.tmp.parent)):
            with self.assertRaises(ValueError):
                self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_missing_campaign_screen(self):
        manifest = self.payload / 'build.json'
        for path in (c.bundle.REINFORCE, c.bundle.AUTORESOLVE,
                     'art/ui/swf/metamap.gfx', 'art/ui/swf/metamap_mainmenu.gfx', 'scar/K5Coop19.scar',
                     'art/ui/screens/gameloadscreen.screen', 'art/ui/swf/loadingscreen.gfx', *c.bundle.CAMPAIGN_PAGES):
            with self.subTest(path=path):
                rows = [r for r in self.index['files'] if r['file'] != 'Mod/Data/' + path]
                manifest.write_text(json.dumps({**self.index, 'files': rows}), 'ascii')
                with self.assertRaisesRegex(ValueError, 'Missing (DXP3 campaign screen|DXP2 loading widget|passive campaign module)'):
                    self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_epilogue_and_history_must_use_retail_layouts(self):
        manifest = self.payload / 'build.json'
        expected = ('art/ui/screens/metamapcampaignnugget.screen', 'art/ui/swf/campaignnugget.gfx',
                    'art/ui/screens/metamapmaphistory.screen', 'art/ui/swf/history.gfx')
        self.assertCountEqual(expected, c.bundle.CAMPAIGN_PAGES)
        for path in expected:
            name = 'Mod/Data/' + path
            row = next(r for r in self.index['files'] if r['file'] == name)
            source = row['input'][2]
            for donor in (None, ['DXP2', path, source], ['DXP3', c.bundle.REINFORCE, source],
                          ['DXP3', path, row['sha']]):
                with self.subTest(path=path, donor=donor), patch.dict(row):
                    if donor is None:
                        del row['input']
                    else:
                        row['input'] = donor
                    manifest.write_text(json.dumps(self.index), 'ascii')
                    with self.assertRaises(ValueError):
                        self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_movie_containers(self):
        # A valid checksum and a .webm filename cannot turn plain text into a video.
        for role in ('intro', 'epilogue'):
            with self.subTest(role=role):
                self.payload = self.tmp / ('bad-' + role)
                sample(self.payload, **{role: b'plain text'})
                with self.assertRaisesRegex(ValueError, f'Invalid Tyranid {role} container'):
                    self.build()
        self.payload = self.tmp / 'duplicate-movies'
        sample(self.payload, intro=b'\x1aE\xdf\xa3epilogue')
        with self.assertRaisesRegex(ValueError, 'Duplicate Tyranid movies'):
            self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_missing_or_old_movies(self):
        manifest = self.payload / 'build.json'
        old = {
            ('intro', 'k5_intro.webm'): ('9d759f031a881d93e4b23e94c273ccb86b4f244bafefa5d8a4e4e0bcd2593b06',),
            ('epilogue', 'k5_standard.webm'): (
                '39e1f5cb661f5bf91fdc727be3e5df074712cf038e5a9cd1b2db24d6a3815e19',
                '86e855667a16f95437a71e4822a0ebd149bb6217d43b649b063072aebf5e1540'),
        }
        for (role, name), hashes in old.items():
            movie = next(r for r in self.index['files'] if r['file'] == 'Mod/Movies/' + name)
            others = [r for r in self.index['files'] if r is not movie]
            for digest in (None, *hashes):
                with self.subTest(role=role, digest=digest):
                    extra = [{**movie, 'sha': digest, 'item': digest}] if digest else []
                    manifest.write_text(json.dumps({**self.index, 'files': others + extra}), 'ascii')
                    with self.assertRaisesRegex(ValueError, f'Missing or obsolete Tyranid {role}'):
                        self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_require_buildings_scenery_and_material(self):
        manifest = self.payload / 'build.json'
        self.assertEqual(len(c.bundle.LIVING_ART),20)
        self.assertEqual(len(set(c.bundle.LIVING_ART.values())),10)
        for path in (*c.bundle.LIVING_ART, c.bundle.LIVING_RSH):
            with self.subTest(path=path):
                rows = [r for r in self.index['files'] if r['file'] != 'Mod/Data/'+path]
                manifest.write_text(json.dumps({**self.index,'files':rows}), 'ascii')
                with self.assertRaisesRegex(ValueError,'Missing living structure'):
                    self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_refuse_wrong_building_donor_or_raw_model(self):
        name = 'Mod/Data/'+c.bundle.STRUCTURES+'hq.whm'
        hq = next(row for row in self.index['files'] if row['file']==name)
        good = hq['input']
        for value in (None, ['T',*good[1:]], ['A',good[1].replace('hq.','elitehive.'),good[2]],
                      ['A',good[1],'0'*64]):
            with self.subTest(value=value):
                if value:
                    hq['input'] = value
                else:
                    hq.pop('input')
                (self.payload/'build.json').write_text(json.dumps(self.index),'ascii')
                with self.assertRaises(ValueError):
                    self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_published_index_and_migration_fingerprints(self):
        # The real channel tests authenticate this file with the public key.
        # Here we can check its format and migration data in the build venv.
        data = json.loads((c.HERE.parent/'updates/preview.json').read_bytes())['release']
        index = data['index']
        with patch.object(c.bundle,'VERSION',index['version']):
            rows = c.bundle.validate_index(index)
        sources = dict(data['sources'])
        digest = c.legacy16.fingerprint((r['file'].lower(),r['size'],r['sha']) for r in rows)
        sources[data['marker']] = [index['version'],data['index_sha'],digest]
        # Local candidates also need migration fingerprints between releases.
        for marker in ('0.19.0 preview','0.18.8 preview'):
            self.assertEqual(tuple(sources[marker]), c.legacy16.SOURCES[marker])
        seen=set(sources['0.19.0 preview'][1:])
        for marker in ('0.19.1', '0.19.2', '0.19.3', '0.19.4', '0.19.5', '0.19.6', '0.19.7'):
            version,index_hash,tree_hash=c.legacy16.SOURCES[marker+' preview']
            self.assertEqual(version,marker+'-preview.1')
            for digest in (index_hash,tree_hash):
                self.assertRegex(digest,r'^[0-9a-f]{64}$')
                self.assertNotIn(digest,seen)
                seen.add(digest)

    def test_bad_payload_and_header(self):
        manifest = self.payload / 'build.json'
        manifest.write_text(json.dumps({**self.index, 'version': '0.18.8-preview.1'}), 'ascii')
        with self.assertRaises(ValueError):
            self.build()
        pack = self.payload / c.bundle.PACK
        with warnings.catch_warnings(), zipfile.ZipFile(pack, 'a') as z:
            warnings.simplefilter('ignore', UserWarning)
            z.writestr(z.namelist()[0], b'duplicate')
        self.index.update(bytes=pack.stat().st_size, payload=c.digest(pack))
        manifest.write_text(json.dumps(self.index), 'ascii')
        with self.assertRaisesRegex(ValueError, 'duplicate data'):
            self.build()
        self.assertFalse(self.calls)
        self.cleared()

    def test_archive_members(self):
        for name in ['config\\FreeUI.module', 'jobs19.pyc', 'disabled19.pyc', 'rotation19.pyc',
                     'setup_app', 'build.json', '_tk_data/tk.tcl']:
            archive = FakeArchive(self.resources)
            del archive.toc[name]
            with self.subTest(name=name), self.assertRaises(ValueError):
                c.check_archive(archive, self.resources)
        for name in ('build.json', 'setup_core.pyc', 'child19.pyc'):
            archive = FakeArchive(self.resources)
            archive.toc[name] = b'stale'
            with self.subTest(name=name), self.assertRaises(ValueError):
                c.check_archive(archive, self.resources)

    def test_windows_64_gui(self):
        dos = b'MZ' + bytes(58) + (64).to_bytes(4, 'little')
        pe = b'PE\x00\x00\x64\x86' + bytes(18) + b'\x0b\x02' + bytes(66) + b'\x02\x00'
        sample_exe = put(self.tmp / 'header.bin', dos + pe)
        c.check_windows_x64(sample_exe)
        for damaged in (pe[:5], pe[:-2] + b'\x03\x00', pe[:4] + b'\x4c\x01' + pe[6:]):
            sample_exe.write_bytes(dos + damaged)
            with self.assertRaises(ValueError):
                c.check_windows_x64(sample_exe)

    def test_duplicate_and_content_change(self):
        members = [self.assets / 'setup.ico'] * len(c.ENTRIES)
        archive = self.tmp / c.NAME
        c.write_zip(archive, members)
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            c.verify_zip(archive, [(4, '0' * 64)] * len(members))
        with warnings.catch_warnings(), zipfile.ZipFile(archive, 'a') as z:
            warnings.simplefilter('ignore', UserWarning)
            z.writestr(c.bundle.PACK, b'duplicate')
        with self.assertRaisesRegex(ValueError, 'duplicate ZIP'):
            c.verify_zip(archive, [])

    def test_cancel_failure_retry(self):
        for exc in (KeyboardInterrupt, RuntimeError):
            with patch.object(c, 'verify_zip', side_effect=exc), self.assertRaises(exc):
                self.build()
            self.assertFalse(self.output.exists())
            self.cleared()
        self.assertTrue(self.build().exists())
        self.cleared()

    def test_index_changed_while_freezing(self):
        def changed(*args):
            (self.payload / 'build.json').write_bytes(b'changed')
        with patch.object(c, 'freeze', side_effect=changed), self.assertRaisesRegex(ValueError, 'changed'):
            self.build()
        self.assertFalse(self.output.exists())
        self.cleared()


if __name__ == '__main__':
    unittest.main()
