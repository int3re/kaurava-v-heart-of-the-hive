"""Correct the Tyrant's displayed HP, without modifying campaign or battle data.

The campaign front end treats every health modifier in the selected research
as an additive integer bonus to the hero, including effects on other units.
The simulation multiplies by the single modifier targeting the campaign EBP.
Keep the game's difficulty scaling and fix just the affected HP text fields.
"""
import math
import struct

import battle_gear12 as gear
import damage15
import gear17,elite17
import gearwide12
import gfx
from selection import push, tag, u

_MODIFIER = "health_maximum_modifier"
_BASE = 0xF0A351FD
_HEALTH = 0x90255BA9
_RACE_PARAM = b"_raceIDS\0"
_STATS = {
    # Last parameter, HP register and the three nested health clip names.
    "wargear": (b"avail_selection\0", 4, ("stats_anim", "stats_panel", "HPText")),
    "commanderscreen": (b"_rangedDamage\0", 6, ("PanelStatsAnim", "PanelStats", "TextHealth")),
}


def _float(row, field):
    kind, raw = row[field]
    assert kind == 0
    return round(struct.unpack_from("<f", raw)[0], 5)


def _health_rows(entries):
    for _, row in gear._modifier_rows(entries):
        if gear._name(row) == _MODIFIER:
            assert b"tp_mod_usage_multiplication.lua" in row[0x5FB72C11][1]
            yield gear._string(row[gear.TARGET]), _float(row, gear.VALUE)


def _ranges(data):
    entity = gear._table(gear._read((data / gear.EBP).read_bytes()))
    base = _float(gear._table(entity[_HEALTH][1]), _BASE)
    tuning = gfx.a.read("attrib/tuning/player_metamap_difficulty_modifiers.rgd")
    scales = []
    for kind, body in gear._table(gear._read(tuning)).values():
        if kind == 100:
            # An empty set of health modifiers means normal 1:1 EBP health.
            rows = list(_health_rows(gear._table(body)))
            assert len(rows) <= 1
            scales.append(rows[0][1] if rows else 1.0)
    import balance185
    assert base == (2000 if (data / balance185.TUNING).is_file() else 2500)
    assert sorted(scales) == [1, 2, 2.5]
    health_inputs = {(s,s) for s in scales}
    profile = data / balance185.TUNING
    if profile.is_file():
        import difficulty188
        levels = difficulty188.read_health(difficulty188.levels(profile.read_bytes()))
        if any(gear.EBP.stem in info for info in levels):
            # Some frontends report the global scalar even when the simulation
            # also applies the entity row. Handle either input, before gear.
            scales = [r.get("", 1) * r.get(gear.EBP.stem, 1) for r in levels]
            assert scales == [1.25, 1., 1.]
            health_inputs = {(s,s) for s in scales}
            health_inputs.update((row.get("",1),s) for row,s in zip(levels,scales,strict=True))

    def research(key):
        root = gear._table(gear._read(gear._research(data, key).read_bytes()))
        return list(_health_rows(gear._table(root[gear.MODIFIERS][1])))

    import brood186
    split=brood186.present(data)
    personal = research(brood186.CARAPACE)
    warriors = research("warrior_ext_carapace")
    target = gear.TITAN + gear.SUFFIX
    multiplier, = [v for k, v in personal if k == target]
    assert all(k != target for k, _ in warriors)
    assert len(personal) == (1 if split else 5) and len(warriors) == 3 and multiplier == 1.3
    assert all(1 <= v < 2 for _, v in personal + warriors)
    # For 0.18.5 the unmodified UI reports 4010 on Normal with five carapace
    # modifiers (4000 + 5 * 2). The three warrior modifiers must not buff
    # the hero. Accept either rounding direction at fractional difficulties.
    result = []
    for scale, effective in sorted(health_inputs):
        hp = round(base * scale)
        life = round(base * effective)
        if life != hp:
            result.append((hp, hp, life))
        for rows, value in ((warriors, life), (personal, round(life * multiplier)),
                            (personal + warriors, round(life * multiplier))):
            additive = scale * sum(int(v) for _, v in rows)
            lo, hi = math.floor(additive), math.ceil(additive)
            result.append((hp + lo, hp + hi, value))
            # At 2.5x, applying the scale before integer conversion produces
            # +3 per modifier. Keep that representation distinct as well.
            per_row = sum(int(v * scale) for _, v in rows)
            # At 1.25 the truncated four-row sum collides with the three
            # warrior rows rounded up. Prefer the normal whole-sum reading.
            if scale != 1.25 and not lo <= per_row <= hi:
                result.append((hp + per_row, hp + per_row, value))
    return result


