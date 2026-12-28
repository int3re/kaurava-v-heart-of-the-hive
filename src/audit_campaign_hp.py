"""Read the player-level health references in a copy of a DE battle snapshot.

Only the caller's single local file is accepted. No game paths, discovery,
network, writes, deserialization of scripts, names or account identifiers.
This is evidence of linked modifiers, not a reconstruction of current HP.
"""
from pathlib import Path
import argparse
import collections
import math
import re
import struct
import sys

import chunks

MAGIC = b"Relic Chunky\r\n\x1a\0" + struct.pack("<II", 1, 1)
HP = b"modifiers\\health_maximum_modifier.lua"
LIMIT = 16 * 1024 * 1024
GUARD = b"guard_infantry_guardsmen.rgd"
FACTIONS = {
    "tyranids_race": "Тираниды", "guard_race": "Гвардия", "ork_race": "Орки",
    "necron_race": "Некроны", "sisters_race": "Сёстры Битвы", "tau_race": "Тау",
    "space_marine_race": "Космодесант", "chaos_marine_race": "Хаос",
    "eldar_race": "Эльдары", "dark_eldar_race": "Тёмные Эльдары",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def word(data, i=0):
    return struct.unpack_from("<I", data, i)[0]


def rows(data, tag, ver=2000, only=False):
    for k, _, version, body, _ in chunks.parts(data):
        require(k == tag or not only, "Unexpected child in " + tag)
        if k == tag:
            require(version == ver, "Unknown version of " + tag)
            yield body


def one(data, tag, ver=2000, only=False):
    found, = rows(data, tag, ver, only)
    return found


def insert(items, key, value):
    require(key not in items, "Duplicate record identifier")
    items[key] = value


def entities(world):
    # DATAENTI starts with the entity ID and a zero-based DATAEBPT index.
    table = one(world, "DATAEBPT")
    blueprints = []
    pos = 4
    require(1 <= word(table) <= 65536, "Invalid blueprint count")
    for _ in range(word(table)):
        size = word(table, pos)
        pos += 4
        require(0 < size <= 1024 and pos + size <= len(table), "Short blueprint")
        blueprints.append(table[pos:pos+size].lower().split(b"\\")[-1])
        pos += size
    require(pos == len(table), "Unexpected blueprint data")
    objects = {}
    for entry in rows(one(world, "FOLDENTL"), "FOLDENTY", only=True):
        info = one(entry, "DATAENTI", 2001)
        key, index = struct.unpack_from("<II", info)
        require(len(info) == 56 and index < len(blueprints), "Invalid entity")
        insert(objects, key, blueprints[index])
    result = {}
    owners = set()
    for entry in rows(one(world, "FOLDPLLS"), "FOLDPLYR", 2001, True):
        # Only the numeric slot, never the player name.
        slot = word(one(entry, "DATAINFO"))
        raw = one(entry, "DATAEGRP")
        count = word(raw)
        require(len(raw) == 4 + 4*count and count <= len(objects), "Invalid group")
        group = collections.Counter()
        for i in range(count):
            key = word(raw, 4+i*4)
            require(key in objects and key not in owners, "Invalid entity owner")
            owners.add(key)
            group[objects[key]] += 1
        insert(result, slot, (count, group[GUARD]))
    return result


def modifier_table(state):
    definitions = one(one(state, "FOLDXWLD"), "FOLDMODM", 2001)
    result = {}
    for record in rows(definitions, "DATAMODI", 2001, True):
        # The first word is an opaque key scoped to this file.
        require(len(record) >= 32, "Short modifier definition")
        insert(result, word(record), record)
    return result


def attached(player, table):
    # Each controller has an ordered array of buckets. Entries consist of a
    # local handle and a reference into this snapshot's modifier manager.
    groups = {}
    for folder in rows(player, "FOLDMODC"):
        count = word(one(folder, "DATAMODD"))
        buckets = list(rows(folder, "DATAMDAC"))
        require(count in (28, 165) and len(buckets) == count, "Unknown controller")
        insert(groups, count, buckets)
    require(set(groups) == {28, 165}, "Missing controller")
    for count, buckets in groups.items():
        for i, bucket in enumerate(buckets):
            length = word(bucket)
            require(len(bucket) == 8 + length * 8, "Unexpected binding count")
            for j in range(length):
                key = word(bucket, 12+j*8)
                require(key in table, "Unresolved modifier")
                raw = table[key]
                if raw.endswith(HP+b"\0"):
                    yield count, i, raw


def multipliers(player, table):
    values = {}
    for count, index, raw in attached(player, table):
        target_size = word(raw, 28)
        start = 32 + target_size
        require(target_size <= 160 and len(raw) == start + 14 + len(HP)
                and word(raw, start+9) == len(HP), "Unknown health record")
        target = raw[32:start]
        require(not target or re.fullmatch(rb"[a-z0-9_]+", target), "Unknown scope")
        value, chance, kind, scope, extra = struct.unpack_from("<ffIII", raw, 8)
        require(kind == 2 and chance == 1 and extra == 0 and
                raw[start:start+9] == b"\1" + b"\0"*8, "Unexpected health operation")
        if not target:
            require((count, index, scope) == (165, 2, 1), "Unknown global binding")
        else:
            require(scope == 0, "Unknown typed binding")
        require(math.isfinite(value) and 0 < value <= 100, "Invalid HP multiplier")
        insert(values, target, round(value, 6))
    require(b"" in values, "No unique player-wide HP multiplier")
    return values


def inspect(raw):
    require(len(raw) <= LIMIT and raw.startswith(MAGIC), "Expected a DE battle snapshot")
    state = one(raw[len(MAGIC):], "FOLDSVGM", 2005, True)
    table = modifier_table(state)
    world = one(state, "FOLDSMEG", 2002)
    groups = entities(world)
    result = {}
    for entry in rows(one(world, "FOLDEPLS"), "FOLDEPIC", only=True):
        pid = one(entry, "DATAPIDI")
        slot = word(pid)
        require(len(pid) == 4 and slot in groups, "Missing owner")
        data = one(entry, "FOLDSIGP", 2005)
        header = one(data, "DATASIPD", 2003)
        n = word(header, 73)
        require(len(header) == 106+n and header[0] in (0, 1), "Invalid slot")
        race = header[77:77+n].decode("ascii")
        require(race in FACTIONS, "Unknown faction")
        total, guardsmen = groups[slot]
        values = multipliers(data, table)
        # Repeated or typed effects must not silently change the global value.
        scalar = values.pop(b"")
        insert(result, slot, dict(ai=bool(header[0]), race=race, entities=total,
                                  guardsmen=guardsmen, factor=scalar, typed=len(values)))
    require(2 <= len(result) <= 8 and result.keys() == groups.keys(), "Slot mismatch")
    require(sum(not r["ai"] for r in result.values()) == 1, "Expected a solo campaign")
    return [result[i] for i in sorted(result)]


def read_copy(path):
    require(path.suffix.lower() == ".sav" and not path.is_symlink() and path.is_file(),
            "Use an ordinary copy of a battle save")
    with path.open("rb") as stream:
        return inspect(stream.read(LIMIT+1))


def present(items):
    yield "Общие множители здоровья в записи боя"
    for row in items:
        if not row["entities"]:
            continue
        role = "Компьютер" if row["ai"] else "Игрок"
        extra = f" · рядовых гвардейцев {row['guardsmen']}" if row["guardsmen"] else ""
        if row["typed"]:
            extra += f" · отдельных модификаторов {row['typed']}"
        factor = format(row["factor"], ".6g").replace(".", ",")
        yield f"{role} · {FACTIONS[row['race']]} · ×{factor}{extra}"
    yield "Пустые позиции скрыты. Итоговое здоровье зависит от свойств бойца и других эффектов."


def main():
    parser = argparse.ArgumentParser(description="Сверить множители здоровья в одной копии боя DE.")
    parser.add_argument("snapshot", type=Path, help="Копия .sav из одиночной кампании")
    try:
        items = read_copy(parser.parse_args().snapshot)
    except (OSError, ValueError, struct.error):
        print("Проверка невозможна. Нужна полная копия поддерживаемой записи боя .sav.", file=sys.stderr)
        return 2
    print("\n".join(present(items)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
