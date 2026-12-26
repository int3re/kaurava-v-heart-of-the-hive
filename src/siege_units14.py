"""The Heart of the Hive and the campaign honour guard use separate cap-free SBPs.

The normal build menus and provincial garrisons retain their original SBPs.
Nothing about their costs, reinforcement, tech or their entity BPs is changed.
"""
import os
from pathlib import Path
import re
import struct
import zlib

import gfx
from battle_gear12 import _read, _table, _string, TYPE
from sga import SGA

ROOT = Path("attrib/sbps/races")
TYPES = ("carnifex", "ravener", "hive_guard", "genestealer", "warrior", "lictor",
         "termagant", "hormagaunt", "gargoyle", "zoanthropes")
MODS = Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods"
CAP = 0x0F0E2BE3
SUPPORT, INFANTRY = 0x0688D643, 0x4FA5F61A


def _sources(data):
    script = Path(__file__).with_name("K5Hive.scar").read_text("ascii")
    rows = re.search(r"^K5HiveAssault\s*=\s*\{(.*?)^\}", script, re.M | re.S)
    if not rows:
        raise ValueError("Missing siege assault table")
    names = re.findall(r'\{\s*"(\w+)"\s*,\s*\d+\s*\}', rows[1])
    assert len(names) == len(set(names)) == 27
    blueprints = {}
    for path in gfx.a.files:
        if path.startswith("attrib/sbps/races/") and path.endswith(".rgd"):
            src = Path(path)
            if src.stem in names:
                assert src.stem not in blueprints
                blueprints[src.stem] = src
    for name in names:
        src = blueprints[name]
        yield src, gfx.a.read(src.as_posix())
    for kind in TYPES:
        src = ROOT / "tyranids" / ("tyranids_squad_" + kind + ".rgd")
        localized = data / src
        path = localized if localized.is_file() else MODS / "Tyranids/Tyranids/Data" / src
        yield src, path.read_bytes()


def _field(buf, table, key, kind):
    """Return the absolute byte position of a typed RGD field."""
    count, = struct.unpack_from("<I", buf, table)
    start = table + 4
    end = start + 12 * count
    offset, = [v for k, t, v in struct.iter_unpack("<III", buf[start:end]) if k == key and t == kind]
    return end + offset


def _caps(raw):
    body = _read(raw)  # checks the original DATAAEGD length and CRC
    cap = _table(_table(body)[CAP][1])
    assert _string(cap[TYPE]) == r"sbpextensions\squad_cap_ext.lua"
    table = _field(raw, 52, CAP, 100)
    for key in (SUPPORT, INFANTRY):
        offset = _field(raw, table, key, 0)
        assert cap[key] == (0, raw[offset:offset+4])
        yield offset


def _copy(data, src):
    return data / src.with_name("k5_" + src.name)


def build(data):
    for src, original in _sources(data):
        dest = _copy(data, src)
        result = bytearray(original)
        for offset in _caps(original):
            struct.pack_into("<f", result, offset, 0)
        struct.pack_into("<I", result, 44, zlib.crc32(result[52:]))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(result)


def check(data):
    game = Path(os.environ["GAME"])
    archives = [gfx.a] + [SGA(game / name / (name+"Data.sga")) for name in ("DXP2", "WXP", "W40k")]
    art = MODS / "Tyranids_Art/Tyranids_Art/Data"
    longest = max(len(Path(path).stem) for path in gfx.a.files
                  if path.startswith("attrib/sbps/races/") and path.endswith(".rgd"))
    verified = set()
    for src, original in _sources(data):
        dest = _copy(data, src)
        assert dest.stem not in verified and len(dest.stem) <= longest
        verified.add(dest.stem)
        clone = dest.read_bytes()
        # Reverse just the two floats and the checksum, then compare the entire
        # file. Any changed cost, requirement, icon, upgrade or offset fails QA.
        restored = bytearray(clone)
        for offset in _caps(clone):
            assert clone[offset:offset+4] == bytes(4)
            restored[offset:offset+4] = original[offset:offset+4]
        restored[44:48] = original[44:48]
        assert restored == original, dest
        ui = _table(_table(clone[52:])[0xBC66A3B7][1])
        icon = _string(_table(ui[0x092474F8][1])[0x931D540E]).lower()
        assert icon
        for sub in ("ingame", "ingame_disabled"):
            path = "art/ui/" + sub + "/" + icon + ".tga"
            assert (art / path).is_file() or any(path in ar.files for ar in archives), path
    assert len(verified) == 37
    print("SIEGE PASS - 37 cap-free mission squads, 74 icon references, all other fields identical")
