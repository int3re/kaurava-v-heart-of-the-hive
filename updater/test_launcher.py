"""Offline checks for app upgrades. All writes are in disposable folders."""
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import launcher as app
import channel as c

TEST_KEY = Ed25519PrivateKey.generate()
BODY = b'MZ' + b'offline data' * 100
NEXT = str(app.number(app.VERSION)[0]+1) + '.0'


def signed(**changes):
    data = dict(app.IDENTITY, version=NEXT, size=len(BODY), sha256=hashlib.sha256(BODY).hexdigest())
    data.update(changes)
    sig = TEST_KEY.sign(app.DOMAIN + c.canonical(data))
    return json.dumps(dict(release=data, signature=sig.hex())).encode()


class Feed(unittest.TestCase):
    def test_numeric(self):
        self.assertLess(app.number('1.9'),app.number('1.10'))
        self.assertLess(app.number('1.10'),app.number('1.10.1'))
        self.assertLess(app.number('1.10.1'),app.number('2.0'))
        for invalid in ('','1','01.1','1.10.0','1.10/1','2.3-preview','1.1 ',None,'1.2.99999'):
            self.assertRaises(ValueError, app.number, invalid)

    def test_published(self):
        current = app.authenticate((c.ROOT / 'updates/launcher.json').read_bytes())
        self.assertEqual(current.version,app.VERSION)
        self.assertFalse(current.newer)
        for doc in ('README.md','docs/TEST.md','updater/README.md'):
            self.assertIn(']('+current.url+')',(c.ROOT/doc).read_text('utf-8-sig'))
        self.assertIn(current.sha256, (c.ROOT/'docs/TEST.md').read_text('utf-8-sig').lower())

    def test_wrong_signature(self):
        self.assertRaises(ValueError,app.authenticate,signed())
        self.assertRaises(ValueError,app.authenticate,(c.ROOT/'updates/preview.json').read_bytes())
        with patch.object(c,'KEY',TEST_KEY.public_key()):
            raw=json.loads(signed())
            raw['release']['version']='9.1'
            self.assertRaises(ValueError,app.authenticate,json.dumps(raw).encode())
            raw['signature']=TEST_KEY.sign(c.canonical(raw['release'])).hex()
            self.assertRaises(ValueError,app.authenticate,json.dumps(raw).encode())

    def test_schema(self):
        with patch.object(c,'KEY',TEST_KEY.public_key()):
            for bad in (dict(version='../latest'),dict(size=0),dict(size=app.MAX_EXE+1),dict(size=True),
                        dict(schema=True),dict(sha256='x'*64),dict(kind='campaign'),dict(channel='other'),
                        dict(url='invalid'),dict(platform='linux')):
                with self.subTest(bad=bad):
                    self.assertRaises(ValueError,app.authenticate,signed(**bad))

    def test_download_limit(self):
        for bad in (b'',b'{}',b' '*5000,b'['*3000):
            self.assertRaises(ValueError,app.authenticate,bad)


