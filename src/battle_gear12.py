"""Extend Tyranids research to the separate Soulstorm commander blueprints.

Work on staged RGD data after localization and the campaign skin. Keep the
skirmish targets, original research names, costs and saved wargear order.
"""
import os
from pathlib import Path
import struct
import zlib

ATTR = Path("attrib")
DEP = Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods/Tyranids/Tyranids/Data"
TITAN = "tyranids_hive_tyrant"
SQUAD = "tyranids_squad_hive_tyrant"
SUFFIX = "_hg_dxp3"
EBP = ATTR / "ebps/races/tyranids/troops" / (TITAN + SUFFIX + ".rgd")
SBP = ATTR / "sbps/races/tyranids" / (SQUAD + SUFFIX + ".rgd")
FIELD = "tyranids_hivetyrant_warp_field"
CAMPAIGN_FIELD = "tyranids_k5_psychic_warp_field"

# Field IDs of the installed RGD tables. Modifier slots are indexed by
# name rather than by their physical position in the serialized file.
MODIFIERS = 0x7C408388
REQUIREMENTS = 0xE925FAF8
TYPE = 0x49D60FAE
TARGET = 0x3C074BEC
VALUE = 0x2ED8F799
SLOTS = (0xDBB7B126, 0x90485C88, 0xF4BF0428, 0x6BF1B3B3, 0xBDDC29F6,
         0xD66A3CA5, 0x49088404)
EMPTY = r"modifiers\no_modifier.lua"
EXTENSIONS = {
    "hivetyrant_carapace": {
        "health_maximum_modifier": (TITAN, 1.30),
        "default_weapon_modifier_hardpoint3": (TITAN, 2.0),
    },
    "hivetyrant_toxic_miasma": {"keen_sight_radius_modifier": (TITAN, 4.0)},
    "hivetyrant_warp_field": {"enable_charge_modifiers": (TITAN, 2.0)},
    "hivetyrant_wings": {
        "enable_squad_jump": (SQUAD, 1.0),
        "default_weapon_modifier_hardpoint4": (TITAN, 1.0),
    },
}


def _read(blob):
    body = blob[52:]
    crc, length = struct.unpack_from("<II", blob, 44)
    if (blob[24:32] != b"DATAAEGD" or len(body) != length or zlib.crc32(body) != crc
            or struct.unpack_from("<II", blob, 36) != (length + 8, 0)):
        raise ValueError("Invalid Tyranids attribute chunk")
    return body


def _write(path, template, body):
    buf = bytearray(template[:52])
    struct.pack_into("<I", buf, 36, len(body)+8)
    struct.pack_into("<II", buf, 44, zlib.crc32(body), len(body))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buf + body)


def _table(raw):
    count, = struct.unpack_from("<I", raw)
    entries = list(struct.iter_unpack("<III", raw[4:4+count*12]))
    payload = raw[4+count*12:]
    out = {}
    for i, (key, kind, start) in enumerate(entries):
        end = entries[i+1][2] if i+1 < count else len(payload)
        if not (0 <= start <= end <= len(payload)) or key in out or (i == 0 and start):
            raise ValueError("Unsupported attribute table")
        out[key] = (kind, payload[start:end])
    return out


def _pack(entries):
    # Keep untouched values and alignment padding byte-for-byte. The changed
    # strings below each grow by a multiple of four bytes.
    index = bytearray(struct.pack("<I", len(entries)))
    body = bytearray()
    for key, (kind, value) in entries.items():
        index.extend(struct.pack("<III", key, kind, len(body)))
        body.extend(value)
    return bytes(index + body)


def _string(entry):
    assert entry[0] == 3
    return entry[1].split(b"\0", 1)[0].decode("ascii")


def _name(row):
    return _string(row[TYPE]).split("\\")[-1].removesuffix(".lua")


def _modifier_rows(entries):
    for key, (kind, raw) in entries.items():
        if kind == 100:
            row = _table(raw)
            if _string(row[TYPE]) != EMPTY:
                yield key, row


