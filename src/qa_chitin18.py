"""Verify the shell, rigs and wargear without opening the game."""
import argparse
import struct
from pathlib import Path
import numpy as np
from world3d import walk
import chitin18 as shell
import remesh15 as whm
from pose15 import animations,visible,pose
from apex18 import LAYERS
from qa_lore18 import check_gear


def shader(blob):
    fields=list(walk(blob))
    key=shell.MAT.encode()
    assert blob.count(key)==4
    assert [n.rstrip(b"\0") for t,n,_,_,_ in fields if t.startswith("FOLD") and n]==[key]*3
    attrs,=[b for k,_,_,b,_ in fields if k=="DATAATTR"]
    assert struct.unpack("<4I",attrs)==(10,512,512,10)
    data,=[b for k,_,_,b,_ in fields if k=="DATADATA"]
    assert len(data)==sum(max(4,512>>i)**2 for i in range(10))
    words=np.frombuffer(data,dtype="<u4").reshape(-1,4)
    assert np.all(words[:,:2]==0xffffffff)
    assert len(np.unique(words[:,2]))>100
    channels=[b for k,_,_,b,_ in fields if k=="DATACHAN"]
    assert len(channels)==6 and channels[0][16:].startswith(key)
    assert not any(key in c for c in channels[1:])
    print("MATERIAL PASS | BC2, 10 levels, 6 channels, opaque")


def check(ref,candidate,*,gear=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if ref is None and gear:
        raise ValueError("Gear comparison needs the previous reference directory")
    whm.check(candidate)
    blob=(candidate/shell.RSH).read_bytes()
    shader(blob)
    assert blob==shell.material(((ref or candidate)/shell.TEMPLATE).read_bytes())
    finisher=False
    talons=False
    clips=0
    frames=0
    mixtures=0
    for i,rel in enumerate(whm.MODELS):
        new=(candidate/rel).read_bytes()
        dst=whm.read(new)
        assert whm.write(dst)==new
        if i==0:
            finisher="k5_tail_hook" in animations(dst)
            talons="k5_talon_cross" in animations(dst)
        layers=set(shell.LAYERS)
        if talons:
            import tyrant19
            layers.update(tyrant19.SHELLS)
        paired=[(None,b) for b in dst.meshes]
        if ref is not None:
            old=(ref/rel).read_bytes()
            original=shell.register(old)
            if i==0 and finisher:
                import strike184
                original=strike184.model_patch(original)
            if talons:
                original=(tyrant19.talon.model_patch(original) if i==0 else
                          tyrant19.ground(whm.read(original)))
            assert list(whm._rig(original))==list(whm._rig(new))
            src=whm.read(original)
            assert src.bones==dst.bones and len(src.meshes)==len(dst.meshes)
            paired=list(zip(src.meshes,dst.meshes))
        keys=[raw[4:].decode("ascii") for tag,_,_,raw,_ in walk(new) if tag=="DATASSHR"]
        assert len(set(keys))==len(keys)==3 and keys[-1]==shell.MAT
        clean={"basebody","baselegs","sthl","sthr","dvll","dvlr"}
        if talons:
            clean.add("wings")
        for a,b in paired:
            if a is not None:
                assert (a.name,a.parent,a.palette)==(b.name,b.parent,b.palette)
            assert b.materials and sum(len(m.faces) for m in b.materials)==len(b.faces)
            assert all(mat.name in keys for mat in b.materials)
            assert (shell.MAT in {mat.name for mat in b.materials})==(b.name in layers)
            if b.name in clean:
                assert whm._boundary(b)==(0,0),b.name
            if a is not None and b.name not in {*shell.LAYERS,*clean,"stll","stlr"}:
                for attr in (*shell.lore18.FIELDS,"faces"):
                    np.testing.assert_array_equal(getattr(a,attr),getattr(b,attr))
            if b.name in layers:
                assert np.all((b.uv>=0)&(b.uv<=1))
                if len(b.materials)>1:
                    assert b.materials[0].faces.max()<b.materials[1].faces.min()
        for clip in animations(dst):
            clips+=1
            if clip.startswith("vis_"):
                continue
            for t in (0.,.15,.33,.5,.72,.90,1.):
                sample=pose(dst,clip,t)
                for part in sample.meshes:
                    assert np.isfinite(part.positions).all() and np.isfinite(part.normals).all()
                frames+=1
        if i!=1:
            for mask in range(32):
                active={tag for j,tag in enumerate(LAYERS) if (1<<j)&mask}
                if mask&16:
                    active.add("wings")
                sel=["vis_sth","vis_dvl"]+["vis_"+tag for tag in sorted(active)]
                chosen=set(visible(dst,"idle_1",.15,sel))
                assert (chosen&{*LAYERS,"wings"})==active
                assert {"sthl","sthr","dvll","dvlr"}<=chosen
                mixtures+=1
    assert (clips,mixtures)==(105+int(finisher)+int(talons),64)
    print("SHELL PASS | 3 skeletons,",clips,"clips,",frames,"poses,",mixtures,"visibility cases")
    if gear:
        check_gear(ref,candidate)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ref",type=Path)
    cli.add_argument("candidate",type=Path)
    cli.add_argument("--gear",action="store_true")
    args=cli.parse_args()
    check(args.ref,args.candidate,gear=args.gear)
