"""Signed updates for the Windows one-file launcher, independent of the mod."""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
import ctypes as ct
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

from cryptography.exceptions import InvalidSignature
import channel as c

VERSION = '1.5'
FEED = c.FEED.rsplit('/', 1)[0] + '/launcher.json'
DOMAIN = b'Kaurava V / launcher / windows-x64 / v1\n'
IDENTITY = dict(schema=1, channel=c.REPO, kind='launcher', platform='windows-x64')
LIMIT = 4096
MAX_EXE = 192 * 1024**2
FROZEN = sys.platform == 'win32' and getattr(sys, 'frozen', False)


def number(version):
    part = r'(?:0|[1-9][0-9]{0,3})'
    if not isinstance(version, str) or not re.fullmatch(part + r'\.' + part + r'(?:\.[1-9][0-9]{0,3})?', version):
        raise ValueError('Неверная версия лаунчера')
    fields = version.split('.')
    return tuple(map(int, fields)) + (0,) * (3 - len(fields))


@dataclass(frozen=True)
class Release:
    version: str
    size: int
    sha256: str

    @property
    def url(self):
        number(self.version)
        return c.WEB + '/releases/download/app-v' + self.version + '/Kaurava-V.exe'

    @property
    def newer(self):
        return number(self.version) > number(VERSION)


def authenticate(raw):
    if not isinstance(raw, bytes) or len(raw) > LIMIT:
        raise ValueError('Не удалось прочитать выпуск лаунчера')
    try:
        envelope = json.loads(raw)
        data = envelope['release']
        c.KEY.verify(bytes.fromhex(envelope['signature']), DOMAIN + c.canonical(data))
        if (set(envelope) != {'release', 'signature'} or
                set(data) != set(IDENTITY) | {'version', 'size', 'sha256'} or
                any(type(data[k]) is not type(v) or data[k] != v for k, v in IDENTITY.items()) or
                type(data['size']) is not int or not 0 < data['size'] <= MAX_EXE or
                not re.fullmatch('[a-f0-9]{64}', data['sha256'])):
            raise ValueError
        number(data['version'])
        return Release(data['version'], data['size'], data['sha256'])
    except (InvalidSignature, TypeError, KeyError, ValueError, RecursionError) as err:
        raise ValueError('Не подтверждена подпись или структура выпуска лаунчера') from err


def check():
    with c.connection(FEED) as response:
        raw = response.read(LIMIT + 1)
    return authenticate(raw), raw


def _download(release, dest, report, get):
    digest = hashlib.sha256()
    total = 0
    with get(release.url) as src, dest.open('xb') as out:
        while chunk := src.read(512 * 1024):
            total += len(chunk)
            if total > release.size:
                raise ValueError('Размер лаунчера превышает указанный в выпуске')
            out.write(chunk)
            digest.update(chunk)
            report(f'Лаунчер {release.version}   ·   {total/1e6:.1f} из {release.size/1e6:.1f} МБ',
                   int(82 * total / release.size))
        if total != release.size or digest.hexdigest() != release.sha256:
            raise ValueError('Не совпала контрольная сумма лаунчера. Повторите загрузку.')
        out.flush()
        os.fsync(out.fileno())


def _plain(path):
    if (not path.is_absolute() or path.suffix.casefold() != '.exe' or not path.is_file()
            or c.api.deps16._linked(path) or path.resolve(strict=True) != path or path.stat().st_nlink != 1):
        raise ValueError('Для автообновления перенесите EXE в обычную папку с правом записи.')


def _move(src, dest):
    # On Windows rename never replaces an existing destination. A scanner
    # or the one-file reader can briefly block the rename.
    end = time.monotonic() + 6
    while True:
        try:
            src.rename(dest)
            return
        except OSError as err:
            if getattr(err, 'winerror', None) not in (5, 32, 33) or time.monotonic() >= end:
                raise
            time.sleep(.15)