def _campaign_targets(source, wanted):
    root = _table(_read(source))
    entries = _table(root[MODIFIERS][1])
    active = {(_name(row), _string(row[TARGET])): row for _, row in _modifier_rows(entries)}
    for effect, (target, amount) in wanted.items():
        if (effect, target + SUFFIX) in active:
            continue
        duplicate = active[effect, target].copy()
        assert abs(struct.unpack_from("<f", duplicate[VALUE][1])[0] - amount) < 1e-4
        slot = next(i for i in SLOTS if _string(_table(entries[i][1])[TYPE]) == EMPTY)
        duplicate[TARGET] = (3, duplicate[TARGET][1].replace(
            target.encode()+b"\0", (target+SUFFIX).encode()+b"\0", 1))
        if effect == "enable_squad_jump" and not _string(duplicate[TYPE]).endswith(".lua"):
            duplicate[TYPE] = (3, duplicate[TYPE][1].replace(b"\0", b".lua\0", 1))
        new = _pack(duplicate)
        assert (len(new)-len(entries[slot][1])) % 4 == 0
        entries[slot] = (100, new)
    root[MODIFIERS] = (100, _pack(entries))
    return _pack(root)


def _field(data):
    # The old aura checks a capillary tower in addition to the research.
    # Only the campaign Tyrant should keep its paid shield without that tower.
    skills = ATTR / "abilities"
    original = (DEP / skills / (FIELD+".rgd")).read_bytes()
    fields = _table(_read(original))
    req = _table(fields[REQUIREMENTS][1])
    tower, = [k for k, (_, d) in req.items() if b"tyranids_capillary_tower.lua" in d]
    req[tower] = next(e for e in req.values() if b"required_none.lua" in e[1])
    fields[REQUIREMENTS] = (100, _pack(req))
    _write(data / skills / (CAMPAIGN_FIELD+".rgd"), original, _pack(fields))
    hero = (data / EBP).read_bytes()
    body = _read(hero)
    old, new = (("abilities\\"+n+".lua").encode() for n in (FIELD, CAMPAIGN_FIELD))
    assert len(old) == len(new) and body.count(old) + body.count(new) == 1
    _write(data / EBP, hero, body.replace(old, new))


def _research(data, key):
    return data / ATTR / "research" / ("tyranids_"+key+"_research.rgd")


# Only the campaign Tyrant uses this controller. Hardpoints 1..7 carry its
# original weapons and biomorphs. Three empty slots act as visibility switches
# following the hero's existing dummy weapon and the frontend WHM animations.
COSMETICS = (
    ("hivetyrant_implant",      8, 0x679CFBE6, "k5spiket", "vis_spikestail"),
    ("hivetyrant_warp_field",   9, 0x3766A053, "k5spikel", "vis_spikeslegs"),
    ("hivetyrant_toxic_miasma",10, 0x212A0F34, "k5venomx", "vis_sackst"),
)
CONTROLLER = Path("art/ebps/races/tyranids/troops/k5titan_fe.whe")
COMBAT, HARDPOINTS, SHOULDER = 0xFE9E5F5A, 0x5B60AD1B, 0x845A985A


def _visual_switches(data):
    hero = (data / EBP).read_bytes()
    entity = _table(_read(hero))
    combat = _table(entity[COMBAT][1])
    points = _table(combat[HARDPOINTS][1])
    shoulder = points[SHOULDER][1]
    assert shoulder.count(b"tyranids_dummy_weapon.lua") == 2 and b"Chaos_Assault_Cannon" in shoulder
    wings = _table(_read(_research(data, "hivetyrant_wings").read_bytes()))
    template, = [r for _, r in _modifier_rows(_table(wings[MODIFIERS][1]))
                 if _name(r) == "default_weapon_modifier_hardpoint4" and _string(r[TARGET]) == TITAN+SUFFIX]
    for key, index, slot, label, _ in COSMETICS:
        switch = shoulder.replace(b"Shoulder", label.encode())
        old = points[slot][1]
        assert old == switch or (_string(_table(old)[0x85E14301]) == "" and b"weapon\\" not in old)
        assert (len(old)-len(switch)) % 4 == 0
        points[slot] = (100, switch)
        path = _research(data, key)
        source = path.read_bytes()
        research = _table(_read(source))
        entries = _table(research[MODIFIERS][1])
        new = template.copy()
        script = ("modifiers\\default_weapon_modifier_hardpoint%d.lua" % index).encode()
        new[TYPE] = (3, script.ljust(len(template[TYPE][1]), b"\0"))
        assert len(script) < len(template[TYPE][1])
        if any(row == new for _, row in _modifier_rows(entries)):
            continue
        free = next(i for i in SLOTS if _string(_table(entries[i][1])[TYPE]) == EMPTY)
        entries[free] = (100, _pack(new))
        research[MODIFIERS] = (100, _pack(entries))
        _write(path, source, _pack(research))
    combat[HARDPOINTS] = (100, _pack(points))
    entity[COMBAT] = (100, _pack(combat))
    _write(data / EBP, hero, _pack(entity))


