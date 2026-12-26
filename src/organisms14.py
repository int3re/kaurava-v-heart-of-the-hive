"""Kaurava V stronghold objectives. SCAR places the node twice and the nest once.

The mission owns the invulnerability lifetime. Both buildings count for Annihilate.
Neither object can train units, change resources or hide itself.
"""
import os
from pathlib import Path
import struct

from battle_gear12 import _read, _write, _table, _pack, _string, TYPE
from world3d import chunk, parts, walk, header


MODS = Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods"
NIDS = MODS / "Tyranids/Tyranids/Data"
ART = MODS / "Tyranids_Art/Tyranids_Art/Data"
# Keep the basename used by SCAR, but place mission entities outside
# the folder the Tyranid race blueprint scans for construction orders.
BUILD_MENU = Path("attrib/ebps/races/tyranids/structures")
STRUCTURES = Path("attrib/ebps/races/npc/structures")
MODELS = Path("art/ebps/races/tyranids/structures")
SHARE = MODELS.parent / "texture_share"
OLD_SKIN = (SHARE / "elitehive").as_posix()
SKIN = (SHARE / "k5nursery").as_posix()
NODE, NEST = "k5_synapse_node", "k5_queen_nest"
OBJECTS = {
    NODE: ("capillary_tower", 3000, 18145460, "k5synapse", "i_capillary_tower"),
    NEST: ("xeno_hive",      6500, 18145464, "k5nursery",     "i_mutation_lair"),
}
SCALE = 1.6


def strings(lang):
    phrases = {
        "Russian": (
            "Синаптический узел",
            "— Живой проводник между роями и гнездом матки.",
            "— Пока цел хотя бы один узел, гнездо неуязвимо.",
            "— Уничтожьте оба узла, затем атакуйте гнездо.",
            "Гнездо матки",
            "— Под сводами выводковой камеры растёт новый рой.",
            "— Гнездо защищают два синаптических узла.",
            "— Когда оба узла падут, уничтожьте гнездо.",
        ),
        "English": (
            "Synapse Node",
            "– A living conduit between the broods and the queen's nest.",
            "– As long as one node survives, the nest is invulnerable.",
            "– Destroy both nodes, then attack the nest.",
            "Queen's Nest",
            "– A new swarm grows beneath the arches of the brood chamber.",
            "– Two synapse nodes protect the nest.",
            "– Once both nodes fall, destroy the nest.",
        ),
    }
    return dict(enumerate(phrases[lang], 18145460))


# Both structures are fully specified EBP tables. Retain the common building
# components only. In particular, do not inherit xeno_hive's spawner, research
# or support capacity, nor the capillary tower's planet-wide modifiers.
KEEP = {
    "modifier", "type", "event_manager", "structure", "sim_entity",
    # Match the campaign NPC beacons. Keep structure_ext for ownership,
    # targeting and building counts. No structure_buildable_ext or cost_ext.
    "entity_blueprint", "health", "sight", "ui",
}
BLUEPRINT, ANIMATOR = 0x794AAAA1, 0x92B8C01E
HEALTH, MAX_HP = 0x90255BA9, 0xF0A351FD
TYPE_EXT, TELEPORT, POSSESS = 0x105C0436, 0x850503E5, 0x865274F1
UI, HOTKEY, INFO = 0xA279183E, 0xCD51558C, 0x092474F8
UI_INDEX = 0x13CB3140
TITLE, HELP, ICON = 0xF3E31B6E, 0x4E5C158E, 0x931D540E
LINES = (0x277F7F59, 0x015BA553, 0x0EF8BC15)


def _extension(entry):
    kind, body = entry
    assert kind == 100
    return _string(_table(body)[TYPE]).split("\\")[-1].removesuffix("_ext.lua")


def _set_text(table, key, value):
    # Never shift an RGD field or change alignment. The original component
    # slots already have enough space for the new UTF-16 UCS references.
    kind, old = table[key]
    assert kind in (3, 4)
    encoded = (value + "\0").encode("utf-16le" if kind == 4 else "ascii")
    assert len(encoded) <= len(old)
    table[key] = kind, encoded.ljust(len(old), b"\0")


