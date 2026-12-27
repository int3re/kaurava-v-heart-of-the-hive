"""Moloch's army banner and race dispatch for captured DE points.

Only the three DE point models and their animation controllers are extended.
The owner's race selects a separate mantle and membrane in each model.
"""
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from battle_gear12 import _actions
from sga import SGA
from world3d import chunk, parts, walk, header, integer, string
import flag_mesh18 as standard

RACE = "tyranids_race"
IDENT = RACE + "/k5_moloch"
TGA = Path("art/banners") / (IDENT + ".tga")
ICON = Path("art/ui/swf/icons/race_icon_tyranids_race.dds")
TEAM = Path("art/team_colours/tyranids_race/Moloch.teamcolour")
ROOT = Path("art/ebps/environment/gameplay")
POINTS = ("strategic_point", "strategic_objective", "relic")
ARCHIVE = Path("DXP3/DXP3Data-Whm-Definitive.sga")
OP = Path("objective_points_SS/objective_points_SS/Data")
OP_WHE = ROOT / "strategic_point_op.whe"
CONDITION = "captured_by_tyranids"
PHASES = ("capturing", "captured", "open_after_flag_plant")
CLAUSE = integer(2) + string("flag_race") + integer(0) + string(RACE) + string("<none>")
TEST = integer(1) + string(CONDITION)
OP_LINKS = {"vis_all": ("ref_tyranids", "ref_default"),
            "vis_point_console": ("vis_no_console_ty", "vis_console"),
            "captured": ("point_captured_ty_override", "point_captured")}


def _encode(actions):
    def group(entries):
        return integer(len(entries)) + b"".join(
            string(name) + integer(mode) + (string(test) if mode < 2 else b"")
            for name, mode, test in entries)
    return integer(len(actions)) + b"".join(
        string(name) + group(motions) + group(children)
        for name, (motions, children) in actions.items())


def _branches(raw, op):
    actions = _actions(raw)
    assert _encode(actions) == raw
    if op:
        # OP already knows this race, but replaces the flag with a chimney.
        # Route only its Tyranid selector through OP's own banner/console.
        for key, (old, new) in OP_LINKS.items():
            items = actions[key][1]
            i, = (i for i, (name, _, condition) in enumerate(items)
                  if condition == CONDITION and name == old)
            assert new in actions
            items[i] = (new, items[i][1], CONDITION)
    else:
        # Only borrow the raise and flutter timings. ref_guard explicitly
        # shows the Aquila regardless of the owning player's banner_name.
        for mode in ("capturing", "captured"):
            motions, children = actions["guard_" + mode]
            assert ("ref_guard", 3, "") in motions and not children
            actions["k5_" + mode] = ([(standard.MOTION if name=="ref_guard" else name, flag, cond)
                                       for name, flag, cond in motions], [])
        for phase in PHASES:
            items = actions[phase][1]
            assert items[-1][1:] == (2, "") and not any(t == CONDITION for _, _, t in items)
            tag = "k5_captured" if phase == "captured" else "k5_capturing"
            items.insert(len(items)-1, (tag, 1, CONDITION))
    return _encode(actions)


def controller(raw, op=False):
    if not raw.startswith(header):
        raise ValueError("unrecognized point controller")
    seen = set()
    def rewrite(body, start=0):
        chunks = []
        for tag, name, ver, payload, _ in parts(body, start):
            if tag == "DATAFBIF":
                continue  # authoring metadata is not used by the game
            if tag in {"FOLDCLST", "FOLDCONL", "DATAACTS"}:
                if tag in seen:
                    raise ValueError("duplicate " + tag)
                seen.add(tag)
            if tag == "FOLDREBP":
                payload = rewrite(payload)
            elif tag == "FOLDCLST" and not op:
                payload += chunk("DATACLAS", 2, CLAUSE, CONDITION)
            elif tag == "FOLDCONL" and not op:
                payload += chunk("DATACOND", 1, TEST, CONDITION)
            elif tag == "FOLDMTRE" and not op:
                # The objective has extra light events on the flag motion.
                # Preserve them when switching only the visibility animation.
                (ver0, template), = ((v,b) for k,n,v,b,_ in parts(payload)
                                     if k=="DATAMTON" and n==b"ref_guard\0")
                clip=string("vis_guard_flag")
                assert template.count(clip)==1
                payload += chunk("DATAMTON",ver0,template.replace(clip,string(standard.CLIP)),standard.MOTION)
            elif tag == "DATAACTS":
                payload = _branches(payload, op)
            chunks.append(chunk(tag, ver, payload, name))
        return b"".join(chunks)
    result = header + rewrite(raw, len(header))
    assert seen == {"FOLDCLST", "FOLDCONL", "DATAACTS"}
    for kind, expected in (("DATACLAS", CLAUSE), ("DATACOND", TEST)):
        found = [b for tag, n, _, b, _ in walk(result)
                 if tag == kind and n.rstrip(b"\0") == CONDITION.encode()]
        assert found == [expected]
    return result


