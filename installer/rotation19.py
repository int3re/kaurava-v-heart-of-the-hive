"""Windows-only retention for verified installer-created upgrade archives.

The parent directory is never deleted. Open the complete retained and retiring
trees before marking any object for deletion. No recursive deletion, filename
globbing, shell command, or path-based unlink is used.
"""
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import ctypes as c
from ctypes import wintypes as w
import os
import re
import stat

import legacy16
from bundle import MOD

_VERSION = r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}"
_BEFORE = re.compile(rf"before-({_VERSION})-from-({_VERSION}(?:-preview\.[0-9]{{1,4}})?)-[a-z0-9_]{{8}}")
_REPARSE = stat.FILE_ATTRIBUTE_REPARSE_POINT
_KERNEL = c.WinDLL("kernel32", use_last_error=True)
_INVALID = w.HANDLE(-1).value


def _api(name, result, *args):
    fn = getattr(_KERNEL, name)
    fn.argtypes = args
    fn.restype = result
    return fn


_open = _api("CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
_close = _api("CloseHandle", w.BOOL, w.HANDLE)
_id = _api("GetFileInformationByHandleEx", w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)
_info = _api("GetFileInformationByHandle", w.BOOL, w.HANDLE, w.LPVOID)
_read = _api("ReadFile", w.BOOL, w.HANDLE, w.LPVOID, w.DWORD, c.POINTER(w.DWORD), w.LPVOID)
_dispose = _api("SetFileInformationByHandle", w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)
_first = _api("FindFirstStreamW", w.HANDLE, w.LPCWSTR, c.c_int, w.LPVOID, w.DWORD)
_next = _api("FindNextStreamW", w.BOOL, w.HANDLE, w.LPVOID)
_done = _api("FindClose", w.BOOL, w.HANDLE)
_drive = _api("GetDriveTypeW", w.UINT, w.LPCWSTR)


class _Stream(c.Structure):
    _fields_ = [("size", c.c_longlong), ("name", w.WCHAR * (260 + 36))]


def _plain_stream(path, is_dir):
    # A signed byte stream does not cover NTFS alternate data streams.
    entry = _Stream()
    handle = _first(str(path), 0, c.byref(entry), 0)
    if handle == _INVALID:
        if is_dir and c.get_last_error() == 38:  # ERROR_HANDLE_EOF
            return
        raise c.WinError(c.get_last_error())
    try:
        if is_dir or entry.name != "::$DATA" or _next(handle, c.byref(entry)):
            raise ValueError("У файла есть дополнительные потоки.")
        if c.get_last_error() != 38:
            raise c.WinError(c.get_last_error())
    finally:
        _done(handle)


def _stamp(path):
    s = path.lstat()
    directory = stat.S_ISDIR(s.st_mode)
    if (s.st_file_attributes & _REPARSE or not s.st_ino or not directory and
            (not stat.S_ISREG(s.st_mode) or s.st_nlink != 1)):
        raise ValueError("Ссылка или нестандартный файл.")
    born = s.st_birthtime_ns if hasattr(s, "st_birthtime_ns") else s.st_ctime_ns
    return (directory, s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, born)


def directory(path):
    """Check all ancestors, including a junction above the profile."""
    if not path.is_absolute() or ".." in path.parts or not re.fullmatch(r"(?:\\\\\?\\)?[A-Za-z]:", path.drive):
        raise ValueError("Нужен абсолютный путь на локальном диске.")
    if _drive(path.anchor[-3:]) != 3:  # DRIVE_FIXED
        raise ValueError("Нужен локальный рабочий диск.")
    for parent in (*reversed(path.parents), path):
        s = parent.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_file_attributes & _REPARSE:
            raise ValueError("Перенаправленный или недоступный путь.")
    if path.resolve(strict=True) != path:
        raise ValueError("Неоднозначный путь.")


def _snapshot(wrapper):
    nodes = {}
    pending = [wrapper]
    while pending:
        path = pending.pop()
        signature = _stamp(path)
        if path in nodes or len(nodes) >= 32768:
            raise ValueError("Неожиданный состав каталога.")
        nodes[path] = signature
        _plain_stream(path, signature[0])
        if signature[0]:
            children = list(path.iterdir())
            if path == wrapper and (len(children) != 1 or children[0].name != MOD):
                raise ValueError("Рядом с модом есть другие данные.")
            pending.extend(children)
    return nodes


@dataclass
class Archive:
    folder: Path
    marker: str
    snapshot: dict

    @property
    def created(self):
        return self.snapshot[self.folder][-1]

    @property
    def size(self):
        return sum(entry[3] for entry in self.snapshot.values() if not entry[0])


def _verified(path, targets):
    match = _BEFORE.fullmatch(path.name)
    if not match or match[1] not in targets:
        raise ValueError("Неизвестный формат резервной копии.")
    directory(path)
    original = _snapshot(path)
    tree = path / MOD
    marker = legacy16.installed_marker(tree)
    if not marker or marker.split()[0] != match[2]:
        raise ValueError("Неизвестная исходная версия.")
    if tuple(map(int, match[1].split("."))) < tuple(map(int, match[2].split("-")[0].split("."))):
        raise ValueError("Несовместимые версии.")
    legacy16.verify(tree, lambda _: None, marker)
    if original != _snapshot(path):
        raise ValueError("Каталог изменился во время проверки.")
    return Archive(path, marker, original)


class _Pin:
    """Hold the exact file identity. Deny new writers, renames and replacements."""
    def __init__(self, path, stamp, retire):
        directory = stamp[0]
        access = 0x80 if directory else 0x80000000  # FILE_READ_ATTRIBUTES or GENERIC_READ
        if retire:
            access |= 0x10000  # DELETE
        # SHARE_READ, OPEN_EXISTING, BACKUP_SEMANTICS | OPEN_REPARSE_POINT.
        self.handle = _open(str(path), access, 1, None, 3, 0x02200000, None)
        if self.handle == _INVALID:
            raise c.WinError(c.get_last_error())
        try:
            file_id = (c.c_uint64 * 3)()  # FILE_ID_INFO, including 128-bit identifier
            info = (w.DWORD * 13)()        # BY_HANDLE_FILE_INFORMATION
            if (not _id(self.handle, 18, file_id, c.sizeof(file_id))
                    or not _info(self.handle, info)):
                raise c.WinError(c.get_last_error())
            identity = (file_id[0], file_id[1] | (file_id[2] << 64))
            if not hasattr(os.stat_result, "st_birthtime_ns"):  # Windows Python 3.11
                identity = (info[7], info[11] << 32 | info[12])
            if (identity != stamp[1:3]
                    or info[0] & _REPARSE or bool(info[0] & stat.FILE_ATTRIBUTE_DIRECTORY) != directory
                    or (not directory and (info[10] != 1 or (info[8] << 32 | info[9]) != stamp[3]
                                            or (retire and info[0] & stat.FILE_ATTRIBUTE_READONLY)))):
                raise ValueError("Свойства объекта изменились.")
        except BaseException:
            self.close()
            raise

    def checksum(self, buffer):
        # A second open by path could observe a different file. Read only the
        # pinned object and compare its tree digest with the approved version.
        digest = sha256()
        n = w.DWORD()
        while True:
            if not _read(self.handle, buffer, len(buffer), c.byref(n), None):
                raise c.WinError(c.get_last_error())
            if not n.value:
                return digest.hexdigest()
            digest.update(buffer[:n.value])

    def close(self):
        if self.handle is not None:
            _close(self.handle)
            self.handle = None

    def retire(self):
        # FILE_DISPOSITION_INFO. Directory removal fails if any entry remains.
        value = c.c_ubyte(1)
        if not _dispose(self.handle, 4, c.byref(value), c.sizeof(value)):
            raise c.WinError(c.get_last_error())
        self.close()


@contextmanager
def _locked(archive, retire):
    with ExitStack() as stack:
        pins, rows = [], []
        buffer = c.create_string_buffer(256 * 1024)
        for path, stamp in archive.snapshot.items():
            lock = _Pin(path, stamp, retire)
            stack.callback(lock.close)
            pins.append(lock)
            if not stamp[0]:
                rel = path.relative_to(archive.folder / MOD).as_posix().lower()
                rows.append((rel, stamp[3], lock.checksum(buffer)))
        if legacy16.fingerprint(rows) != legacy16.SOURCES[archive.marker][2]:
            raise ValueError("Содержимое копии изменилось.")
        yield pins


def _wrappers(root):
    return {p.name: _stamp(p)[1:3] for p in root.iterdir()
            if p.name.startswith("before-") and _BEFORE.fullmatch(p.name)
            and not p.lstat().st_file_attributes & _REPARSE and p.is_dir()}


def rotate(profile, version, report, keep, dry_run, stop):
    if type(dry_run) is not bool:
        raise ValueError("Укажите режим проверки явно.")
    directory(profile)
    root = profile / "KauravaV-Backups"
    result = dict(kept=None, eligible=[], removed=[], skipped={}, eligible_bytes=0, removed_bytes=0)
    if not os.path.lexists(root) and keep is None:
        return result
    directory(root)
    if keep is not None and (keep.parent.parent != root or keep.name != MOD):
        raise ValueError("Неверный путь к сохраняемой копии.")
    targets = {version.split("-")[0]}
    targets.update(v[0].split()[0].split("-")[0] for v in legacy16.SOURCES.values())
    candidates = []
    wrappers = _wrappers(root)
    for path in root.iterdir():
        if not path.name.startswith("before-"):
            continue
        try:
            candidates.append(_verified(path, targets))
        except (ValueError, OSError, RuntimeError):
            result["skipped"][path.name] = "Неизвестные, занятые или изменённые данные."
    candidates.sort(key=lambda item: item.created, reverse=True)
    if keep is not None:
        selected = next((b for b in candidates if b.folder / MOD == keep), None)
        if selected is None or selected.created < candidates[0].created:
            raise ValueError("Последняя резервная копия не подтверждена.")
        candidates.remove(selected)
    elif candidates:
        selected = candidates.pop(0)
        if candidates and selected.created == candidates[0].created:
            raise ValueError("Не удалось однозначно определить последнюю копию.")
    else:
        return result
    result["kept"] = selected.folder.name
    result["eligible"] = [b.folder.name for b in candidates]
    result["eligible_bytes"] = sum(b.size for b in candidates)
    report(f"Оставляем {selected.folder.name}. Проверенных прежних копий — {len(candidates)}.")
    if dry_run or not candidates:
        return result
    stop()
    root_stamp = _stamp(root)
    with ExitStack() as stack:
        parent = _Pin(root, root_stamp, False)
        stack.callback(parent.close)
        stack.enter_context(_locked(selected, False))
        for archive in candidates:
            name = archive.folder.name
            report("Повторная сверка копии перед удалением · " + name)
            stop()
            try:
                directory(root)
                if _wrappers(root) != wrappers or _stamp(root)[1:3] != root_stamp[1:3]:
                    raise ValueError("Список копий изменился.")
                with _locked(archive, True) as pins:
                    if (_snapshot(archive.folder) != archive.snapshot
                            or _snapshot(selected.folder) != selected.snapshot or _wrappers(root) != wrappers):
                        raise ValueError("Копия изменилась во время проверки.")
                    for pin in reversed(pins):
                        pin.retire()
                del wrappers[name]
                result["removed"].append(name)
                result["removed_bytes"] += archive.size
            except (ValueError, OSError, RuntimeError):
                result["skipped"][name] = "Копия изменилась или занята. Проверьте её вручную."
                report("Ротация остановлена. Последняя проверенная копия сохранена.")
                break
    return result
