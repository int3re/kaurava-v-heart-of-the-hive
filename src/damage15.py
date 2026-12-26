"""Tyrant base weapon readout for the two Soulstorm campaign movies.

The front end supplies two zeroes, not a per-weapon loadout. Keep real
nonzero values intact. Never infer weapon research from HP or unspent points.
"""
import struct
from pathlib import Path

import battle_gear12 as gear
import gfx
from selection import num, packbits, push, tag, u

# The start-of-battle HUD on the installed Tyranids build shows 100-150
# and 176-200. The latter is eight times the Devourer's 22-25 damage row.
# This is a verified display convention for this loadout, not a DPS formula.
_TALONS = "tyranids_sct_talons_high_hivetyrant"
_GUN = "tyranids_devourer_low_hivetyrant"
_EXTRA = "tyranids_melee_hivetyrant"
_SLOTS = {0x4890A31C: _TALONS, 0x1A37EF89: _GUN, 0xF8179021: _EXTRA}
_BASE = {_TALONS: (100, 150), _GUN: (22, 25), _EXTRA: (50, 100)}
_BONUSES = {("tyranids_hivetyrant_adrenal_research", _EXTRA): 1.15,
            ("tyranids_hivetyrant_implant_research", _EXTRA): 1.2,
            ("tyranids_warrior_adrenal_glands_research", _TALONS): 1.15}


def strings(lang):
    rows = {
        "Russian": (
            "Когти (база)", "Стрельба (база)",
            "Урон когтей до улучшений. «Ярость воинов» усиливает их на 15 %. "
            "Адреналиновые железы и имплант усиливают отдельную атаку с уроном 50–100 на 15 % и 20 %.",
            "Базовый показатель «Пожирателя» в бою. Одно попадание наносит 22–25 ед. урона "
            "до учёта брони. Показатель меняется при смене оружия.",
        ),
        "English": (
            "Talons (base)", "Ranged (base)",
            "Base talon damage. Warrior Adrenal Glands add 15%. The Tyrant's Adrenal "
            "Glands and Implant Attack boost a separate 50–100 attack by 15% and 20%.",
            "Base Devourer readout in battle. One hit deals 22–25 damage before armour. "
            "Changing weapons changes this value.",
        ),
    }[lang]
    return dict(enumerate(rows, 18145392))


def _sub(table, *keys):
    for key in keys:
        kind, payload = table[key]
        assert kind == 100
        table = gear._table(payload)
    return table


def _float(row, key):
    kind, payload = row[key]
    assert kind == 0
    return round(struct.unpack_from("<f", payload)[0], 5)


def profile(data):
    """Prove the two displayed ranges and the scope of all ten biomorphs."""
    from qa_native import lua, seq

    def read(rel):
        path = data / rel
        if not path.is_file():
            path = gear.DEP / rel
        return gear._table(gear._read(path.read_bytes()))

    hero = read(gear.EBP)
    points = _sub(hero, gear.COMBAT, gear.HARDPOINTS)
    base = {}
    for key, name in _SLOTS.items():
        slot = _sub(points, key, 0x6E57AC2A, 0x97C9A04C)  # weapon_table.weapon_01
        assert gear._string(slot[0x8F1A0EA1]) == "weapon\\" + name + ".lua"
        weapon = read(Path("attrib/weapon") / (name + ".rgd"))
        row = _sub(weapon, 0x53DAF16E, 0x65C3A374, 0x5AFDBF9E)
        base[name] = (_float(row, 0x3801F697), _float(row, 0x13B8FCB6))
    if base != _BASE:
        raise ValueError(f"Tyrant loadout changed, recheck battle HUD and tooltips: {base}")
    race = lua(data / "scenarios/sp/races/tyranids_race.race")
    items = seq(race.WarGear)
    assert len(items) == 10 and race.CommanderName == gear.SQUAD + gear.SUFFIX
    effects = []
    for item in items:
        research = read(Path("attrib/research") / (item.Research + ".rgd"))
        for _, row in gear._modifier_rows(_sub(research, gear.MODIFIERS)):
            weapon = gear._string(row[gear.TARGET])
            effect = gear._name(row)
            if weapon in base and effect in ("max_damage_weapon_modifier", "min_damage_weapon_modifier"):
                assert b"tp_mod_usage_multiplication.lua" in row[0x5FB72C11][1]
                assert b"tp_mod_apply_to_weapon_type.lua" in row[0x3E1E5AA6][1]
                effects.append((item.Research, weapon, effect, _float(row, gear.VALUE)))
    assert sorted(effects) == sorted((item, target, kind + "_damage_weapon_modifier", v)
                                     for (item, target), v in _BONUSES.items()
                                     for kind in ("min", "max"))
    return tuple("-".join(str(int(x * factor)) for x in base[name])
                 for name, factor in ((_TALONS, 1), (_GUN, 8)))


# Retail stats sprite, native field name, argument register, caption ID,
# spare depth below the corresponding mouse surface, original tooltip ID.
_PANELS = {
    "wargear": (121, (("MeleeText", 2, 110, 21, "$3210001"),
                      ("RangedText", 5, 108, 23, "$3210002"))),
    "commanderscreen": (97, (("TextMeleeDamage", 2, 92, 31, "$3204017"),
                             ("TextRangedDamage", 3, 90, 33, "$3204018"))),
}
_THIS = b"\x96\x02\x00\x04\x01"
_GET, _SET = b"\x4e", b"\x4f"


