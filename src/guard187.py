"""Read the actual K5 campaign data for the offline Guard fire comparison.

No runtime data, saves, registry, memory, or network access. Only the staged
Tyranids data and the user's DXP3Data.sga, read through the project readers.
Attribute field names follow the Relic RGD dictionary (see docs/GUARD.md).
"""
import argparse
import json
from pathlib import Path
import math
import re
import struct

import balance185 as b
import battle_gear12 as g
import gfx
from qa_roster186 import COMMANDERS, _members

COMBAT, HARDPOINTS, SLOTS, WEAPON = 0xfe9e5f5a, 0x5b60ad1b, 0x6e57ac2a, 0x8f1a0ea1
AREA, WEAPON_DAMAGE, DAMAGE = 0x53daf16e, 0x65c3a374, 0x5afdbf9e
POWERS, AGAINST, POWER = 0xba331af5, 0xb8fc682f, 0xe205a6e6
TYPE_EXT, ARMOUR_TYPE, ARMOUR, FLOOR = 0x105c0436, 0x8955beb5, 0x6273b874, 0x844f3e07
ATTACK = {"accuracy": 0xe205b1da, "reload": 0x09cea8a9, "range": 0xbc7bf425}
DAMAGE_FIELDS = {"low": 0x3801f697, "high": 0x13b8fcb6, "minimum": 0x44e670bc}
GUNS = (
    ("las", "Лазган", "infantry_guardsmen", "lasgun_guardsmen"),
    ("plasma", "Плазмомёт", "infantry_guardsmen", "plasma_gun_guardsmen"),
    ("bolter", "Тяжёлый болтер", "heavy_weapons_team_entrenched_sp", "heavy_bolter_heavy_weapons_team"),
    ("cannon", "Автопушка", "heavy_weapons_team_entrenched_sp", "autocannon_heavy_weapons_team"),
    ("turret", "Болтерная турель", "turret_heavy_bolter", "heavy_bolter_turret"),
)
SITES = ("termagant", "hormagaunt", "genestealer", "warrior", "warrior_hvy", "ravener",
         "gargoyle", "zoanthropes", "ripperswarm", "lictor", "biovores", "broodlord",
         "hive_guard", "carnifex", "carnifex_khazi", "carnifex_skiller", "carnifex_uber", "trygon")
BOSSES = ("Тиран Улья", "Босс орков", "Командор Космодесанта", "Лорд некронов",
          "Архонт тёмных эльдар", "Лорд Хаоса", "Канонисса", "Провидица эльдар",
          "Командир Тау", "Капитан Гвардии")
LEVELS = (b.EASY, b.NORMAL, b.HARD)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(data, path):
    key = Path(path).as_posix()
    if (data / path).is_file():
        blob = (data / path).read_bytes()
    else:
        blob = gfx.a.read(key)
    return g._table(g._read(blob))


def number(root, key):
    kind, blob = root[key]
    require(kind == 0 and len(blob) == 4, "Expected numeric RGD field")
    result, = struct.unpack("<f", blob)
    require(math.isfinite(result), "Invalid floating point field")
    return round(result, 5)


def sub(root, *keys):
    for k in keys:
        kind, data = root[k]
        require(kind == 100, "Expected nested RGD field")
        root = g._table(data)
    return root


def tables(root):
    for kind, blob in root.values():
        if kind == 100:
            yield g._table(blob)


def armour(root):
    ref = g._string(root[g.TYPE])
    match = re.fullmatch(r"type_armour\\tp_([a-z_]+)\.lua", ref)
    require(match, "Unknown armour class")
    return match[1]


def weapon(data, key, title, source, name, types):
    troop = "structures" if source.startswith("turret") else "troops"
    user = read(data, f"attrib/ebps/races/guard/{troop}/guard_{source}.rgd")
    equipped = {g._string(slot[WEAPON]) for point in tables(sub(user, COMBAT, HARDPOINTS))
                for slot in tables(sub(point, SLOTS)) if WEAPON in slot}
    require(f"weapon\\guard_{name}.lua" in equipped, f"{source} cannot use {name}")
    root = read(data, f"attrib/weapon/guard_{name}.rgd")
    shot = sub(root, AREA, WEAPON_DAMAGE, DAMAGE)
    stats = {k: number(root, field) for k, field in ATTACK.items()}
    stats.update({k: number(shot, field) for k, field in DAMAGE_FIELDS.items()})
    require(0 < stats["accuracy"] <= 1 and stats["reload"] > 0 and stats["range"] > 0
            and 0 <= stats["low"] <= stats["high"] and stats["minimum"] > 0, "Invalid firearm")
    piercing = {}
    for entry in tables(sub(shot, POWERS)):
        kind = armour(sub(entry, AGAINST))
        if kind in types:
            require(kind not in piercing, "Duplicate armour class")
            piercing[kind] = number(entry, POWER)
    require(set(piercing) == types, "Incomplete weapon/target matrix")
    return dict(id=key, name=title, ap=piercing, **stats)


def modifiers(root):
    # Allow an absent modifier (identity) but never infer an unknown modifier.
    out = []
    for difficulty in LEVELS:
        multiplier = {}
        for _, row in g._modifier_rows(sub(root, difficulty)):
            target = g._string(row[g.TARGET])
            require(g._name(row) == "health_maximum_modifier" and target not in multiplier and
                    number(row, 0x1f031b44) == 1 and b._ref(row, 0x5fb72c11) == b.MULTIPLY,
                    "Unexpected, probabilistic or stacked health modifier")
            require(b._ref(row, b.APPLICATION) == (b.ENTITY_TYPE if target else
                    r"type_modifierapplicationtype\tp_mod_apply_to_entity.lua"), "Unknown modifier scope")
            multiplier[target] = number(row, g.VALUE)
        out.append(multiplier)
    return out


