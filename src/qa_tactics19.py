"""Solo tactics tests. No game launch, save files, network or live orders."""
from pathlib import Path
import os
import re
import struct
import sys

from lupa.lua51 import LuaRuntime

import hq17
import tactics19


RULE = Path("scar/winconditions/K5Brood.scar")
ORDINARY = set(range(36)) - {0, 1, 3, 6, 10, 11, 14, 15, 16, 18, 22, 23, 24, 26, 30, 31}
FOES = (
    ("guard_race", "guard_hq", "guard_squad_lemanruss", "guard_squad_hellhound", "brood"),
    ("ork_race", "ork_hq", "ork_squad_tankbusta", "ork_squad_nob", "brood"),
    ("chaos_marine_race", "chaos_hq", "chaos_squad_obliterator", "chaos_squad_raptor", "synapse"),
    ("space_marine_race", "space_marine_hq", "space_marine_squad_predator", "space_marine_squad_assault", "synapse"),
    ("eldar_race", "eldar_hq", "eldar_squad_fire_dragon", "eldar_squad_banshees", "synapse"),
    ("necron_race", "monolith", "necron_heavy_destroyer_squad", "necron_pariah_squad", "heavy"),
    ("tau_race", "tau_hq", "tau_hammerhead_gunship_squad", "tau_fire_warrior_squad", "heavy"),
    ("dark_eldar_race", "dark_eldar_hq", "dark_eldar_squad_ravager", "dark_eldar_squad_wych", "synapse"),
    ("sisters_race", "sisters_hq", "sisters_squad_celestian", "sisters_squad_immolator_tank", "brood"),
)
GUARD = FOES[0]
CASES = """
    missing paused ally coop paired wrong_owner defence two_people extra_foe third_team guest
    wrong_race unknown dead hq_lost hq_unfinished reversed stronghold same_id same_team unknown_coop
    other_site hidden stale wiped distant hero film orbital late_join swapped short_req short_power cap
    hq_tech busy pending unfinished no_queue collision not_here refuse broken lost move_interrupted loaded
    transfer lost_sight jammed blocked expired autocannon laser no_weapon old_weapon reject_weapon poor
    foreign_layout bounded horde idle_only finished exit resume resume_exit resume_moved
""".split()
HEAVIES = ["tyranids_squad_" + name for name in (
    "carnifex", "carnifex_khazi", "carnifex_skiller", "carnifex_uber", "trygon"
)] + ["k5_tyranids_squad_carnifex"]


def verify(scar):
    if not __debug__:
        raise RuntimeError("Enable assertions for tactical QA")
    fixture = Path(__file__).with_name("test_tactics19.lua").read_bytes()
    cases = [("all_maps", i, GUARD) for i in range(36)]
    cases += [("profile", 34, foe) for foe in FOES]
    cases += [(name, 34, GUARD) for name in CASES]
    cases += [(name, site, GUARD) for name in ("new_team", "east") for site in range(32, 36)]
    cases += [("bp_" + name, 34, GUARD) for name in HEAVIES]
    for name, site, foe in cases:
        vm = LuaRuntime(register_eval=False, register_builtins=False)
        vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
        vm.execute(fixture)
        vm.execute(scar)
        try:
            assert vm.globals().testTactics19(name, site, site in ORDINARY, *foe)
        except Exception as error:
            raise AssertionError((name, site, foe[0])) from error
    print(f"TACTICS PASS | {len(cases)} Lua cases, 9 factions, 36 territory gates, 8 posts")
    return len(cases)


