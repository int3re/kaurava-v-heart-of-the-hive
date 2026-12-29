"""Local AI overlays for K5. Apply after squad generation, alongside ai16.

Only two AI declarations are staged. No edits to weapons, squads, player stats,
existing power values, AI difficulty, or initialization of the base AI manager.
"""
from pathlib import Path
import re

LOADER = Path("ai/races/raceloader.ai")
CHAOS = Path("ai/races/chaos_marine_race/info/chaosunitstats.ai")
# Existing AI threat bands for the new support and siege creatures.
BROOD19 = {"zz_k5_tervigon_squad": "tyranids_squad_carnifex",
           "zz_k5_hierophant_squad": "tyranids_squad_trygon"}
PROFILES = {
    **BROOD19,
    "ork_squad_fighta_bomba_noff_sp_dxp3": "ork_squad_fighta_bomba",
    "ork_squad_fighta_bomba_sp_dxp3": "ork_squad_fighta_bomba",
    "ork_squad_warboss_sp_dxp3_enemy": "ork_squad_warboss_advance_sp",
    "ork_squad_trukk_sp_dxp3": "ork_squad_trukk",
    "necron_lord_squad_sp": "necron_lord_squad",
    "necron_lord_squad_sp_deceiver": "necron_lord_squad",
    "necron_basic_warrior_squad_dxp3_sp": "necron_basic_warrior_squad",
    "necron_wraith_squad_sp_dxp3": "necron_wraith_squad",
    "necron_restored_monolith_squad_sp_dxp3": "necron_restored_monolith_squad",
    "chaos_squad_rhino_sp_dxp3": "chaos_squad_rhino",
    "chaos_squad_sorcerer_sp_dxp3": "chaos_squad_sorcerer",
    "space_marine_squad_assault_sp_dxp3": "space_marine_squad_assault",
    "space_marine_squad_rhino_sp_dxp3": "space_marine_squad_rhino",
    "sisters_squad_canoness_advance_sp": "sisters_squad_canoness",
    "sisters_squad_exorcist_tank_sp_dxp3": "sisters_squad_exorcist_tank",
    "sisters_squad_living_saint_sp_dxp3": "sisters_squad_living_saint",
    "sisters_squad_rhino_sp_dxp3": "sisters_squad_rhino",
    "eldar_squad_falcon_grav_tank_sp_dxp3": "eldar_squad_falcon_grav_tank",
    "eldar_squad_fire_prism_sp_dxp3": "eldar_squad_fire_prism",
    "eldar_squad_nightwing_elite_sp_dxp3": "eldar_squad_nightwing",
    "eldar_squad_vypers_sp_dxp3": "eldar_squad_vypers",
    "eldar_squad_warp_spider_sp_dxp3": "eldar_squad_warp_spider",
    "dark_eldar_squad_dais_of_destruction_sp_dxp3": "dark_eldar_squad_dais_of_destruction",
    "dark_eldar_squad_hellion_sp_dxp3": "dark_eldar_squad_hellion",
    "dark_eldar_squad_raider_sp_dxp3": "dark_eldar_squad_raider",
    "dark_eldar_squad_scourge_sp_dxp3": "dark_eldar_squad_scourge",
    "tau_crisis_suit_squad_sp_dxp3": "tau_crisis_suit_squad",
    "tau_fire_warrior_squad_clone_sp": "tau_fire_warrior_squad",
    "tau_vespid_auxiliary_squad_sp_dxp3": "tau_vespid_auxiliary_squad",
    "tyranids_squad_hive_tyrant_hg_dxp3": "tyranids_squad_hive_tyrant",
}
# Only aliases of actual units. No automated suffix stripping or invented
# values for narrative markers, cinematics or units with no known base.
for _unit in ("hormagaunt", "termagant", "genestealer", "warrior", "ravener", "lictor",
              "gargoyle", "zoanthropes", "carnifex"):
    _bp = "tyranids_squad_" + _unit
    PROFILES["k5_" + _bp] = _bp
    if _unit in ("hormagaunt", "termagant", "genestealer", "warrior"):
        PROFILES["k5_aux_" + _bp] = _bp


def _profiles():
    lines = []
    for alias, base in sorted(PROFILES.items()):
        lines.append(f"    if UnitStrengths.{alias} == nil then")
        lines.append(f"        UnitStrengths.{alias} = UnitStrengths.{base}")
        if base in ("tyranids_squad_warrior", "space_marine_squad_assault", "eldar_squad_warp_spider",
                    "dark_eldar_squad_hellion", "dark_eldar_squad_scourge",
                    "tau_fire_warrior_squad", "tau_vespid_auxiliary_squad"):
            lines.append(f"        if LeaderStrengths.{alias} == nil then")
            lines.append(f"            LeaderStrengths.{alias} = LeaderStrengths.{base}")
            lines.append("        end")
        lines.append("    end")
    return ("\n".join(lines)+"\n").encode("ascii")


