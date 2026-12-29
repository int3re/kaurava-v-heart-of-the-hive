"""Tiny tests with a Python stand-in for Blender. No installed artwork required."""
from pathlib import Path
from contextlib import redirect_stderr
from io import StringIO
import os
import subprocess
import sys
import unittest
from unittest import mock

import render_assets19 as render
import workspace19 as work

TOOL = r"""
import os, sys, struct, zlib
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import render_assets19 as render
src=Path(sys.argv[2])
mode=sys.argv[3]
kind='colony' if src.name=='colony15.py' else 'garrison'
if mode=='wrong-scope':
    os.environ['K5_RENDER_SCOPE']='0'*64
scene, models, out=render.context(kind,src)
assert scene==src.parent and out.parent==Path.cwd()
assert all(Path(os.environ[k]).parent==out.parent for k in ('BLENDER_USER_CONFIG','CUDA_CACHE_PATH',
                                                           'APPDATA','LOCALAPPDATA','USERPROFILE'))
if mode=='error':
    raise SystemExit(13)
if mode=='skip':
    raise SystemExit(0)
if mode=='unexpected':
    (out/'extra').touch()
def chunk(tag, data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
def test_image(w,h):
    data=b''.join(b'\0'+bytes((k+ord(mode[0]))%256 for k in range(w*3)) for _ in range(h))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
            +chunk(b'IDAT',zlib.compress(data))+chunk(b'IEND',b''))
args=sys.argv[4:]
if kind=='colony':
    w=int(args[args.index('--width')+1])
    h=int(args[args.index('--height')+1])
    names=args[args.index('--view')+1:args.index('--width')]
else:
    w=h=272
    names=args[1:]
for name in names:
    image=test_image(w,h)
    if mode=='trailing':
        image+=b'bad'
    (out/(name+'.png')).write_bytes(image[:31] if mode=='bad' else image)
"""


class Stills(unittest.TestCase):
    def setUp(self):
        top = self.enterContext(work.session('render-check'))
        self.root = work.initialize(top / 'isolated')
        self.inputs = top / 'source'
        self.inputs.mkdir()
        for filename in render.SCENES.values():
            (self.inputs / filename).write_bytes(b'test-only')
        self.enterContext(mock.patch.dict(os.environ, K5_WORK_ROOT=str(self.root)))
        self.mode = 'ok'
        def fake(exe, script, options):
            return [sys.executable, '-I', '-B', '-c', TOOL, str(render.HERE), str(script), self.mode, *options]
        self.enterContext(mock.patch.object(render, '_command', fake))

    def run_case(self, *args, kind='colony'):
        opts = [kind, '--scripts', str(self.inputs), '--blender', str(self.inputs / 'colony15.py'),
                '--scene-root', str(self.inputs), '--width', '16', '--height', '9', '--source', 'snapshot']
        try:
            return render.render(render.parse([*opts, *args]))
        finally:
            self.assertFalse((self.root / 'temp' / render.JOB).exists())
            self.assertTrue(all(f.read_bytes() == b'test-only' for f in self.inputs.iterdir()))

    def test_partial_refresh_and_garrison(self):
        self.assertIsNone(self.run_case('--check-only'))
        self.assertFalse((self.root / 'renders').exists())
        slot = self.run_case()
        original = (slot / 'nest.png').read_bytes()
        other = (slot / 'colony.png').read_bytes()
        self.mode = 'redraw'
        self.assertEqual(self.run_case('--view', 'nest'), slot)
        self.assertNotEqual((slot / 'nest.png').read_bytes(), original)
        self.assertEqual((slot / 'colony.png').read_bytes(), other)
        second = self.run_case('--angles', '--plates', '5', kind='garrison')
        self.assertEqual(set((self.root / 'renders').iterdir()), {slot, second})
        self.assertTrue((second / '5.png').is_file())

    def test_bad_output_and_busy_asset_keep_prior(self):
        slot = self.run_case()
        previous = render._verify(slot, slot.name)
        for self.mode in ('skip', 'bad', 'trailing', 'unexpected', 'error', 'wrong-scope'):
            with redirect_stderr(StringIO()), self.assertRaises((ValueError, subprocess.CalledProcessError)):
                self.run_case()
            self.assertEqual(render._verify(slot, slot.name), previous)
        self.mode = 'ok'
        if os.name == 'nt':
            with (slot / 'colony.png').open('rb'), self.assertRaises(OSError):
                self.run_case()
        (slot / 'artist.png').write_bytes(b'unknown')
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertEqual((slot / 'artist.png').read_bytes(), b'unknown')
        (slot / 'artist.png').unlink()
        (slot / 'nest.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertEqual((slot / 'nest.png').read_bytes(), b'changed')

    def test_recover_both_publication_steps(self):
        slot = self.run_case()
        replacing = slot.parent / ('.replacing-' + slot.name)
        slot.rename(replacing)
        self.mode = 'skip'
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertTrue(slot.exists())
        self.assertFalse(replacing.exists())
        original = render._settle
        def fail_after_rename(tmp, parent, key):
            if key == slot.name and replacing.exists() and slot.exists():
                raise InterruptedError('Injected after rename')
            original(tmp, parent, key)
        self.mode = 'redraw'
        with mock.patch.object(render, '_settle', fail_after_rename), self.assertRaises(InterruptedError):
            self.run_case()
        self.assertTrue(replacing.exists() and slot.exists())
        self.mode = 'skip'
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertEqual(list(slot.parent.iterdir()), [slot])
        render._verify(slot, slot.name)

    def test_direct_or_unowned_session_rejected(self):
        with self.assertRaises(ValueError):
            render.context('colony', self.inputs / 'colony15.py')
        with self.assertRaises(ValueError):
            self.run_case('--angles', '--plates', '21', kind='garrison')

    def test_build_lock_covers_only_build_inputs(self):
        with work._lock(self.root, 'build'):
            with self.assertRaises(work.Busy):
                self.run_case('--source', 'build')
            self.assertIsNone(self.run_case('--check-only', '--view', 'nest'))


if __name__ == '__main__':
    unittest.main()
