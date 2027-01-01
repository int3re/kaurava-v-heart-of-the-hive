"""Soulstorm campaign reserves. Restore two missing markers and audit purchases.

The local DXP3 archive supplies both maps. Only the two repeat-attack versions
in the staged mod get an extra marker. The garrison and trained troops share SBPs.
The honour guard has dedicated SBPs with the same EBP and the same upgrades.
"""
from collections import Counter
from math import hypot
from pathlib import Path
import re
import struct

import numpy as np

import battle_gear12 as rgd
import brood186
import gfx
import locale7
from world3d import chunk, integer, pack, parts, s, string, vals, walk

SP = Path("scenarios/sp")
SQUAD = "tyranids_squad_"
HONOUR = "termagant hormagaunt genestealer warrior ravener lictor zoanthropes carnifex gargoyle".split()
GARRISON = "woth termagant hormagaunt warrior".split()
# P1's open plateau on the repeat attack. The Tau stronghold's original
# scripted drop is 122m from this skirmish HQ and is deliberately not reused.
FIXES = {
    "8p_nan_yanoi_attack_skirmish": ("MM_Reinforcement12", (214, 20, -114)),
    "8p_peninsula of iseult_attack_skirmish": ("MM_Reinforcement13", (227, 13.5, -179)),
}


def _markers(raw):
    seen = set()
    markers = {}
    for kind, _, _, body, _ in walk(raw):
        if kind != "DATASMKD":
            continue
        idx, = vals(body, 0, "I")
        name, pos = s(body, 4)
        shape, pos = s(body, pos)
        if name.startswith("MM_Reinforcement"):
            assert name not in markers and shape == "basic_marker", name
        markers[name] = idx, vals(body, pos, "3f")
        seen.add(idx)
    return markers, seen


def _placement(raw, point, markers):
    x, y, z = point
    fields = {}
    entities = {}
    starts = {}
    for kind, _, _, body, _ in walk(raw):
        if kind in ("DATAHMAP", "DATAIMPA", "DATAIMAP"):
            fields[kind] = body
        elif kind == "DATAENTI":
            entities[vals(body, 0, "I")[0]] = vals(body, 44, "3f")
        elif kind == "FOLDPLYR":
            player = {k: b for k, _, _, b, _ in parts(body)}
            starts[vals(player["DATAINFO"], 0, "I")[0]] = vals(player["DATAEGRP"], 4, "I")[0]
    # Both maps use a 512m playable square inside the larger landscape.
    # Validate a flat 16m pad with extra clearance on the pathing grid.
    for kind, size, offset, radius, value in (
            ("DATAHMAP", 513, 8, 4, 4*y),
            ("DATAIMPA", 256, 12, 5, 2),
            ("DATAIMAP", 256, 8, 5, 0)):
        assert vals(fields[kind], 0, "II") == (size, size)
        grid = np.frombuffer(fields[kind], "u1", offset=offset).reshape(size, size)
        u, v = size//2 + x//2, size//2 + z//2
        pad = grid[v-radius:v+radius+1, u-radius:u+radius+1]
        assert pad.size == (2*radius+1)**2 and np.all(pad == value), (kind, point)
    def distance(pos):
        return hypot(pos[0]-x, pos[2]-z)
    assert min(map(distance, entities.values())) > 20
    assert min(distance(p) for _, p in markers.values()) > 14
    assert len(starts) == 8 and 20 < distance(entities[starts[1000]]) < 55
    assert all(distance(entities[i]) > 120 for owner, i in starts.items() if owner != 1000)


def _restore(raw, label, point):
    if not __debug__:
        raise RuntimeError("Run map validation with assertions enabled")
    markers, ids = _markers(raw)
    if label in markers:
        return raw
    assert len(markers) == len(ids) == 67 and max(ids) == 447
    expected = {"MM_Reinforcement" + str(i) for i in range(14)}
    assert expected - set(markers) == {label}
    _placement(raw, point, markers)
    body = integer(max(ids)+1) + string(label) + string("basic_marker")
    body += pack("5f3I", *point, 255., 255., 0, 0, 0)
    extra = chunk("FOLDSMKF", 1, chunk("DATASMKD", 1, body))

    def append_marker(buf):
        out = bytearray()
        for kind, name, ver, payload, _ in parts(buf):
            if kind == "FOLDSMKR":
                head, *rest = parts(payload)
                assert head[0] == "DATASMKI" and head[3] == integer(len(ids))
                assert len(rest) == len(ids) and all(t[0] == "FOLDSMKF" for t in rest)
                p = head[4]
                payload = payload[:p] + integer(len(ids)+1) + payload[p+4:] + extra
            elif kind in ("FOLDSCEN", "FOLDSMEG", "FOLDSCAR"):
                payload = append_marker(payload)
            out.extend(chunk(kind, ver, payload, name))
        return bytes(out)

    result = raw[:24] + append_marker(raw[24:])
    updated, new_ids = _markers(result)
    assert len(result) == len(raw)+len(extra)
    assert updated.pop(label) == (448, point) and updated == markers and new_ids == ids | {448}
    # This compares all entity, player, pathing, group, terrain and original
    # marker payloads, including marker order and every alternative side.
    def unchanged(buf):
        return [(k,n,v,b,p) for k,n,v,b,p in walk(buf)
                if not k.startswith("FOLD") and k != "DATASMKI" and not (k == "DATASMKD" and b == body)]
    assert unchanged(raw) == unchanged(result)
    return result