def _loader(raw):
    start = raw.index(b"function RaceLoader:InitGlobalRaceInfo()")
    end = raw.index(b"\nend", start)
    body = raw[start:end]
    if body.count(b"return true") != 1 or body.count(b"oRace:LoadGlobalInfo()") != 1:
        raise ValueError("Unexpected AI loader")
    pos = raw.rindex(b"\n", start, start + body.index(b"return true")) + 1
    if pos < start + body.index(b"oRace:LoadGlobalInfo()"):
        raise ValueError("Global race tables are not initialized")
    nl = b"\r\n" if b"\r\n" in body else b"\n"
    return raw[:pos] + _profiles().replace(b"\n", nl) + raw[pos:]


def _cultist(raw):
    import gfx
    archive = gfx.a
    squad = "chaos_squad_cultist_advance_sp"
    entity = "chaos_cultist_advance_sp"
    weapon = "chaos_plasma_gun_cultist_prisoner"
    sbp = archive.read("attrib/sbps/races/chaos/" + squad + ".rgd")
    ebp = archive.read("attrib/ebps/races/chaos/troops/" + entity + ".rgd")
    if (("ebps\\races\\chaos\\troops\\"+entity+".lua").encode() not in sbp
            or ("weapon\\"+weapon+".lua").encode() not in ebp
            or "attrib/weapon/"+weapon+".rgd" not in archive.files):
        raise ValueError("Unexpected DXP3 cultist loadout")
    anchor = b'sbp_name = "' + squad.encode() + b'"'
    if raw.count(anchor) != 1:
        raise ValueError("Unexpected cultist row")
    first = raw.index(anchor)
    last = raw.index(b"sbp_name", first+len(anchor))
    row = raw[first:last]
    for field, old, new in (("ebp_name", "chaos_cultist", entity),
                            ("name", "chaos_plasma_gun_cultist", weapon)):
        token = f'{field} = "{old}"'.encode()
        updated = f'{field} = "{new}"'.encode()
        if row.count(updated) + row.count(token) != 1:
            raise ValueError("Unexpected advance cultist entry")
        row = row.replace(token, updated)
    return raw[:first] + row + raw[last:]


def _expected(mods):
    source = Path(mods) / "Tyranids/Tyranids/Data"
    for rel, render in ((LOADER, _loader), (CHAOS, _cultist)):
        raw = (source / rel).read_bytes()
        yield rel, raw, render(raw)


def build(mods, data):
    pending = {}
    for rel, original, expected in _expected(mods):
        dest = Path(data) / rel
        if dest.is_symlink():
            raise ValueError("Redirected AI target")
        if dest.exists():
            current = dest.read_bytes()
            if current == expected:
                continue
            if current != original:
                raise ValueError("Unrelated staged AI override: " + rel.name)
        pending[dest] = expected
    for dest, blob in pending.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)


def check(mods, data):
    import gfx
    from lupa.lua51 import LuaRuntime
    source = Path(mods) / "Tyranids/Tyranids/Data"
    vm = LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
    vm.execute("io,os,require,package,dofile,loadfile,python,debug=nil,nil,nil,nil,nil,nil,nil,nil")
    vm.execute("UnitStrengths={} LeaderStrengths={} Attachments={}")
    for rel, original, expected in _expected(mods):
        assert (Path(data)/rel).read_bytes() == expected, rel.name
        vm.compile(expected, name=rel.name)
    stock = {p.rsplit("/", 1)[-1][:-4] for p in gfx.a.files
             if p.startswith("attrib/sbps/") and p.endswith(".rgd")}
    stock.update(p.stem.lower() for p in (source/"attrib/sbps").rglob("*.rgd"))
    for path in (source/"ai/races").rglob("*stats.ai"):
        text = re.sub(r'--\[\[.*?\]\]|--[^\n]*', '', path.read_text("latin1"), flags=re.S)
        for group, key, value in re.findall(
                r"(?m)^\s*(UnitStrengths|LeaderStrengths)\.(\w+)\s*=\s*(\d+)\s*$", text):
            vm.globals()[group][key] = int(value)
    powers = vm.globals().UnitStrengths
    for alias, target in PROFILES.items():
        assert target in stock and powers[target] is not None, target
        if alias in BROOD19:
            assert (data/"attrib/sbps/races/tyranids"/(alias+".rgd")).is_file(), alias
        elif not alias.startswith("k5_"):
            assert alias in stock, alias
    before = dict(powers.items())
    vm.execute(_profiles())
    for name, strength in before.items():
        assert powers[name] == strength, name
    for alias, target in PROFILES.items():
        assert powers[alias] == before.get(alias, before[target]), alias
        if alias not in before:
            assert vm.globals().LeaderStrengths[alias] == vm.globals().LeaderStrengths[target], alias
    powers.ork_squad_trukk_sp_dxp3 = 321
    vm.execute(_profiles())
    assert powers.ork_squad_trukk_sp_dxp3 == 321
    assert powers.zz_k5_hierophant_squad == 1000 and powers.zz_k5_tervigon_squad == 490
    print("AI PROFILE PASS -", len(PROFILES), "campaign aliases, retained overrides, DXP3 cultist gear")
