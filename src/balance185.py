"""Solo campaign tuning for Hive Fleet Moloch.

The difficulty overlay is built from the installed DXP3 table. Do not edit the
global multiplier, the opponent's file, any skirmish unit or the save format.
One row per entity covers normal, guard and garrison squads without stacking.
"""
from pathlib import Path
import struct

import battle_gear12 as gear
import gfx

TUNING = Path("attrib/tuning/player_metamap_difficulty_modifiers.rgd")
EASY, NORMAL, HARD = 0x3C08DA41, 0xC0911625, 0x4EAC9FAE
HEALTH, HP, REGEN = 0x90255BA9, 0xF0A351FD, 0x36C43493
APPLICATION = 0x3E1E5AA6
ENTITY_TYPE = r"type_modifierapplicationtype\tp_mod_apply_to_entity_type.lua"
MULTIPLY = r"type_modifierusagetype\tp_mod_usage_multiplication.lua"
# modifier_01 (the retail scalar) is reserved. Use contiguous names regardless
# of the order in which the attribute editor serialized those fields.
SLOTS = (
    0x90485C88, 0xF4BF0428, 0xBDDC29F6, 0x6BF1B3B3, 0xD66A3CA5,
    0x49088404, 0x9149F47D, 0x51E794A3, 0x70D97630, 0x0E808FCF,
    0xF3C493B9, 0x69C65671, 0xC7735ABF, 0x406D5710, 0xC17418E2,
    0x813FBCA9, 0x8A4E736C, 0x173D65F0, 0x6A086606, 0xD6E00218,
    0x002CDA40, 0x19932CA2, 0xEC1A97E4, 0xA4A3E31C, 0xC015320B,
    0x9CDE8178, 0xD737A8DB, 0x49AACC52, 0x6C9CAE5D,
    0x513485B5, 0x967EA48B, 0x0EBD0944, 0xE87B636F,
)
# Influence. Retain the same key on old saves and on separate cap-free awards.
COSTS = dict(termagant=225, hormagaunt=250, genestealer=275, warrior=475,
             ravener=350, lictor=375, zoanthropes=550, carnifex=850, gargoyle=300)

# Price the size of the army on the strategic map. In combat taper only
# the health bonus on the easier difficulties. Hard has no bonus to taper.
BROODS = ("gaunt_won gargoyle hormagaunt hormagaunt_max ripperswarm "
          "ripperswarm_global spinegaunt spinegaunt_max termagant termagant_max").split()
SPECIALISTS = ("biovores broodlord broodlord_leader genestealer genestealer_max "
               "genestealer_retinue_squad lictor ravener warrior warrior_hvy "
               "warrior_hvy_bs zoanthropes").split()
BEHEMOTHS = "carnifex carnifex_khazi carnifex_skiller carnifex_uber hive_guard trygon".split()
# Per-entity compensation cancels half of the 2.5/2 retail bonuses.
# Do not touch buildings, orbital helpers, non-Tyranids or the hard table.
CAMPAIGN = (*BROODS, *SPECIALISTS, *BEHEMOTHS, "spore_cluster", "hive_tyrant", "hive_tyrant_hg_dxp3")
LIMITS = {EASY: ((CAMPAIGN, .5),), NORMAL: ((CAMPAIGN, .5),)}


def _ref(row, field):
    return gear._string(gear._table(row[field][1])[gear.TYPE])


def _template(data):
    raw = gear._research(data, "warrior_ext_carapace").read_bytes()
    root = gear._table(gear._read(raw))
    source, = [r for _,r in gear._modifier_rows(gear._table(root[gear.MODIFIERS][1]))
               if gear._name(r) == "health_maximum_modifier"
               and gear._string(r[gear.TARGET]) == "tyranids_warrior"]
    if (_ref(source, APPLICATION) != ENTITY_TYPE or _ref(source, 0x5FB72C11) != MULTIPLY
            or source[gear.VALUE][0] != 0):
        raise ValueError("Unexpected Tyranid entity modifier")
    return source


def _modifier(template, slot, bp, amount):
    row = template.copy()
    # The final type reference includes slot-dependent alignment bytes.
    tail = 0xA265C746
    if _ref(row, tail) != _ref(slot, tail):
        raise ValueError("Unexpected modifier type")
    row[tail] = slot[tail]
    target = bp.encode("ascii") + b"\0"
    # Preserve the table's alignment as names of different lengths are emitted.
    width = len(row[gear.TARGET][1])
    width += (max(0, len(target) - width) + 3) // 4 * 4
    row[gear.TARGET] = 3, target.ljust(width, b"\0")
    row[gear.VALUE] = 0, struct.pack("<f", amount)
    return gear._pack(row)


def _overlay(raw, data):
    root = gear._table(gear._read(raw))
    if set(root) != {EASY, NORMAL, HARD}:
        raise ValueError("Unknown difficulty layout")
    template = _template(data)
    for level, groups in LIMITS.items():
        fields = gear._table(root[level][1])
        active = list(gear._modifier_rows(fields))
        if (len(active) != 1 or active[0][0] != gear.SLOTS[0]
                or gear._name(active[0][1]) != "health_maximum_modifier"
                or gear._string(active[0][1][gear.TARGET]) != ""
                or active[0][1][gear.VALUE] != (0, struct.pack("<f", 2.5 if level == EASY else 2))):
            raise ValueError("Expected unmodified retail player bonus")
        seen = set()
        for names, amount in groups:
            for name in names:
                bp = "tyranids_" + name
                if (name in seen or len(seen) >= len(SLOTS)
                        or not (data / gear.EBP.parent / (bp + ".rgd")).is_file()):
                    raise ValueError(f"Bad difficulty target {bp}")
                slot = SLOTS[len(seen)]
                if _ref(fields, slot) != gear.EMPTY:
                    raise ValueError("Difficulty modifier slot occupied")
                payload = _modifier(template, gear._table(fields[slot][1]), bp, amount)
                if (len(payload) - len(fields[slot][1])) % 4:
                    raise ValueError("Misaligned health modifier")
                fields[slot] = 100, payload
                seen.add(name)
        root[level] = 100, gear._pack(fields)
    return gear._pack(root)


def _commander(raw):
    root = gear._table(gear._read(raw))
    fields = gear._table(root[HEALTH][1])
    for key, before, after in ((HP, 2500, 2000), (REGEN, 4, 2.5)):
        if fields[key] != (0, struct.pack("<f", before)):
            raise ValueError("Unknown campaign Tyrant stats")
        fields[key] = 0, struct.pack("<f", after)
    root[HEALTH] = 100, gear._pack(fields)
    return gear._pack(root)


def build(data):
    source = gfx.a.read(TUNING.as_posix())
    hero = (data / gear.EBP).read_bytes()
    if (data / TUNING).exists():
        raise ValueError("Refusing to overwrite custom campaign tuning")
    tuned = _overlay(source, data)
    adjusted = _commander(hero)
    gear._write(data / TUNING, source, tuned)
    gear._write(data / gear.EBP, hero, adjusted)
