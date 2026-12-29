"""Verify encoded staged models, including nine native SyncKill_4 targets."""
from pathlib import Path
import struct
import numpy as np

import battle_gear12 as gear
import pose15
import remesh15 as whm
import strike184 as tail
import strike19 as talon
import tyrant19 as k5
from qa_strike184 import _records,_motion,_matrices,_markers,_Reader
from sga import SGA
from world3d import walk,string


def _menu(model):
    bind = pose15.world_matrices(model.bones)
    home = _matrices(model,"idle_4",[0])[0]
    np.testing.assert_allclose(home[0],bind[0],atol=1.e-6)
    assert 1.41<bind[0,1,3]<1.42
    for b in k5.REBIND:
        j = next(i for i,node in enumerate(model.bones) if node.name==b)
        np.testing.assert_allclose(home[j],bind[j],atol=1.e-6)
    masks = 0
    for name,raw in pose15._clips(model):
        if name.startswith("vis_"):
            tr,rot = pose15._tracks(model,name)[0][k5.ROOT]
            assert len(tr)==len(rot)==1
            np.testing.assert_allclose(tr[0,1:],model.bones[0].position,atol=1.e-6)
            np.testing.assert_allclose(rot[0,1:],model.bones[0].rotation,atol=1.e-6)
            masks += 1
        if name in k5.IDLES:
            frames, = struct.unpack_from("<I",raw)
            mats = _matrices(model,name,np.linspace(0,1,frames))
            np.testing.assert_allclose(mats[0],home,atol=1.e-5)
            np.testing.assert_allclose(mats[-1],home,atol=1.e-5)
            assert abs(np.diff(mats[:,0,1,3])).max()<.005
            assert {"sthr","sthl","baselegs"}<=set(pose15.visible(model,name,0))
    assert masks==(14 if len(model.meshes)==28 else 18)
    print("GROUNDED PASS -",masks,"equipment roots, 3 x 3 handoffs on 152 joints")


def _controller(raw):
    fields = _records(raw,"DATAMTON")
    actions = gear._actions(next(b for k,_,_,b,_ in walk(raw) if k=="DATAACTS"))
    assert actions["synckill_4_motion"]==([(talon.SHARED,0,"wep_sth"),("synckill_4",2,"")],[])
    assert _records(raw,"DATACOND")["wep_sth"]==struct.pack("<I",1)+string("weapon_sth")
    assert string("chaos_assault_cannon") in _records(raw,"DATACLAS")["weapon_sth"]
    assert _motion(fields[talon.SHARED])==([],[("synckill_4",1.),(talon.CLIP,1.)],[],1)
    clips,alt,cues,kind = _motion(fields[talon.CLIP])
    assert (clips,alt,kind)==([talon.CLIP],[],2)
    assert len(cues)==9 and all(0<=time<5.2 for _,time in cues)
    assert [time for _,time in cues]==sorted(time for _,time in cues)
    assert [(k,round(time*155/5.2)) for k,time in cues if k.startswith(("k5_","spark_"))]==[
        ("k5_pin",26),("spark_sthr3",26),("spark_sthl3",72),("k5_cast",106)]
    events = _records(raw,"DATAEVNT")
    assert all(k in events for k,_ in cues)
    for name,expected in (
        ("k5_pin",{"attach_to_target_marker":"sync_kill_4_marker","attach_our_marker":talon.GRIP}),
        ("k5_cast",{"detach_from_target":"yes","detach_marker_transform":talon.TOSS,"detach_velocity":"5"})):
        stream = _Reader(events[name])
        assert {stream.text():stream.text() for _ in range(stream.count())}==expected
        assert not stream.read()


