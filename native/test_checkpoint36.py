"""Exercise an offline Kaurava V 0.19 checkpoint on Win64 with Lua 5.0.3.

Run test_checkpoint36.ps1 -Save <copy.cmp> -OwnershipRoot <ownership> in a
managed K5 workspace. The checkpoint must be from the first Basin victory
on Easy with wings and one hired Warrior brood. Only the strategic state is
recorded. The subsequent attack, callbacks and both peers are test doubles.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import runpy
import struct

from test_bridge34 import HERE, need, reference, runtime19, tool, work

SRC = HERE.parent / "src"
GUARD = "k5_tyranids_squad_warrior"
WINGS = "tyranids_hivetyrant_wings_research"


def check_data(data):
    # Use local staged data only. Do not execute files supplied by the caller.
    import battle_gear12 as gear

    def text(rel):
        # The retail territory list contains a commented block of NIS names.
        raw = (data / "scenarios/sp" / rel).read_text("latin1")
        return re.sub(r"--\[\[.*?\]\]|--[^\n]*", "", raw, flags=re.S)

    def block(content, name):
        match = re.search(r"^" + name + r"\s*=\s*\{(.*?)^\}", content, re.M | re.S)
        need(match, "Missing " + name)
        return match[1]

    def attr(rel):
        return gear._table(gear._read((data / "attrib" / (rel + ".rgd")).read_bytes()))

    marker = (data.parent.parent / "k5-build.txt").read_bytes().strip()
    need(marker in (b"0.19.0 preview", b"0.19.1 preview", b"0.19.2 preview", b"0.19.3 preview", b"0.19.4 preview", b"0.19.5 preview", b"0.19.6 preview", b"0.19.7 preview", b"0.20.0 preview", b"0.20.4 preview", b"0.20.5 preview",b"0.21.0 preview",b"0.21.2 preview",b"0.21.3 preview"),
         "Expected staged Kaurava V 0.19.0, 0.19.1, 0.19.2, 0.19.3, 0.19.4, 0.19.5, 0.19.6, 0.19.7, 0.20.0, 0.20.4, 0.20.5, 0.21.0, 0.21.2 or 0.21.3 preview")
    campaign = text("kaurava.map")
    sites = re.findall(r'^\s*"([^"]+)"', block(campaign, "Territories"), re.M)
    need(len(sites) == 36 and sites[31:] == ["K5_Hive", "K5_Pool", "K5_Spores", "K5_Ruins", "K5_Wastes"],
         "Province mapping changed")
    pool = text("k5_pool.ter")
    rewards = re.findall(r'Race\s*=\s*"tyranids_race",\s*Blueprint\s*=\s*"(\w+)",\s*Count\s*=\s*(\d+)',
                         block(pool, "VictoryBonusSquads"))
    need(rewards == [(GUARD, "1")] and 'MissionFileAttacking = "4p_k5_terraces"' in pool
         and re.search(r'NeighborTerritories\s*=\s*\{[^}]*"K5_Ruins"', pool)
         and 'MissionFileAttacking = "4p_k5_breakwater"' in text("k5_ruins.ter"),
         "Basin reward or next route changed")
    race = text("races/tyranids_race.race")
    need(re.findall(r"^EasyStartingRequisition\s*=\s*(\d+)", campaign, re.M) == ["900"]
         and re.findall(r"^\s*" + GUARD + r"\s*=\s*(\d+)", block(race, "BonusSquadCosts"), re.M) == ["475"],
         "Check campaign influence and guard price")
    slots = re.findall(r'Research\s*=\s*"(\w+)"', block(race, "WarGear"))
    need(len(slots) == 10 and slots[5] == WINGS, "Wings slot changed")
    rows = gear._modifier_rows(gear._table(attr("research/" + WINGS)[gear.MODIFIERS][1]))
    effects = [(gear._name(row), gear._string(row[gear.TARGET]), struct.unpack_from("<f", row[gear.VALUE][1])[0])
               for _, row in rows]
    for effect in (("enable_squad_jump", gear.SQUAD + gear.SUFFIX, 1.0),
                   ("default_weapon_modifier_hardpoint4", gear.TITAN + gear.SUFFIX, 1.0)):
        need(effects.count(effect) == 1, "Missing or duplicate campaign wing modifier")
    squad = attr("sbps/races/tyranids/" + GUARD)
    caps = gear._table(squad[0x0F0E2BE3][1])
    need(all(caps[k] == (0, bytes(4)) for k in (0x0688D643, 0x4FA5F61A)), "Guard consumes population")
    entry = gear._table(gear._table(squad[0xE5E5A333][1])[0x885F1978][1])
    need(gear._string(entry[0x5ABB4D2B]).lower().replace("\\", "/") ==
         "ebps/races/tyranids/troops/tyranids_warrior.lua", "Wrong Warrior loadout")
    packed = runtime19.script()
    need((data / runtime19.PATH).read_bytes() == packed, "Staged co-op API differs from sources")
    rules = (data / "scar/winconditions/K5Brood.scar").read_text("latin1")
    for script in ("K5Brood.scar", "K5Gear.scar", "K5Escort.scar"):
        original = (SRC / script).read_text("ascii")
        if script == "K5Brood.scar":
            original = runtime19.attach(original)
        need(rules.count(original.strip()) == 1, "Different staged " + script)
    return packed


def run(args):
    need(__debug__, "Keep RGD assertions enabled")
    root = work.root()
    os.environ.setdefault("K5_MODS_ROOT", str(root / "resources/Mods"))
    save = args.save.absolute()
    data = work._absolute((args.data or root / "current/KauravaNative/Mod/Data").absolute())
    owners = work._absolute(args.owners.absolute())
    lua = (args.lua or root / "resources/lua-5.0.3.tar.gz").absolute()
    for path in (save, lua):
        work._absolute(path.parent)
        work._simple(path, directory=False)
    for item in (save, owners, data, lua):
        need(not item.is_relative_to(root / "temp"), "Keep inputs outside managed temporary files")
    need(save.suffix.lower() == ".cmp" and 0 < work._simple(save, directory=False).st_size <= 1024**2,
         "Use an ordinary strategic save copy")
    raw = save.read_bytes()
    stamp = hashlib.sha256(raw).hexdigest()
    need(not args.sha256 or stamp == args.sha256.lower(), "Checkpoint digest mismatch")
    with work.session("checkpoint36") as lab:
        packed = check_data(data)
        import progression13
        progress = progression13.report(save)
        need(progress["active_slots"] == [1] and progress["research_ids"] == (3732,)
             and progress["estimated_unused"] == 0, "Expected first promotion spent on wings")
        reference(lab, lua)
        for src in (HERE / "test_world20.lua", HERE / "test_points23.lua", SRC / "K5Brood.scar",
                    SRC / "K5Gear.scar", SRC / "K5Escort.scar"):
            (lab / src.name).write_bytes(src.read_bytes())
        (lab / "K5Coop19.scar").write_bytes(packed)
        tool(lab, "cl.exe", "/nologo", "/std:c++17", "/W4", "/WX", "/utf-8", "/EHsc", "/permissive-",
             "/Od", f"/I{owners}/include", f"/I{HERE}", "/external:Iinclude", "/external:W0",
             HERE / "test_checkpoint36.cpp", owners / "src/ownership.cpp", "ref50.lib", "/Fe:checkpoint36.exe")
        fake_battle = runpy.run_path(str(HERE / "test-host17.py"))["battle"]
        grid = data / "scenarios/sp/4p_k5_breakwater.sgb"
        need(0 < work._simple(grid, directory=False).st_size <= 1024**2, "Unexpected test map size")
        # No private .cmp, profile path, or generated save appears on disk.
        payload = "\n".join([raw.hex(), fake_battle(34), fake_battle(35), grid.read_bytes().hex()]) + "\n"
        result = tool(lab, lab / "checkpoint36.exe", input_data=payload.encode("ascii"))
        need(hashlib.sha256(save.read_bytes()).hexdigest() == stamp, "Source checkpoint changed")
        print(result.decode("ascii").strip())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--save", type=Path, required=True)
    cli.add_argument("--sha256", help="Optional expected digest of the local copy")
    cli.add_argument("--owners", type=Path, required=True)
    cli.add_argument("--data", type=Path, help="Verified staged Mod/Data directory")
    cli.add_argument("--lua", type=Path, help="Reference Lua 5.0.3 source archive")
    run(cli.parse_args())
