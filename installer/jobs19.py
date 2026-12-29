"""Short-lived, exclusive staging for the Windows installer and launcher.

Never search the user's profile for things that look like temporary directories.
A crashed job may be recovered only at its one designated location, with all
three original file identities and the same parent. A mismatched job is left
untouched. No worker stays running after the installer exits.
"""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from pathlib import Path
import ctypes
import os
import re

import rotation19 as fs
import bundle
import deps16

STAMP = ".k5-session"
KINDS = {
    "stage": {"modules"},
    "Download": {"sources", "release.zip", bundle.PACK},
    "Unpack": {"de-sources"},
    "Update": {"candidate", "release.json"},
}
SAVES = {".sav", ".cmp", ".save", ".rec", ".profile", ".replay", ".scm"}
PERSONAL = {"profiles", "profile", "savegames", "savedgames", "saves", "local.ini"}
_staging = set()
DEPENDENCY_EXTENSIONS = set((
    ".lua .scar .screen .module .rgd .ai .ucs .txt .teamcolour .ico .rar .tga .doc "
    ".fda .rat .con .events .rtx .whe .whm .dds .rsh .wtp .psd .onetoc2 .sgb .wav .mgp .sgm .log"
).split())


def _slot(parent, kind):
    if kind not in KINDS:
        raise ValueError("Неизвестное назначение папки.")
    return Path(parent) / ("K5-" + kind + "-job19")


def _canonical(path):
    text = os.path.normcase(str(Path(path).resolve()))
    return Path(text.removeprefix("\\\\?\\"))


def protect(parent, kind, *sources):
    """Check selected inputs before even attempting to recover an abandoned slot."""
    location = _canonical(_slot(parent, kind))
    for source in sources:
        if source is not None and _canonical(source).is_relative_to(location):
            raise ValueError("Источник совпадает с временной папкой. Данные не изменены.")


def _dependency(parts, directory):
    if not parts or parts[0] not in deps16.NAMES:
        return False
    if len(parts) == 1:
        return directory
    if parts[1] == parts[0] + ".module":
        return len(parts) == 2 and not directory
    return parts[1] == parts[0] and (directory or Path(parts[-1]).suffix.lower() in DEPENDENCY_EXTENSIONS)


def _allowed(kind, parts, directory, campaign):
    """Recognize the output layout instead of deleting a complete subdirectory."""
    head, *rest = parts
    if head not in KINDS[kind]:
        return False
    if not rest:
        return directory == (head in {"modules", "de-sources", "candidate", "sources"})
    sources = set(deps16.PACK) | {k + ".html" for k in deps16.PAGES}
    if kind == "Update":
        return head == "candidate" and rest == ["launcher.part"] and not directory
    if kind == "Download":
        return head == "sources" and len(rest) == 1 and rest[0] in sources and not directory
    if kind == "stage":
        if rest[0] == bundle.MOD:
            return (directory and len(rest) == 1 or
                    ("/".join(rest[1:]).lower(), directory) in campaign)
        return _dependency(rest, directory)
    if not re.fullmatch("de-[a-z0-9_]{8}", rest[0]):
        return False
    if len(rest) == 1:
        return directory
    sub, *tail = rest[1:]
    if not tail:
        return sub in ({"raw", "ready", "tool"} if directory else sources)
    if sub == "tool":
        return len(tail) == 1 and tail[0] in deps16._TOOLS and not directory
    if sub == "ready":
        return _dependency(tail, directory)
    if sub == "raw":
        return (tail == [deps16._INNER] and not directory or
                _dependency([tail[0], *tail], directory))
    return False


def _token(path, kind):
    marker = path / STAMP
    pieces = ["K5 temporary v1", kind]
    for entry in (path.parent, path, marker):
        pieces.extend(map(str, fs._stamp(entry)[1:3]))
    return "|".join(pieces).encode("ascii")


def _safe(p):
    if p.suffix.lower() in SAVES or p.name.lower() in PERSONAL:
        raise ValueError("В папке обнаружено сохранение или пользовательский профиль.")


def tree(root):
    """Identity, size, last write, creation and type. Never follow a link."""
    stack, found = [root], {}
    while stack:
        p = stack.pop()
        _safe(p)
        if p in found or len(found) >= 65536 or (p != root and root not in p.parents):
            raise ValueError("Неожиданный состав временной папки.")
        stamp = fs._stamp(p)
        fs._plain_stream(p, stamp[0])
        found[p] = stamp
        if stamp[0]:
            stack.extend(p.iterdir())
    return found