def _costs(db):
    import battle_gear12 as rgd

    def nested(data, *path):
        for key in path:
            tag, raw = data[key]
            assert tag == 100
            data = rgd._table(raw)
        return data

    def number(data, key):
        tag, raw = data[key]
        assert tag == 0
        return struct.unpack_from("<f", raw)[0]

    def read(rel):
        return rgd._table(rgd._read(db.read("attrib/" + rel + ".rgd")))

    def cost(table):
        values = nested(table, 0xE7056DB7)
        return number(values, 0xE330DA1C), number(values, 0x150FB7E0), number(table, 0x0338164A)

    crew = read("ebps/races/guard/troops/guard_heavy_weapons_team")
    assert cost(nested(crew, 0xE3506FDF, 0x8A6E8012)) == (225, 50, 40)
    cap = nested(read("sbps/races/guard/guard_heavy_weapons_team_squad"), 0x0F0E2BE3)
    assert (number(cap, 0x4FA5F61A), number(cap, 0x0688D643)) == (2, 0)
    for name, expected in (("autocannon", (75, 30, 26)), ("lasgun", (50, 50, 20))):
        assert cost(nested(read(f"weapon/guard_{name}_heavy_weapons_team"), 0xE7056DB7)) == expected


def _blueprints(data, code):
    from sga import SGA

    root = Path(os.environ["GAME"])
    db = SGA(root / "DXP3/DXP3Data.sga")
    symbols = (root / "Tools/ScarDoc/function_list.htm").read_text("utf16")
    for func in set(re.findall(r"\b([A-Z]\w+_\w+)\(", code)):
        assert func.startswith("K5") or f'name="{func}"' in symbols, func
    assert b"SCMD_Entrench" in db.read("scenarios/sp/meta_introscenes6.scar")
    for word in ("SQUADSTATEID_Idle", "RT_Requisition", "RT_Power", "CT_SquadCap"):
        assert word in symbols, word
    for name in HEAVIES:
        assert (data / f"attrib/sbps/races/tyranids/{name}.rgd").is_file(), name
    rosters = {Path(key).stem: key.split("/")[3] for key in db.files
               if key.startswith("attrib/sbps/races/") and key.endswith(".rgd")}
    hqs = {Path(key).stem: key.split("/")[3] for key in db.files
           if key.startswith("attrib/ebps/races/") and "/structures/" in key and key.endswith(".rgd")}
    vm = LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("function Scar_AddInit() end")
    vm.execute(code)
    for race, hq, *_ in FOES:
        profile = vm.globals().K5T19_Profile(race)
        assert profile.hq == hq
        for line in (profile.heavy, profile.line):
            assert len(line) == 3
            for i in range(1, len(line) + 1):
                assert rosters[line[i]] == hqs[hq], (race, line[i])
    barracks = db.read("attrib/ebps/races/guard/structures/guard_infantry.rgd")
    assert rb"sbps\races\guard\guard_heavy_weapons_team_squad.lua" in barracks
    team = db.read("attrib/sbps/races/guard/guard_heavy_weapons_team_squad.rgd")
    assert rb"sbpextensions\squad_entrench_ext.lua" in team
    assert rb"addons\addon_guard_hq_1.lua" in team
    assert b"guard_heavy_weapon_team_entrenched_squad_sp" in team
    gun = db.read("attrib/ebps/races/guard/troops/guard_heavy_weapons_team_entrenched_sp.rgd")
    for name in ("autocannon", "lasgun"):
        assert f"weapon\\guard_{name}_heavy_weapons_team.lua".encode("ascii") in gun
    _costs(db)


def check(data, scar=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for tactical QA")
    data = Path(data)
    if scar is None:
        scar = (data / RULE).read_text("ascii")
    sp = data / "scenarios/sp"
    keys = re.findall(r'"([^"]+)"', re.search(r"(?s)Territories\s*=\s*\{(.*?)--\[\[",
                      (sp / "kaurava.map").read_text("latin1"))[1])
    assert len(keys) == 36 and set(hq17.eligible(sp, keys)) == ORDINARY
    text = tactics19.script(sp, keys)
    assert scar.count(text) == 1, "Tactics missing or stale in the combined campaign rule"
    assert not re.search(r"\b(?:Squad_Create|Squad_Spawn|Squad_ForceUpgradeWeapons|Cpu_Lock\w*|"
                         r"Player_(?:Set|Add)\w+|FOW_\w+|World_Set\w+)\s*\(", text)
    _blueprints(data, text)
    return verify(scar)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        verify(tactics19.template([""] * 32 + list(tactics19.MAPS)))
    else:
        check(Path(sys.argv[1]))
