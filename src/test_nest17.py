"""Offline regression for the two K5 stronghold buildings. No running game needed."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import shutil
import struct

from battle_gear12 import _read, _write, _table, _pack, _string
import organisms14 as org
import hiveqa14
from sga import SGA


def components(blob):
    return {org._extension(value): value for value in _table(_read(blob)).values()}


def reference(game):
    archive = SGA(game / "DXP2/DXP2Data.sga")
    for bp, campaign, api in (
        ("npc_necron_resurrection_beacon", "necron", "Entity_CreateBuildingMarker"),
        ("npc_necron_possession_beacon", "necron", "Entity_CreateBuildingMarker"),
        ("npc_necron_chronometron_beacon", "necron", "Entity_CreateBuildingMarker"),
        ("npc_necron_veil_beacon", "necron", "Entity_CreateBuildingMarker"),
        ("npc_infiltration_spotter", "tau", "Entity_CreateBuildingPosition"),
    ):
        data = components(archive.read("attrib/ebps/races/npc/structures/" + bp + ".rgd"))
        assert "structure" in data and "structure_buildable" not in data and "cost" not in data
        ui = _table(data["ui"][1])
        assert not _string(ui[org.HOTKEY])
        lines = archive.read("scenarios/sp/stronghold_" + campaign + ".scar").decode("latin1").splitlines()
        assert any(api + "(" in ln and bp in ln and not ln.lstrip().startswith("--") for ln in lines)
    print("REFERENCE PASS - five NPC objects with campaign building placement calls")


def run(base, work):
    def stage(rel):
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / rel, dest)

    def rejected(label):
        try:
            with redirect_stdout(StringIO()):
                org.check(out)
        except (ValueError, AssertionError, KeyError):
            return
        raise AssertionError("missed invalid object " + label)

    if not __debug__:
        raise RuntimeError("run with Python assertions enabled")
    reference(Path(os.environ["GAME"]))
    hiveqa14.check(base)
    work.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=work, prefix="nest_test_") as folder:
        out = Path(folder) / "Data"
        stage(Path("attrib/racebps/tyranids_race.rgd"))
        for f in (base / org.BUILD_MENU).glob("tyranids_*.rgd"):
            stage(f.relative_to(base))
        originals = {p.name: p.read_bytes() for p in (out / org.BUILD_MENU).glob("*.rgd")}
        assert len(originals) == 10
        org.build(out)
        for f in (base / org.MODELS).glob("k5synapse.*"):
            stage(f.relative_to(base))
        stage(org.MODELS / "k5nursery.whm")
        org.check(out)
        assert {p.name: p.read_bytes() for p in (out / org.BUILD_MENU).glob("*.rgd")} == originals
        count = 0
        for name, (source, *_) in org.OBJECTS.items():
            f = out / org.STRUCTURES / (name + ".rgd")
            blob = f.read_bytes()
            old = base / org.BUILD_MENU / f.name
            if old.exists():
                a, b = components(old.read_bytes()), components(blob)
                assert a.keys() - b.keys() == {"structure_buildable", "cost"} and not b.keys() - a.keys()
                assert {k for k in b if b[k] != a[k]} == {"ui"}
                before, after = _table(a["ui"][1]), _table(b["ui"][1])
                assert {k for k in before if before[k] != after[k]} == {org.UI_INDEX}
            for offset in (org.BUILD_MENU, Path("attrib/ebps/races/npc/backup")):
                stale = out / offset / f.name
                stale.parent.mkdir(parents=True, exist_ok=True)
                stale.write_bytes(blob)
                rejected("duplicate " + str(offset))
                stale.unlink()
                count += 1
            donor = _table(_read(originals["tyranids_" + source + ".rgd"]))
            for field in ("structure_buildable", "cost", "ui", "structure"):
                root = _table(_read(blob))
                key = next(k for k, v in donor.items() if org._extension(v) == field)
                if field == "structure":
                    del root[key]
                elif field == "ui":
                    ui = _table(root[org.UI][1])
                    ui[org.HOTKEY] = _table(donor[org.UI][1])[org.HOTKEY]
                    root[org.UI] = 100, _pack(ui)
                else:
                    root[key] = donor[key]
                _write(f, blob, _pack(dict(sorted(root.items()))))
                rejected(field)
                f.write_bytes(blob)
                count += 1
            menu = out / org.BUILD_MENU / ("tyranids_" + source + ".rgd")
            root = _table(_read(originals[menu.name]))
            ui = _table(root[org.UI][1])
            ui[org.UI_INDEX] = 0, struct.pack("<f", 0.0)
            root[org.UI] = 100, _pack(ui)
            _write(menu, originals[menu.name], _pack(root))
            rejected("displaced normal building")
            menu.write_bytes(originals[menu.name])
            count += 1
        with redirect_stdout(StringIO()):
            org.check(out)
        print("NEST PASS - both isolated buildings, ten unchanged donors,", count, "negative tests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="existing full Mod/Data for read-only references")
    parser.add_argument("work", type=Path, help="location for temporary isolated files")
    args = parser.parse_args()
    run(args.data, args.work)
