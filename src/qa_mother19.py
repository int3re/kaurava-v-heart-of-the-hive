"""Tervigon checks for the combined solo rule, local WHM and actual RGD data."""
from pathlib import Path
import os
import re
import struct
import sys

from lupa.lua51 import LuaRuntime

import mother19 as k

SITES = set(range(36)) - {0, 1, 3, 6, 10, 11, 14, 15, 16, 18, 22, 23, 24, 26, 30, 31}
CASES = """
    normal defence coop unknown_coop active ally mirror wrong_battle no_attacker
    stronghold wrong_race cpu lost missing no_cap no_spawn already_empty
    grant_denied not_research charge_denied capfull battle replaced id_change
    site_change dead stolen other duplicate no_pos defeated now_coop finished
    reload lost_script lost_marker rebuy no_create post_spawn_error
    interval interval_exit interval_moved interval_owner
""".split()


def verify(scar):
    cases = [("map", site) for site in range(36)] + [(case, 32) for case in CASES]
    fixture = Path(__file__).with_name("test_mother19.lua").read_bytes()
    for case, site in cases:
        vm = LuaRuntime(register_eval=False, register_builtins=False)
        vm.execute("io=nil os=nil debug=nil package=nil require=nil loadfile=nil dofile=nil python=nil")
        vm.execute(fixture)
        vm.execute(scar)
        try:
            assert vm.globals().testMother19(case, site, site in SITES)
        except Exception as exc:
            raise AssertionError((case, site)) from exc
    print(f"MOTHER PASS | {len(cases)} Lua cases, 36 maps, 2 broods, cap, defeat, rehire, save/load")
    return len(cases)