def _contents(slot, kind, campaign):
    items = {}
    for p in slot.iterdir():
        if p.name == STAMP:
            continue
        if p.name not in KINDS[kind]:
            raise ValueError("Во временной папке появились посторонние файлы.")
        items.update(tree(p))
    for path, state in items.items():
        if not _allowed(kind, path.relative_to(slot).parts, state[0], campaign):
            raise ValueError("Посторонние данные оставлены на месте · " + str(path.relative_to(slot)))
    return items


def _id(path):
    return fs._stamp(path)[1:3]


def prepared(folder, profile):
    """Only permit retraction of a candidate built by our live session."""
    slot = profile / 'K5-stage-job19'
    if folder.parent != slot / "modules" or not _staging or _id(slot) not in _staging:
        return None
    return signature(folder)


def signature(folder):
    """Check all objects and byte streams before returning to disposable storage."""
    rows = {}
    for path, stamp in tree(folder).items():
        digest = None
        if not stamp[0]:
            value = sha256()
            with path.open('rb') as src:
                for block in iter(lambda: src.read(1024 * 1024), b''):
                    value.update(block)
            digest = value.digest()
        if fs._stamp(path) != stamp:
            raise ValueError("Файлы изменились во время проверки.")
        rows[path.relative_to(folder)] = stamp, digest
    return rows


def _empty(slot, kind, expected, marker, campaign):
    if _token(slot, kind) != expected or fs._stamp(slot / STAMP) != marker:
        raise ValueError("Каталог подготовки изменился.")
    items = _contents(slot, kind, campaign)
    with ExitStack() as stack:
        pins = []
        for p, stamp in items.items():
            lock = fs._Pin(p, stamp, True)
            stack.callback(lock.close)
            pins.append(lock)
        fs.directory(slot)
        if (_token(slot, kind) != expected or fs._stamp(slot / STAMP) != marker
                or _contents(slot, kind, campaign) != items):
            raise ValueError("Во время очистки изменились файлы.")
        for lock in reversed(pins):
            lock.retire()


@contextmanager
def session(parent, kind, *, index=None):
    """No UUID trees. Parallel writers cannot acquire the directory twice."""
    if kind not in KINDS:
        raise ValueError("Неизвестное назначение папки.")
    parent = Path(parent)
    fs.directory(parent)
    if parent == Path(parent.anchor):
        raise ValueError("Укажите отдельную рабочую папку.")
    slot = _slot(parent, kind)
    campaign = set()
    if index is not None:
        for row in index["files"]:
            file = Path(row["file"])
            campaign.add((file.as_posix().lower(), False))
            campaign.update((p.as_posix().lower(), True) for p in file.parents if p != Path("."))
    marker = slot / STAMP
    try:
        slot.mkdir()
    except FileExistsError:
        new = False
    else:
        new = True
    fs.directory(slot)
    # Acquiring DELETE without SHARE_DELETE excludes other holders even if
    # their reads have already finished. The object stays pinned during work.
    with ExitStack() as stack:
        scope = fs._Pin(slot, fs._stamp(slot), True)
        stack.callback(scope.close)
        fs._plain_stream(slot, True)
        if new:
            with marker.open("xb") as stream:
                stream.write(_token(slot, kind))
                stream.flush()
                os.fsync(stream.fileno())
        expected = _token(slot, kind)
        mark = fs._stamp(marker)
        if mark[0] or mark[3] != len(expected):
            raise ValueError("Неизвестная временная папка.")
        fs._plain_stream(marker, False)
        receipt = fs._Pin(marker, mark, True)
        stack.callback(receipt.close)
        if receipt.checksum(ctypes.create_string_buffer(1024)) != sha256(expected).hexdigest():
            raise ValueError("Не подтверждён владелец временной папки.")
        _empty(slot, kind, expected, mark, campaign)
        if kind == 'stage':
            identity = _id(slot)
            _staging.add(identity)
        try:
            yield slot
        finally:
            if kind == 'stage':
                _staging.discard(identity)
            _empty(slot, kind, expected, mark, campaign)
            receipt.retire()
            scope.retire()
