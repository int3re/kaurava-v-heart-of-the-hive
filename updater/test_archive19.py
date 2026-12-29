"""Offline launch-package checks. No GUI, game, profile, network or signing key."""
from contextlib import contextmanager, ExitStack
import importlib.util
import json
import marshal
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from updater import build as app


def sample():
    """Small in-memory stand-in for the packaging lifecycle tests as well."""
    data = {name.replace('/','\\'):path.read_bytes() for name,path in app.RESOURCES.items()}
    data.update({name+'.pyc': app._PYC+app._compiled(path,True) for name,path in app.MODULES.items()})
    data['dashboard'] = app._compiled(app.HERE/'dashboard.py',False)
    data['preview.json'] = app.PREVIEW.read_bytes()
    data['PYZ.pyz'] = b'PYZ\0'+importlib.util.MAGIC_NUMBER+(17).to_bytes(4,'big')+bytes(5)+marshal.dumps([])
    return data


@contextmanager
def reader(data):
    kinds = {'PYZ.pyz':'z','dashboard':'s'}
    toc = {name:(0,len(raw),len(raw),0,kinds.get(name,'b')) for name,raw in data.items()}
    archive = SimpleNamespace(toc=toc,extract=data.__getitem__)
    fake = SimpleNamespace(CArchiveReader=lambda exe:archive)
    # Restore only this reader. A full sys.modules snapshot can discard a
    # lazily loaded public verifier while a native exception type stays live.
    key = 'PyInstaller.archive.readers'
    previous = sys.modules.get(key)
    sys.modules[key] = fake
    try:
        yield archive
    finally:
        if previous is None:
            del sys.modules[key]
        else:
            sys.modules[key] = previous


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.lab = stack.enter_context(app.workspace19.session('test-archive19'))
        stack.enter_context(patch.dict(os.environ,{k:str(self.lab) for k in
                                  ('TEMP','TMP','TMPDIR','PYINSTALLER_CONFIG_DIR')}))
        self.data = sample()
        self.file = self.lab/'mini.pkg'

    def test_pyinstaller_format(self):
        # Exercise the actual archive reader and writers on a tiny package.
        # No bootloader or GUI dependencies are collected, imported or run.
        from PyInstaller.archive.writers import CArchiveWriter, ZlibArchiveWriter
        from PyInstaller.building.utils import compile_pymodule
        pyz = self.lab/'PYZ.pyz'
        ZlibArchiveWriter(str(pyz),[],{})
        for cached in (True,False):
            entries = [('dashboard',str(app.HERE/'dashboard.py'),True,'s'),
                       ('PYZ.pyz',str(pyz),False,'z'),('preview.json',str(app.PREVIEW),True,'b')]
            entries.extend((name,str(path),True,'b') for name,path in app.RESOURCES.items())
            for name,path in app.MODULES.items():
                cache = {name:compile(path.read_bytes(),str(path),'exec')} if cached else None
                source = compile_pymodule(name,str(path),str(self.lab/'obj'),0,code_cache=cache)
                entries.append((name+'.pyc',source,True,'b'))
            CArchiveWriter(str(self.file),entries,'python3.dll')
            app.check_archive(self.file)
            self.assertLess(self.file.stat().st_size,1_000_000)

    def test_previous_delivery_and_external_manual_update(self):
        self.assertTrue({'rotation19','jobs19','disabled19','launcher','audit_models182',
                         'campaign_build18','model_view','compat19'} <= set(app.MODULES))
        local = self.lab/'K5-Preview.json'
        local.write_bytes(b'external manual file')
        with reader(self.data):
            app.check_archive(self.file)
        old = self.data.copy()
        for name in ('rotation19','jobs19','disabled19'):
            del old[name+'.pyc']
        # An older signed list can be formatted differently. The existing
        # program and an adjacent manual channel file are never rewritten.
        old['preview.json'] += b'\n'
        with reader(old):
            app.check_archive(self.file,current=False)
            with self.assertRaisesRegex(ValueError,'preview.json'):
                app.check_archive(self.file)
        self.assertEqual(local.read_bytes(),b'external manual file')

    def test_signature_checked_even_if_source_matches(self):
        signed = json.loads(self.data['preview.json'])
        signed['release']['sha256'] = '0'*64
        value = json.dumps(signed).encode()
        source = self.lab/'preview.json'
        source.write_bytes(value)
        with patch.object(app,'PREVIEW',source), reader({**self.data,'preview.json':value}):
            for fresh in (True,False):
                with self.assertRaises(ValueError):
                    app.check_archive(self.file,current=fresh)

    def test_stale_bytecode_resources_and_entry(self):
        for entry in ['dashboard',*sorted(app._CLIENT),'config\\FreeUI.module','manifest.txt','PYZ.pyz']:
            with self.subTest(entry=entry):
                data = self.data.copy()
                old = data.pop(entry)
                with reader(data),self.assertRaises(ValueError):
                    app.check_archive(self.file)
                data[entry] = old[:-1]+bytes([old[-1]^1])
                with reader(data),self.assertRaises(ValueError):
                    app.check_archive(self.file)
        with reader(self.data) as archive:
            archive.toc['preview.json'] = (0,1,2_000_001,0,'b')
            with self.assertRaisesRegex(ValueError,'type or size'):
                app.check_archive(self.file)

    def test_runtime_families_and_shared_bytecode(self):
        names = ('python313.dll', 'python314t.dll', 'VCRUNTIME140_1.dll', 'MSVCP140_ATOMIC_WAIT.dll',
                 'api-ms-win-core-console-l1-2-0.dll', 'ucrtbase.dll', 'libcrypto-3-x64.dll',
                 '_ctypes.pyd', '_cffi_backend.cp314-win_amd64.pyd', 'PySide6/Qt6Core.dll',
                 'PySide6/plugins/platforms/qwindows.dll', 'PySide6/QtGui.pyd',
                 'cryptography/hazmat/bindings/_rust.pyd','shiboken6/shiboken6.abi3.dll')
        dependencies = {name:b'test' for name in names}
        code = app._PYC+marshal.dumps(compile('pass','json/__init__.py','exec'))
        data = {**self.data, **dependencies, 'json\\__init__.pyc':code}
        with reader(data):
            app.check_archive(self.file)
        for corrupt in (code[:4], b'bad!'+code[4:], code[:16]+b'\0'+code[17:]):
            data['json\\__init__.pyc'] = corrupt
            with reader(data),self.assertRaisesRegex(ValueError,'Invalid launcher bytecode'):
                app.check_archive(self.file)

    def test_private_artifacts_and_ambiguous_names(self):
        for entry in ('keytool.pyc','private/Feed.Key.DPAPI','KEYTOOL','publish_launcher.pyc',
                      'setup_gui.pyc','workspace19.pyc','child19.pyc','test_channel.pyc',
                      'checks.exe','K5Session.lib','K5Bridge.dll','probe.pyd','diagnostics/report.json',
                      'launcher.json','python3-probe.dll','PySide6/probe.dll','vcruntime-lab.dll',
                      'shiboken6/K5Debug.dll','cryptography/tools.pyd',
                      'K5-Preview.json','build.json','checks.log','other/preview.json',
                      'PREVIEW.JSON','config/FreeUI.module','..\\shadow','D:/invalid'):
            with self.subTest(entry=entry), reader({**self.data,entry:b'x'}),self.assertRaises(ValueError):
                app.check_archive(self.file)


if __name__ == '__main__':
    unittest.main(verbosity=2)