def _actions(raw):
    # WHE actions consist of motion and child action lists. Flags 0/1 carry
    # a condition name, 2/3 are unconditional. Preserve names and ordering.
    from io import BytesIO
    stream = BytesIO(raw)
    def number():
        return struct.unpack("<I", stream.read(4))[0]
    def name():
        return stream.read(number()).decode("ascii")
    def group():
        items = []
        for _ in range(number()):
            label, flag = name(), number()
            items.append((label, flag, name() if flag < 2 else ""))
        return items
    count = number()
    result = {name(): (group(), group()) for _ in range(count)}
    assert len(result) == count and stream.tell() == len(raw)
    return result


def _visual_actions(raw):
    from world3d import integer, string
    acts = _actions(raw)
    # Base carapace switches on *both* spikes. Their own purchases now drive them.
    acts["vis_carapace"][0].remove(("vis_spikes", 3, ""))
    for _, _, _, label, motion in COSMETICS:
        for _, children in acts.values():
            if ("vis_wings", 0, "wings") in children:
                children.append((motion, 0, label))
        acts[motion] = ([(motion, 3, "")], [])
    def group(items):
        return integer(len(items)) + b"".join(string(label) + integer(flag) + (string(test) if test else b"")
                                               for label, flag, test in items)
    return integer(len(acts)) + b"".join(string(k) + group(m) + group(c) for k,(m,c) in acts.items())


def _visual_controller(data):
    from world3d import parts, chunk, header, integer, string, pack
    path = data / CONTROLLER
    raw = path.read_bytes()
    if b"weapon_range_upgrade_k5spiket" in raw:
        return
    additions = dict.fromkeys(("FOLDCLST", "FOLDCONL", "FOLDMTRE"), b"")
    for _, _, _, label, motion in COSMETICS:
        key = "weapon_range_upgrade_" + label.lower()
        clause = integer(2) + string(key) + integer(0) + string("chaos_assault_cannon") + string("<none>")
        additions["FOLDCLST"] += chunk("DATACLAS", 2, clause, label)
        additions["FOLDCONL"] += chunk("DATACOND", 1, integer(1)+string(label), label)
        info = integer(1) + string(motion) + pack("IBII", 0, 1, 0, 1) + bytes(39)
        additions["FOLDMTRE"] += chunk("DATAMTON", 4, info, motion)
    out = header
    for tag, n, v, body, _ in parts(raw, 24):
        if tag == "FOLDREBP":
            pieces = []
            for k, nm, ver, payload, _ in parts(body):
                if k == "DATAACTS":
                    payload = _visual_actions(payload)
                pieces.append(chunk(k, ver, payload+additions.get(k,b""), nm))
            body = b"".join(pieces)
        out += chunk(tag, v, body, n)
    path.write_bytes(out)


def _check_visuals(data):
    from world3d import walk
    from biomorphs import slots
    assert [row[-1] for row in COSMETICS] == [slots[i][-1] for i in (2,3,4)]
    ctl = (data / CONTROLLER).read_bytes()
    model = (data / CONTROLLER.with_suffix(".whm")).read_bytes()
    anim = {n.rstrip(b"\0").decode() for k,n,_,_,_ in walk(model) if k == "FOLDANIM"}
    actions = _actions(next(b for k,_,_,b,_ in walk(ctl) if k == "DATAACTS"))
    assert actions["vis_carapace"][0] == [("vis_carap2", 3, "")]
    entity = _table(_read((data / EBP).read_bytes()))
    points = _table(_table(entity[COMBAT][1])[HARDPOINTS][1])
    for key, index, slot, label, motion in COSMETICS:
        research = _table(_read(_research(data, key).read_bytes()))
        effects = [(r[VALUE][1], _string(r[TARGET])) for _,r in _modifier_rows(_table(research[MODIFIERS][1]))
                   if _name(r) == "default_weapon_modifier_hardpoint%d" % index]
        assert effects == [(struct.pack("<f",1), TITAN+SUFFIX)]
        switch = _string(_table(points[slot][1])[0x85E14301])
        assert switch == "Weapon_Range_Upgrade_" + label and switch.lower().encode() in ctl
        assert motion in anim and actions[motion] == ([(motion, 3, "")], [])
        linked = {k for k,(_, children) in actions.items() if (motion, 0, label) in children}
        assert {"move","idle","die","jump_flying"} <= linked
        assert linked == {k for k,(_, children) in actions.items() if ("vis_wings",0,"wings") in children}


