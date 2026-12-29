"""Tiny offline lease tests. Every simulated job lives under a work.session."""
import os
from pathlib import Path
import subprocess as sp
import sys
import time
from unittest import mock

import child19 as child
import workspace19 as work

HERE = Path(__file__).resolve().parent
PY = [sys.executable, "-B", "-I", "-c"]
WORKER = """
from pathlib import Path
import time
Path("ready").touch()
deadline = time.monotonic() + 15
while not Path("release").exists() and time.monotonic() < deadline:
    time.sleep(.025)
"""
OWNER = """
import os, subprocess as sp, sys, threading, time
import child19, workspace19
with workspace19.session("interrupted") as files:
    (files / "earlier").write_bytes(b"keep")
    if sys.argv[2] == "nested":
        files = files / "workers" / "guest"
        files.mkdir(parents=True)
    def abandon():
        while not (files / "ready").exists():
            time.sleep(.01)
        os._exit(47)
    threading.Thread(target=abandon, daemon=True).start()
    child19.run(files, [sys.executable, "-B", "-I", "-c", sys.argv[1]], cwd=files,
                stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
"""


def require(cond):
    if not cond:
        raise AssertionError("Unexpected child lease state")


def reject(error, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except error:
        return
    raise AssertionError(f"Expected {error.__name__}")


def normal(files):
    marker = files / ".k5-child"
    child.ensure_idle(files)
    reject(ValueError, child.ensure_idle, Path("relative"))
    reject(ValueError, child.ensure_idle, files / "missing")
    reject(ValueError, child.ensure_idle, files / "..")
    options = dict(cwd=files, check=True, capture_output=True, text=True)
    if os.name == "nt":
        options["startupinfo"] = sp.STARTUPINFO()
    ret = child.run(files, PY + ["import sys; print(sys.stdin.read())"],
                    input="ok", **options)
    require(ret.stdout.strip() == "ok" and not marker.exists())
    proxy = child.Proxy(files)
    require(proxy.DEVNULL == sp.DEVNULL and proxy.TimeoutExpired is sp.TimeoutExpired)
    ret = proxy.run(PY + ["from pathlib import Path; print(Path('.k5-child').is_file())"],
                    stdin=proxy.DEVNULL, **options)
    require(ret.stdout.strip() == "True" and not marker.exists())
    reject(proxy.CalledProcessError, proxy.run, PY + ["raise SystemExit(13)"], **options)
    if os.name == "nt":
        require(not options["startupinfo"].lpAttributeList["handle_list"])
    reject(sp.CalledProcessError, child.run, files, PY + ["raise SystemExit(13)"], **options)
    reject(sp.TimeoutExpired, child.run, files, PY + ["import time; time.sleep(3)"],
           timeout=.1, **options)
    reject(FileNotFoundError, child.run, files, [str(files / "missing.exe")], **options)
    require(not marker.exists())
    marker.write_bytes(b"unknown")
    reject(ValueError, child.ensure_idle, marker)
    reject(ValueError, child.ensure_idle, files)
    reject(ValueError, child.run, files, PY + ["raise SystemExit(1)"])
    require(marker.read_bytes() == b"unknown")
    marker.unlink()


def orphan(root, nested=False):
    base = root / "temp/interrupted/files"
    files = base / "workers/guest" if nested else base
    sibling = base / "earlier"
    marker = files / ".k5-child"
    owner = sp.run([sys.executable, "-B", "-c", OWNER, WORKER, "nested" if nested else "root"],
                   cwd=HERE, timeout=20)
    try:
        require(owner.returncode == 47 and (files / "ready").exists())
        stamp = (base.parent / ".session").read_bytes()
        reject(child.Busy, child.ensure_idle, files)
        reject(child.Busy, child.run, files, PY + ["pass"])
        reject(work.Busy, work.session("interrupted").__enter__)
        require(marker.is_file())
        require(work.recover() == [] and (files / "ready").exists())
        require(sibling.read_bytes() == b"keep" and (base.parent / ".session").read_bytes() == stamp)
    finally:
        if files.is_dir():
            (files / "release").touch()
            deadline = time.monotonic() + 18
            while True:
                try:
                    child.ensure_idle(files)
                    break
                except child.Busy:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(.025)
    original = marker.read_bytes()
    marker.write_bytes(original + b"bad")
    reject(ValueError, child.ensure_idle, files)
    reject(ValueError, work.session("interrupted").__enter__)
    require(sibling.read_bytes() == b"keep" and (base.parent / ".session").read_bytes() == stamp)
    marker.write_bytes(original)
    copy = files / "copy"
    os.link(marker, copy)
    try:
        reject(ValueError, child.ensure_idle, files)
    finally:
        copy.unlink()
    marker.rename(copy)
    try:
        marker.write_bytes(original)
        reject(ValueError, child.ensure_idle, files)
    finally:
        marker.unlink()
        copy.rename(marker)
    child.ensure_idle(files)
    require(work.recover() == ["interrupted"] and not base.parent.exists())


def main():
    with work.session("child-check") as outer:
        root = work.initialize(outer / "isolated")
        with mock.patch.dict(os.environ, K5_WORK_ROOT=str(root)):
            with work.session("normal") as files:
                normal(files)
            orphan(root)
            orphan(root, nested=True)
            with work.session("interrupted") as fresh:
                require(not list(fresh.iterdir()))
    print("child19: normal, failures, timeout, hard exit, root and nested orphans, recovery, tampering OK")


if __name__ == "__main__":
    main()