# AVM1. Register 1 is the receiver in the retail DefineFunction2 callbacks.
# Keep their original code, indices and return behaviour. The appended code
# has a balanced stack and uses no additional registers or native calls.
_THIS = b"\x96\x02\0\x04\x01"
_GET, _SET = b"\x4e", b"\x4f"
_RAW, _NIDS = "k5NativeHealth", "k5TyranidStats"


def _reg(index):
    return b"\x96\x02\0\x04" + bytes([index])


def _when(test, body):
    # ActionNot, ActionIf with a forward jump over body.
    return test + b"\x12\x9d\x02\0" + u(len(body)) + body


def _callbacks(movie, ranges, damage=None):
    _, hp_reg, names = _STATS[movie]
    field = _THIS + b"".join(push(n) + _GET for n in names) + push("text")
    raw = _THIS + push(_RAW)
    race = _THIS + push(_NIDS)
    number = raw + _GET + b"\x4a"  # ActionToNumber, handles text or numeric inputs
    changes = b""
    for low, high, hp in ranges:
        # Numeric comparison only. Unknown health values pass through intact.
        matches = number + push(low) + b"\x49"  # Equals2
        if high != low:
            assert high == low + 1
            matches += number + push(high) + b"\x49\x11"  # Equals2, Or
        changes += _when(matches, field + push(hp) + _SET)
    correct = _when(race + _GET, changes)
    # Either callback may arrive first. Preserve the raw HP on each stats
    # update, and restore it if a reused movie changes race.
    stats = raw + _reg(hp_reg) + _SET + correct
    new_race = race + _reg(3) + push("tyranids_race") + b"\x49" + _SET
    icon = new_race + _when(raw + _GET, field + raw + _GET + _SET + correct)
    if damage is not None:
        damage_stats, damage_icon = damage15.callbacks(movie, names[:2], race + _GET, damage)
        stats += damage_stats
        icon += damage_icon
    if movie=="wargear":stats += gear17.callback()
    return {_STATS[movie][0]: stats, _RACE_PARAM: icon}


def _edit_actions(actions, movie, ranges, damage=None):
    edits = []
    for parameter, addition in _callbacks(movie, ranges, damage).items():
        assert actions.count(parameter) == 1
        length_at = actions.index(parameter) + len(parameter)
        length, = struct.unpack_from("<H", actions, length_at)
        expected = 56 if parameter == _RACE_PARAM else (168 if movie == "commanderscreen" else 112)
        assert length == expected
        start = length_at + 2
        edits.append((length_at, start + length, u(length+len(addition)) + actions[start:start+length] + addition))
    for start, end, replacement in sorted(edits, reverse=True):
        actions = actions[:start] + replacement + actions[end:]
    return actions


def _labels(raw):
    # These are shared fields on the campaign screen. Private UCS strings
    # explain the counter for all races without changing base translations.
    for original, private in ((b"$3210016",b"$18145390"),(b"$3210017",b"$18145391")):
        if private in raw:
            continue
        i,k,d,p = next(row for row in gfx.tags(raw,21) if row[1]==37 and row[2].endswith(original+b"\0"))
        raw=raw[:i]+tag(k,d.replace(original,private))+raw[p+len(d):]
    return raw[:4]+struct.pack("<I",len(raw)-8)+raw[8:]


def _patch(source, movie, ranges, damage):
    if movie=="wargear":
        source=gear17.patch(_labels(source))
    elif movie=="commanderscreen":
        source=elite17.patch(source)
    source = damage15.captions(source, movie)
    def callbacks(raw):
        root, = [r for r in gfx.tags(raw, 21) if r[1] == 12 and _RACE_PARAM in r[2]]
        return root
    start, kind, current, body = callbacks(source)
    original = callbacks(gfx.get(movie))[2]
    patched = _edit_actions(original, movie, ranges, damage)
    if current == patched:
        return source
    if current != original and current != _edit_actions(original, movie, ranges):
        raise ValueError(f"Unexpected {movie} callbacks")
    new = source[:start] + tag(kind, patched) + source[body+len(current):]
    return new[:4] + struct.pack("<I", len(new)-8) + new[8:]


def build(data):
    ranges = _ranges(data)
    damage = damage15.profile(data)
    for movie in _STATS:
        path = data / gearwide12.DIRECTORY / (movie + ".gfx")
        path.write_bytes(_patch(path.read_bytes(), movie, ranges, damage))


def check(data):
    ranges = _ranges(data)
    damage = damage15.profile(data)
    offset = gearwide12._offset(data)
    for movie, sides in gearwide12.MOVIES.items():
        source = _patch(gfx.get(movie), movie, ranges, damage)
        built = (data / gearwide12.DIRECTORY / (movie + ".gfx")).read_bytes()
        # Still check all original geometry, buttons, masks and movies.
        gearwide12._check_movie(source, built, offset, sides)
    print("HEALTH PASS - Commander and Wargear layout, Tyrant HP at all three difficulties")
