"""Bounded build and QA scratch space. No discovery of user/game profiles.

Everything removable lives in one explicitly marked, locked slot under temp.
A successful publication must move its output out of the slot before exit.
"""
from contextlib import contextmanager
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import child19

OWNER = b"K5-work-v1"
NAME = re.compile(r"[a-z][a-z0-9-]{0,35}")
TEMP_VARS = ("TEMP", "TMP", "TMPDIR")


Busy = child19.Busy


def _simple(p, *, directory=True):
    info = p.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (getattr(info, "st_file_attributes", 0) & 0x400 or not expected(info.st_mode)
            or (not directory and info.st_nlink != 1)):
        raise ValueError(f"Unmanaged or linked entry in scratch space: {p}")
    return info


def _absolute(path):
    p = Path(path)
    if (not p.is_absolute() or p == Path(p.anchor) or ".." in p.parts
            or (os.name == "nt" and (str(p).startswith("\\\\") or
                p.drive.upper() == os.environ.get("SystemDrive", "C:").upper()))):
        raise ValueError("K5 work requires an absolute path on a non-system local volume")
    for item in reversed([p, *p.parents]):
        if os.path.lexists(item):
            _simple(item)
    if p.resolve() != p:
        raise ValueError(f"Redirected work path: {p}")
    return p


def _folder(path):
    path.mkdir(exist_ok=True)
    _simple(path)
    return path


def initialize(path):
    path = _absolute(path)
    path.mkdir(exist_ok=True, parents=True)
    _absolute(path)
    marker = path / ".k5-owner"
    if not os.path.lexists(marker):
        if any(path.iterdir()):
            raise ValueError("Only an empty directory can become a K5 work root")
        with marker.open("xb") as stream:
            stream.write(OWNER)
    return validate(path)


def validate(path):
    path = _absolute(path)
    marker = path / ".k5-owner"
    if _simple(marker, directory=False).st_size != len(OWNER) or marker.read_bytes() != OWNER:
        raise ValueError(f"Unknown K5 owner marker under {path}")
    return path


def root(base=None):
    if base is not None:
        p = _absolute(base)
        # Explicit work directories may contain unrelated data. Only a
        # dedicated empty/known child can be enrolled.
        if os.path.lexists(p / ".k5-owner"):
            return validate(p)
        return initialize(p / ".k5-work")
    setting = os.environ.get("K5_WORK_ROOT")
    if not setting:
        raise ValueError("Set K5_WORK_ROOT and run workspace19.py init once")
    return validate(setting)


@contextmanager
def _lock(parent, name):
    if not NAME.fullmatch(name):
        raise ValueError("Invalid job name")
    path = _folder(parent / "locks") / (name + ".lock")
    if os.path.lexists(path):
        _simple(path, directory=False)
    with path.open("a+b") as lock:
        _simple(path, directory=False)
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            def take():
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            def release():
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def take():
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            def release():
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        try:
            take()
        except OSError as exc:
            raise Busy(f"Job {name} is already running") from exc
        try:
            yield
        finally:
            lock.seek(0)
            release()


def _signature(path):
    return child19.identity(path, _simple(path))


def _marker(slot, parent):
    return {"owner": OWNER.decode(), "name": slot.name,
            "root": _signature(parent), "directory": _signature(slot),
            "files": _signature(slot / "files")}


def _verify(slot, parent, *, allow_finished=False):
    validate(parent)
    _simple(parent / "temp")
    if slot.parent != parent / "temp" or not NAME.fullmatch(slot.name):
        raise ValueError("Invalid session path")
    _simple(slot)
    marker = slot / ".session"
    if _simple(marker, directory=False).st_size > 512:
        raise ValueError(f"Oversized session marker: {slot}")
    info = json.loads(marker.read_text("ascii"))
    if allow_finished and not os.path.lexists(slot / "files"):
        # A previous cleanup may have stopped between deleting the empty
        # data directory and deleting the marker. Only finish that pair.
        pair = info.get("files") if isinstance(info, dict) else None
        if (not isinstance(pair, list) or len(pair) != 2 or
                not all(type(v) is int for v in pair)):
            raise ValueError(f"Unknown final session marker: {slot}")
        expected = {"owner": OWNER.decode(), "name": slot.name,
                    "root": _signature(parent), "directory": _signature(slot),
                    "files": pair}
    else:
        expected = _marker(slot, parent)
    if info != expected:
        raise ValueError(f"Unrecognized work item: {slot}")
    return marker


