"""Use the Soulstorm commander rules for both Tyrant blueprints.

The campaign's starting unit, equipment and replacement must address the
same squad. Keep the original skirmish/AI unit and both production prices.
"""
import re
import struct
import battle_gear12 as g
import brood186 as b

REGULAR = g.SBP.with_name(g.SQUAD + ".rgd")
SQUADS = (REGULAR, g.SBP)
REFS = tuple("sbps\\races\\tyranids\\" + path.stem + ".lua" for path in SQUADS)
PRODUCTION = (0x0CC3C867, 0x0BC7DE3C)
REQUIRE = (0x0D7E048C, g.REQUIREMENTS)
SLOTS = (0x998413EA, 0xF4BEB137)
REPLACEMENT = 0x4F5B9D41
META, DISPLAY = 0x93D89AF4, 0x97956297
LIMIT = 0x63BBC72D


def _read(data, path):
    return g._table(g._read((data / path).read_bytes()))


def _rows(root, path):
    for key in path:
        kind, payload = root[key]
        assert kind == 100
        root = g._table(payload)
    return root


def _replace(root, path, value):
    """Keep offsets of untouched fields congruent modulo four at every level."""
    key = path[0]
    kind, old = root[key]
    if len(path) > 1:
        assert kind == 100
        value = _replace(g._table(old), path[1:], value)
    root[key] = kind, value + bytes((len(old) - len(value)) % 4)
    return g._pack(root)


def _text(name):
    return 3, name.encode("ascii") + b"\0"


def _cap(roster):
    # Same two-variant cumulative limit as the stock campaign commanders.
    units = {key: (entry if key == g.TYPE else _text("")) for key, entry in roster.items()}
    for key, name in zip(SLOTS, REFS):
        units[key] = _text(name)
    table = g._pack(units)
    kind, label = _text(r"requirements\required_cumulative_squad_cap.lua")
    return g._pack({
        PRODUCTION[1]: (100, table + bytes(-len(table) % 4)),
        g.TYPE: (kind, label + bytes(-len(label) % 4)),
        LIMIT: (0, struct.pack("<f", 1)),
        DISPLAY: (2, bytes(4)),
    })


def _mode(campaign, display):
    # Both the purchase check and the UI filter are necessary: both
    # blueprints use the same icon position and key in the Warrior Hive.
    return g._pack({
        g.TYPE: _text(r"requirements\required_human_player_metamap_game.lua"),
        META: (2, bytes([campaign])),
        DISPLAY: (2, bytes([display])),
    })


def build(data):
    root = _read(data, b.HIVE)
    roster = _rows(root, PRODUCTION)
    if g._string(roster[REPLACEMENT]) or g._string(roster[0xCCD15DAA]) != REFS[0]:
        raise ValueError("Unexpected Warrior Hive commander slots")
    cap = _cap(roster)
    changes = {b.HIVE: _replace(root, (*PRODUCTION, REPLACEMENT), _text(REFS[1])[1])}
    for campaign, path in enumerate(SQUADS):
        root = _read(data, path)
        rows = _rows(root, REQUIRE)
        names = {k: g._name(g._table(raw)) for k, (t, raw) in rows.items() if t == 100}
        limit, = [k for k, name in names.items() if name == "required_squad_cap"]
        gate = 0x2668C126 if campaign else 0x3546A2AD
        if (names[gate] != ("required_human_player_metamap_game" if campaign else "required_none")
                or names[0x781F4E8B] != "required_none"):
            raise ValueError(f"{path}: commander gates no longer match the source")
        for key, raw in ((limit, cap), (gate, _mode(campaign, False)),
                         (0x781F4E8B, _mode(campaign, True))):
            payload = _replace(root, (*REQUIRE, key), raw)
            root = g._table(payload)
        changes[path] = payload
    for path, body in changes.items():
        g._write(data / path, (data / path).read_bytes(), body)


def check(data):
    from qa_native import lua, seq
    race = lua(data / "scenarios/sp/races/tyranids_race.race")
    assert race.CommanderName == SQUADS[1].stem
    hive = _read(data, b.HIVE)
    roster = _rows(hive, PRODUCTION)
    sources = [p.read_bytes() for p in (data / b.HIVE.parent).glob("*.rgd")]
    # Do not let a future change introduce a shop route around a map unlock.
    sold = {name.decode("ascii") for blob in sources
            for name in re.findall(rb"research\\(tyranids_\w+)\.lua", blob)}
    gear = {item.Research for item in seq(race.WarGear)}
    assert len(gear) == 10
    assert sold & gear == {b.name(key) for key in (
        "hivetyrant_implant", "hivetyrant_warp_field", "hivetyrant_toxic_miasma",
        "warrior_adrenal_glands", "warrior_ext_carapace", "hormagaunt_adrenal_glands")}
    assert b.name(b.SKIRMISH) in sold
    weapons = set(re.findall(rb"weapon\\tyranids_(\w+)_hivetyrant\.lua", (data / g.EBP).read_bytes()))
    assert weapons == {b"melee", b"devourer_low", b"sct_talons_high", b"barbed_strangler",
                       b"bw", b"devourer", b"sct_talons", b"venom_canon"}
    assert g._string(roster[REPLACEMENT]) == REFS[1]
    for ref in REFS:
        assert sum(raw.count(ref.encode("ascii")) for raw in sources) == 1
    for campaign, path in enumerate(SQUADS):
        hero = g.EBP if campaign else g.EBP.with_name(g.TITAN + ".rgd")
        assert ("troops\\" + hero.stem + ".lua").encode("ascii") in (data / path).read_bytes()
        root = _read(data, path)
        rows = _rows(root, REQUIRE)
        rules = [g._table(raw) for t, raw in rows.values() if t == 100]
        names = [g._name(row) for row in rules]
        assert names.count("required_structure") == names.count("global_required_addon") == 1
        assert "required_squad_cap" not in names
        gates = [row for row in rules if g._name(row) == "required_human_player_metamap_game"]
        assert sorted((r[META][1][0], r[DISPLAY][1][0]) for r in gates) == [(campaign, 0), (campaign, 1)]
        cap, = [r for r in rules if g._name(r) == "required_cumulative_squad_cap"]
        assert cap[LIMIT] == (0, struct.pack("<f", 1)) and cap[DISPLAY][1][0] == 0
        units = _rows(cap, (PRODUCTION[1],))
        assert tuple(g._string(units[k]) for k in SLOTS) == REFS
        assert all(not g._string(v) for k,v in units.items() if k not in (*SLOTS, g.TYPE))
    print("COMMANDER PASS | 2 exclusive recruitment modes, shared cap 1, campaign replacement")
