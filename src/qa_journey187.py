"""Verify the Trygon route using the RGD, UCS and SGB files that ship to players."""
import json
from pathlib import Path
import re
import struct
import sys

import battle_gear12 as g
import journey187
from locale7 import ID


# Only the active requirement extensions count. A secondary placement or combat
# extension can contain unrelated entries (e.g. space_marine_armoury).
STRUCTURE = "ebps/races/tyranids/structures/tyranids_"
TROOP = "ebps/races/tyranids/troops/tyranids_"
ADDON = "addons/tyranids_"
SQUAD = "sbps/races/tyranids/tyranids_"
FILES = {
    STRUCTURE: ["hq", "gaunt_hive", "warrior_hive", "carnifex_hive", "xeno_hive", "relic_hive"],
    TROOP: ["woth", "trygon"],
    ADDON: ["hq_addon_1", "hq_addon_2"],
    SQUAD: ["squad_trygon"],
}
NAMES = {
    "gaunt_hive": 18425070, "warrior_hive": 18425080, "hq_addon_1": 18425410,
    "carnifex_hive": 18425110, "xeno_hive": 18425090, "hq_addon_2": 18425420,
    "relic_hive": 18425390, "trygon": 18426170,
}


def nested(table, *keys):
    for key in keys:
        tag, body = table[key]
        assert tag == 100
        table = g._table(body)
    return table


def number(table, key):
    tag, body = table[key]
    assert tag == 0
    return struct.unpack_from("<f", body)[0]


def link(table, key):
    return g._string(table[key]).replace("\\", "/")


def costs(table, is_addon):
    root = table if is_addon else nested(table, 0xE3506FDF)
    timer = nested(root, 0x8A6E8012)
    items = nested(timer, 0xE7056DB7)
    values = (number(items, 0x95C6E512), number(items, 0xE330DA1C), number(timer, 0x0338164A))
    assert all(v >= 0 and v.is_integer() for v in values)
    # The two original Spire add-ons include a 1e-12 sentinel in this float.
    sentinel = struct.unpack("<f", struct.pack("<f", 1e-12))[0] if is_addon else 0
    assert number(items, 0x150FB7E0) == sentinel
    assert all(number(items, key) == 0 for key in (0xA7269BCD, 0xE67C5779))
    return list(map(int, values))


def requirements(table, *keys):
    group = nested(table, *keys, g.REQUIREMENTS)
    result = {}
    for key, (kind, _) in group.items():
        if kind == 100:
            row = nested(group, key)
            if g._name(row) != "required_none":
                result.setdefault(g._name(row), []).append(row)
    return result


def tech(tables):
    first, second = [ADDON + "hq_addon_" + str(i) + ".lua" for i in [1, 2]]
    addons = nested(tables["hq"], 0x09D52044, 0x040BD2F7)
    assert [link(addons, k) for k in [0x060F1BCF, 0x4E72F08D]] == [first, second]
    assert nested(tables["woth"], 0xB57F7372)[0x1349D349][1][0] == 1
    for level, choices in enumerate([("gaunt_hive", "warrior_hive"), ("carnifex_hive", "xeno_hive")], 1):
        gates = requirements(tables[f"hq_addon_{level}"])
        either, = gates.pop("required_structure_either")
        assert {link(either, key) for key in (0x23135E7E, 0xC785191D)} == {
            STRUCTURE + name + ".lua" for name in choices}
        if level == 1:
            hq, = gates.pop("required_structure")
            assert link(hq, 0x77F45B50) == STRUCTURE + "hq.lua"
        else:
            local = gates.pop("local_required_addon")
            assert len(local) == 2 and all(link(row, 0xEA6C5178) == first for row in local)
            assert sorted(row[0x97956297][1][0] for row in local) == [0, 1]
        assert not gates
    for name in ("gaunt_hive", "warrior_hive", "carnifex_hive", "xeno_hive", "relic_hive"):
        gates = requirements(tables[name], 0x79443116)
        fleet, = gates.pop("required_squad")
        assert link(fleet, 0x752C4354) == SQUAD + "squad_woth.lua" and number(fleet, 0x18D836D9) == 1
        if name != "relic_hive":
            cap, = gates.pop("required_cap")
            assert number(cap, 0x5B7596BA) == 10
        if name in ("gaunt_hive", "warrior_hive"):
            gate, = gates.pop("required_structure")
            assert link(gate, 0x77F45B50) == STRUCTURE + "hq.lua"
        else:
            gate, = gates.pop("global_required_addon")
            assert link(gate, 0x6A93C8E9) == (second if name == "relic_hive" else first)
        assert not gates, (name, gates.keys())
    warren = tables["relic_hive"]
    assert link(nested(warren, 0x0CC3C867, 0x0BC7DE3C), 0x998413EA) == SQUAD + "squad_trygon.lua"
    cap = nested(warren, 0xC0AC117D, g.MODIFIERS, 0x90485C88)
    assert g._name(cap) == "support_cap_player_modifier" and number(cap, g.VALUE) == 5
    squad = tables["squad_trygon"]
    requirements_for_unit(squad, second)
    return {name: costs(tables[name], name.startswith("hq_addon")) for name in NAMES}