def _team(raw):
    # Preserve the selected badge, colours, pattern and line endings.
    rule = rb'(?m)^([ \t]*banner_name[ \t]*=[ \t]*)"([^"\r\n]*)"'
    found, = re.finditer(rule, raw)
    if found[2] not in (b"", IDENT.encode()):
        raise ValueError("Moloch already has a different custom banner")
    return raw[:found.start(2)] + IDENT.encode() + raw[found.end(2):]


def _banner(icon, texconv):
    # Format conversion of the existing K5 emblem. DE's player banners are
    # 128 x 192 BGRA, bottom scanline first. No drawing or channel recolour.
    if texconv is None:
        texconv = "texconv.exe"
    with tempfile.TemporaryDirectory(prefix="k5_banner_", dir=icon.parent) as tmp:
        subprocess.run([str(texconv), "-nologo", "-w", "128", "-h", "192",
                        "-m", "1", "-ft", "tga", "-f", "R8G8B8A8_UNORM",
                        "-o", tmp, str(icon)], check=True, stdout=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        data = (Path(tmp) / (icon.stem + ".tga")).read_bytes()
    assert data[:12] == b"\0\0\2" + bytes(9)
    assert struct.unpack_from("<HHB", data, 12) == (128, 192, 32)
    assert data[17] in (8, 40) and len(data) == 18 + 128*192*4 + 26
    if data[17] == 40:
        rows = [data[i:i+512] for i in range(18, 18+128*192*4, 512)]
        return data[:17] + b"\x08" + b"".join(reversed(rows)) + data[-26:]
    return data


def _controllers(game, mods, include_op):
    de = SGA(game / ARCHIVE)
    for name in POINTS:
        rel = ROOT / (name + ".whe")
        yield rel, de.read(rel.as_posix()), False
    source = mods / OP / OP_WHE
    if include_op is True or (include_op is None and source.is_file()):
        yield OP_WHE, source.read_bytes(), True


def build(game, mods, data, *, include_op=None, texconv=None):
    """Call after artwork.build and icons12.build in a clean staging tree."""
    outputs = {TEAM: _team((data / TEAM).read_bytes()),
               TGA: _banner(data / ICON, texconv),
               standard.RTX: standard.texture((data / ICON).read_bytes())}
    meshes = SGA(game / standard.ARCHIVE)
    for rel, raw, op in _controllers(game, mods, include_op):
        outputs[rel] = controller(raw, op)
        if not op:
            path = rel.with_suffix(".whm")
            outputs[path] = standard.model(meshes.read(path.as_posix()))
    for rel, raw in outputs.items():
        dest = data / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)


def check(game, mods, data, *, include_op=None):
    team = (data / TEAM).read_bytes()
    assert _team(team) == team and b'force_name = "Moloch"' in team
    assert b'associated_race = "tyranids_race"' in team
    banner = (data / TGA).read_bytes()
    assert banner[:18] == b"\0\0\2" + bytes(9) + struct.pack("<HHBB", 128, 192, 32, 8)
    assert len(banner) == 18 + 128*192*4 + 26 and banner.endswith(b"TRUEVISION-XFILE.\0")
    assert len(set(banner[18:-26:4])) > 64 and min(banner[21:-26:4]) == 255
    source = list(_controllers(game, mods, include_op))
    meshes = SGA(game / standard.ARCHIVE)
    assert (data / standard.RTX).read_bytes()==standard.texture((data / ICON).read_bytes())
    assert (data / OP_WHE).is_file() == any(op for _, _, op in source)
    for rel, raw, op in source:
        assert (data / rel).read_bytes() == controller(raw, op), rel
        model = rel.with_suffix(".whm")
        if op:
            assert not (data / model).exists()
        else:
            assert (data / model).read_bytes()==standard.model(meshes.read(model.as_posix())),model
    assert not (data / "art/banners/ork_race").exists()
    assert not (data / "attrib/racebps/ork_race.rgd").exists()
    print("BANNER PASS - Moloch, three DE models and controllers" + (" and Objective Points SS" if len(source) == 4 else ""))