@unittest.skipUnless(os.name=='nt','Windows launcher')
class Update(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/'Лаунчер (2).exe'
        self.path.write_bytes(b'old executable')
        self.original=self.path.read_bytes()
        self.events=[]
        self.key=patch.object(c,'KEY',TEST_KEY.public_key())
        self.key.start()
        self.addCleanup(self.key.stop)

    def apply(self,raw=None,download=BODY,launch=None,stop=None):
        def receive(url):
            self.events.append(url)
            return io.BytesIO(download)

        def start(path,release):
            self.assertEqual(path,self.path)
            self.assertEqual(path.read_bytes(),BODY)
            self.events.append('launch')

        return app._install(raw or signed(),self.path,lambda *a:None,
                            stop or (lambda:self.events.append('closed')),receive,launch or start)

    def intact(self):
        self.assertEqual(self.original,self.path.read_bytes())
        self.assertFalse(list(self.path.parent.glob('K5-Update-*')))
        self.assertNotIn('launch',self.events)

    def test_success_and_backup(self):
        b=self.apply()
        self.assertEqual(b.read_bytes(),self.original)
        self.assertEqual(self.events,['closed',c.WEB+'/releases/download/app-v'+NEXT+'/Kaurava-V.exe','closed','launch'])
        self.assertEqual(self.path.read_bytes(),BODY)

    def test_backup_collision(self):
        other=self.path.with_name(self.path.name+'.v'+app.VERSION+'.bak')
        other.write_bytes(b'personal')
        b=self.apply()
        self.assertNotEqual(b,other)
        self.assertEqual(b.read_bytes(),self.original)
        self.assertEqual(other.read_bytes(),b'personal')

    def advance(self, step, launch=None):
        source, target = '7.' + str(step), '7.' + str(step + 1)
        body = BODY + target.encode()
        raw = signed(version=target, size=len(body), sha256=hashlib.sha256(body).hexdigest())
        with patch.object(app, 'VERSION', source):
            return self.apply(raw, body, launch or (lambda *_: None))

    def test_retains_one_signed_launcher_and_legacy_files(self):
        legacy = self.advance(0)
        older = self.advance(1)
        copy = older.with_name(older.name + '-abcd1234')
        copy.write_bytes(older.read_bytes())
        current = self.advance(2)
        self.assertEqual(self.path.read_bytes(), BODY + b'7.3')
        self.assertEqual(current.read_bytes(), BODY + b'7.2')
        self.assertFalse(older.exists())
        self.assertEqual(legacy.read_bytes(), self.original)
        self.assertEqual(copy.read_bytes(), BODY + b'7.1')
        self.assertEqual(len(list(self.path.parent.glob('*.json'))), 2)

    def test_unsigned_or_edited_current_stops_retirement(self):
        self.advance(0)
        old = self.advance(1)
        receipt, = self.path.parent.glob('*.v7.2.k5-*.json')
        receipt.write_bytes(b'{}')
        current = self.advance(2)
        self.assertTrue(old.exists() and current.exists())
        self.assertEqual(receipt.read_bytes(), b'{}')

    def test_modified_locked_and_linked_copies_are_protected(self):
        self.advance(0)
        protected = self.advance(1)
        with protected.open('rb'):
            self.advance(2)
            self.assertTrue(protected.exists())
            os.link(protected, self.path.parent / 'alias')
        self.advance(3)
        self.assertTrue(protected.exists())
        (self.path.parent / 'alias').unlink()
        stream = Path(str(protected) + ':notes')
        stream.write_bytes(b'keep')
        self.advance(4)
        self.assertEqual(stream.read_bytes(), b'keep')
        stream.unlink()
        stamp = protected.stat()
        protected.write_bytes(b'!' * stamp.st_size)
        os.utime(protected, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.advance(5)
        self.assertEqual(protected.read_bytes(), b'!' * stamp.st_size)

    def test_no_retirement_on_interrupted_activation(self):
        self.advance(0)
        old = self.advance(1)
        def cancel(*args):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.advance(2, cancel)
        self.assertTrue(old.exists())
        self.assertEqual(self.path.read_bytes(), BODY + b'7.2')
        self.assertEqual(len(list(self.path.parent.glob('*.json'))), 2)

    def test_ctrl_c_immediately_after_first_rename(self):
        move = app._move
        def cancel(src, dest):
            move(src, dest)
            if src == self.path:
                raise KeyboardInterrupt
        with patch.object(app, '_move', cancel), self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.intact()

    def test_receipt_io_failure_does_not_reverse_the_update(self):
        with patch.object(app, '_retain_launcher', side_effect=OSError('busy')):
            legacy = self.advance(0)
        self.assertEqual(self.path.read_bytes(), BODY + b'7.1')
        self.assertEqual(legacy.read_bytes(), self.original)

    def test_incomplete_or_corrupt(self):
        for body in (BODY[:-1], BODY+b'!', BODY[:-1]+b'!'):
            self.assertRaises(ValueError,self.apply,download=body)
            self.intact()

    def test_downgrade(self):
        for version in ('0.1', app.VERSION):
            self.assertRaises(ValueError,self.apply,raw=signed(version=version))
        self.assertEqual([],self.events)
        self.intact()

    def test_game_reopened(self):
        def guard():
            if self.events:
                raise RuntimeError('busy')
        self.assertRaisesRegex(RuntimeError,'busy',self.apply,stop=guard)
        self.assertEqual(len(self.events),1)
        self.intact()

    def test_unsigned_not_fetched(self):
        self.assertRaises(ValueError,self.apply,raw=b'{}')
        self.assertFalse(self.events)
        self.intact()

    def test_failed_start(self):
        def broken(path,release):
            raise OSError('rejected')
        self.assertRaisesRegex(RuntimeError,'восстановлена',self.apply,launch=broken)
        self.intact()

    def test_locked_file(self):
        with self.path.open('rb'), patch.object(app.time, 'monotonic', side_effect=[0,20]):
            self.assertRaises((OSError,RuntimeError),self.apply)
        self.intact()

    def test_second_rename_failure(self):
        move=app._move
        def fail_second(src,dest):
            if src.name=='launcher.part':
                raise OSError('busy')
            move(src,dest)
        with patch.object(app,'_move',fail_second):
            self.assertRaisesRegex(RuntimeError,'восстановлена',self.apply)
            self.intact()

    def test_hardlink_rejected(self):
        os.link(self.path,self.path.with_name('other.exe'))
        self.assertRaises(ValueError,self.apply)
        self.intact()

    def test_verify_at_execution(self):
        self.path.write_bytes(BODY[:-1]+b'!')
        with self.assertRaises(ValueError),app._verified(self.path, app.authenticate(signed())):
            self.fail('modified image accepted')
        self.path.write_bytes(BODY)
        with app._verified(self.path, app.authenticate(signed())):
            self.assertRaises(OSError,self.path.write_bytes,b'changed')
        self.assertEqual(self.path.read_bytes(),BODY)


@unittest.skipUnless(os.name=='nt','Windows interface')
class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import dashboard
        cls.ui=dashboard
        cls.qt=dashboard.QApplication.instance() or dashboard.QApplication(['test'])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name).resolve()
        s=self.ui.QSettings(str(home/'options.ini'),self.ui.QSettings.Format.IniFormat)
        self.w=self.ui.Dashboard(s,home,preview=True)
        self.w.preview=False
        self.addCleanup(self.w.deleteLater)
        self.release=app.Release(NEXT,len(BODY),hashlib.sha256(BODY).hexdigest())
        self.raw=signed()
        self.data=self.w.release
        self.addCleanup(self.w.close)

    def settle(self):
        end=time.monotonic()+8
        while self.w.job is not None and time.monotonic()<end:
            self.qt.processEvents()
            time.sleep(.005)
        self.assertIsNone(self.w.job)

    def test_auto_disabled_manual(self):
        self.w.auto.setChecked(False)
        with (patch.object(app,'FROZEN',True),
              patch.object(c,'check',return_value=self.data),
              patch.object(app,'check',return_value=(self.release,self.raw)),
              patch.object(app,'install',side_effect=RuntimeError('test')) as run):
            self.w.check_now()
            self.settle()
            run.assert_not_called()
            self.assertFalse(self.w.upgrade.isHidden())
            self.w.upgrade.click()
            self.settle()
            self.assertEqual(self.w.error,'test')
            run.assert_called_once()

    def test_wait_and_cancel(self):
        busy='Перед изменениями закройте Dawn of War.'
        def install(raw,report,guard,minimized):
            guard()
        with (patch.object(app,'FROZEN',True),
              patch.object(c,'check',return_value=self.data),
              patch.object(app,'check',return_value=(self.release,self.raw)),
              patch.object(c.api,'ensure_closed',side_effect=RuntimeError(busy)),
              patch.object(app,'install',side_effect=install) as run):
            self.w.check_now()
            self.settle()
            self.assertTrue(self.w.client_waiting)
            self.w.auto.click()
            self.w.retry_install()
            self.assertFalse(self.w.client_waiting)
            self.assertFalse(self.w.auto.isChecked())
            run.assert_called_once()

    def test_launcher_first_after_exit(self):
        (self.w.profile/'Mods'/c.bundle.MOD).mkdir(parents=True)
        (self.w.profile/'Mods'/c.bundle.MOD/'k5-build.txt').write_text(next(iter(self.data['sources'])))
        def install(raw,report,guard,minimized):
            guard()
            return Path('backup.bak')
        with (patch.object(app,'FROZEN',True),
              patch.object(c,'check',return_value=self.data),
              patch.object(app,'check',return_value=(self.release,self.raw)),
              patch.object(c.api,'ensure_closed',side_effect=[RuntimeError('Перед изменениями'),None]),
              patch.object(c,'run') as campaign,
              patch.object(app,'install',side_effect=install) as run):
            self.w.check_now()
            self.settle()
            self.assertTrue(self.w.client_waiting and self.w.waiting)
            self.w.retry_install()
            self.settle()
            self.assertEqual(run.call_count,2)
            campaign.assert_not_called()

    def test_independent_channels(self):
        with (patch.object(c,'check',return_value=self.data),
              patch.object(app,'check',side_effect=ValueError('bad feed')),
              patch.object(app,'install') as run):
            self.w.check_now()
            self.settle()
            self.assertTrue(self.w.online)
            self.assertFalse(self.w.client_waiting)
            self.assertIn('bad feed',self.w.error)
            run.assert_not_called()

    def test_local_download_is_manual(self):
        with (patch.object(c, 'offline_release', return_value=(self.data, True)),
              patch.object(c, 'check', side_effect=ConnectionError('offline')),
              patch.object(app, 'check', side_effect=ConnectionError('offline')),
              patch.object(c, 'installed', return_value=next(iter(self.data['sources']))),
              patch.object(c, 'run') as campaign):
            self.w.auto.setChecked(True)
            self.w.check_now()
            self.settle()
            self.assertFalse(self.w.online or self.w.waiting)
            self.assertIn('локальный ZIP', self.w.notice)
            self.assertEqual(self.w.error, '')
            self.assertEqual(self.w.status, 'update')
            campaign.assert_not_called()

    def test_stale_server_never_downgrades(self):
        old = dict(self.data,index=dict(self.data['index'],version='0.16.0-preview.1'))
        with (patch.object(c, 'offline_release', return_value=(self.data, True)),
              patch.object(c, 'check', return_value=old),
              patch.object(app, 'check', return_value=(None,None)),
              patch.object(c, 'run') as campaign):
            self.w.check_now()
            self.settle()
            self.assertIs(self.w.release, self.data)
            self.assertFalse(self.w.online or self.w.waiting)
            self.assertIn('более свежий', self.w.notice)
            campaign.assert_not_called()

    def test_bad_signature_is_visible_offline(self):
        with (patch.object(c, 'offline_release', side_effect=ValueError('bad signature')),
              patch.object(c, 'check', side_effect=ConnectionError('offline')),
              patch.object(app, 'check', side_effect=ConnectionError('offline')),
              patch.object(c, 'run') as campaign):
            self.w.check_now()
            self.settle()
            self.assertIn('bad signature', self.w.error)
            self.assertFalse(self.w.online or self.w.waiting)
            self.assertIs(self.w.release, self.data)
            campaign.assert_not_called()

    def test_cannot_start_from_spurious_arguments(self):
        with patch.object(app,'FROZEN',True):
            self.assertFalse(app.confirm_start(['--after-update','secret',app.VERSION,'normal']))
            self.assertFalse(app.confirm_start(['--after-update','1'*32,app.VERSION,'normal']))


if __name__ == '__main__':
    unittest.main()