def requirements_for_unit(squad, second):
    gates = requirements(squad, 0x0D7E048C)
    owner, = gates.pop("required_ownership")
    assert link(owner, 0x55764C70) == "relic_struct" and number(owner, 0x00D5B8D5) == 1
    limit, = gates.pop("required_squad_cap")
    assert number(limit, 0x6D9C62C4) == 1
    structure, = gates.pop("required_structure")
    assert link(structure, 0x77F45B50) == STRUCTURE + "relic_hive.lua"
    tier, = gates.pop("global_required_addon")
    assert link(tier, 0x6A93C8E9) == second and not gates
    assert number(nested(squad, 0x0F0E2BE3), 0x0688D643) == 4
    assert link(nested(squad, 0xE5E5A333, 0x885F1978), 0x5ABB4D2B) == TROOP + "trygon.lua"
    assert 0xAC25F41E in squad  # tunnel command


def inspect(data):
    tables, references = {}, {}
    for folder, names in FILES.items():
        for name in names:
            blob = (data / "attrib" / (folder + name + ".rgd")).read_bytes()
            tables[name] = g._table(g._read(blob))
            references[name] = {int(m[1][::2]) for m in ID.finditer(blob)}
    assert set(journey187.TIPS) <= set().union(*references.values())
    assert {18426173, 18426176} <= references["trygon"] & references["squad_trygon"]
    assert {18425392, 18425393} <= references["relic_hive"]
    assert all(key in references[name] for name, key in NAMES.items())
    locales = {}
    for lang in ("Russian", "English"):
        text = (data.parent / "Locale" / lang / "K5.ucs").read_text("utf16")
        entries = [line.split("\t", 1) for line in text.splitlines()]
        ui = {int(k): value for k, value in entries}
        assert len(ui) == len(entries)
        tips = journey187.strings(lang)
        assert len(tips) == 13 and all(ui[k] == s and len(s) < 121 for k, s in tips.items())
        locales[lang] = ui
    return tables, locales


def check(data, page=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for release checks")
    tables, locales = inspect(Path(data))
    costs_by_unit = tech(tables)
    assert costs_by_unit["trygon"] == [0, 600, 90]
    assert costs_by_unit["relic_hive"] == [65, 0, 60]
    for name, key in NAMES.items():
        costs_by_unit[name].insert(0, locales["Russian"][key])
    print("TRYGON PASS - 2 branches per tier, local beacon, Warren, 1 relic, 4 support, 1 unit, 26 tips")
    if page is not None:
        from routes187 import atlas
        maps = atlas(Path(data) / "scenarios/sp", locales["Russian"])
        result = json.dumps([costs_by_unit, maps], ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        html = Path(page).read_text("utf8")
        saved, = re.findall(r"^const journeyData=(.*)$", html, re.M)
        assert saved == result, "The planner differs from the release data"
        print("ATLAS PASS - 5 maps, 20 deployment sites, 10 relics, 40 validated routes")
    return costs_by_unit, locales["Russian"]


if __name__ == "__main__":
    check(*sys.argv[1:])
