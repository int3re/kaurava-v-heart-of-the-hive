"""Build Kaurava V once, check that same tree, then promote by rename."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import os
import sys
import child19
import workspace19 as work

ROOT = Path(__file__).resolve().parent
MODULE = "KauravaNative"
LABEL = "0.19.4 preview"
STAMP = "verified.json"
OLD = "verified-before-publish"


def identity(path):
    work._simple(path)
    if {p.name for p in path.iterdir()} != {"k5-build.txt", MODULE + ".module", "Mod"}:
        raise ValueError(f"Unexpected top-level files in {path}")
    if not (path / "Mod/Data").is_dir():
        raise ValueError("Missing game data")
    entries = []
    folders = [work._extended(path)]
    while folders:
        here = folders.pop()
        work._simple(here)
        for node in here.iterdir():
            rel = node.relative_to(work._extended(path)).as_posix()
            if node.is_dir():
                work._simple(node)
                folders.append(node)
                entries.append((rel + "/", 0, ""))
            else:
                stat = work._simple(node, directory=False)
                if node.suffix.lower() in (".cmp", ".sav", ".rec", ".profile"):
                    raise ValueError(f"Unexpected save, refusing to rotate {node}")
                h = sha256()
                with node.open("rb") as stream:
                    for part in iter(lambda: stream.read(1024 * 1024), b""):
                        h.update(part)
                entries.append((rel, stat.st_size, h.hexdigest()))
    tag = (path / "k5-build.txt").read_text("ascii").strip()
    return dict(schema="k5-verified-v1", build=tag, files=sum(bool(x[2]) for x in entries),
                sha256=sha256(json.dumps(sorted(entries), separators=(",", ":")).encode()).hexdigest())


def verify(directory):
    work._simple(directory)
    if {f.name for f in directory.iterdir()} != {STAMP, MODULE}:
        raise ValueError("Existing output contains files outside the verified build")
    marker = directory / STAMP
    if work._simple(marker, directory=False).st_size > 512:
        raise ValueError("Unexpected build marker")
    state = json.loads(marker.read_text("utf8"))
    if state != identity(directory / MODULE):
        raise ValueError("Existing build has changed. Its files have been preserved.")
    return state


def recover(parent, scratch):
    """Previous output is never inside a disposable directory until a commit."""
    work.validate(parent)
    if scratch != parent / "temp/build/files":
        raise ValueError("Recovery requires the active build session")
    work._verify(scratch.parent, parent)
    old, active = parent / OLD, parent / "current"
    if os.path.lexists(old):
        verify(old)
        if os.path.lexists(active):
            verify(active)
            # Free the previous, already superseded tree before a new build.
            with work.session("build-retired", base=parent) as trash:
                old.rename(trash / "prior-finished")
        else:
            old.rename(active)
    if os.path.lexists(active):
        verify(active)


def verify_current():
    parent = work.root()
    with work._lock(parent, "build"):
        return verify(parent / "current")


def promote(parent, scratch):
    """Keep the live installation and its one installer rollback independent."""
    work.validate(parent)
    if scratch != parent / "temp/build/files":
        raise ValueError("Publication must use the active build session")
    work._verify(scratch.parent, parent)
    incoming, active, old = scratch / "publish", parent / "current", parent / OLD
    new = verify(incoming)
    if new["build"] != LABEL or os.path.lexists(old):
        raise ValueError("Unexpected candidate or pending transaction")
    if os.path.lexists(active):
        prior = verify(active)
        if new == prior:
            return new
        active.rename(old)
    try:
        incoming.rename(active)
        if verify(active) != new:
            raise ValueError("Published files changed")
    except BaseException:
        # Never blindly remove a user change during publication.
        if os.path.lexists(active) and verify(active) == new and not incoming.exists():
            active.rename(incoming)
        if not os.path.lexists(active) and os.path.lexists(old):
            verify(old)
            old.rename(active)
        raise
    if os.path.lexists(old):
        verify(old)
        old.rename(scratch / "prior-verified")
    return new


def run():
    priv = Path(os.environ["K5_SOURCE_ROOT"])
    if not priv.is_absolute() or not (priv / "assets").is_dir():
        raise ValueError("K5_SOURCE_ROOT must contain the original build inputs")
    parent = work.root()
    deps = work._absolute(os.environ.get("K5_MODS_ROOT", parent / "resources/Mods"))
    for folder in (priv, deps, Path(os.environ["GAME"])):
        if not folder.is_absolute() or folder.resolve().is_relative_to(parent / "temp"):
            raise ValueError(f"Keep inputs outside scratch: {folder}")
    for name in ("FreeUI", "Tyranids", "Tyranids_Art"):
        work._simple(deps / name)
    with work.session("build") as scratch:
        recover(parent, scratch)
        staging = scratch / "publish"
        staging.mkdir()
        dst = staging / MODULE
        env = dict(os.environ, K5_OUTPUT=str(dst), K5_JOB_DIR=str(scratch), K5_MODS_ROOT=str(deps),
                   K5_REPORT_DIR=str(scratch), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        for script, args in (("check_source.py", ["--lua"]), ("native.py", []),
                             ("qa_native.py", []), ("qa7.py", [])):
            print("Running", script, flush=True)
            child19.run(scratch, [sys.executable, "-B", "-u", str(ROOT / "src" / script), *args],
                        env=env, cwd=ROOT / "src", check=True)
        record = identity(dst)
        if record["build"] != LABEL:
            raise ValueError("Unexpected candidate version")
        with (staging / STAMP).open("x", encoding="ascii") as output:
            json.dump(record, output)
        print("Verified", promote(parent, scratch), flush=True)
    return 0


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--verify", action="store_true", help="Read the last successful output without rebuilding")
    group.add_argument("--recover", action="store_true", help="Recover interrupted jobs and publication")
    options = cli.parse_args()
    if options.verify:
        print("Verified", verify_current())
    elif options.recover:
        with work.session("build") as tmp:
            root = work.root()
            recover(root, tmp)
            print("Recovered", verify(root / "current") if (root / "current").exists() else "no build")
    else:
        raise SystemExit(run())
