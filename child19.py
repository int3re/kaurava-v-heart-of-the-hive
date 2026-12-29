"""Protect one workspace subprocess, even after its parent exits abruptly.

The child inherits a live file handle at creation. There is no PID-registration
window or PID reuse. Callers hold the workspace's slot lock while starting a
command or checking for leftovers. Commands must retain the inherited handle.
"""
import os
from pathlib import Path
import stat
import subprocess


class Busy(RuntimeError):
    """The child (or a process sharing its handle) still holds the slot."""


class Proxy:
    """Local subprocess replacement for test clients with a fixed run() call."""
    def __init__(self, files):
        self.files = files

    def run(self, argv, **kwargs):
        return run(self.files, argv, **kwargs)

    def __getattr__(self, name):
        return getattr(subprocess, name)


def _path(files):
    folder = Path(files)
    if not folder.is_absolute() or folder == folder.parent or ".." in folder.parts:
        raise ValueError("Invalid child workspace")
    try:
        for entry in (*reversed(folder.parents), folder):
            info = entry.lstat()
            if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("Invalid child workspace")
    except FileNotFoundError as exc:
        raise ValueError("Missing child workspace") from exc
    return folder / ".k5-child"


def identity(path, info):
    """Canonical Windows identity, including in Blender's older Python."""
    if os.name != 'nt' or info.st_dev > 0xffffffff:
        return [info.st_dev, info.st_ino]
    # Older Python supplies only the low DWORD of the NTFS volume serial.
    # Upgrade that observation, never truncate a stored journal value.
    import _winapi
    import ctypes as ct
    from ctypes import wintypes as wt
    query = ct.WinDLL('kernel32', use_last_error=True).GetFileInformationByHandleEx
    query.argtypes = [wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD]
    query.restype = wt.BOOL
    handle = _winapi.CreateFile(str(path), 0, 7, 0, _winapi.OPEN_EXISTING, 0x02200000, 0)
    try:
        raw = ct.create_string_buffer(24)
        if not query(handle, 18, raw, len(raw)):  # FILE_ID_INFO
            raise ct.WinError(ct.get_last_error())
    finally:
        _winapi.CloseHandle(handle)
    volume = int.from_bytes(raw.raw[:8], 'little')
    number = int.from_bytes(raw.raw[8:], 'little')
    if (volume & 0xffffffff != info.st_dev or number & 0xffffffffffffffff != info.st_ino
            or not number):
        raise ValueError('Windows file identity changed')
    return [volume, number]


def _stamp(path):
    d, m = path.parent.lstat(), path.lstat()
    if (not stat.S_ISREG(m.st_mode) or m.st_nlink != 1
            or getattr(m, "st_file_attributes", 0) & 0x400):
        raise ValueError("Linked or invalid child marker")
    ids = identity(path.parent, d) + identity(path, m)
    return (f"K5-child-v1\n{os.path.normcase(str(path.parent))}\n"
            + ":".join(map(str, ids)) + "\n").encode()


def _lock(fd):
    if os.name != "nt":
        import fcntl
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Busy("Child still holds the workspace") from exc


def _probe(path):
    if os.name != "nt":
        return os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    import _winapi as win
    import msvcrt
    try:
        # No sharing, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
        handle = win.CreateFile(str(path), win.GENERIC_READ, 0, 0, win.OPEN_EXISTING, 0x200000, 0)
    except OSError as exc:
        if exc.winerror in (32, 33):
            raise Busy("Child still holds the workspace") from exc
        raise
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        win.CloseHandle(handle)
        raise


def ensure_idle(files):
    """Read-only preflight. Unknown markers and live jobs must block cleanup."""
    path = _path(files)
    try:
        expected = _stamp(path)
    except FileNotFoundError:
        _path(files)
        return
    with os.fdopen(_probe(path), "rb") as stream:
        fd = stream.fileno()
        _lock(fd)
        if (not os.path.samestat(os.fstat(fd), path.lstat())
                or stream.read(len(expected) + 1) != expected or _stamp(path) != expected):
            raise ValueError("Child marker changed")


def run(files, argv, **kwargs):
    """Run a single foreground tool in an exclusively held work.session."""
    path = _path(files)
    ensure_idle(files)
    if os.path.lexists(path):
        raise ValueError("Recover the interrupted session before reusing it")
    with path.open("xb") as stream:
        fd = stream.fileno()
        _lock(fd)
        expected = _stamp(path)
        stream.write(expected)
        stream.flush()
        os.fsync(fd)
        if os.name == "nt":
            import msvcrt
            handle = msvcrt.get_osfhandle(fd)
            startup = (kwargs.get("startupinfo") or subprocess.STARTUPINFO()).copy()
            attrs = startup.lpAttributeList
            attrs["handle_list"] = [*attrs.get("handle_list", ()), handle]
            kwargs["startupinfo"] = startup
            os.set_handle_inheritable(handle, True)
        else:
            kwargs["pass_fds"] = (*kwargs.get("pass_fds", ()), fd)
        try:
            return subprocess.run(argv, **kwargs)
        finally:
            # Close our own copy before probing. If a surviving child inherited
            # the handle the journal stays in place for the next recovery.
            stream.close()
            ensure_idle(files)
            if not os.path.lexists(path) or _stamp(path) != expected:
                raise ValueError("Child workspace changed")
            path.unlink()
