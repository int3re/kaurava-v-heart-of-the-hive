from pathlib import Path
import numpy as np
import remesh15 as whm
import pose15
import argparse
import os
from apex18 import HOSTS, LAYERS
from lore18 import FIELDS
import shutil
import tempfile


def check(ref,candidate,*,gear=False):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    whm.check(candidate)
    clips=0
    checks=0
    for path in whm.MODELS:
        src,out=[(d/path).read_bytes() for d in (ref,candidate)]
        old,new=map(whm.read,(src,out))
        assert old.bones==new.bones and list(whm._rig(src))==list(whm._rig(out))
        assert len(new.meshes)==len(old.meshes)
        for a,b in zip(old.meshes,new.meshes):
            assert (a.name,a.palette,a.parent)==(b.name,b.palette,b.parent)
            assert [x.name for x in a.materials]==[x.name for x in b.materials]
            if a.name in LAYERS:continue
            n=1095 if a.name=="basehead" else HOSTS.get(a.name,len(a.positions))
            for field in FIELDS:
                np.testing.assert_array_equal(getattr(a,field)[:n],getattr(b,field)[:n])
            for m in (a,b):
                assert min(m.faces.ravel())>=0 and int(m.faces.max())<len(m.positions)
            np.testing.assert_array_equal(a.faces[a.faces.max(axis=1)<n],b.faces[b.faces.max(axis=1)<n])
        for clip in pose15.animations(new):
            clips+=1
            if not clip.startswith("vis_"):
                for time in (.05,.5,.95):
                    for m in pose15.pose(new,clip,time).meshes:
                        assert np.isfinite(m.positions).all() and np.isfinite(m.normals).all()
        if path!=whm.MODELS[1]:
            for mask in range(16):
                active={tag for i,tag in enumerate(LAYERS) if (1<<i)&mask}
                selector=["vis_sth","vis_dvl"]+["vis_"+tag for tag in sorted(active)]
                visible=set(pose15.visible(new,"idle_1",.15,selector))
                assert visible&set(LAYERS)==active and {"sthl","sthr","dvll","dvlr"}<=visible
                checks+=1
    assert (clips,checks)==(105,32)
    print("RIG PASS - 3 skeletons, 105 existing clips including visibility, 32 combinations")
    if gear:
        check_gear(ref,candidate)


def check_gear(ref,candidate):
    if not os.environ.get("GAME"):
        raise ValueError("Set GAME to the root of your Dawn of War Definitive Edition installation")
    import evolution18 as evo
    with tempfile.TemporaryDirectory(dir=os.environ.get("K5_JOB_DIR") or candidate.parent) as tmp:
        clone=Path(tmp)/"Mod"/"Data"
        for path in (evo.RACE,evo.PREVIEW,evo.gear.CONTROLLER,evo.gear.EBP,
                     *(evo.gear._research(ref,n).relative_to(ref) for n in (*evo.RESEARCH,"carnifex_regeneration"))):
            (clone/path).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ref/path,clone/path)
        for lang in ("Russian","English"):
            path=Path("Locale")/lang/"K5.ucs"
            (clone.parent/path).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ref.parent/path,clone.parent/path)
        for path in whm.MODELS:
            (clone/path).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(candidate/path,clone/path)
        previous=os.environ.get("K5_OUTPUT")
        try:
            os.environ["K5_OUTPUT"]=str(clone.parent.parent)
            evo.check(clone)
        finally:
            if previous is None:
                os.environ.pop("K5_OUTPUT",None)
            else:
                os.environ["K5_OUTPUT"]=previous


if __name__=="__main__":
    parser=argparse.ArgumentParser(description="Check the K5 Tyrant geometry and animation tracks")
    parser.add_argument("ref",type=Path,help="original preview Mod/Data")
    parser.add_argument("candidate",type=Path,help="output of lore18.py")
    parser.add_argument("--gear",action="store_true",help="also check real wargear files using the local game and Tyranids data")
    args=parser.parse_args()
    check(args.ref,args.candidate,gear=args.gear)
