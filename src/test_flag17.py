"""Offline proof of point-owner selection. Does not launch the game."""
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile
import argparse
import struct
import os

from battle_gear12 import _actions
from world3d import walk, parts, string
import flag_mesh18 as standard
from sga import SGA
import flag17 as f

VANILLA = {
    "ork_race", "chaos_marine_race", "space_marine_race", "guard_race", "necron_race",
    "tau_race", "eldar_race", "dark_eldar_race", "sisters_race",
}


def _parse(raw):
    records = [(tag, name.rstrip(b"\0").decode("latin1"), body)
               for tag, name, _, body, _ in walk(raw)]
    actions, = (_actions(b) for tag, _, b in records if tag == "DATAACTS")
    races = {}
    for tag, name, b in records:
        if tag != "DATACLAS" or b"flag_race" not in b:
            continue
        assert struct.unpack_from("<2I", b) == (2, 9) and b[8:17] == b"flag_race"
        length, = struct.unpack_from("<I", b, 21)
        race = b[25:25+length].decode("ascii")
        assert race not in races
        races[race] = name
    return actions, races, records


def _select(chain, condition):
    for action, mode, check in chain:
        if (mode in (0, 1) and check == condition) or mode == 2:
            return action
    raise AssertionError("no point fallback")


def _cloth(art, mesh, name):
    assert name.encode() in mesh
    side = art if isinstance(art, bytes) else art.read_bytes()
    panel, = (struct.unpack("<4f", b) for tag, _, _, b, _ in walk(side) if tag == "DATAPTBN")
    width, height = next(struct.unpack("<2I", b) for tag, _, _, b, _ in walk(side) if tag == "DATAINFO")
    x, y, w, h = panel
    assert min(x, y) >= 0 and w > 0 and h > w and x+w <= width and y+h <= height


def _verify(src, dest, op=False):
    old, old_races, original = _parse(src)
    new, races, actual = _parse(dest)
    # Discard build metadata and the modified action lists. Everything else,
    # including all original race comparisons, motion data and sound, must match.
    def keep(records):
        return [(tag, n, b) for tag, n, b in records
                if not tag.startswith("FOLD") and tag not in ("DATAACTS", "DATAFBIF")
                and (op or n not in (f.CONDITION, standard.MOTION))]
    assert keep(original) == keep(actual)
    assert races[f.RACE] == f.CONDITION
    assert races == {**old_races, f.RACE: f.CONDITION}
    assert "ork_race" in races and races["ork_race"] != f.CONDITION
    if op:
        assert old.keys() == new.keys()
        assert {k for k in old if old[k] != new[k]} == set(f.OP_LINKS)
        for key, (previous, replacement) in f.OP_LINKS.items():
            assert old[key][0] == new[key][0] and len(old[key][1]) == len(new[key][1])
            for before, after in zip(old[key][1], new[key][1]):
                if before[2] == f.CONDITION:
                    assert before[0] == previous and after == (replacement, before[1], f.CONDITION)
                else:
                    assert before == after
        assert _select(new["vis_all"][1], f.CONDITION) == "ref_default"
        assert _select(new["captured"][1], f.CONDITION) == "point_captured"
        assert _select(new["vis_point_console"][1], f.CONDITION) == "vis_console"
        assert _select(new["vis_all"][1], races["tyranid_race"]) == "ref_splinterfleet"
        return len(old_races)-1

    assert set(old_races) == VANILLA
    motion, = (b for tag, n, b in actual if n==standard.MOTION and tag=="DATAMTON")
    assert string(standard.CLIP) in motion and b"vis_guard_flag" not in motion
    assert new.keys() - old.keys() == {"k5_capturing", "k5_captured"}
    assert {k for k in old if old[k] != new[k]} == set(f.PHASES)
    for phase in f.PHASES:
        assert new[phase][0] == old[phase][0]
        chain, expected = new[phase][1], old[phase][1]
        assert [x for x in chain if x[2] != f.CONDITION] == expected
        for race in VANILLA | {"unknown_race"}:
            actual_owner = _select(chain, races.get(race))
            assert actual_owner == _select(expected, old_races.get(race))
        action = _select(chain, f.CONDITION)
        assert action == ("k5_captured" if phase == "captured" else "k5_capturing")
        assert (standard.MOTION, 3, "") in new[action][0]
        assert ("ref_guard", 3, "") not in new[action][0]
        assert ("flag_idle_overlay", 3, "") in new[action][0]
        assert ("ref_orks", 3, "") not in new[action][0]
    return len(VANILLA) * len(f.PHASES)