def build(data):
    for key, wanted in EXTENSIONS.items():
        path = _research(data, key)
        source = path.read_bytes()
        _write(path, source, _campaign_targets(source, wanted))
    _field(data)
    _visual_switches(data)
    _visual_controller(data)


def check(data):
    from qa_native import lua, seq
    race = lua(data / "scenarios/sp/races/tyranids_race.race")
    assert race.CommanderName == SQUAD + SUFFIX
    gear = seq(race.WarGear)
    assert len(gear) == 10
    import brood186
    for key, wanted in EXTENSIONS.items():
        source = brood186.SKIRMISH if key==brood186.CARAPACE and brood186.present(data) else key
        raw = _read(_research(data, source).read_bytes())
        entries = _table(_table(raw)[MODIFIERS][1])
        effects = [(_name(row), _string(row[TARGET]), struct.unpack_from("<f", row[VALUE][1])[0])
                   for _, row in _modifier_rows(entries)]
        for effect, (target, amount) in wanted.items():
            for name in (target, target+SUFFIX):
                matches = [v for k, t, v in effects if k == effect and name == t]
                assert len(matches) == 1 and abs(matches[0] - amount) < 1e-4, (key, name)
    checks = [
        (TITAN+SUFFIX, "health_maximum_modifier"),
        (TITAN+SUFFIX, "default_weapon_modifier_hardpoint5"),
        ("tyranids_melee_hivetyrant", "max_damage_weapon_modifier"),
        (TITAN+SUFFIX, "enable_charge_modifiers"),
        (TITAN+SUFFIX, "keen_sight_radius_modifier"),
        (SQUAD+SUFFIX, "enable_squad_jump"),
        ("tyranids_melee_warrior", "max_damage_weapon_modifier"),
        ("tyranids_warrior", "health_maximum_modifier"),
        ("tyranids_warrior", "speed_maximum_modifier"),
        ("tyranids_melee_hormagaunt", "max_damage_weapon_modifier"),
    ]
    for item, match in zip(gear, checks, strict=True):
        raw = _read((data / ATTR / "research" / (item.Research+".rgd")).read_bytes())
        entries = _table(_table(raw)[MODIFIERS][1])
        assert match in [(_string(row[TARGET]), _name(row)) for _, row in _modifier_rows(entries)]
    entity = _read((data / EBP).read_bytes())
    squad = _read((DEP / SBP).read_bytes())
    aura = _read((data / ATTR / "abilities" / (CAMPAIGN_FIELD+".rgd")).read_bytes())
    assert (TITAN+SUFFIX+".lua").encode() in squad and b"tyranids_hivetyrant_wings_research.lua" in squad
    assert (CAMPAIGN_FIELD+".lua").encode() in entity and b"tyranids_hivetyrant_toxic_miasma.lua" in entity
    assert b"tyranids_hivetyrant_warp_field_research.lua" in aura and b"tyranids_capillary_tower" not in aura
    assert b"Weapon_Range_Upgrade_Shoulder" in entity and b"k5titan_fe" in entity
    controller = (data / "art/ebps/races/tyranids/troops/k5titan_fe.whe").read_bytes()
    assert all(s in controller for s in (b"vis_wings", b"weapon_range_upgrade_shoulder", b"vis_carapace", b"vis_adrenal"))
    _check_visuals(data)
    print("BATTLE GEAR PASS - 10 research bindings, 6 combat visuals, 9 additional campaign modifiers, campaign warp field")