def _make_ebp(data, name):
    source, hp, first, model, _ = OBJECTS[name]
    raw = (NIDS / BUILD_MENU / ("tyranids_" + source + ".rgd")).read_bytes()
    root = {k: v for k, v in _table(_read(raw)).items() if _extension(v) in KEEP}
    assert {_extension(e) for e in root.values()} == KEEP
    blueprint = _table(root[BLUEPRINT][1])
    _set_text(blueprint, ANIMATOR, "races/tyranids/structures/" + model)
    if name == NEST:
        # Match the selection and collision dimensions to the larger mesh.
        for field in (0x1C1F3205, 0x3551F036, 0xA8DA5AF3):
            kind, value = blueprint[field]
            assert kind == 0
            blueprint[field] = kind, struct.pack("<f", struct.unpack("<f", value)[0] * SCALE)
    root[BLUEPRINT] = 100, _pack(blueprint)
    # Do not let an attacker acquire the objective or use it for summoning.
    flags = _table(root[TYPE_EXT][1])
    for key in (TELEPORT, POSSESS):
        kind, value = flags[key]
        assert kind == 2
        flags[key] = kind, bytes(len(value))
    root[TYPE_EXT] = 100, _pack(flags)
    health = _table(root[HEALTH][1])
    health[MAX_HP] = 0, struct.pack("<f", hp)
    root[HEALTH] = 100, _pack(health)
    ui = _table(root[UI][1])
    _set_text(ui, HOTKEY, "")
    # Restore the stock NPC default, not the donor's button position.
    ui[UI_INDEX] = 0, struct.pack("<f", 1.0)
    info = _table(ui[INFO][1])
    _set_text(info, TITLE, "$" + str(first))
    lines = _table(info[HELP][1])
    for k, (kind, _) in lines.items():
        if kind == 4:
            index = first + 1 + LINES.index(k) if k in LINES else 0
            _set_text(lines, k, "$" + str(index))
    info[HELP] = 100, _pack(lines)
    ui[INFO] = 100, _pack(info)
    root[UI] = 100, _pack(ui)
    _write(data / STRUCTURES / (name + ".rgd"), raw, _pack(root))


def _scaled_model(source):
    """Uniformly enlarge the animated brood chamber in model coordinates.

    All source meshes are skinned. Translate the bind pose, position keys,
    vertices and locators together. Never scale normals, weights, quaternions,
    UVs or animation times. Keep all original textures and event references.
    """
    def adjust(tag, version, raw, parent):
        body = bytearray(raw)

        def count(pos):
            return struct.unpack_from("<I", body, pos)[0]

        def scale(pos, floats):
            fmt = "<%df" % floats
            values = struct.unpack_from(fmt, body, pos)
            struct.pack_into(fmt, body, pos, *(v * SCALE for v in values))

        if tag == "DATASKEL":
            assert version == 5 and count(0) == 12
            pos = 4
            for _ in range(count(0)):
                pos += 4 + count(pos) + 4  # name and parent
                scale(pos, 3)
                pos += 28
            assert pos == len(body)
        elif tag == "DATAMARK":
            assert version == 1
            pos = 4
            for _ in range(count(0)):
                for _ in range(2):
                    pos += 4 + count(pos)  # marker name and parent
                scale(pos+36, 3)
                pos += 48
            assert pos == len(body)
        elif tag == "DATADATA" and parent == "FOLDMSLC":
            assert version == 2 and body[4] == 1
            pos = 17
            for _ in range(count(13)):
                pos += 8 + count(pos)  # bone name and index
            vertices = count(pos)
            assert count(pos+4) == 39 and 0 < vertices < 4096
            scale(pos+8, vertices*3)
        elif tag == "DATADATA" and parent == "FOLDANIM":
            assert version == 2 and count(8) == 12
            pos = 12
            for _ in range(count(8)):
                pos += 4 + count(pos)
                keys = count(pos)
                pos += 4
                for _ in range(keys):
                    scale(pos+4, 3)
                    pos += 16
                pos += 4 + count(pos)*20  # rotational keys
                assert body[pos] in (0, 1)
                pos += 1
            assert count(pos) == 11  # leave all mesh visibility tracks intact
        elif tag == "DATABVOL":
            assert version == 2 and len(body) == 61
            scale(1, 6)
        elif tag == "DATAANBV":
            assert version == 1 and len(body) == 24
            scale(0, 6)
        return bytes(body)

    def convert(raw, start=0, parent=""):
        out = []
        for tag, name, version, body, _ in parts(raw, start):
            if tag == "FOLDRSGM":
                assert name == b"elitehive\0"
                name = b"k5nursery\0"
            body = convert(body, 0, tag) if tag.startswith("FOLD") else adjust(tag, version, body, parent)
            out.append(chunk(tag, version, body, name))
        return b"".join(out)

    assert source.startswith(header)
    result = header + convert(source, len(header))
    assert len(result) == len(source)
    # One shared shader reference and twelve mesh/material bindings. Keep the
    # normal Hive's faction colour separate from the fortress's purple plates.
    assert len(OLD_SKIN) == len(SKIN) and result.count(OLD_SKIN.encode()) == 13
    return result.replace(OLD_SKIN.encode(), SKIN.encode())