def _inspect_model(raw):
    """Parse the mesh attachments and opacity keys separately from the writer."""
    from io import BytesIO
    from remesh15 import _bones
    def uint():
        return struct.unpack("<I", src.read(4))[0]
    def label():
        return src.read(uint()).decode("ascii")
    slots, clips, attachments = {}, {}, {}
    bones = _bones(next(b for k,n,_,b,_ in walk(raw) if k=="DATASKEL"))
    for k,n,_,b,_ in walk(raw):
        if k=="FOLDMSLC":
            name=n[:-1].decode("ascii")
            assert name not in slots
            slots[name]=b
        elif k=="FOLDMSGR":
            src=BytesIO(next(body for tag,_,_,body,_ in parts(b) if tag=="DATADATA"))
            for _ in range(uint()):
                key=label()
                assert uint()==0
                attachments[key]=struct.unpack("<i", src.read(4))[0]
            assert not src.read()
        elif k=="FOLDANIM":
            anim=n[:-1].decode("ascii")
            assert anim not in clips
            assert all(child==n for _,child,*_ in parts(b))
            src=BytesIO(next(body for tag,_,_,body,_ in parts(b) if tag=="DATADATA"))
            src.read(8)
            for _ in range(uint()):
                label()
                src.read(16*uint())
                src.read(20*uint()+1)
            curves=src.getvalue()[:src.tell()]
            opacity={}
            for _ in range(uint()):
                key=label()
                assert src.read(12)==struct.pack("<3I",2,0,0)
                opacity[key]=[struct.unpack("<2f",src.read(8)) for _ in range(uint())]
            assert src.read()==bytes(4) and opacity.keys()==slots.keys()
            clips[anim]=(curves, opacity)
    assert slots.keys()==attachments.keys()
    return slots,attachments,clips,bones


def _verify_model(before,after,controller):
    import numpy as np
    from remesh15 import _mesh
    original,parents,old,bones=_inspect_model(before)
    slots,links,clips,other=_inspect_model(after)
    assert other==bones
    own={standard.POLE,standard.CLOTH}
    guard={"guard_banner","guard_banner_rod"}
    assert slots.keys()-original.keys()==own
    for name in original:
        assert original[name]==slots[name] and parents[name]==links[name]
    assert clips.keys()-old.keys()=={standard.CLIP}
    for name,(curve,tracks) in old.items():
        newcurve,newtracks=clips[name]
        assert newcurve==curve and all(newtracks[k]==v for k,v in tracks.items())
        assert all(newtracks[x]==[(0.,0.)] for x in own)
    newcurve,tracks=clips[standard.CLIP]
    assert newcurve==old["vis_guard_flag"][0]
    assert all(tracks[k]==[(0.,1.)] for k in own)
    assert all(tracks[k]==[(0.,0.)] for k in guard)
    assert all(tracks[k]==v for k,v in old["vis_guard_flag"][1].items() if k not in guard)
    # DE combines visibility, flutter, lifting and base tracks. Compare the
    # full ordered opacity stacks, not just the single positive visibility key.
    actions,_,records=_parse(controller)
    clip={key:b[8:8+struct.unpack_from("<I",b,4)[0]].decode("ascii")
          for tag,key,b in records if tag=="DATAMTON"}
    for phase in ("capturing","captured"):
        def stack(prefix,key):
            return [clips[clip[m]][1][key] for m,_,_ in actions[prefix+"_"+phase][0]]
        for src,own_key in (("guard_banner",standard.CLOTH),("guard_banner_rod",standard.POLE)):
            assert stack("guard",src)==stack("k5",own_key)
            for other in (stack("k5",src),stack("guard",own_key)):
                assert all(value==0 for curve in other for _,value in curve)
    assert links[standard.POLE]==parents["guard_banner_rod"] and links[standard.CLOTH]==-1
    assert bones[links[standard.POLE]].name=="guard_banner_rod"
    for key in own:
        b=next(p for k,n,v,p,_ in parts(slots[key]) if k=="DATADATA")
        # DE stores the vertex count / 3 at offset 5 in these models.
        # The local legacy mesh reader expects the actual triangle count.
        pos=b.index(string(standard.MAT))+len(string(standard.MAT))
        triangles=struct.unpack_from("<I",b,pos)[0]//3
        obj=_mesh(b[:5]+struct.pack("<I",triangles)+b[9:],key,links[key])
        assert len(obj.materials)==1 and obj.materials[0].name==standard.MAT
        assert np.isfinite(obj.positions).all() and (obj.uv>=0).all() and (obj.uv<=1).all()
        vertices=obj.positions[obj.faces]
        cross=np.cross(vertices[:,1]-vertices[:,0],vertices[:,2]-vertices[:,0])
        assert (np.linalg.norm(cross,axis=1)>1.e-8).all()
        if key==standard.CLOTH:
            assert len(obj.palette)==3 and all(bones[i].name==name for name,i in obj.palette)
            assert np.ptp(obj.uv,axis=0).min()>.70
            assert np.allclose(obj.weights.sum(1),1)
    shader,=(b for k,n,_,b,_ in walk(after) if k=="FOLDSHDR" and n[:-1].decode()==standard.MAT)
    assert shader.count(string(standard.TEXTURE))==2 and b"ig_strategicpflag" not in shader
    assert sum(k=="FOLDSTXT" and n[:-1].decode()==standard.TEXTURE for k,n,*_ in walk(after))==1
    return len(old)


