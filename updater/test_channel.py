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


if __name__ == '__main__':
    unittest.main()