def _swap(exe, staged, release, launch):
    _plain(exe)
    original, candidate = exe.stat(), staged.stat()
    backup = exe.with_name(exe.name + '.v' + VERSION + '.bak')
    if os.path.lexists(backup):
        backup = backup.with_name(backup.name + '-' + secrets.token_hex(4))
    try:
        _move(exe, backup)
        if not os.path.samestat(backup.stat(), original):
            raise ValueError('Файл приложения был заменён извне')
        _move(staged, exe)
        _plain(exe)
        if not os.path.samestat(exe.stat(), candidate):
            raise ValueError('Файл обновления изменился')
        launch(exe, release)
    except BaseException as cause:
        if not os.path.lexists(backup) or not os.path.samestat(backup.lstat(), original):
            raise
        try:
            if os.path.lexists(exe):
                if not os.path.samestat(exe.stat(follow_symlinks=False), candidate):
                    raise ValueError('Обнаружен посторонний файл')
                _move(exe, staged)
            _move(backup, exe)
        except Exception as err:
            raise RuntimeError(f'Восстановите прежний лаунчер из {backup}\n{err}') from cause
        if not isinstance(cause, Exception):
            raise
        raise RuntimeError('Лаунчер не обновлён. Прежняя версия восстановлена.\n' + str(cause)) from cause
    return backup


def _receipt(exe, version, stamp):
    # A same-volume rename into .bak preserves this file identity. A copied
    # executable or a backup from before signed receipts gets no such match.
    tag = hashlib.sha256(c.canonical(stamp[1:])).hexdigest()[:32]
    return exe.with_name(exe.name + '.v' + version + '.k5-' + tag + '.json')


@contextmanager
def _certified(exe, path, version, retire=False):
    """Keep the exact executable and its signed release pinned together."""
    import rotation19 as files
    stamp = files._stamp(path)
    if stamp[0] or not 0 < stamp[3] <= MAX_EXE:
        raise ValueError('Unexpected launcher file')
    proof = _receipt(exe, version, stamp)
    note = files._stamp(proof)
    if note[0] or not 0 < note[3] <= LIMIT:
        raise ValueError('Unexpected launcher receipt')
    with proof.open('rb') as stream:
        raw = stream.read(LIMIT + 1)
    signed = authenticate(raw)
    if signed.version != version or signed.size != stamp[3] or c.canonical(json.loads(raw)) != raw:
        raise ValueError('Launcher receipt does not match the archive')
    with ExitStack() as stack:
        pins = []
        block = ct.create_string_buffer(256 * 1024)
        for item, initial, digest in ((path, stamp, signed.sha256),
                                      (proof, note, hashlib.sha256(raw).hexdigest())):
            pin = files._Pin(item, initial, retire)
            stack.callback(pin.close)
            if pin.checksum(block) != digest or files._stamp(item) != initial:
                raise ValueError('Launcher archive changed during verification')
            files._plain_stream(item, False)
            pins.append(pin)
        yield pins


def _retain_launcher(exe, backup, raw, work):
    """Run only after startup confirmation. Unidentified files stay in place."""
    import rotation19 as files
    release = authenticate(raw)
    files.directory(exe.parent)
    files.directory(work)
    if work.parent != exe.parent or backup.parent != exe.parent:
        raise ValueError('Unexpected launcher archive path')
    pattern = re.compile(re.escape(exe.name) + r'\.v([0-9.]{3,14})\.bak(?:-[a-f0-9]{8})?')
    match = pattern.fullmatch(backup.name)
    if not match or match[1] != VERSION or not release.newer:
        raise ValueError('Unexpected launcher archive version')
    proof = _receipt(exe, release.version, files._stamp(exe))
    if not os.path.lexists(proof):
        signed = work / 'release.json'
        with signed.open('xb') as stream:
            stream.write(c.canonical(json.loads(raw)))
            stream.flush()
            os.fsync(stream.fileno())
        signed.rename(proof)  # On Windows never overwrites an existing entry.
    # First update from an untracked version records only the new receipt.
    if not os.path.lexists(_receipt(exe, VERSION, files._stamp(backup))):
        return
    with ExitStack() as stack:
        root = files._Pin(exe.parent, files._stamp(exe.parent), False)
        stack.callback(root.close)
        stack.enter_context(_certified(exe, exe, release.version))
        stack.enter_context(_certified(exe, backup, VERSION))
        for item in exe.parent.iterdir():
            match = pattern.fullmatch(item.name)
            if not match:
                continue
            try:
                if number(match[1]) >= number(VERSION):
                    continue
                with _certified(exe, item, match[1], retire=True) as pins:
                    files.directory(exe.parent)
                    for pin in pins:
                        pin.retire()
            except (OSError, ValueError, RuntimeError):
                # Unknown, unsigned, modified or busy backups belong to the user.
                continue


