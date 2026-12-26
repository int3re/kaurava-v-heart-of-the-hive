"""Verify live team materials, controller isolation and WHM identity against a local build."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import shutil
import struct
import numpy as np

from world3d import walk
import artwork
import battle_gear12
import carapace7 as colors
import choice17
import living15
import remesh15


def _median(art, name, layer):
    """Sample BC2 blocks where the unmodified WTP mask exposes one team colour."""
    src = art / colors.SHARE
    raw = (src / (name + ".rsh")).read_bytes()
    attrs, pixels = [b for tag, _, _, b, _ in walk(raw) if tag in ("DATAATTR", "DATADATA")]
    kind, w, h, levels = struct.unpack("<4I", attrs)
    assert kind == 10 and w % 4 == h % 4 and levels > 1
    wtp = (src / (name + "_default.wtp")).read_bytes()
    mask, = (b[8:] for tag, _, _, b, _ in walk(wtp)
             if tag == "DATAPTLD" and struct.unpack_from("<I", b)[0] == layer)
    assert len(mask) == w * h
    idx = np.nonzero(np.frombuffer(mask, dtype=np.uint8) > 80)[0][::11]
    x, y = idx % w, idx // w
    blocks = np.frombuffer(pixels, dtype="<u4", count=w * h // 4).reshape(-1, 4)
    samples = blocks[(y // 4) * (w // 4) + x // 4]
    endpoints = samples[:, 2]
    first = endpoints & 65535
    last = endpoints >> 16
    selector = (samples[:, 3] >> (2 * ((y % 4) * 4 + x % 4))) & 3
    k = np.array([0., 1., 1/3., 2/3.])[selector, None]

    def rgb(v):
        return np.stack([(v >> 11) * (255/31), ((v >> 5) & 63) * (255/63), (v & 31) * (255/31)], axis=1)
    values = rgb(first) * (1-k) + rgb(last) * k
    selected = values[values.max(axis=1) > 32]
    assert len(selected) > 50
    return tuple(int(k) for k in np.rint(np.median(selected, axis=0)))


def _tones(mods):
    art = mods / colors.ART
    for name in ("hivetyrant", "hormagaunt"):
        red, shell, bone = [_median(art, name, layer) for layer in (0, 1, 3)]
        assert red[0] > 3 * max(red[1:]) and max(shell) < 70
        assert bone[0] > bone[1] > bone[2] > 100
        print("Source mask samples", name, red, shell, bone)
    weapon = _median(art, "hivetyrantweapon", 0)
    assert weapon[0] > 3 * max(weapon[1:])
    print("Source weapon sample", weapon)


def _armour(out):
    # Same Tyrant pass as living15.build, without preparing the other buildings.
    def points(obj):
        return next(x.positions[:886] for x in obj.meshes if x.name == "basebody")
    ref = points(remesh15.read((out / colors.MODELS[0]).read_bytes()))
    X = np.c_[ref, np.ones(len(ref))]
    for rel in colors.MODELS:
        path = out / rel
        obj = remesh15.read(path.read_bytes())
        warp = np.linalg.lstsq(X, points(obj), rcond=None)[0]
        assert np.max(np.abs(X @ warp - points(obj))) < .0001
        living15.tyrant(obj, warp)
        path.write_bytes(remesh15.write(obj))


def run(mods, base, work):
    if not __debug__:
        raise RuntimeError("run with Python assertions enabled")
    _tones(mods)
    work.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=work, prefix="tyrant_test_") as folder:
        out = Path(folder) / "Data"
        for root, rel in ((base, colors.RACE), (base, colors.PALETTE), (mods / colors.NIDS, colors.EBP)):
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / rel, out / rel)
        (out / colors.FE).mkdir(parents=True, exist_ok=True)
        (out / "art/ui/swf").mkdir(parents=True, exist_ok=True)
        artwork.cameras(out / colors.FE, mods)
        colors.build(mods, out)
        battle_gear12._visual_controller(out)
        remesh15.build(out)
        _armour(out)
        remesh15.check(out)
        choice17.build(mods, out)
        colors.check(mods, out)
        assert sorted(x.name for x in (out/colors.SHARE).iterdir())==["k5titan_fe.rsh","k5titan_feweapon.rsh"]
        assert (out / colors.PALETTE).read_bytes() == (base / colors.PALETTE).read_bytes()

        def reject(rel, invalid):
            path = out / rel
            good = path.read_bytes()
            assert good != invalid
            try:
                path.write_bytes(invalid)
                with redirect_stdout(StringIO()):
                    colors.check(mods, out)
            except AssertionError:
                return
            finally:
                path.write_bytes(good)
            raise AssertionError(f"missed stale colour binding in {rel}")

        old = (colors.SHARE / "k5titan_fe").as_posix().encode()
        new = (colors.SHARE / "hivetyrant").as_posix().encode()
        assert len(old) == len(new)
        for rel in colors.MODELS:
            actual = (out / rel).read_bytes()
            binding = new if rel == colors.MODELS[0] else old
            expected = (base / rel).read_bytes().replace(old, binding).replace(new, binding)
            assert actual == expected, rel
            model = remesh15.read(actual)
            bindings = [m.name for mesh in model.meshes for m in mesh.materials]
            assert len(bindings) == 28 and set(bindings) == {binding.decode(), binding.decode() + "weapon"}
            whe = rel.with_suffix(".whe")
            if rel.name != "k5_frontend.whm":
                assert (out / whe).read_bytes() == (base / whe).read_bytes()
            reject(rel, actual.replace(binding, old if binding == new else new))
        reject(colors.RACE, (out / colors.RACE).read_bytes().replace(b'"Moloch"', b'"Leviathan"'))
        reject(colors.RACE, (out / colors.RACE).read_bytes().replace(b'ApplyTeamColours = true', b'ApplyTeamColours = false'))
        reject(colors.PALETTE, (mods / colors.NIDS / colors.PALETTE.parent / "Leviathan.teamcolour").read_bytes())
        colors.check(mods, out)
        print("COLOUR PASS - three intact models, 84 mesh bindings, 6 negative tests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="existing full Mod/Data for read-only references")
    parser.add_argument("work", type=Path, help="directory for isolated temporary files")
    args = parser.parse_args()
    run(Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods", args.data, args.work)