def _material():
    """Keep the original shader and the entire authored alternate mip chain."""
    variant = (ART / (OLD_SKIN + "_default_1.rtx")).read_bytes()
    original = (ART / (OLD_SKIN + ".rsh")).read_bytes()
    (tag, _, tv, texture, _), = parts(variant, len(header))
    assert tag == "FOLDTXTR"
    (_, original_name, sv, shader, _), = (c for c in walk(original) if c[0] == "FOLDSHDR")
    reference = original_name.rstrip(b"\0")
    assert reference.lower() == OLD_SKIN.encode() and shader.count(reference) == 1
    shader = shader.replace(reference, SKIN.encode())
    return header + chunk("FOLDSHRF", 1, chunk("FOLDTXTR", tv, texture, SKIN)
                          + chunk("FOLDSHDR", sv, shader, SKIN), SKIN)


def _reject_old_copies(data):
    for name in OBJECTS:
        if (data / BUILD_MENU / (name + ".rgd")).exists():
            raise ValueError(f"{name} still in the Tyranid build menu. Use a clean staging directory.")


def build(data):
    _reject_old_copies(data)
    for name in OBJECTS:
        _make_ebp(data, name)
    folder = data / MODELS
    folder.mkdir(parents=True, exist_ok=True)
    for ext in (".whm", ".whe", ".lua"):
        raw = (ART / MODELS / ("elitehive" + ext)).read_bytes()
        (folder / ("k5nursery" + ext)).write_bytes(_scaled_model(raw) if ext == ".whm" else raw)
    (data / SHARE).mkdir(parents=True, exist_ok=True)
    (data / (SKIN + ".rsh")).write_bytes(_material())


def _check_menu(data):
    _reject_old_copies(data)
    race = Path("attrib/racebps/tyranids_race.rgd")
    race = (data if (data / race).is_file() else NIDS) / race
    paths = _table(_table(_read(race.read_bytes()))[0xED38FCA3][1])
    folder = Path("attrib/ebps") / _string(paths[0x5F0C22B7]).replace("\\", "/")
    assert folder == BUILD_MENU and not STRUCTURES.is_relative_to(folder)
    for name in OBJECTS:
        copies = list((data / "attrib/ebps").rglob(name + ".rgd"))
        assert copies == [data / STRUCTURES / (name + ".rgd")], copies
    # Localization and skin changes elsewhere must not alter construction.
    def commands(p):
        rgd = _table(_read(p.read_bytes()))
        bindings = {_extension(e): e for e in rgd.values()}
        ui = _table(rgd[UI][1])
        return (ui[HOTKEY], ui[UI_INDEX], bindings["structure_buildable"],
                bindings["cost"], bindings["requirement"])
    units = list((NIDS / BUILD_MENU).glob("tyranids_*.rgd"))
    assert len(units) >= 10
    for donor in units:
        overlay = data / BUILD_MENU / donor.name
        if overlay.exists():
            assert commands(overlay) == commands(donor), donor.name
    print("BUILD MENU PASS", len(units), "Tyranid structures, two NPC-only objectives")


