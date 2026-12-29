"""Offline release-candidate checks in an isolated profile.

No service calls, game launch, process tools or setup executable. Inputs only
supply reads. This module never obtains the active profile from the registry.
The temporary package contains selected files, not a distribution.
"""
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
import argparse
import os
import random
import shutil
import struct
import sys
import zipfile

import bundle
import deps16
import legacy16
import make_payload
import setup_core as api

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workspace19


def reject(fn):
    try:
        fn()
    except (ValueError, RuntimeError, FileNotFoundError, FileExistsError):
        return
    raise AssertionError("unexpected success")


def codec():
    rng = random.Random(1717)
    for n in (1, 5, 24, 32, 49, 288, 2341, 42451):
        base = rng.randbytes(n)
        for out in (base, base[::-1], base[:n//2]+b"K5"+base[n//2:], base*2, bytes(n), rng.randbytes(210)):
            delta = make_payload.delta(base, out)
            assert bundle.rebuild(base, delta, len(out)) == out
            reject(lambda: bundle.rebuild(base, delta, len(out)+1))
    for path in ("../save.txt", "C:" + "/data.fda", "Mod/../file.dds", "/Mod/data.dds",
                 "Mods/a.exe", "Mod/Data/./a.rgd", "a/. /test.ai"):
        reject(lambda: bundle.validate_path(path))
    print("Codec PASS - 48 pairs, seven rejected paths", flush=True)


def _literal_length(delta):
    n, pos = 0, len(bundle.MAGIC)
    while pos < len(delta):
        off, length = struct.unpack_from("<II", delta, pos)
        pos += 8
        if off == 0xffffffff:
            n += length
            pos += length
    assert pos == len(delta)
    return n


def _sample(game, mods, stage, overlay, root):
    local = make_payload.Local(game, {name: mods / name for name in deps16.NAMES})
    payload = root / "partial-test.bin"
    rows = []
    missing = []
    paths = ["k5-build.txt", "KauravaNative.module", "Mod/Data/scenarios/sp/kaurava.map",
             "Mod/Data/scar/winconditions/K5Brood.scar", "Mod/Data/scar/winconditions/annihilate.scar"]
    paths += ["Mod/Data/" + rel for rel in sorted(bundle.SPECIAL)]
    with zipfile.ZipFile(payload, "x") as archive:
        for rel in paths:
            src = local.find(rel)
            original = local.read(*src) if src else None
            file = stage / rel
            if not file.exists() and overlay is not None and (overlay/rel).is_file():
                file = overlay / rel
            if file.is_file():
                raw = file.read_bytes()
            else:
                # A partially built stage may not yet have the final overlay.
                # Exercise the original archive lookup and report this clearly.
                assert src and src[0] in ("DXP3", "DXP3WHM", "W40KWHM")
                raw = original
                missing.append(rel)
            data = raw
            row = dict(file=rel, sha=bundle.digest(raw), size=len(raw))
            if src:
                base = bundle.patch_base(src[0], original)
                data = make_payload.delta(base, raw, compact=src[0]=="Engine")
                assert bundle.rebuild(base, data, len(raw)) == raw
                if src[0] == "Engine":
                    print("Engine screen literals", _literal_length(data), "of", len(raw), flush=True)
                    assert _literal_length(data) < len(raw) / 3
                row["input"] = [*src, bundle.digest(original)]
            row["item"] = bundle.digest(data)
            make_payload.add(archive, row["item"], data)
            rows.append(row)
    index = dict(name=bundle.MOD, format=1, files=rows, version=bundle.VERSION,
                 bytes=payload.stat().st_size, payload=deps16.checksum(payload).lower())
    bundle.validate_index(index)
    reject(lambda: local.find("Mod/Data/"+bundle.POINT_OP))
    reject(lambda: local.read("Engine", bundle.REINFORCE))
    reject(lambda: local.read("DXP3WHM", bundle.MENU))
    reject(lambda: local.read("W40KWHM", next(iter(bundle.POINT_WHE))))
    reject(lambda: local.read("DXP3WHM", next(iter(bundle.POINT_WHM))))
    for row in rows:
        rel = row["file"].lower().removeprefix("mod/data/")
        if rel in bundle.SPECIAL:
            assert tuple(row["input"][:2]) == bundle.SPECIAL[rel]
            wrong = {**index, "files":[{k:v for k,v in x.items() if k != "input"} if x is row else x for x in rows]}
            reject(lambda: bundle.validate_index(wrong))
    print("Archive patch PASS. Source-only lookups pending final overlay:", missing, flush=True)
    return index, payload


def test_update(game, mods, baseline, reference, stage, overlay, work=None, release=None):
    if not __debug__:
        raise RuntimeError("run with Python assertions enabled")
    if (stage / "k5-build.txt").read_text("ascii").strip() not in bundle.BUILD_MARKERS:
        raise ValueError(f"Expected a {bundle.VERSION} target, not a legacy source")
    codec()
    # Pure samples. Never invoke tasklist or another executable in QA.
    from types import SimpleNamespace
    for status, response in ((0, b'"W40k.exe","131"'), (1, b""), (0, b"")):
        result = SimpleNamespace(returncode=status, stdout=response)
        with patch.object(api.subprocess, "run", return_value=result):
            if status or response:
                reject(api.ensure_closed)
            else:
                api.ensure_closed()
    source_marker = legacy16.installed_marker(baseline)
    assert source_marker in legacy16.SOURCES
    source_version = source_marker.split()[0]
    count = legacy16.verify_reference(reference, source_marker)
    others = sorted(set(legacy16.SOURCES) - {source_marker})
    for other in others:
        reject(lambda: legacy16.verify_reference(reference, other))
        reject(lambda: legacy16.verify(baseline, lambda _: None, other))
    assert legacy16.verify(baseline, lambda _: None, source_marker) == count
    assert api.valid(game)
    print("Reference PASS -", source_marker, count, "files. Cross-version mismatch rejected.", flush=True)
    # Keep positional work compatible. Unmarked explicit locations receive
    # their own private child. Never enroll or clean a supplied source tree.
    base = work.absolute() if work is not None else workspace19.root()
    for source in (game, mods, baseline, stage, overlay, release):
        if source is not None and base.resolve().is_relative_to(source.resolve()):
            raise ValueError("Keep package scratch outside the release and source trees")
    with workspace19.session("package", base=base) as temp, ExitStack() as stack:
        stack.enter_context(patch.object(deps16, "prepare", side_effect=AssertionError("unexpected dependency preparation")))
        stack.enter_context(patch.object(api.subprocess, "run", side_effect=AssertionError("unexpected process launch")))
        profile = api.long_path(temp / "Тест длинного пути с пробелами и кириллицей" / api.PROFILE)
        assert profile.resolve() == profile and profile != mods.parent
        target = profile / "Mods"
        target.mkdir(parents=True)
        if release is None:
            index, payload = _sample(game, mods, stage, overlay, profile)
        else:
            index = api.read(release / "build.json")
            payload = release / bundle.PACK
            assert api.verify_files(index, stage, lambda _: None) == len(index["files"])
        before = profile / "Profiles" / "Test" / "Singleplayer" / "SaveGames" / "sentinel.dat"
        before.parent.mkdir(parents=True)
        before.write_bytes(b"untouched test save")
        unrelated = target / "OtherMod" / "sample.txt"
        unrelated.parent.mkdir()
        unrelated.write_bytes(b"other")
        dest = target / bundle.MOD
        shutil.copytree(baseline, dest, copy_function=shutil.copyfile)
        # The reference install can also be inside a deep test directory.
        mods = api.long_path(mods)
        for name in deps16.NAMES:
            source = mods / name
            assert deps16.tree_hash(source) in (legacy16.DEPS[name], api.OLDER_TYRANIDS)
            shutil.copytree(source, target / name, copy_function=shutil.copyfile)
        if deps16.tree_hash(target / "Tyranids") == api.OLDER_TYRANIDS:
            points = "objective_points_SS"
            assert deps16.tree_hash(mods / points) == api.OLDER_POINTS
            shutil.copytree(mods / points, target / points, copy_function=shutil.copyfile)

        def report(_):
            pass

        def run(action="install", stop=lambda: None, package=payload):
            return api.operate(action, game, None, report, profile, index, package, stop=stop)

        def blocked():
            raise RuntimeError("game running")

        def unchanged():
            assert before.read_bytes() == b"untouched test save"
            assert unrelated.read_bytes() == b"other"

        status = run("verify")
        assert source_version in status and bundle.VERSION in status
        tag = dest / "k5-build.txt"
        original_marker = tag.read_bytes()
        for text in (*others, source_marker + " modified", bundle.VERSION):
            tag.write_bytes(text.encode("ascii"))
            reject(run)
            reject(lambda: run("verify"))
        tag.write_bytes(original_marker)
        reject(lambda: run(stop=blocked))
        reject(lambda: run("remove", stop=blocked))
        # If both verified legacy forms can be reproduced locally, verify
        # the Objective Points set and then exercise the clean dependency layout.
        predecessor = target / "Tyranids" / "Tyranids.module"
        if deps16.tree_hash(target / "Tyranids") == api.OLDER_TYRANIDS:
            legacy = predecessor.read_bytes()
            predecessor.write_bytes(deps16.without_objective(legacy))
            assert deps16.tree_hash(target / "Tyranids") == legacy16.DEPS["Tyranids"]
            assert source_version in run("verify")
            print("Dependency PASS - verified both recognized layouts", flush=True)
        extra = dest / "custom.txt"
        extra.write_bytes(b"extra")
        reject(run)
        extra.rename(profile / "extra.txt")
        marker = dest / "KauravaNative.module"
        backup_text = marker.read_bytes()
        marker.write_bytes(b"changed")
        reject(run)
        marker.write_bytes(backup_text)
        marker.rename(profile / "missing.module")
        reject(run)
        (profile / "missing.module").rename(marker)
        altered = target / "FreeUI" / "FreeUI.module"
        good = altered.read_bytes()
        altered.write_bytes(b"edited")
        reject(run)
        altered.write_bytes(good)
        altered.parent.rename(profile / "missing")
        reject(run)
        (profile / "missing").rename(altered.parent)
        corrupt = profile / "corrupt.bin"
        corrupt.write_bytes(b"broken")
        reject(lambda: run(package=corrupt))
        assert not (profile / "KauravaV-Backups").exists()
        assert legacy16.verify(dest, report, source_marker) == count
        unchanged()
        print("Guards PASS - process, edited, missing and extra files, dependency and payload failures", flush=True)

        calls = []
        def collision():
            calls.append(1)
            if not dest.exists():
                blocked()
        with patch.object(api, "rotate_backups") as rotation:
            reject(lambda: run(stop=collision))
            rotation.assert_not_called()
        assert len(calls) >= 3 and legacy16.verify(dest, report, source_marker) == count
        original = api.verify_files
        failed = []
        def interrupt(index, folder, report):
            if folder == dest:
                failed.append(1)
                raise ValueError("simulated failure after activation")
            return original(index, folder, report)
        with patch.object(api, "verify_files", interrupt), patch.object(api, "rotate_backups") as rotation:
            reject(run)
            rotation.assert_not_called()
        assert failed and legacy16.verify(dest, report, source_marker) == count
        assert not list(profile.glob("K5-rollback-*")) and not list(profile.glob("K5-stage-*"))
        unchanged()
        print("Rollback PASS - interruption before publication and after activation", flush=True)
        completed = []
        rotate = api.rotate_backups
        def checked_rotation(folder, reporter, *, keep, dry_run, stop):
            assert folder == profile and not dry_run
            assert api.verify_files(index, dest, report) == len(index["files"])
            result = rotate(folder, reporter, keep=keep, dry_run=dry_run, stop=stop)
            completed.append((keep, result))
            return result
        with patch.object(api, "rotate_backups", checked_rotation):
            message = run()
        assert source_version in message and bundle.VERSION in message and "KauravaV-Backups" in message
        backups = list((profile / "KauravaV-Backups").glob("before-*/KauravaNative"))
        assert len(backups) == 1 and legacy16.verify(backups[0], report, source_marker) == count
        (kept, result), = completed
        assert kept == backups[0] and result["kept"] == kept.parent.name and not result["removed"]
        assert rotate(profile, report)["kept"] == kept.parent.name
        assert backups[0].parent.name.startswith(f"before-{bundle.VERSION.split('-')[0]}-from-{source_version}-")
        assert str(len(index["files"])) in run("verify")
        assert "Готово" in run()
        run("remove")
        assert not dest.exists() and backups[0].is_dir()
        paused, = (profile / "KauravaV-Backups").glob("disabled-*/KauravaNative")
        before_resume = paused.lstat()
        assert "Установлено" in run()
        assert os.path.samestat(before_resume, dest.lstat()) and not paused.parent.exists()
        assert api.verify_files(index, dest, report) == len(index["files"])
        assert legacy16.verify(kept, report, source_marker) == count
        unchanged()
        print("Update PASS - verified full legacy backup, idempotent install, archive, restore, sentinel files unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("game", "mods", "baseline", "reference", "stage"):
        parser.add_argument(key, type=Path)
    parser.add_argument("work", type=Path, nargs="?", help="optional scratch parent, defaults to K5_WORK_ROOT")
    parser.add_argument("--work", "-work", dest="work_override", type=Path)
    parser.add_argument("--overlay", type=Path)
    parser.add_argument("--release", type=Path, help="existing full build.json and payload directory")
    parser.add_argument("--also", type=Path, nargs=2, metavar=("BASELINE","REFERENCE"),
                        action="append", default=[],
                        help="test a further baseline and index pair, repeat for each extra release")
    parser.add_argument("--all-sources", action="store_true", help="require every supported baseline")
    args = parser.parse_args()
    if args.work_override is not None:
        if args.work is not None:
            parser.error("Pass either positional work or --work")
        args.work = args.work_override
    versions = [(args.baseline,args.reference), *args.also]
    markers = {legacy16.installed_marker(b) for b, _ in versions}
    if None in markers or len(markers) != len(versions):
        parser.error("Unrecognized or duplicate previous release")
    if args.all_sources and markers != set(legacy16.SOURCES):
        parser.error("Include each supported baseline via --also BASELINE REFERENCE")
    for baseline, reference in versions:
        test_update(args.game,args.mods,baseline,reference,args.stage,args.overlay,args.work,args.release)
