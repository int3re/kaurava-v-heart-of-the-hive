"""Re-enable the exact, unchanged copy this installer disabled.

An older archive, another version, a hand-edited tree or an ambiguous match
remains independent. No archive is deleted to satisfy a numerical limit.
"""
from hashlib import sha256
import ctypes
import json
import os
import re
import jobs19
import rotation19 as fs
import legacy16
from bundle import MOD

NOTE = ".k5-disabled"


def _receipt(folder, version, index):
    wrapper = folder.parent
    fs.directory(folder)
    fs._plain_stream(wrapper, True)
    ids = {p.relative_to(folder).as_posix(): stamp for p, stamp in jobs19.tree(folder).items()}
    package = legacy16.fingerprint((f["file"].lower(), f["size"], f["sha"]) for f in index["files"])
    identity = [fs._stamp(p)[1:3] for p in (wrapper.parent, wrapper)]
    record = [version, wrapper.name, package, identity, ids]
    return b"K5 disabled v1\n" + sha256(json.dumps(record, sort_keys=True).encode()).hexdigest().encode()


def mark(folder, version, index):
    data = _receipt(folder, version, index)
    with (folder.parent / NOTE).open("xb") as receipt:
        receipt.write(data)
        receipt.flush()
        os.fsync(receipt.fileno())


def _match(wrapper, version, index):
    fs.directory(wrapper)
    if {p.name for p in wrapper.iterdir()} != {NOTE, MOD}:
        return None
    note = wrapper / NOTE
    signature = fs._stamp(note)
    fs._plain_stream(note, False)
    expected = _receipt(wrapper / MOD, version, index)
    if signature[0] or signature[3] != len(expected) or note.read_bytes() != expected:
        return None
    return (wrapper, fs._stamp(wrapper), signature, expected)


def find(profile, dest, version, index):
    """Prefer the most recently disabled exact tree, including after repair."""
    root = profile / "KauravaV-Backups"
    if not os.path.lexists(root):
        return None
    if dest != profile / "Mods" / MOD or os.path.lexists(dest):
        raise ValueError("Нельзя восстановить кампанию поверх другой папки.")
    fs.directory(root)
    if os.path.lexists(dest.parent):
        fs.directory(dest.parent)
    pattern = re.compile("disabled-" + re.escape(version) + "-[a-z0-9_]{8}")
    candidates = []
    for path in root.iterdir():
        if not pattern.fullmatch(path.name):
            continue
        try:
            row = _match(path, version, index)
            if row:
                candidates.append(row)
        except (ValueError, RuntimeError, OSError):
            continue
    return max(candidates, key=lambda row: (row[1][-1], row[0].name), default=None)


def resume(profile, dest, version, index, verify, stop, *, chosen=None):
    """Reuse the directory by rename, undoing the rename if validation fails."""
    candidate = find(profile, dest, version, index)
    if not candidate or chosen is not None and candidate != chosen:
        return False
    wrapper, status, note, expected = candidate
    source = wrapper / MOD
    verify(source)
    original = source.lstat()
    stop()
    handle = fs._Pin(wrapper, status, True)
    try:
        proof = fs._Pin(wrapper / NOTE, note, True)
        try:
            if (proof.checksum(ctypes.create_string_buffer(1024)) != sha256(expected).hexdigest()
                    or _receipt(source, version, index) != expected
                    or fs._stamp(wrapper) != status):
                raise ValueError("Сохранённая копия изменилась.")
            fs.directory(dest.parent)
            try:
                source.rename(dest)
                verify(dest)
            except BaseException:
                if (not os.path.lexists(source) and os.path.lexists(dest)
                        and os.path.samestat(dest.lstat(), original)):
                    # The directory pin denies the new child entry on Windows.
                    # Keep the receipt pinned while allowing the move back.
                    handle.close()
                    fs.directory(wrapper)
                    fs.directory(dest)
                    if fs._stamp(wrapper)[1:3] != status[1:3]:
                        raise ValueError("Каталог отключённой копии изменился.")
                    dest.rename(source)
                raise
            try:
                proof.retire()
                handle.retire()  # Windows refuses to delete a non-empty wrapper.
            except OSError:
                pass  # The verified installation already succeeded.
        finally:
            proof.close()
    finally:
        handle.close()
    return True