def gear(data):
    bonuses = {}
    for key, title in (("hivetyrant_carapace", "Хитиновый панцирь"),
                       ("warrior_ext_carapace", "Защита воинов")):
        root = g._table(g._read(g._research(data, key).read_bytes()))
        for _, row in g._modifier_rows(sub(root, g.MODIFIERS)):
            if g._name(row) != "health_maximum_modifier":
                continue
            unit = g._string(row[g.TARGET])
            require(unit not in bonuses and b._ref(row, 0x5fb72c11) == b.MULTIPLY and
                    b._ref(row, b.APPLICATION) == b.ENTITY_TYPE and number(row, 0x1f031b44) == 1,
                    "Unexpected, indirect or probabilistic armour upgrade")
            bonuses[unit] = [title, number(row, g.VALUE)]
    require(len(bonuses) == 4, "Unknown set of armour upgrades")
    return bonuses


def target(data, file, name, levels, equipment, leader):
    key = Path(file).stem
    raw = read(data, file)
    hp = sub(raw, b.HEALTH)
    base = number(hp, b.HP)
    scale = [round(row.get("", 1) * row.get(key, 1), 5) for row in levels]
    require(number(hp, 0x02b5e45a) == 0, "In-combat regeneration is modified")
    return dict(id=key, name=name, leader=leader, armour=armour(sub(raw, TYPE_EXT, ARMOUR_TYPE)),
                defence=number(hp, ARMOUR), floor=number(hp, FLOOR), base=base, scale=scale,
                regen=number(hp, b.REGEN), gear=equipment.get(key))


def build(data):
    require((data/b.TUNING).is_file(), "Missing campaign tuning")
    levels = modifiers(read(data, b.TUNING))
    other = modifiers(read(data, "attrib/tuning/metamap_difficulty_modifiers.rgd"))
    bonuses = gear(data)
    locale = data.parent / "Locale/Russian/K5.ucs"
    labels = {int(k): v for k, v in (s.split("\t", 1) for s in locale.read_text("utf-16").splitlines()
                                       if "\t" in s and s.split("\t", 1)[0].isdigit())}
    troops = []
    for short in SITES:
        file = g.EBP.parent / ("tyranids_" + short + ".rgd")
        fields = sub(read(data, file), 0xa279183e, 0x092474f8)
        code = fields[0xf3e31b6e][1].decode("utf-16le").strip("\0")
        require(re.fullmatch(r"\$\d+", code), "Missing unit label")
        troops.append(target(data, file, labels[int(code[1:])], levels, bonuses, False))
    for (race, unit), name in zip(COMMANDERS, BOSSES, strict=True):
        base, regen = _members(data, race, unit)
        if race == "tyranids":
            path = g.EBP.as_posix()
        else:
            path, = [p for p in gfx.a.files if p.startswith("attrib/ebps/races/") and
                     p.endswith("/" + unit + ".rgd")]
        stats = target(data, path, name, levels, bonuses, True)
        require(stats["base"] == base and stats["regen"] == regen, "Wrong commander")
        troops.append(stats)
    require(len(troops) == len({t["id"] for t in troops}) == 28 and
            sum(t["gear"] is not None for t in troops) == len(bonuses), "Roster mismatch")
    require(all(t["base"] > 0 and min(t["scale"]) > 0 and t["regen"] >= 0 and
                t["defence"] >= 0 and 0 <= t["floor"] <= 100 for t in troops), "Invalid target")
    types = {t["armour"] for t in troops}
    loadout = sub(read(data, "attrib/sbps/races/guard/guard_squad_guardsmen.rgd"), 0xe5e5a333)
    require(g._string(sub(loadout, 0x885f1978)[0x5abb4d2b]) ==
            r"ebps\races\guard\troops\guard_infantry_guardsmen.lua", "Guardsman changed")
    guardsman = read(data, "attrib/ebps/races/guard/troops/guard_infantry_guardsmen.rgd")
    require(number(sub(guardsman, b.HEALTH), b.HP) == 160, "Update the GUARD.md example")
    scenario = (data / "scar/winconditions/K5Brood.scar").read_bytes()
    require(scenario.count(b'K5Port_Deploy("guard_squad_guardsmen",4,') == 2 and
            scenario.count(b'K5Port_Deploy("guard_squad_guardsmen",5,') == 1, "Port fixture changed")
    return dict(units=troops, guns=[weapon(data, *spec, types) for spec in GUNS],
                stock=[v.get("", 1) for v in levels], other=[v.get("", 1) for v in other],
                guardsBase=number(sub(read(data,
                    "attrib/ebps/races/guard/troops/guard_infantry_guardsmen.rgd"), b.HEALTH), b.HP))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Local staging directory KauravaNative/Mod/Data")
    parser.add_argument("page", type=Path, help="docs/guard.html")
    parser.add_argument("--write", action="store_true", help="Update the single embedded numeric table")
    args = parser.parse_args()
    if __debug__ is False:
        parser.error("Use normal Python mode. Roster validation requires assertions.")
    expected = build(args.data)
    page = args.page.read_text("utf-8")
    pattern = r'(<script type="application/json" id="stats">)(.*?)(</script>)'
    entry, = re.findall(pattern, page, re.S)
    encoded = json.dumps(expected, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    if args.write:
        page = page.replace("".join(entry), entry[0] + encoded + entry[2])
        args.page.write_bytes(page.encode())
    require(json.loads(re.search(pattern, page, re.S)[2]) == expected, "Guard data drift")
    print("MATCHUPS PASS | 28 entities, 5 weapons, 3 difficulties, 4 item targets")
