"""Offline proof of point-owner selection. Does not launch the game."""
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
import argparse
import struct
import os

from battle_gear12 import _actions
from world3d import walk
from sga import SGA
import flag17 as f

VANILLA = {
    "ork_race", "chaos_marine_race", "space_marine_race", "guard_race", "necron_race",
    "tau_race", "eldar_race", "dark_eldar_race", "sisters_race",
}


def _parse(raw):
    records = [(tag, name.rstrip(b"\0").decode("latin1"), body)
               for tag, name, _, body, _ in walk(raw)]
    actions, = (_actions(b) for tag, _, b in records if tag == "DATAACTS")
    races = {}
    for tag, name, b in records:
        if tag != "DATACLAS" or b"flag_race" not in b:
            continue
        assert struct.unpack_from("<2I", b) == (2, 9) and b[8:17] == b"flag_race"
        length, = struct.unpack_from("<I", b, 21)
        race = b[25:25+length].decode("ascii")
        assert race not in races
        races[race] = name
    return actions, races, records


def _select(chain, condition):
    for action, mode, check in chain:
        if (mode in (0, 1) and check == condition) or mode == 2:
            return action
    raise AssertionError("no point fallback")


def _cloth(art, mesh, name):
    assert name.encode() in mesh
    side = art if isinstance(art, bytes) else art.read_bytes()
    panel, = (struct.unpack("<4f", b) for tag, _, _, b, _ in walk(side) if tag == "DATAPTBN")
    width, height = next(struct.unpack("<2I", b) for tag, _, _, b, _ in walk(side) if tag == "DATAINFO")
    x, y, w, h = panel
    assert min(x, y) >= 0 and w > 0 and h > w and x+w <= width and y+h <= height


def _verify(src, dest, op=False):
    old, old_races, original = _parse(src)
    new, races, actual = _parse(dest)
    # Discard build metadata and the modified action lists. Everything else,
    # including all original race comparisons, motion data and sound, must match.
    def keep(records):
        return [(tag, n, b) for tag, n, b in records
                if not tag.startswith("FOLD") and tag not in ("DATAACTS", "DATAFBIF")
                and (op or n != f.CONDITION)]
    assert keep(original) == keep(actual)
    assert races[f.RACE] == f.CONDITION
    assert races == {**old_races, f.RACE: f.CONDITION}
    assert "ork_race" in races and races["ork_race"] != f.CONDITION
    if op:
        assert old.keys() == new.keys()
        assert {k for k in old if old[k] != new[k]} == set(f.OP_LINKS)
        for key, (previous, replacement) in f.OP_LINKS.items():
            assert old[key][0] == new[key][0] and len(old[key][1]) == len(new[key][1])
            for before, after in zip(old[key][1], new[key][1]):
                if before[2] == f.CONDITION:
                    assert before[0] == previous and after == (replacement, before[1], f.CONDITION)
                else:
                    assert before == after
        assert _select(new["vis_all"][1], f.CONDITION) == "ref_default"
        assert _select(new["captured"][1], f.CONDITION) == "point_captured"
        assert _select(new["vis_point_console"][1], f.CONDITION) == "vis_console"
        assert _select(new["vis_all"][1], races["tyranid_race"]) == "ref_splinterfleet"
        return len(old_races)-1

    assert set(old_races) == VANILLA
    assert new.keys() - old.keys() == {"k5_capturing", "k5_captured"}
    assert {k for k in old if old[k] != new[k]} == set(f.PHASES)
    for phase in f.PHASES:
        assert new[phase][0] == old[phase][0]
        chain, expected = new[phase][1], old[phase][1]
        assert [x for x in chain if x[2] != f.CONDITION] == expected
        for race in VANILLA | {"unknown_race"}:
            actual_owner = _select(chain, races.get(race))
            assert actual_owner == _select(expected, old_races.get(race))
        action = _select(chain, f.CONDITION)
        assert action == ("k5_captured" if phase == "captured" else "k5_capturing")
        assert ("ref_guard", 3, "") in new[action][0]
        assert ("flag_idle_overlay", 3, "") in new[action][0]
        assert ("ref_orks", 3, "") not in new[action][0]
    return len(VANILLA) * len(f.PHASES)


def run(game, mods, baseline, work, converter=None):
    if not __debug__:
        raise RuntimeError("run with Python assertions enabled")
    work.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=work, prefix="flag_") as folder:
        def make(name, source, op):
            out = Path(folder) / name / "Data"
            for rel in (f.ICON, f.TEAM):
                dst = out / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                copyfile(baseline / rel, dst)
            f.build(game, source, out, texconv=converter, include_op=op)
            f.check(game, source, out, include_op=op)
            assert (out / f.ICON).read_bytes() == (baseline / f.ICON).read_bytes()
            assert (out / f.TEAM).read_bytes() == f._team((baseline / f.TEAM).read_bytes())
            assert not (out / "attrib").exists()
            return out

        clean = make("clean", Path(folder) / "empty", None)
        forced = make("pack", mods, False)
        art = SGA(game / "W40k/W40kData-Whm-Definitive.sga")
        cloth = SGA(game / "W40k/W40kData-SharedTextures-Definitive.sga")
        slot = "art/ebps/races/imperial_guard/texture_share/ig_strategicpflag"
        total = 0
        for rel, src, op in f._controllers(game, mods, False):
            _cloth(cloth.read(slot + "_default.wtp"), art.read(rel.with_suffix(".whm").as_posix()), slot)
            blob = (clean / rel).read_bytes()
            total += _verify(src, blob)
            assert blob == (forced / rel).read_bytes()
        assert total == 81
        print("DE PASS - 81 original race choices, 9 Tyranid branches, all three cloth slots")
        if (mods / f.OP / f.OP_WHE).is_file():
            extra = make("extra", mods, None)
            for path in clean.rglob("*"):
                if path.is_file():
                    assert path.read_bytes() == (extra / path.relative_to(clean)).read_bytes()
            dep = mods / f.OP
            slot = "art/ebps/races/default/texture_share/default_banner"
            _cloth(dep / (slot + "_default.wtp"), (dep / f.OP_WHE.with_suffix(".whm")).read_bytes(), slot)
            count = _verify((dep / f.OP_WHE).read_bytes(), (extra / f.OP_WHE).read_bytes(), True)
            print("OP PASS -", count, "other race bindings intact, only three Tyranid links changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="staged Mod/Data containing the K5 race icon and Moloch")
    parser.add_argument("work", type=Path, help="temporary test directory")
    parser.add_argument("--texconv", type=Path)
    args = parser.parse_args()
    run(Path(os.environ["GAME"]), Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods",
        args.data, args.work, args.texconv)