def _records(data):
    import battle_gear12 as g
    import brood186
    sub = k._nested

    def read(rel):
        raw = (data / rel).read_bytes()
        assert g._pack(g._table(g._read(raw))) == g._read(raw)
        return g._table(g._read(raw))

    def number(root, *path):
        kind, payload = sub(root, *path[:-1])[path[-1]]
        assert kind == 0
        return struct.unpack_from("<f", payload)[0]

    def text(root, *path):
        return g._string(sub(root, *path[:-1])[path[-1]])

    def label(root, index):
        assert root[0xF3E31B6E][1].decode("utf-16le").strip("\0") == "$" + str(k.BASE + index)
        assert text(root, 0x931D540E) == k.ICON
        if not index:
            lines = sub(root, k.HELP)
            assert [lines[x][1].decode("utf-16le").strip("\0") for x in k.LABELS[:5]] == [
                "$" + str(k.BASE + j) for j in range(1, 6)]

    for language in ("Russian", "English"):
        content = (data.parent / "Locale" / language / "K5.ucs").read_text("utf16")
        for index, value in k.strings(language).items():
            assert content.splitlines().count(str(index) + "\t" + value) == 1, (language, index)
    hive = read(k.HIVE)
    paths = sub(hive, k.SPAWN, k.TABLE)
    expected = ["tyranids_squad_carnifex_" + v for v in ("khazi", "skiller")]
    expected += ["tyranids_squad_carnifex", "tyranids_squad_carnifex_uber", k.GROUP]
    slots = (0x998413EA, 0xF4BEB137, 0x49568243, 0xCCD15DAA, k.FIFTH)
    assert [text(paths, slot) for slot in slots] == ["sbps\\races\\tyranids\\" + n + ".lua" for n in expected]
    assert all(not text(paths, q) for q in set(paths) - set(slots) - {g.TYPE})
    assert k._hive(data)[1] == hive
    squad, unit = read(k.SBP), read(k.EBP)
    assert text(squad, 0xE5E5A333, 0x885F1978, 0x5ABB4D2B) == "ebps\\races\\tyranids\\troops\\" + k.UNIT + ".lua"
    assert number(squad, 0x0F0E2BE3, 0x0688D643) == 3
    assert number(squad, 0x0F0E2BE3, 0x4FA5F61A) == 0
    assert number(squad, 0xE5E5A333, 0x951DDDCA) == number(squad, 0xE5E5A333, 0xD20D05D5) == 1
    rules = sub(squad, 0x0D7E048C, g.REQUIREMENTS)
    tier, cap, human, hidden, access, spent = [sub(rules, key) for key in k.REQ]
    assert g._name(tier) == "global_required_addon"
    assert text(tier, 0x6A93C8E9) == r"addons\tyranids_hq_addon_2.lua"
    assert g._name(cap) == "required_squad_cap" and number(cap, 0x6D9C62C4) == 1
    assert g._name(human) == "required_human_player_metamap_game" and human[0x93D89AF4][1][0] == 1
    for row, name, flags in ((hidden, k.TECH[0], (1, 1, 0)), (access, k.TECH[0], (0, 0, 0)),
                             (spent, k.TECH[2], (0, 0, 1))):
        assert g._name(row) == "required_research"
        assert text(row, 0x3580CCC4) == "research\\" + name + ".lua"
        assert tuple(row[j][1][0] for j in (0x97956297, 0x1FE65FA9, 0x064F6A16)) == flags
    assert number(unit, k.COST_EXT, k.TIME, k.PRICE, 0xE330DA1C) == 520
    assert number(unit, k.COST_EXT, k.TIME, k.PRICE, 0x150FB7E0) == 0
    assert number(unit, k.COST_EXT, k.TIME, 0x0338164A) == 60
    assert number(unit, 0x90255BA9, 0xF0A351FD) == 2400
    assert number(unit, 0x4B94C56B, 0xFF8E60C4) == 12
    assert number(unit, 0xA279183E, k.HINT) == 5
    flags = sub(unit, 0x105C0436)
    assert tuple(flags[j][1][0] for j in (0xE3352D9E, 0x865274F1, 0x850503E5)) == (1, 0, 0)
    assert text(unit, 0x794AAAA1, 0x92B8C01E).lower() == "races/tyranids/troops/" + k.UNIT
    assert not text(unit, 0xA279183E, 0xCD51558C)
    assert {g._string(v) for key, v in sub(unit, k.ABILITY, 0x35EF6EC4).items()
            if key != g.TYPE and g._string(v)} == {
                r"abilities\tyranids_synapse_aura.lua", r"abilities\tyranids_synapse_aura_showoff.lua"}
    donor = read(k.EBPS / ("tyranids_" + k.DONOR + ".rgd"))
    if (data.parents[1]/"k5-build.txt").read_text("ascii").strip() in ("0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
        # Only the Carnifex acquired SyncKill_4. The Tervigon retains its
        # original controller and must not be sent into the horn throw.
        import finish192
        donor = g._table(finish192._weight(g._pack(donor),1.,0.))
    for field in (0xFE9E5F5A, 0xABCFBB71, 0x1D225EF8):
        assert donor[field] == unit[field]
    label(sub(unit, 0xA279183E, k.INFO), 0)
    label(sub(squad, 0xBC66A3B7, k.INFO), 0)
    for i, tech in enumerate(k.TECH):
        marker = read(Path("attrib/research") / (tech + ".rgd"))
        assert not list(g._modifier_rows(sub(marker, g.MODIFIERS)))
        assert all(marker[key] == expected for key, expected in brood186._defaults().items())
        label(sub(marker, k.INFO), 6 + i)
    kids = read(k.SBPS / "tyranids_squad_termagant.rgd")
    assert number(kids, 0x0F0E2BE3, 0x4FA5F61A) == 2
    assert number(kids, 0xE5E5A333, 0xD20D05D5) == 6
    print("MOTHER DATA PASS | HQ addon 2, Hive slot 5, 520/60s/3, cap 1, Synapse, RU/EN, three neutral save markers")


def _rig(data):
    """Verify all 24 controller clips and the belly's height at each live pose."""
    import numpy as np
    import chitin18
    import pose15
    import remesh15 as whm
    from troops15 import ART
    from world3d import walk
    marker=(data.parents[1]/"k5-build.txt").read_text("ascii").strip()
    updated=marker in ("0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")
    donor=k.MODELS/(k.DONOR+".whm")
    raw=(data/donor).read_bytes()
    if updated:
        import qa_broods192
        raw=qa_broods192.reference(k.DONOR,(ART/donor).read_bytes(),raw,ordered=marker in ("0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"))
    source = whm.read(raw)
    mesh = (data / k.MODELS / (k.UNIT + ".whm")).read_bytes()
    model = whm.read(mesh)
    assert whm.write(model) == mesh
    assert len(model.bones) == 114 and source.bones == model.bones[:-1]
    assert model.bones[-1].name == k.JOINT and model.bones[-1].parent == 13
    assert len(model.meshes) == len(source.meshes) == 18
    assert pose15.animations(model) == pose15.animations(source) and len(pose15.animations(model)) == 24
    controller = (data / k.MODELS / (k.UNIT + ".whe")).read_bytes()
    expected=(ART / k.MODELS / (k.DONOR + ".whe")).read_bytes()
    if updated:
        import discharge192
        expected=discharge192.controller(expected,False)
    assert controller == expected
    assert all(clip in controller for clip in (b"vis_stst", b"move_all_1", b"melee_attack_stfr_1"))
    sim = (data / k.MODELS / (k.UNIT + ".lua")).read_bytes()
    assert sim.count(b"0.78") == 2 and b"0.65" not in sim
    skin = (data / (k.SKIN + ".rsh")).read_bytes()
    attr, pixels = [v for tag, _, _, v, _ in walk(skin) if tag in ("DATAATTR", "DATADATA")]
    assert struct.unpack("<4I", attr) == (10, 512, 512, 10)
    assert len(pixels) == sum(max(4, 512 >> j)**2 for j in range(10))
    shaders = {name.rstrip(b"\0").decode() for tag, name, _, _, _ in walk(mesh) if tag == "DATASSHR"}
    assert shaders == {m.name for part in model.meshes for m in part.materials}
    assert {k.SKIN, k.HATCHLING} <= shaders
    for path in shaders:
        assert any((folder / (path + ".rsh")).is_file() for folder in (data, ART)), path
    added = 0
    for old, new in zip(source.meshes, model.meshes, strict=True):
        assert old.name == new.name
        if new.name not in ("model_head", "model_body"):
            assert np.array_equal(old.positions, new.positions) and np.array_equal(old.faces, new.faces)
            continue
        assert np.array_equal(old.faces, new.materials[0].faces)
        assert np.isfinite(new.positions).all() and np.isfinite(new.normals).all()
        assert np.max(abs(new.weights.sum(1)-1)) < .00001
        assert len(new.faces) * 3 < 65536
        for material in new.materials[1:]:
            faces = material.faces
            added += len(faces)
            assert faces.min() >= len(old.positions)
            p, q, r = new.positions[faces].transpose(1, 0, 2)
            normals = np.cross(q-p, r-p)
            assert np.min(np.linalg.norm(normals, axis=1)) > .00001
            if material.name == k.SKIN:
                assert (np.sum(normals * new.normals[faces].mean(1), axis=1) > 0).all()
    # The brood sac uses the pre-plating gaunt head and arms. Adaptive
    # smoothing in 0.19.3 removes exactly 380 splits on the hatchling.
    expected={"0.19.2 preview":19087,"0.19.3 preview":18707,"0.19.4 preview":18707,"0.19.5 preview":18707,"0.19.6 preview":18707,"0.19.7 preview":18707,"0.20.0 preview":18707,"0.20.4 preview":18707,"0.20.5 preview":18707,"0.21.0 preview":18707,"0.21.2 preview":18707,"0.21.3 preview":18707}
    assert added == expected.get(marker,14275), (marker,added)
    for label, ankle in (("model_legl", 4), ("model_legr", 110)):
        # The whole hip-to-hoof surface is connected. The underneath UV
        # island has a ten-vertex rim with identical bind and skin data, so
        # it stays welded in every clip, including articulated ankle motion.
        leg, = [part for part in model.meshes if part.name == label]
        top, sole = sorted(chitin18.islands(leg), key=len, reverse=True)
        assert len(top) > 900 and len(sole) == 22
        seam = (leg.positions[top, None] == leg.positions[np.array(sole)[None, :]]).all(2)
        a, b = np.where(seam)
        assert len(a) == len(set(a)) == len(set(b)) == 10
        for i, j in zip(a, b, strict=True):
            l, r = top[i], sole[j]
            assert tuple(leg.indices[l]) == tuple(leg.indices[r]) == (ankle, 255, 255, 255)
            assert tuple(leg.weights[l]) == tuple(leg.weights[r]) == (1, 0, 0, 0)
    body, = [v for v in model.meshes if v.name == "model_body"]
    assert body.palette == (("carnifexspine2", 13), (k.JOINT, 113))
    assert set(np.unique(body.indices)) == {13, 113, 255}
    assert len(body.materials) == 3 and body.materials[-1].name == k.HATCHLING
    if marker in ("0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
        assert len(body.materials[-1].faces)==704+679
    assert np.count_nonzero(body.weights[:, 1] > .01) > 3500
    bind = pose15.world_matrices(model.bones)
    reference = np.linalg.inv(bind[13])
    assert np.allclose(bind[13], bind[113])
    shown = pose15.visible(model, "idle_all_1", layers=("vis_stfr", "vis_stbk"))
    assert {"model_head", "model_body", "model_scythingtalonsfront", "model_scythingtalonsback"} <= set(shown)
    triangles = sum(len(mesh.faces) for mesh in model.meshes if mesh.name in shown)
    frames = 0
    clearance = 9999
    # Skin only the body for the floor test. Both palette entries share the
    # same rest pose and the new child only translates relative to the parent.
    for clip, raw in pose15._clips(model):
        src, flags, duration = pose15._tracks(source, clip)
        tracks, current, seconds = pose15._tracks(model, clip)
        assert flags.keys() == current.keys() and duration == seconds
        assert all(np.array_equal(flags[key], current[key]) for key in flags)
        assert set(tracks) - {k.JOINT} == set(src)
        for name in src:
            assert all(np.array_equal(l, r) for l, r in zip(src[name], tracks[name], strict=True))
        if not clip.startswith(("idle_all_", "die_normal_all_", "move_all_", "melee_attack_stfr_", "capture_all_")):
            continue
        motion, turns = tracks[k.JOINT]
        assert not len(turns) and len(motion) >= 17
        assert np.all(np.diff(motion[:, 0]) > 0) and np.max(np.abs(motion[:, 1:])) > .05
        if not clip.startswith("die_"):
            assert np.allclose(motion[0, 1:], motion[-1, 1:])
        for t in np.linspace(0, 1, whm._u32(raw, 0)):
            matrix = np.eye(4)
            for idx in (0, 12, 13):
                bone = model.bones[idx]
                tr, rot = tracks.get(bone.name, ((), ()))
                local = np.eye(4)
                local[:3, 3] = pose15._sample(tr, t, bone.position)
                q = pose15._sample(rot, t, bone.rotation, True)
                local[:3, :3] = pose15._matrix(q / np.linalg.norm(q))
                matrix = matrix @ local
            shift = matrix[1, :3] @ pose15._sample(motion, t, (0, 0, 0))
            y = matrix[1] @ reference
            low = float(np.min(body.positions @ y[:3] + y[3] + body.weights[:, 1] * shift))
            assert low >= .025, (clip, float(t), low)
            clearance = min(clearance, low)
            frames += 1
    normal, faded = [(data / p).read_bytes() for p in k.ICONS]
    assert normal[:18] == faded[:18] and normal[18:] != faded[18:]
    assert len(normal) == len(faded) == 18 + 128*128*4 and normal[21::4] == faded[21::4]
    assert normal[21::4].count(255) > 13000
    print(f"MOTHER MESH PASS | {added} extra triangles, {triangles} drawn, 114 bones, 24 clips, "
          f"{frames} sampled frames, minimum belly height {clearance:.3f}")


def check(data, scar=None):
    data = Path(data)
    if scar is None:
        scar = (data / "scar/winconditions/K5Brood.scar").read_text("ascii")
    if isinstance(scar, bytes):
        scar = scar.decode("ascii")
    section = k.script()
    assert scar.count(section.strip()) == 1
    symbols = (Path(os.environ["GAME"]) / "Tools/ScarDoc/function_list.htm").read_text("utf16")
    for func in set(re.findall(r"\b([A-Z]\w+_\w+)\(", section)):
        assert func.startswith("K5") or f'name="{func}"' in symbols, func
    _records(data)
    _rig(data)
    return verify(scar)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        check(Path(sys.argv[1]))
    else:
        verify(k.script())