def _play(model):
    raw = dict(pose15._clips(model))
    clip = raw[talon.CLIP]
    count,duration,bones = struct.unpack_from("<IfI",clip)
    assert (count,bones)==(156,140) and abs(duration-5.2)<1.e-5
    assert tail._visible_tracks(clip)==tail._visible_tracks(raw["melee_idle"])
    tracks = pose15._tracks(model,talon.CLIP)[0]
    assert set(tracks)=={b.name for b in model.bones}
    for name,(xyz,q) in tracks.items():
        for keys in (xyz,q):
            assert len(keys) in (1,count) and np.isfinite(keys).all() and keys[0,0]==0
            assert np.all(np.diff(keys[:,0])>0) and (len(keys)==1 or keys[-1,0]==1)
        np.testing.assert_allclose(np.linalg.norm(q[:,1:],axis=1),1,atol=1.e-5)
        assert np.all((q[1:,1:]*q[:-1,1:]).sum(axis=1)>np.cos(np.radians(22/2))),name
    markers = _markers(model._source)
    assert markers[talon.GRIP][0]=="sthrbone03" and markers[talon.TOSS][0]==""
    for key in (talon.GRIP,talon.TOSS):
        frame = markers[key][1][:3,:3]
        np.testing.assert_allclose(frame.T@frame,np.eye(3),atol=2.e-5)
        assert abs(np.linalg.det(frame)-1)<2.e-5
    t = np.linspace(0,1,count)
    q = _matrices(model,talon.CLIP,t)
    rest = _matrices(model,"melee_idle",[0])[0]
    for frame in (0,-1):
        np.testing.assert_allclose(q[frame],rest,atol=2.e-5)
    index = {b.name:i for i,b in enumerate(model.bones)}
    for name in ("legbone16","legbone23"):
        assert np.max(np.ptp(q[:,index[name],:3,3]*.7,axis=0))<.025
    assert np.linalg.norm(np.diff(q[:,:,:3,3]*.7,axis=0),axis=-1).max()<.9
    grip = q[:,index["sthrbone03"]]@markers[talon.GRIP][1]
    grip[:,:3,3] *= .7
    point = grip[:,:3,3]
    assert 3.40<point[56,1]<3.46 and 2.5<point[72,1]<2.6
    toss = markers[talon.TOSS][1]
    np.testing.assert_allclose(point[106],toss[:3,3]*.7,atol=.00001)
    assert (point[107]-point[105])@toss[:3,0]>.4
    bounds = _records(model._source,"DATAANBV")[talon.CLIP]
    box = np.array(struct.unpack("<6f",bounds)).reshape(2,3)
    tips = {m.name:int(np.argmin(m.positions[:,1])) for m in model.meshes if m.name in ("sthl","sthr")}
    for frame,time in enumerate(t):
        for m in pose15.pose(model,talon.CLIP,time).meshes:
            assert np.isfinite(m.positions).all() and np.isfinite(m.normals).all()
            assert np.all(m.positions.min(0)>=box[0]) and np.all(m.positions.max(0)<=box[1])
            if m.name=="sthr" and 26<=frame<=106:
                assert np.linalg.norm(m.positions[tips[m.name]]*.7-point[frame])<.15
            if m.name=="sthl" and frame==72:
                assert np.linalg.norm(m.positions[tips[m.name]]*.7-point[frame])<.25
    for lower in ("dvl","stl","vc","bs"):
        for wings in (False,True):
            layers = ["vis_sth","vis_"+lower]+(["vis_wings"] if wings else [])
            active = set(pose15.visible(model,talon.CLIP,72/155,layers))
            assert {"sthl","sthr","basebody","basehead","baselegs"}<=active
            assert ("wings" in active)==wings
    return grip[26:107]


def _targets(game,grip):
    # These are examples whose encoded target motions have been inspected.
    # Testing a skeleton does not force the engine to select the target.
    for source,names in (
        ("WXP",("imperial_guard/guardsmen",)),
        ("W40k",("space_marines/space_marine","orks/boyz","eldar/guardian","chaos/chaos_sorcerer")),
        ("DXP2",("necrons/necron_basic_warrior","tau/fire_warrior")),
        ("DXP3",("sisters/battle_sister","dark_eldar/warrior"))):
        archive = SGA(game/source/(source+"Data-Whm-Definitive.sga"))
        for name in names:
            path = "art/ebps/races/"+name.replace("/","/troops/")
            raw = archive.read(path+".whm")
            assert b"sync_death_4" in archive.read(path+".whe")
            bones = whm._bones(next(b for k,_,_,b,_ in walk(raw) if k=="DATASKEL"))
            target = whm.Model(bones,[],raw)
            parent,marker = _markers(raw)["sync_kill_4_marker"]
            assert not parent
            root = grip@np.linalg.inv(marker)
            np.testing.assert_allclose(root[0,:3,:3],np.diag([-1,1,-1]),atol=.002)
            assert np.linalg.norm(root[0,[0,2],3]-[0,3.5])<.1 and abs(root[0,1,3])<.42
            death = "syncdeath_4" if "syncdeath_4" in pose15.animations(target) else "sync_death_4"
            duration = pose15._tracks(target,death)[-1]
            t = np.arange(26,107)*5.2/(155*duration)
            # A shorter death animation (the Guardian) holds its last frame.
            mats = root[:,None]@_matrices(target,death,np.minimum(t,1.))
            body = {b.name:mats[:,i,:3,3] for i,b in enumerate(bones) if b.name.startswith("bip01 ")}
            assert min(pt[:,1].min() for pt in body.values())>=0,name
            spine = body["bip01 spine2"][:,1]
            assert spine[30]>3.25 and 2.4<spine[46]<3.2 and spine[-1]>3.,name
    print("TALON CONTACT PASS - 9 DE skeletons, 81 held samples each")


def check(game,data):
    if not __debug__:
        raise RuntimeError("Enable assertions for release QA")
    reference = None
    for rel in (k5.FRONT,k5.GEAR,k5.CAMPAIGN,k5.BASE):
        path = data/rel
        m = whm.read(path.read_bytes())
        assert whm.write(m)==m._source
        for name,count in (("baselegs",22),("sthl",6),("sthr",6),("wings",0)):
            part = k5._mesh(m,name)
            assert whm._boundary(part)==(0,0)
            if count:
                assert part.materials[-1].name==k5.chitin18.MAT
                assert len(part.materials[-1].faces)==260*count
                assert part.materials[0].faces.max()<part.materials[-1].faces.min()
            else:
                assert 4900<len(part.faces)<5300
        if rel in (k5.FRONT,k5.GEAR):
            _menu(m)
        else:
            _controller(path.with_suffix(".whe").read_bytes())
            held = _play(m)
            if reference is None:
                reference = held
                _targets(game,held)
            else:
                np.testing.assert_allclose(held,reference,atol=1.e-5)
            print("TALONS PASS -",path.stem,"156 poses, 9 events, 8 loadouts")


if __name__=="__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("game",type=Path)
    cli.add_argument("data",type=Path)
    args = cli.parse_args()
    check(args.game,args.data)
