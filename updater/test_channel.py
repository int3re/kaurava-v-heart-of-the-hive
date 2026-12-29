"""Offline checks with the signed repository channel and disposable profiles."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import io
import json
import os

import channel as c

RAW = (c.ROOT / 'updates/preview.json').read_bytes()
DATA = c.authenticate(RAW)


class Tests(unittest.TestCase):
    def test_minimum_supported_release(self):
        self.assertEqual(c.FLOOR, DATA['index']['version'])
        self.assertGreaterEqual(c.version(c.bundle.VERSION), c.version(c.FLOOR))
        with self.assertRaises(ValueError):
            c.authenticate(RAW, floor="9999.99.99-preview.1")

    def test_player_downloads(self):
        # A stale byte count or old release link makes a correct download
        # look corrupt. Compare the instructions against the signed feed.
        url = c.url(DATA['index']['version'])
        guide = (c.ROOT / 'docs' / 'TEST.md').read_text('utf-8-sig')
        for doc in (guide, (c.ROOT / 'README.md').read_text('utf-8-sig')):
            self.assertIn(']('+url+')',doc)
            self.assertIn(']('+url+'.sha256)',doc)
        self.assertIn(format(DATA['size'], ',').replace(',', ' ')+' байт',guide)
        self.assertIn(DATA['sha256'].upper(),guide.upper())

    def test_signature(self):
        for field in ('size', 'notes', 'sha256', 'sources','marker','index'):
            with self.subTest(field=field):
                obj = json.loads(RAW)
                obj['release'][field] = None
                with self.assertRaisesRegex(ValueError, 'Подпись'):
                    c.authenticate(json.dumps(obj).encode())

    def test_state(self):
        self.assertEqual('new', c.state(DATA,''))
        self.assertEqual('current', c.state(DATA, DATA['marker']))
        self.assertEqual('unknown', c.state(DATA, '9.0.0 preview'))
        self.assertEqual('unknown', c.state(DATA, '?'))
        for marker in DATA['sources']:
            self.assertEqual('update', c.state(DATA, marker))

    def test_version(self):
        self.assertLess(c.version('0.9.9 preview'), c.version('0.18.1-preview.1'))
        self.assertRaises(ValueError, c.version, '../main')
        self.assertRaises(ValueError, c.authenticate, RAW, '9.0.0 preview')

    def test_block_busy(self):
        with tempfile.TemporaryDirectory() as td:
            def blocked():
                raise RuntimeError('busy')
            with patch.object(c.api, 'valid', return_value=True), self.assertRaisesRegex(RuntimeError,'busy'):
                c.run(DATA,'install',None,Path(td),'',print,stop=blocked,get=lambda url:self.fail(url))
            self.assertFalse(any(Path(td).iterdir()))

    def test_incomplete(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, 'контрольная сумма'):
                c.fetch(DATA,Path(td),lambda *a:None,lambda url:io.BytesIO(b'incomplete'))
            self.assertFalse((Path(td)/c.bundle.PACK).exists())

    def test_edited_or_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)/'Mods'/c.bundle.MOD
            folder.mkdir(parents=True)
            marker = folder/'k5-build.txt'
            marker.write_text('0.17.0 preview')
            (folder/'custom.txt').write_text('keep')
            with patch.object(c.api,'valid',return_value=True):
                for value in ('0.17.0 preview','?'):
                    marker.write_text(value)
                    with self.assertRaises(ValueError):
                        c.run(DATA,'install',None,Path(td),value,lambda *a:None,stop=lambda:None,
                              get=lambda url:self.fail(url))
                    self.assertEqual('keep',(folder/'custom.txt').read_text())
                    self.assertEqual(value,marker.read_text())

    def test_context_restored(self):
        saved = c.legacy16.SOURCES
        with self.assertRaises(RuntimeError):
            with c.target(DATA):
                self.assertIs(c.legacy16.SOURCES,DATA['sources'])
                raise RuntimeError('abort')
        self.assertIs(c.legacy16.SOURCES,saved)


class LocalRelease(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.feed = self.base / c.LOCAL_FEED
        data = json.loads(RAW)['release']
        major, minor, p, _ = c.version(data['index']['version'])
        v = f'{major}.{minor}.{p+1}'
        data['marker'] = v+' preview'
        data['index']['version'] = v+'-preview.1'
        data['index']['bytes'], data['size'] = 27, 128
        self.zip = self.base / c.archive(data['index']['version'])
        key = Ed25519PrivateKey.generate()
        patched = patch.object(c, 'KEY', key.public_key())
        patched.start()
        self.addCleanup(patched.stop)
        self.raw = c.canonical(dict(release=data, signature=key.sign(c.canonical(data)).hex()))
        self.data = data

    def test_signed_newer_pair(self):
        previous = c.bundle.VERSION, c.api.VERSION, c.bundle.BUILD_MARKERS, c.legacy16.SOURCES
        self.assertEqual((DATA, False), c.offline_release(DATA, self.base))
        self.zip.write_bytes(bytes(128))
        self.assertEqual((DATA, False), c.offline_release(DATA, self.base))
        self.feed.write_bytes(self.raw)
        found, available = c.offline_release(DATA, self.base)
        self.assertTrue(available)
        self.assertEqual(found, self.data)
        self.assertIs(c.prefer(found, DATA), found)
        self.assertIs(c.prefer(DATA, found), found)
        self.assertEqual(previous, (c.bundle.VERSION, c.api.VERSION,
                                    c.bundle.BUILD_MARKERS, c.legacy16.SOURCES))
        # Same size is insufficient. Verify the archive before unpacking.
        empty = self.base / 'check'
        empty.mkdir()
        with self.assertRaisesRegex(ValueError, 'контрольная сумма'):
            c.fetch(found, empty, lambda *a: None, lambda url: self.zip.open('rb'), local=True)
        self.assertFalse((empty / c.bundle.PACK).exists())

    def test_incomplete_or_link(self):
        self.feed.write_bytes(self.raw)
        self.assertRaisesRegex(ValueError, 'не хватает', c.offline_release, DATA, self.base)
        self.zip.write_bytes(bytes(1))
        self.assertRaisesRegex(ValueError, 'размер', c.offline_release, DATA, self.base)
        for path in (self.feed, self.zip):
            with patch.object(c.api.deps16, '_linked', side_effect=lambda p: p == path):
                self.assertRaisesRegex(ValueError, 'обычный файл', c.offline_release, DATA, self.base)

    def test_bad_descriptor(self):
        changed = json.loads(self.raw)
        changed['release']['title'] += '!'
        for raw in (c.canonical(changed), b'', b'['*12, b' '*(c.LIMIT+1)):
            self.feed.write_bytes(raw)
            self.assertRaises(ValueError, c.offline_release, DATA, self.base)

    def test_conflicting_build(self):
        self.assertRaisesRegex(ValueError, 'разные', c.prefer, DATA, dict(DATA,sha256='0'*64))


if __name__ == '__main__':
    unittest.main()
