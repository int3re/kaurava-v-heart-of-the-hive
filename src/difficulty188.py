"""Campaign HP on Kaurava V. Leave all combat modifiers outside difficulty alone."""
from pathlib import Path
import struct

import balance185 as b
import battle_gear12 as g
import gfx

ENEMY = Path("attrib/tuning/metamap_difficulty_modifiers.rgd")
MENU = Path("art/ui/swf/selectdifficultyscreen.gfx")
LEVELS = (b.EASY, b.NORMAL, b.HARD)
FIRST = 8871881
TIPS = {
    "Russian": (
        "Здоровье войск Роя ×1,25, остальных рас игрока ×2,5. Враг ×1. Урон обеих сторон ×1.",
        "Здоровье войск Роя ×1, остальных рас игрока ×2. Враг ×1. Урон обеих сторон ×1.",
        "Обе стороны сражаются с базовым здоровьем ×1 и уроном ×1.",
    ),
    "English": (
        "Your units: Swarm HP ×1.25, other races ×2.5. Enemy HP ×1. Both sides deal ×1 damage.",
        "Your units: Swarm HP ×1, other races ×2. Enemy HP ×1. Both sides deal ×1 damage.",
        "Both sides have ×1 base health and deal ×1 damage.",
    ),
}


def localize(strings, language):
    for i, tip in enumerate(TIPS[language], FIRST):
        if i in strings:
            raise ValueError("Difficulty text ID already used")
        strings[i] = tip


def levels(raw):
    root = g._table(g._read(raw))
    if set(root) != set(LEVELS):
        raise ValueError("Unrecognized difficulty table")
    return root


def read_health(root):
    # This is an allow-list over ALL active entries on both sides. A
    # damage, accuracy or other handicap must never sneak in beside HP.
    result = []
    for key in LEVELS:
        active = {}
        for _, row in g._modifier_rows(g._table(root[key][1])):
            target = g._string(row[g.TARGET])
            if (g._name(row) != "health_maximum_modifier" or target in active
                    or b._ref(row, 0x5FB72C11) != b.MULTIPLY
                    or row[0x1F031B44] != (0, struct.pack("<f", 1.0))
                    or b._ref(row, b.APPLICATION) != (b.ENTITY_TYPE if target else
                        r"type_modifierapplicationtype\tp_mod_apply_to_entity.lua")):
                raise ValueError("Unexpected difficulty modifier")
            active[target] = round(struct.unpack("<f", row[g.VALUE][1])[0], 5)
        result.append(active)
    return result


def enemy_body(raw):
    root = levels(raw)
    if read_health(root) != [{"": 0.4}, {}, {"": 1.0}]:
        raise ValueError("Unexpected DXP3 enemy table")
    easy = g._table(root[b.EASY][1])
    slot = g.SLOTS[0]
    row = g._table(easy[slot][1])
    row[g.VALUE] = 0, struct.pack("<f", 1.0)
    easy[slot] = 100, g._pack(row)
    root[b.EASY] = 100, g._pack(easy)
    if root[b.EASY] != root[b.HARD]:
        raise ValueError("Enemy easy does not match the neutral stock hard row")
    return g._pack(root)


def menu_bytes(source):
    # Equal-sized ActionPush strings preserve branch offsets and button handlers.
    for i in range(3):
        prefix = b"\x96\x16\0\0$"
        original = prefix + str(3203004+i).encode() + b"\0"
        replacement = prefix + str(FIRST+i).encode() + b"\0"
        if source.count(original) != 1 or replacement in source:
            raise ValueError("Unexpected difficulty tooltip")
        source = source.replace(original, replacement)
    return source


def build(data):
    if (data/ENEMY).exists() or (data/MENU).exists():
        raise ValueError("Expected a fresh campaign output")
    # Identity damage is represented by the absence of a scaling effect.
    # No extra player-wide modifiers that could interfere with wargear or cover.
    read_health(levels((data/b.TUNING).read_bytes()))
    source = gfx.a.read(ENEMY.as_posix())
    body = enemy_body(source)
    menu = menu_bytes(gfx.a.read(MENU.as_posix()))
    g._write(data/ENEMY, source, body)
    (data/MENU).parent.mkdir(exist_ok=True, parents=True)
    (data/MENU).write_bytes(menu)