def check(data):
    _check_menu(data)
    for name, (_, hp, first, model, icon) in OBJECTS.items():
        body = _read((data / STRUCTURES / (name + ".rgd")).read_bytes())
        root = _table(body)
        assert {_extension(e) for e in root.values()} == KEEP
        assert not any(part in body for part in (b"spawner_ext", b"resource_ext", b"sbps\\",
                                                  b"research\\", b"ability_ext", b"hq_ext"))
        assert _table(root[HEALTH][1])[MAX_HP] == (0, struct.pack("<f", hp))
        assert _string(_table(root[BLUEPRINT][1])[ANIMATOR]) == "races/tyranids/structures/" + model
        ui = _table(root[UI][1])
        info = _table(ui[INFO][1])
        assert not _string(ui[HOTKEY])
        assert ui[UI_INDEX] == (0, struct.pack("<f", 1.0))
        assert b"structure_buildable_ext" not in body and b"cost_ext" not in body
        assert all(_table(root[TYPE_EXT][1])[k][1][0] == 0 for k in (TELEPORT, POSSESS))
        assert _string(info[ICON]) == "tyranids_icons/" + icon
        for sub in ("ingame", "ingame_disabled"):
            tga = ART / "art/ui" / sub / "Tyranids_icons" / (icon + ".TGA")
            assert struct.unpack_from("<HHB", tga.read_bytes(), 12) == (64, 64, 32)
        lines = _table(info[HELP][1])
        for i, entry in enumerate([info[TITLE]] + [lines[k] for k in LINES]):
            assert entry[1].decode("utf-16le").rstrip("\0") == "$" + str(first+i)
            for lang in ("Russian", "English"):
                assert strings(lang)[first+i]
        folder = data / MODELS
        files = {ext: (folder / (model + ext)).read_bytes() for ext in (".whm", ".whe", ".lua")}
        chunks = list(walk(files[".whm"]))
        bounds = [struct.unpack_from("<6f", b, 1) for t, _, _, b, _ in chunks if t == "DATABVOL"]
        animations = {n.rstrip(b"\0") for t, n, _, _, _ in chunks if t == "FOLDANIM"}
        assert any(n.startswith(b"die") for n in animations)
        assert sum(n.startswith(b"idle") for n in animations) >= (5 if name == NEST else 3)
        height = bounds[-1][1] + bounds[-1][4]
        assert 14 < height < 21
        if name == NEST:
            for ext in (".whe", ".lua"):
                assert files[ext] == (ART / MODELS / ("elitehive" + ext)).read_bytes()
            assert files[".whm"].count(SKIN.encode()) == 13 and OLD_SKIN.encode() not in files[".whm"]
            material = (data / (SKIN + ".rsh")).read_bytes()
            assert material == _material()
            texture, = (d for t, _, _, d, _ in walk(material) if t == "FOLDTXTR")
            original = (ART / (OLD_SKIN + "_default_1.rtx")).read_bytes()
            assert texture == next(d for t, _, _, d, _ in walk(original) if t == "FOLDTXTR")
            bound, = (d for t, _, _, d, _ in walk(material)
                      if t == "DATACHAN" and d[12:16] != bytes(4))
            size, = struct.unpack_from("<I", bound, 12)
            assert bound[16:16+size] == SKIN.encode()
        print("OBJECTIVE PASS", name, hp, "base HP, height", round(height, 1), "no production")