def run(game, mods, baseline, work, converter=None):
    if not __debug__:
        raise RuntimeError("run with Python assertions enabled")
    work.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=work, prefix="flag_") as folder:
        def make(name, source, op):
            out = Path(folder) / name / "Data"
            for rel in (f.ICON, f.TEAM):
                dst = out / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                copyfile(baseline / rel, dst)
            f.build(game, source, out, texconv=converter, include_op=op)
            f.check(game, source, out, include_op=op)
            assert (out / f.ICON).read_bytes() == (baseline / f.ICON).read_bytes()
            assert (out / f.TEAM).read_bytes() == f._team((baseline / f.TEAM).read_bytes())
            assert not (out / "attrib").exists()
            return out

        clean = make("clean", Path(folder) / "empty", None)
        forced = make("pack", mods, False)
        art = SGA(game / "W40k/W40kData-Whm-Definitive.sga")
        cloth = SGA(game / "W40k/W40kData-SharedTextures-Definitive.sga")
        slot = "art/ebps/races/imperial_guard/texture_share/ig_strategicpflag"
        total = animations = 0
        for rel, src, op in f._controllers(game, mods, False):
            _cloth(cloth.read(slot + "_default.wtp"), art.read(rel.with_suffix(".whm").as_posix()), slot)
            blob = (clean / rel).read_bytes()
            total += _verify(src, blob)
            assert blob == (forced / rel).read_bytes()
            model=rel.with_suffix(".whm")
            assert (clean/model).read_bytes()==(forced/model).read_bytes()
            animations+=_verify_model(art.read(model.as_posix()), (clean/model).read_bytes(), blob)
        assert total == 81 and animations==61
        print("DE PASS - 81 original race choices, 9 Tyranid branches, 61 untouched original tracks, 3 separate animated standards")
        if (mods / f.OP / f.OP_WHE).is_file():
            extra = make("extra", mods, None)
            for path in clean.rglob("*"):
                if path.is_file():
                    assert path.read_bytes() == (extra / path.relative_to(clean)).read_bytes()
            dep = mods / f.OP
            slot = "art/ebps/races/default/texture_share/default_banner"
            _cloth(dep / (slot + "_default.wtp"), (dep / f.OP_WHE.with_suffix(".whm")).read_bytes(), slot)
            count = _verify((dep / f.OP_WHE).read_bytes(), (extra / f.OP_WHE).read_bytes(), True)
            print("OP PASS -", count, "other race bindings intact, only three Tyranid links changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="staged Mod/Data containing the K5 race icon and Moloch")
    parser.add_argument("work", type=Path, help="temporary test directory")
    parser.add_argument("--texconv", type=Path)
    args = parser.parse_args()
    run(Path(os.environ["GAME"]), Path(os.environ["APPDATA"]) / "Relic Entertainment/Dawn of War/Mods",
        args.data, args.work, args.texconv)
