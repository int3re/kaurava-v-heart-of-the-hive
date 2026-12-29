"""Small offline lifecycle tests. Never use a game, launcher or user profile."""
from pathlib import Path
import tempfile
from unittest import mock
import os
import subprocess
import sys
import workspace19 as work

HERE = Path(__file__).resolve().parent


def require(cond):
    if not cond:
        raise AssertionError("Unexpected workspace result")


def reject(fn, errors=(ValueError, OSError)):
    try:
        fn()
    except errors:
        return
    raise AssertionError("Unexpected cleanup or invalid work path accepted")


def abandoned(name, directory):
    code = ("import os, workspace19 as w\n"
            "with w.session(" + repr(name) + ") as p:\n"
            " (p/'partial.txt').write_text('partial')\n"
            " os._exit(47)\n")
    ret = subprocess.run([sys.executable, "-B", "-c", code], cwd=HERE,
                         env=dict(os.environ, K5_WORK_ROOT=str(directory)))
    require(ret.returncode == 47)


def main():
    if os.name == 'nt':
        # Blender embeds a Python which only reports partial identities.
        from types import SimpleNamespace
        directory = HERE.lstat()
        low = SimpleNamespace(st_dev=directory.st_dev & 0xffffffff,
                              st_ino=directory.st_ino & 0xffffffffffffffff)
        require(work.child19.identity(HERE, low) == work._signature(HERE))
        low.st_ino ^= 1
        reject(lambda: work.child19.identity(HERE, low))
    with work.session("workspace-check") as raw:
        top = Path(raw)
        parent = work.initialize(top / "isolated")
        other = top / "unique"
        other.write_bytes(b"keep")
        with mock.patch.dict(os.environ, K5_WORK_ROOT=str(parent)):
            env = dict(os.environ)
            for value in ("", "a/b", "..", "c:", "build\\job", "w" * 37):
                reject(lambda: work.session(value).__enter__())
            reject(lambda: work.initialize(top))
            reject(lambda: work.validate(top))
            reject(lambda: work.initialize(Path("../invalid")))
            for error in (None, OSError, KeyboardInterrupt, SystemExit):
                try:
                    with work.session("quick") as job:
                        require(job == parent / "temp/quick/files" and not list(job.iterdir()))
                        require(all(Path(os.environ[x]) == job for x in work.TEMP_VARS))
                        require(Path(tempfile.gettempdir()) == job)
                        (job / "tmp").mkdir()
                        (job / "tmp/sample").write_text("partial")
                        if error:
                            raise error()
                except BaseException as exc:
                    require(type(exc) is error)
                require(not job.parent.exists())
                require(all(os.environ.get(k) == env.get(k) for k in work.TEMP_VARS))
            with work.session("outer") as outer:
                with work.session("inner") as inner:
                    require(outer.exists() and inner.exists())
                    reject(lambda: work.session("outer").__enter__(), (work.Busy,))
                    require(work.recover() == [])
                require(outer.exists() and not inner.exists())
            abandoned("interrupted", parent)
            require((parent / "temp/interrupted/files/partial.txt").exists())
            with work.session("next") as q:
                require(q.is_dir() and not (parent / "temp/interrupted").exists())
            abandoned("repeat", parent)
            with work.session("repeat") as q:
                require(not list(q.iterdir()))
            unidentified = parent / "temp/protected"
            unidentified.mkdir()
            (unidentified / "source.py").write_text("protected")
            reject(lambda: work.session("protected").__enter__())
            require((unidentified / "source.py").read_text() == "protected")
            abandoned("changed", parent)
            marker = parent / "temp/changed/.session"
            copy = marker.read_bytes()
            marker.write_bytes(b"{}")
            reject(lambda: work.session("changed").__enter__())
            require((parent / "temp/changed/files/partial.txt").is_file())
            marker.write_bytes(copy)
            require(work.recover() == ["changed"])
            abandoned("replaced", parent)
            slot = parent / "temp/replaced"
            original = slot / "files"
            original.rename(top / "original")
            original.mkdir()
            (original / "unique").write_bytes(b"keep")
            reject(lambda: work.session("replaced").__enter__())
            require((original / "unique").read_bytes() == b"keep")
            original.rename(top / "replaced-files")
            (top / "original").rename(original)
            require(work.recover() == ["replaced"])
            abandoned("finished", parent)
            finished = parent / "temp/finished/files"
            (finished / "partial.txt").unlink()
            finished.rmdir()
            require(work.recover() == ["finished"])
            try:
                with work.session("linked") as job:
                    os.link(other, job / "external")
            except ValueError:
                require((job / "external").is_file() and other.read_bytes() == b"keep")
                (job / "external").unlink()
            else:
                raise AssertionError("Hard link was not protected")
            require(work.recover() == ["linked"])
            with work.session("explicit", base=top / "separate") as job:
                require(top / "separate/.k5-work" in job.parents)
            require(not job.parent.exists() and other.read_bytes() == b"keep")
            if os.name == "nt":
                reject(lambda: work.validate(Path(os.environ["SystemDrive"] + "/unrelated")))
        print("PASS workspace | success, errors, interrupts, hard exit, recovery, locks, "
              "invalid roots, markers, links, nested sessions and previous temp environment")


if __name__ == "__main__":
    main()