def build(data):
    pending = {}
    for mission, args in FIXES.items():
        key = SP / (mission + ".sgb")
        original = gfx.a.read(key.as_posix())
        revised = _restore(original, *args)
        path = Path(data) / key
        if path.exists() and path.read_bytes() not in (original, revised):
            raise ValueError(f"Refusing to overwrite an unrelated scenario edit in {key}")
        if revised != original:
            pending[path] = revised
    for path, blob in pending.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)


def _scenario(data, path):
    return (data / path).read_bytes() if (data / path).is_file() else gfx.a.read(path.as_posix())


def _areas(data, race):
    from qa_native import lua, seq, settings
    main = lua(data / SP / "kaurava.map")
    costs = dict(race.BonusSquadCosts)
    import balance185
    table = balance185.COSTS if (data / balance185.TUNING).is_file() else {n: 125+i*50 for i,n in enumerate(HONOUR)}
    assert costs == {prefix+SQUAD+n: table[n] for prefix in ("", "k5_") for n in HONOUR}
    points = set()
    for group in (race.ReinforcementSquads, race.DeepStrikeSquads, race.ReinforcementStructures):
        for row in seq(group):
            assert row.Cost > 0 and len(row.Markers)
            points.update(seq(row.Markers))
    for group in (race.ReinforcementSquads, race.DeepStrikeSquads):
        assert [row.Blueprint for row in seq(group)] == [SQUAD+n for n in GARRISON]
    awarded = Counter()
    missions = {}
    campaign_scripts = fallback = 0
    for territory in seq(main.Territories):
        item = settings(_scenario(data, SP / (territory.lower()+".ter")))
        troops = [row for row in (seq(item.VictoryBonusSquads) if item.VictoryBonusSquads else ())
                  if row.Race == "tyranids_race"]
        if item.Stronghold:
            assert not troops, territory
        else:
            assert len(troops) == 1 and troops[0].Count == 1 and troops[0].Blueprint in costs, territory
            awarded[troops[0].Blueprint] += 1
        if item.ScriptedMission:
            source = _scenario(data, SP / (item.MissionFileAttacking.lower()+".scar"))
            assert b"MetaMap_UpdatePlayerWargear(g_Player1)" in source
            campaign_scripts += 1
        if item.SkirmishWinConditions and "K5Brood" in seq(item.SkirmishWinConditions):
            fallback += 1
        for mode in ("MissionFileAttacking", "MissionFileAttackingConquered", "MissionFileDefending"):
            key = item[mode].lower()
            if key in FIXES:
                assert mode == "MissionFileAttackingConquered" and item.Stronghold
            if key not in missions:
                raw = _scenario(data, SP / (key+".sgb"))
                if key in FIXES:
                    assert raw == _restore(gfx.a.read("scenarios/sp/"+key+".sgb"), *FIXES[key])
                markers, _ = _markers(raw)
                assert points <= markers.keys(), (key, points - markers.keys())
                missions[key] = territory
    assert len(main.Territories) == 36 and len(missions) == 54 and FIXES.keys() <= missions.keys()
    assert sum(awarded.values()) == 26 and awarded.keys() == {"k5_"+SQUAD+n for n in HONOUR}
    assert campaign_scripts == 9 and fallback == 27
    print("RESERVES PASS - 36 territories, 54 scenario variants, 26 rewards, 9 guard types,",
          "4 garrison and 4 deep strike types,", campaign_scripts, "stock scripted gear calls,",
          fallback, "K5 gear fallbacks")


