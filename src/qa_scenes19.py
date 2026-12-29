"""Replay all story branches against the real objective / evacuation functions."""
from pathlib import Path
import re
import struct

from lupa.lua51 import LuaRuntime

import scenes19

ROOT = Path(__file__).parent
KEYS = [""] * 31 + list(scenes19.SITES)
MAPS = ("terraces", "glasshouse", "breakwater", "masts")


def _runtime():
    vm = LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
    return vm


def _cases():
    for slot in (0, 1):
        for variant, other in enumerate((0, 33, 34, 35)):
            yield "normal", 32, other, 1, slot, variant
        for variant, other in enumerate((0, 32, 34, 35)):
            for wind in (1, -1):
                yield "normal", 33, other, wind, slot, 4 + variant
        for variant, other in enumerate((0, 33, 32)):
            for outcome in (1, 2, 3):
                yield "normal", 34, other, outcome, slot, 7 + outcome + 3 * variant
            for last in (0, 1, 2):
                yield "normal", 35, other, last, slot, 17 + variant
    for site, line in ((32, 0), (33, 4), (34, 8), (35, 17)):
        for mode in ("before", "mid", "boxed", "disabled", "no_fx", "broken_fx"):
            yield mode, site, 0, 1, 0, line
        for mode in ("invalid_start", "dead", "guard_changed", "coop_late", "game_over"):
            yield mode, site, 0, 1, 0, 100
        if site < 35:
            yield "caption", site, 0, 1, 0, line
    for mode in ("old_save", "missing", "stronghold", "coop", "paired", "defend", "observer",
                 "other", "lost_hive", "bad_owner", "wrong_attacker", "already_owned"):
        yield mode, 32, 0, 1, 0, -1
    for site in range(32):
        yield "foreign", site, 0, 1, 0, -1
    for mode, site in (("network", 35), ("mismatch", 32), ("allied", 33),
                       ("masts_stopped", 35), ("no_evac", 34), ("not_complete", 32)):
        yield mode, site, 0, 1, 0, 100
    for mode in ("offset1", "offset2", "late_call"):
        yield mode, 35, 33, 0, 1, 18
    yield "release", 34, 32, 2, 0, 15
    yield "stuck", 32, 33, 1, 0, 1


def _material_check():
    import air15
    artifacts = {}
    for name, args in scenes19.FX.items():
        vm = _runtime()
        payload = scenes19.definition(name)
        vm.execute(payload)
        types = vm.globals().fxtypes
        assert len(types) == 2
        emitter, ring = [{p.name: p.value for p in types[i].fx.properties.values()} for i in (1, 2)]
        assert emitter["Emitter_Loop"] == ring["Loop"] == 0
        assert emitter["Emitter_Duration"] + ring["Duration"] < 4.5
        assert ring["Texture"] == "K5/" + args[3] + ".TGA"
        assert args[5][0][-1] == args[5][-1][-1] == 0
        stem = "scene19_" + name
        artifacts["art/events/k5/" + stem + ".events"] = air15.payload(stem)
        artifacts["art/fx/k5/" + stem + ".lua"] = payload
    return artifacts


def _simulate(scar):
    fixture = (ROOT / "test_scenes19.lua").read_bytes()
    cues, points, visuals = set(), set(), set()
    for count, case in enumerate(_cases(), 1):
        vm = _runtime()
        vm.execute(fixture)
        vm.execute(scar)
        try:
            assert vm.globals().testScenes19(*case)
        except Exception as exc:
            raise AssertionError(case) from exc
        for row in vm.globals().sceneSamples.values():
            points.add((case[1], row.x, row.y, row.z))
            visuals.add(row.name)
        for key in vm.globals().sceneCues.values():
            cues.add(int(key[1:]))
    assert visuals == set(scenes19.FX)
    for lang in ("Russian", "English"):
        messages = scenes19.strings(lang)
        assert cues == set(messages) and len(cues) == 20
        assert len(set(messages.values())) == len(messages)
        assert all(len(s) <= 108 and "\n" not in s and "\t" not in s for s in messages.values())
    print(f"SCENES PASS | {count} cases, {len(cues)} lines, {len(visuals)} finite effects")
    return points


def verify(scar):
    if not __debug__:
        raise RuntimeError("Enable assertions for scene QA")
    assert scar.strip() == scenes19.script(KEYS).strip()
    for forbidden in ("Camera_", "FOW_", "Cmd_", "Command_", "Ping_", "Objective_",
                      "Squad_", "Entity_", "PlayerProfile_", "Sound_", "FXEventLooping",
                      "World_Set", "Player_Set", "MetaMap_Set", "Rule_AddOneShot"):
        assert forbidden not in scar, forbidden
    _material_check()
    support = "\n".join((ROOT / (name + ".scar")).read_text("ascii")
                        for name in ("K5Evac", "K5Port", "K5Masts", "K5Delta", "K5Front19"))
    support = re.sub(r"@(\w+)@", lambda m: str(KEYS.index(m[1])), support)
    return _simulate(support + "\n" + scar)


def check(data, scar):
    from world3d import walk

    assert scenes19.script(KEYS).strip() in scar
    for name, contents in _material_check().items():
        assert (data / name).read_bytes() == contents, name
    for args in scenes19.FX.values():
        assert (data / "art/fx/k5" / (args[3].lower() + ".tga")).is_file()
    for lang in ("Russian", "English"):
        ucs = data.parent / "Locale" / lang / "K5.ucs"
        rows = [s.split("\t", 1) for s in ucs.read_text("utf16").splitlines() if s.startswith("181481")]
        assert len(rows) == len(scenes19.LINES)
        assert {int(k): s for k, s in rows} == scenes19.strings(lang)
    points = _simulate(scar)
    for site, name in enumerate(MAPS, 32):
        raw = (data / "scenarios/sp" / ("4p_k5_" + name + ".sgb")).read_bytes()
        terrain, = (chunk for tag, _, _, chunk, _ in walk(raw) if tag == "DATAHMAP")
        assert struct.unpack_from("<II", terrain) == (257, 257)
        for i, x, y, z in points:
            if site == i:
                ground = terrain[8 + (128 + round(z / 2)) * 257 + 128 + round(x / 2)] / 4
                assert abs(y - ground - .22) < .001, (name, x, z, y, ground)
    print(f"SCENES DATA PASS | {len(points)} positions on {len(MAPS)} SGB heightmaps")