def _when(test, body):
    return test + b"\x12\x9d\x02\0" + u(len(body)) + body


def _names(index):
    return tuple("k5" + word + str(index) for word in ("RawDamage", "ShowBase", "Label", "BaseLabel"))


def callbacks(movie, panel_names, race, values):
    """Return deltas for SetStats and SetRaceIcon, in either call order."""
    panel = _THIS + b"".join(push(n) + _GET for n in panel_names)
    save = _THIS + push("k5ReceivedDamage") + push(1) + _SET
    update = b""
    for i, (name, register, *_) in enumerate(_PANELS[movie][1]):
        stored, flag, stock, extra = _names(i)
        raw = _THIS + push(stored)
        use_base = _THIS + push(flag)
        field = panel + push(name) + _GET + push("text")
        save += raw + b"\x96\x02\0\x04" + bytes([register]) + _SET
        # Restore the native readout on race change. ToNumber accepts both
        # 0 and "0" and leaves ranges and unknown text alone.
        update += field + raw + _GET + _SET + use_base + push(0) + _SET
        zero = raw + _GET + b"\x4a" + push(0) + b"\x49"
        replace = field + push(values[i]) + _SET + use_base + push(1) + _SET
        update += _when(race, _when(zero, replace))
        normal = panel + push(stock) + _GET
        custom = panel + push(extra) + _GET
        # Do not assume a translated caption exists before its timeline loads.
        swap = normal + push("_visible") + use_base + _GET + b"\x12" + _SET
        swap += custom + push("_alpha") + push(0) + _SET
        swap += _when(use_base + _GET, custom + push("_alpha") + push(100) + _SET)
        update += _when(custom, swap)
    return save + update, _when(_THIS + push("k5ReceivedDamage") + _GET, update)


def _hover(record, tip, index):
    """Choose only the string passed to the original rollover callback."""
    old = push(tip)  # combined with the following two arguments in retail
    args = push(1)[3:] + push("_root")[3:]
    native = old[:1] + u(len(old)-3+len(args)) + old[3:] + args
    at = record.index(native)
    size, = struct.unpack_from("<I", record, at-4)
    assert size == 53 and record[at+size:at+size+4] == b"\0\x40\0\0"
    private = push("$" + str(18145394 + index))
    choose = push("_root") + b"\x1c" + push(_names(index)[1]) + _GET
    choose += b"\x9d\x02\0" + u(len(old)+5) + old + b"\x99\x02\0" + u(len(private)) + private
    changed = choose + b"\x96" + u(len(args)) + args
    return (record[:at-4] + struct.pack("<I", size+len(changed)-len(native))
            + changed + record[at+len(native):])


def captions(raw, movie):
    """Use native UCS translation for the two race-specific captions.

    Clone text definitions only. The original artwork, text fields, mouse
    areas and panel transforms remain in place. Start clones at zero alpha.
    """
    panel, fields = _PANELS[movie]
    if b"k5BaseLabel0\0" in raw:
        return raw
    records = list(gfx.tags(raw, 21))
    ids = {int.from_bytes(d[:2], "little") for _, k, d, _ in records
           if k in (2, 22, 32, 34, 37, 39, 83, 1001)}
    assert not {200, 201} & ids
    start, _, sprite, body = next(r for r in records if r[1] == 39 and r[2][:2] == u(panel))
    assert sprite[2:4] == u(1)
    definitions = b""
    children = list(gfx.tags(sprite, 4))
    depths = {d[1:3] for _, k, d, _ in children if k == 26}
    depths.update(d[2:4] for _, k, d, _ in children if k == 70)
    edits = []
    zero_alpha = packbits("01" + num(10, 4) + num(256, 10)*3 + num(0, 10))
    for index, (_, _, text_id, depth, tip) in enumerate(fields):
        assert u(depth) not in depths
        _, _, stock, custom = _names(index)
        old = next(d for _, k, d, _ in records if k == 37 and d[:2] == u(text_id))
        assert old.endswith((b"$3204009\0", b"$3204010\0"))
        definitions += tag(37, u(200+index) + old[2:-9] + ("$%d\0" % (18145392+index)).encode())
        at, _, obj, payload = next(r for r in children if r[1] == 26 and r[2][:1] == b"\x06"
                                   and r[2][3:5] == u(text_id))
        named = b"\x26" + obj[1:] + stock.encode() + b"\0"
        clone = b"\x2e" + u(depth) + u(200+index) + obj[5:] + zero_alpha + custom.encode() + b"\0"
        edits.append((at, payload+len(obj), tag(26, named)+tag(26, clone)))
        at, _, hover, payload = next(r for r in children if r[1] == 26 and tip.encode() in r[2])
        edits.append((at, payload+len(hover), tag(26, _hover(hover, tip, index))))
    end = body + len(sprite)
    for at, following, new in sorted(edits, reverse=True):
        sprite = sprite[:at] + new + sprite[following:]
    raw = raw[:start] + definitions + tag(39, sprite) + raw[end:]
    return raw[:4] + struct.pack("<I", len(raw)-8) + raw[8:]