def _extended(path):
    if os.name == "nt" and not str(path).startswith("\\\\?\\"):
        return Path("\\\\?\\" + str(path))
    return path


def _remove(slot, parent):
    marker = _verify(slot, parent, allow_finished=True)
    if any(item.name not in (".session", "files") for item in slot.iterdir()):
        raise ValueError(f"Unexpected sibling inside work item: {slot}")
    data = slot / "files"
    if os.path.lexists(data):
        _simple(data)
        child19.ensure_idle(data)
        # Preflight the complete tree before removing the first file. Never
        # use recursive deletes on roots supplied by a caller or a test.
        files, folders = [], []
        tree = _extended(data)
        stack = [tree]
        while stack:
            folder = stack.pop()
            _simple(folder)
            folders.append(folder)
            with os.scandir(folder) as listing:
                for e in listing:
                    node = Path(e.path)
                    if folder != tree and os.path.normcase(e.name) == ".k5-child":
                        # Parallel tools can hold separate leases in nested
                        # directories. Match the original (non-extended)
                        # spelling used by child19 when it stamped the file.
                        # A single active or unrecognized lease protects the
                        # whole session, including already visited siblings.
                        child19.ensure_idle(data / folder.relative_to(tree))
                    if e.is_dir(follow_symlinks=False):
                        _simple(node)
                        stack.append(node)
                    else:
                        info = _simple(node, directory=False)
                        files.append((node, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
        _verify(slot, parent)
        for node, volume, number, size, updated in files:
            if tree not in node.parents:
                raise ValueError(f"Outside the session: {node}")
            info = _simple(node, directory=False)
            if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (volume, number, size, updated):
                raise ValueError(f"Scratch entry changed: {node}")
            node.unlink()
        for folder in reversed(folders):
            _simple(folder)
            folder.rmdir()
    _verify(slot, parent, allow_finished=True)
    if set(slot.iterdir()) != {marker}:
        raise ValueError(f"New files appeared during cleanup: {slot}")
    marker.unlink()
    slot.rmdir()


def _reap(parent, omit=None):
    temp = _folder(parent / "temp")
    removed = []
    for slot in temp.iterdir():
        if slot.name == omit or not NAME.fullmatch(slot.name):
            continue
        try:
            _simple(slot)
            if not os.path.lexists(slot / ".session"):
                continue
            with _lock(parent, slot.name):
                _remove(slot, parent)
                removed.append(slot.name)
        except Busy:
            continue
        except (OSError, ValueError) as exc:
            print(f"Protected {slot.name}: {exc}", file=sys.stderr)
    return removed


def recover(base=None):
    return _reap(root(base))


@contextmanager
def session(name, *, base=None):
    """Reuse a single exclusively held job directory. Recover abandoned jobs."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("Invalid job name")
    parent = root(base)
    with _lock(parent, name):
        _reap(parent, name)
        slot = parent / "temp" / name
        if os.path.lexists(slot):
            _simple(slot)
            _remove(slot, parent)
        slot.mkdir()
        try:
            files = _folder(slot / "files")
            with (slot / ".session").open("x", encoding="ascii") as marker:
                json.dump(_marker(slot, parent), marker)
        except BaseException:
            if (slot / "files").is_dir() and not any((slot / "files").iterdir()):
                _simple(slot / "files")
                (slot / "files").rmdir()
            if not any(slot.iterdir()):
                slot.rmdir()
            raise
        prior = {k: os.environ.get(k) for k in TEMP_VARS}
        previous = tempfile.tempdir
        try:
            for key in TEMP_VARS:
                os.environ[key] = str(files)
            tempfile.tempdir = str(files)
            yield files
        finally:
            tempfile.tempdir = previous
            for key, value in prior.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            _remove(slot, parent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    init = cmd.add_parser("init")
    init.add_argument("location", nargs="?", type=Path)
    cmd.add_parser("recover")
    run = cmd.add_parser("run")
    run.add_argument("job")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == "init":
        print(initialize(args.location or os.environ["K5_WORK_ROOT"]))
    elif args.action == "recover":
        print("Recovered", recover())
    else:
        argv = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        if not argv:
            parser.error("Provide a test command")
        with session(args.job) as tmp:
            env = dict(os.environ, K5_JOB_DIR=str(tmp), PYTHONDONTWRITEBYTECODE="1")
            return child19.run(tmp, argv, env=env, check=False).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