def _vanilla(data, path):
    source = rgd._read((rgd.DEP / path).read_bytes())
    current = rgd._read((data / path).read_bytes()) if (data / path).is_file() else source
    def undo(hit):
        key = int(hit[1][::2]) - locale7.OFFSET
        return ("$"+str(key)).encode("utf-16le") if 16000000 <= key < 16100000 else hit[0]
    expected=source
    if path.name in ("tyranids_carnifex.rgd","tyranids_carnifex_skiller.rgd"):
        stamp=data.parents[1]/"k5-build.txt"
        if stamp.is_file() and stamp.read_text("ascii").strip() in ("0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
            import finish192
            assert path.parent==finish192.ATTR
            expected=finish192._weight(source)
    assert locale7.ID.sub(undo, current) == expected, path
    return rgd._table(current)


def _weapons(fields):
    if 0x8F1A0EA1 in fields and rgd._string(fields[rgd.TYPE]) == r"tables\weapon_details.lua":
        name = rgd._string(fields[0x8F1A0EA1]).lower()
        if name:
            yield Path(name.replace("\\", "/")).stem
    for kind, raw in fields.values():
        if kind in (100, 101):
            yield from _weapons(rgd._table(raw))


def _gear(data, race):
    from qa_native import seq
    bindings = {}
    for name in sorted(set(HONOUR + GARRISON)):
        squad = SQUAD+name
        root = _vanilla(data, Path("attrib/sbps/races/tyranids") / (squad+".rgd"))
        load = rgd._table(root[0xE5E5A333][1])
        unit = rgd._string(rgd._table(load[0x885F1978][1])[0x5ABB4D2B]).lower()
        entity = Path("attrib") / Path(unit.replace("\\", "/")).with_suffix(".rgd")
        assert entity.stem == "tyranids_"+name
        body = _vanilla(data, entity)
        weapons = set(_weapons(rgd._table(body[rgd.COMBAT][1]))) if rgd.COMBAT in body else set()
        for weapon in weapons:
            _vanilla(data, Path("attrib/weapon") / (weapon+".rgd"))
        bindings[name] = {entity.stem, squad} | weapons
        if struct.unpack_from("<f", load[0x951DDDCA][1])[0] > struct.unpack_from("<f", load[0xD20D05D5][1])[0]:
            assert 0x7B636725 in root, squad
    targets = set.union(*bindings.values())
    purchases = seq(race.WarGear)
    assert len(purchases) == len(set(r.Research for r in purchases)) == 10
    def effects(raw):
        modifiers = rgd._table(rgd._table(rgd._read(raw))[rgd.MODIFIERS][1])
        return Counter(tuple(row.items()) for _, row in rgd._modifier_rows(modifiers)
                       if rgd._string(row[rgd.TARGET]).lower() in targets)
    # Check ordinary building research as well as campaign wargear. Several
    # damage modifiers for the same weapon may name different armour classes.
    research = {}
    for path in (rgd.DEP / "attrib/research").rglob("tyranids_*.rgd"):
        override = data / path.relative_to(rgd.DEP)
        expected = effects(path.read_bytes())
        seen = effects(override.read_bytes()) if override.is_file() else expected
        if brood186.present(data) and path.stem==brood186.name(brood186.CARAPACE):
            assert effects(rgd._research(data,brood186.SKIRMISH).read_bytes())==expected
            assert not seen
        elif brood186.present(data) and path.stem==brood186.name(brood186.LEAP):
            edited=Counter()
            for item,count in expected.items():
                row=dict(item)
                assert rgd._name(row)==brood186.SPEED and rgd._string(row[rgd.TARGET]) in brood186.WARRIORS
                assert row[rgd.VALUE]==(0,struct.pack("<f",1.5))
                row[rgd.VALUE]=0,struct.pack("<f",1.1)
                edited[tuple(row.items())]+=count
            assert seen==edited
        else:
            assert seen == expected, path.stem
        research[path.stem] = seen
    matched = {}
    for entry in purchases:
        seen = research[entry.Research]
        assert all(count == 1 for count in seen.values()), entry.Research
        affected = {rgd._string(dict(row)[rgd.TARGET]).lower() for row in seen}
        matched[entry.Research] = {unit for unit, names in bindings.items() if affected & names}
    assert matched["tyranids_warrior_adrenal_glands_research"] >= {"warrior", "ravener"}
    assert matched["tyranids_warrior_ext_carapace_research"] == {"warrior", "ravener"}
    assert matched[brood186.name(brood186.LEAP)] == {"warrior"}
    if brood186.present(data):
        assert not matched[brood186.name(brood186.CARAPACE)]
    assert matched["tyranids_hormagaunt_adrenal_glands_research"] == {"hormagaunt", "termagant"}
    script = (data / "scar/winconditions/K5Brood.scar").read_text("ascii")
    ids = re.findall(r'"(\w+)"', re.search(r"K5Gear\s*=\s*K5Gear\s+or\s*\{.*?research=\{(.*?)\}", script, re.S)[1])
    assert ["tyranids_"+name+"_research" for name in ids] == [r.Research for r in purchases]
    print("RESERVE GEAR PASS - 10 original SBP/EBP pairs, unchanged loadouts and reinforcement,",
          len(research), "research files,", len(matched), "campaign IDs,",
          sum(bool(v) for v in matched.values()), "affect reserve types")
    return matched


def check(data):
    from qa_native import lua
    data = Path(data)
    race = lua(data / SP / "races/tyranids_race.race")
    _areas(data, race)
    return _gear(data, race)