def _install(raw, exe, report, stop, get, launch):
    release = authenticate(raw)
    if not release.newer:
        raise ValueError('Этот выпуск уже установлен или устарел')
    stop()
    _plain(exe)
    before = exe.stat()
    try:
        import jobs19
        with jobs19.session(exe.parent, 'Update') as work:
            # Windows denies a rename back into a pinned directory. Give the
            # reversible swap its own child while the receipt stays locked.
            slot = Path(work) / 'candidate'
            slot.mkdir()
            staged = slot / 'launcher.part'
            _download(release, staged, report, get)
            report('Сверяем файлы лаунчера и проверяем, закрыта ли игра', 85)
            stop()
            if not os.path.samestat(before, exe.stat()):
                raise ValueError('Лаунчер изменился во время загрузки')
            report(f'Запускаем лаунчер {release.version}   ·   Окно откроется заново', 95)
            backup = _swap(exe, staged, release, launch)
            try:
                _retain_launcher(exe, backup, raw, Path(work))
            except (OSError, ValueError, RuntimeError):
                # A confirmed update must never be rolled back by housekeeping.
                report('Лаунчер обновлён. Прежние резервные копии оставлены на месте.', 100)
            return backup
    except PermissionError as exc:
        raise RuntimeError('Нет доступа к EXE. Перенесите лаунчер в папку с правом записи.\n'+str(exc)) from exc


def install(raw, report, stop, minimized):
    if not FROZEN:
        raise ValueError('Обновляется только собранный лаунчер Windows')
    return _install(raw, Path(sys.executable), report, stop, c.connection,
                    lambda path, release: _restart(path, release, minimized))


# Two one-shot events carry no paths or commands. The old process must
# receive READY and authorize the handoff before the new window can run.
@contextmanager
def _event(nonce, name, create):
    k = ct.WinDLL('kernel32', use_last_error=True)
    label = 'Local\\KauravaV-' + nonce + '-' + name
    k.CreateEventW.restype = k.OpenEventW.restype = w.HANDLE
    k.CreateEventW.argtypes = [ct.c_void_p, w.BOOL, w.BOOL, w.LPCWSTR]
    k.OpenEventW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.WaitForSingleObject.restype = w.DWORD
    k.SetEvent.argtypes = k.CloseHandle.argtypes = [w.HANDLE]
    ct.set_last_error(0)
    handle = (k.CreateEventW(None, True, False, label) if create else
              k.OpenEventW(0x00100002, False, label))  # SYNCHRONIZE | EVENT_MODIFY_STATE
    if not handle:
        raise ct.WinError(ct.get_last_error())
    try:
        if create and ct.get_last_error() == 183:
            raise RuntimeError('Событие запуска уже существует')

        def signal():
            if not k.SetEvent(handle):
                raise ct.WinError(ct.get_last_error())

        def wait(ms):
            result = k.WaitForSingleObject(handle, ms)
            if result not in (0, 258):
                raise ct.WinError(ct.get_last_error())
            return result == 0

        yield signal, wait
    finally:
        k.CloseHandle(handle)


@contextmanager
def _verified(path, release):
    # Deny writers and rename while verifying the installed image and
    # waiting for the new process to initialise its window.
    k = ct.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,ct.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    handle = k.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == w.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        _plain(path)
        with path.open('rb') as src:
            if (src.read(2) != b'MZ' or os.fstat(src.fileno()).st_size != release.size):
                raise ValueError('Неверный формат приложения')
            src.seek(0)
            if hashlib.file_digest(src, 'sha256').hexdigest() != release.sha256:
                raise ValueError('Файл EXE изменился перед запуском')
        yield
    finally:
        k.CloseHandle(handle)


def _restart(exe, release, minimized):
    nonce = secrets.token_hex(16)
    with (_verified(exe, release), _event(nonce, 'ready', True) as (_, ready),
          _event(nonce, 'commit', True) as (commit, _)):
        args = [str(exe), '--after-update', nonce, release.version, 'min' if minimized else 'normal']
        child = subprocess.Popen(args, cwd=exe.parent, close_fds=True,
                                 env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT':'1'})
        until = time.monotonic() + 50
        while not ready(150):
            if child.poll() is not None or time.monotonic() >= until:
                raise RuntimeError('Новая версия не смогла открыть окно.')
        if child.poll() is not None:
            raise RuntimeError('Новая версия завершилась раньше времени.')
        commit()


def confirm_start(args):
    if (not FROZEN or len(args) != 4 or args[0] != '--after-update'
            or not re.fullmatch('[a-f0-9]{32}', args[1])
            or args[2] != VERSION or args[3] not in ('min','normal')):
        return False
    try:
        with (_event(args[1], 'ready', False) as (ready, _),
              _event(args[1], 'commit', False) as (_, committed)):
            ready()
            return committed(10000)
    except OSError:
        return False
