"""Separate campaign gear from the original base technologies.

The ordinary Hive Tyrant carapace is a skirmish technology. Its bonus for
Warriors and Raveners duplicates Warrior Carapace if the strategy layer grants
both. Keep all ten campaign identifiers, even on continued strategic saves.
Point only the building's skirmish technology to a late-sorting verbatim copy.
"""
from pathlib import Path
import struct

import battle_gear12 as g
import gfx

CARAPACE = "hivetyrant_carapace"
LEAP = "warrior_leaping"
SKIRMISH = "zz_skirmish_plating"
HIVE = Path("attrib/ebps/races/tyranids/structures/tyranids_warrior_hive.rgd")
BUILDING_RESEARCH = 0x18E0BF57
HERO = g.TITAN + g.SUFFIX
WARRIORS = ("tyranids_warrior", "tyranids_warrior_hvy")
HP = "health_maximum_modifier"
SPEED = "speed_maximum_modifier"
UI, TIME, SHORTCUT, PRIORITY = 0x092474F8, 0x8A6E8012, 0xCD51558C, 0x13CB3140
TEMPLATE = "attrib/research/chaos_wargear_upgrade_03_plasma_pistol_research.rgd"
# Only retain the neutral properties of a campaign reward. In particular
# there is no requirement to build a Warrior Hive or to buy a base upgrade.
DEFAULTS = (g.REQUIREMENTS, TIME, SHORTCUT, PRIORITY)


def name(key):
    return "tyranids_" + key + "_research"


def present(data):
    return g._research(data, SKIRMISH).is_file()


def _defaults():
    root = g._table(g._read(gfx.a.read(TEMPLATE)))
    requirements = [g._string(g._table(v)[g.TYPE]) for kind,v in g._table(root[g.REQUIREMENTS][1]).values()
                    if kind == 100]
    if (len(requirements)!=11 or set(requirements)!={r"requirements\required_none.lua"} or
            root[SHORTCUT]!=(3,bytes(4)) or root[PRIORITY]!=(0,struct.pack("<f",1))):
        raise ValueError("Unexpected Soulstorm wargear schema")
    return {k:root[k] for k in DEFAULTS}


def _tooltip(key, raw):
    codes = {CARAPACE: ((18429519,18145020), (18429523,18145060), (18429524,18145050)),
             LEAP: ((18429545,18145028), (18429546,18145068), (18429548,18145058))}
    for old,new in codes[key]:
        src,dst = (("$"+str(v)).encode("utf-16le") for v in (old,new))
        if raw.count(src)!=1 or len(src)!=len(dst):
            raise ValueError("Unrecognised Tyranid UI labels")
        raw = raw.replace(src,dst)
    return raw


def _copy(key, raw, defaults):
    root = g._table(g._read(raw))
    source = g._table(root[g.MODIFIERS][1])
    empty = next(row for row in source.values() if row[0]==100 and g._string(g._table(row[1])[g.TYPE])==g.EMPTY)
    # Pack from the first two slots. Never leave holes before the hero switch.
    clean = dict(source)
    for slot,_ in g._modifier_rows(source):
        if (len(clean[slot][1])-len(empty[1]))%4:
            raise ValueError("Unexpected research slot alignment")
        clean[slot]=empty
    active = [(g._name(row),g._string(row[g.TARGET]),row) for _,row in g._modifier_rows(source)]
    requested = ([("default_weapon_modifier_hardpoint3",HERO,2.), (HP,HERO,1.30)]
                 if key==CARAPACE else [(SPEED,unit,1.50) for unit in WARRIORS])
    for slot,(effect,target,old) in zip(g.SLOTS,requested):
        row, = [v for k,t,v in active if (k,t)==(effect,target)]
        if (row[g.VALUE]!=(0,struct.pack("<f",old)) or
                b"tp_mod_apply_to_entity_type.lua" not in row[0x3E1E5AA6][1] or
                (b"tp_mod_usage_addition.lua" if effect.startswith("default_weapon") else
                 b"tp_mod_usage_multiplication.lua") not in row[0x5FB72C11][1]):
            raise ValueError("Unexpected campaign modifier")
        if key==LEAP:
            row[g.VALUE]=(0,struct.pack("<f",1.10))
        clean[slot]=100,g._pack(row)
    flags=g._pack(clean)
    if len(flags)%4:
        raise ValueError("Misaligned wargear table")
    root[g.MODIFIERS]=100,flags
    root[UI]=100,_tooltip(key,root[UI][1])
    root.update(defaults)
    return g._pack(root)


def _route(hive):
    fields = g._table(g._read(hive))
    marker = fields[BUILDING_RESEARCH][1]
    old = (name(CARAPACE)+".lua").encode("ascii")
    new = (name(SKIRMISH)+".lua").encode("ascii")
    if len(new)!=len(old) or marker.count(old)!=1 or hive.count(old)!=1 or new in hive:
        raise ValueError("Unexpected Warrior Hive research table")
    fields[BUILDING_RESEARCH] = 100,marker.replace(old,new)
    return g._pack(fields)


def build(data):
    defaults = _defaults()
    dest = g._research(data,SKIRMISH)
    library = {p.stem.lower() for folder in (data,g.DEP) for p in (folder/"attrib/research").glob("*.rgd")}
    if dest.exists() or dest.stem<=max(library):
        raise ValueError("The skirmish copy must follow all existing Tyranid research names")
    hive = (data/HIVE).read_bytes()
    writes = [(data/HIVE,hive,_route(hive))]
    originals = {key: g._research(data,key).read_bytes() for key in (CARAPACE,LEAP)}
    for key, raw in originals.items():
        writes.append((g._research(data,key),raw,_copy(key,raw,defaults)))
    # Never replace the skirmish conditions, technology bonus, cost, or UI.
    with dest.open("xb") as target:
        target.write(originals[CARAPACE])
    for path,raw,body in writes:
        g._write(path,raw,body)
