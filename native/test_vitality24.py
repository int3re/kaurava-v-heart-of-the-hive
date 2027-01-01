"""Build numeric health fixtures from a private staged campaign.

This is a transport test. Real current and maximum values always come from
the host's SCAR API. No formula, squad blueprint or local path goes on the wire.
"""
from pathlib import Path
import math
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "src"
if not (SOURCE / "battle_gear12.py").is_file():
    SOURCE = HERE.parent / "kaurava-native"
sys.path.insert(0, str(SOURCE))
import battle_gear12 as g

EASY, NORMAL, HARD = 0x3C08DA41, 0xC0911625, 0x4EAC9FAE
HERO = "tyranids_squad_hive_tyrant_hg_dxp3"


def require(condition):
    if not condition:
        raise ValueError("Unsupported Kaurava V campaign data for health observations")


def number(fields, key):
    kind, blob = fields[key]
    require(kind == 0)
    value = struct.unpack_from("<f", blob)[0]
    require(math.isfinite(value) and value > 0)
    return value


def health_modifiers(entries):
    buffs = {}
    for _, row in g._modifier_rows(entries):
        if g._name(row) == "health_maximum_modifier":
            unit = g._string(row[g.TARGET])
            require(unit not in buffs and b"tp_mod_usage_multiplication.lua" in row[0x5FB72C11][1])
            buffs[unit] = number(row, g.VALUE)
    return buffs


def generate(data):
    data = Path(data)
    def read(rel):
        return g._table(g._read((data / rel).read_bytes()))

    control = (HERE / "K5Control20.scar").read_text("ascii")
    body = re.search(r"K5Control20_Types=\{([^}]+)}", control)[1]
    units = sorted((name, int(kind)) for name, kind in re.findall(r"(\w+)\s*=\s*(\d+)", body))
    require(len(units) == len(dict(units)) == 31 and HERO not in dict(units))
    race = (data / "scenarios/sp/races/tyranids_race.race").read_text("latin1")
    require(re.search(r'(?m)^CommanderName\s*=\s*"([^"]+)"', race)[1] == HERO)
    stats = []
    for name, kind in [(HERO, 0)] + units:
        squad = read("attrib/sbps/races/tyranids/" + name + ".rgd")
        load = g._table(squad[0xE5E5A333][1])
        entry = g._table(load[0x885F1978][1])
        target = g._string(entry[0x5ABB4D2B]).lower().replace("\\", "/")
        stem = re.sub(r"^k5_(?:aux_)?", "", name).replace("_squad_", "_")
        require(target == "ebps/races/tyranids/troops/" + stem + ".lua")
        entity = read("attrib/ebps/races/tyranids/troops/" + stem + ".rgd")
        base = number(g._table(entity[0x90255BA9][1]), 0xF0A351FD)
        sizes = tuple(number(load, k) for k in (0xD20D05D5, 0x951DDDCA))
        require(all(v.is_integer() for v in sizes) and 1 <= sizes[0] <= sizes[1] <= 64)
        stats.append((kind, stem, sizes, base))

    tuning = read("attrib/tuning/player_metamap_difficulty_modifiers.rgd")
    armor = []
    for key in ("hivetyrant_carapace", "warrior_ext_carapace"):
        research = "tyranids_" + key + "_research"
        require('Research="' + research + '"' in race)
        entries = read("attrib/research/" + research + ".rgd")
        armor.append(health_modifiers(g._table(entries[g.MODIFIERS][1])))
    if (data/"attrib/research/tyranids_zz_skirmish_plating_research.rgd").is_file():
        require(set(armor[0]) == {"tyranids_hive_tyrant_hg_dxp3"})
        require(not armor[0].keys() & armor[1].keys())
    out = []
    fair = (data.parent.parent / "k5-build.txt").read_bytes().strip() in (b"0.20.0 preview", b"0.20.4 preview", b"0.20.5 preview",b"0.21.0 preview",b"0.21.2 preview",b"0.21.3 preview")
    limits = (2500, 2000, 2000) if fair else (5000, 4000, 2000)
    for level, expected in zip((EASY, NORMAL, HARD), limits, strict=True):
        buffs = health_modifiers(g._table(tuning[level][1]))
        scalar = buffs.pop("", 1)
        if fair:
            require(all(scalar * buffs.get(unit, 1) == expected / 2000 for _, unit, _, _ in stats))
        for mask in range(4):
            for size in (0, 1):
                values = []
                for kind, unit, sizes, base in stats:
                    hp = base * scalar * buffs.get(unit, 1) * sizes[size]
                    for i, effect in enumerate(armor):
                        if mask & (1 << i):
                            hp *= effect.get(unit, 1)
                    # Millipoints exercise fractional readings while keeping
                    # the expected ceiling independent of Lua and C++ floats.
                    scaled = round(hp * 1000)
                    require(1000 <= scaled <= 100000000)
                    if kind == 0:
                        require(abs(scaled - expected * (1300 if mask & 1 else 1000)) <= 1)
                    values.extend((kind, scaled))
                out.append(" ".join(map(str, values)))
    require(len(out) == 24)
    return "\n".join(out) + "\n"
