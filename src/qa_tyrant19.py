"""Verify encoded staged models, including nine native SyncKill_4 targets."""
from pathlib import Path
from hashlib import sha256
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


def published_190(data):
    """Keep archived builds testable without regenerating them with 0.19.1 keys."""
    stamp = data.parent.parent / "k5-build.txt"
    if not stamp.is_file() or stamp.read_text("ascii").strip() != "0.19.0 preview":
        return False
    expected = {
        k5.BASE: "4b051edac863f23469466d8b4249ba202fd4f344854f91ca0f0c7ee6beab20ca",
        k5.CAMPAIGN: "006482f7934b454dbe93cff1eaf33116bbaaa867b8a677dc25796981f8a6ac8c",
        k5.FRONT: "3d11fe11eec22fb4fdb7bc277d3796912b4740000bb4e79732e9f4c3e6bd7aa9",
        k5.GEAR: "703e36b31c4c07c8b573e0f5bcc9d8c43569ae7c9b97b84ba3eacc979a2f61d0",
    }
    for path, digest in expected.items():
        if sha256((data / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Tyrant differs from 0.19.0-preview.1: {path}")
    return True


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


def _blade_gap(model,bind):
    """Find a separating plane for the last metre of each actual blade.

    Check eight intervals per encoded frame across the slash. Separating
    the convex hulls also rules out intersecting faces between vertices.
    """
    times = np.linspace(67,78,89)/155
    sample = _matrices(model,talon.CLIP,times)
    def blade(part):
        mesh = k5._mesh(model,part)
        i = int(np.argmin(mesh.positions[:,1]))
        distance = np.linalg.norm(mesh.positions-mesh.positions[i],axis=1)*tail.SCALE
        ids = np.argsort(distance)[:np.count_nonzero(distance<1.)]
        wrist = mesh.indices[i,0]
        assert len(ids)>20 and np.all(mesh.indices[ids,0]==wrist)
        assert np.all(mesh.weights[ids,0]>.99999)
        local = np.c_[mesh.positions[ids],np.ones(len(ids))]@np.linalg.inv(bind[wrist]).T
        return np.einsum("fij,nj->fni",sample[:,wrist,:3],local)*tail.SCALE
    def gap(a,b):
        # Iteratively refine the closest point of the difference hull.
        # Only the measured projection gap certifies clearance.
        v = a[0]-b[0]
        best = 0.
        for _ in range(16):
            axis = v/max(np.linalg.norm(v),1.e-12)
            support = a[np.argmin(a@axis)]-b[np.argmax(b@axis)]
            best = max(best,support@axis)
            d = support-v
            v += np.clip(-v@d/max(d@d,1.e-12),0.,1.)*d
        return best
    result = min(gap(a,b) for a,b in zip(blade("sthl"),blade("sthr")))
    assert result>.07,result
    return result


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
        assert np.all((q[1:,1:]*q[:-1,1:]).sum(axis=1)>np.cos(np.radians(15/2))),name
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
    assert np.linalg.norm(np.diff(q[:,:,:3,3]*.7,axis=0),axis=-1).max()<.66
    grip = q[:,index["sthrbone03"]]@markers[talon.GRIP][1]
    grip[:,:3,3] *= .7
    point = grip[:,:3,3]
    assert 3.40<point[56,1]<3.46 and 2.5<point[72,1]<2.6
    toss = markers[talon.TOSS][1]
    np.testing.assert_allclose(point[106],toss[:3,3]*.7,atol=.00001)
    release = point[107]-point[105]
    assert np.linalg.norm(release)>.4
    np.testing.assert_allclose(release/np.linalg.norm(release),toss[:3,0],atol=2.e-5)
    bind = pose15.world_matrices(model.bones)
    snout = index["headbone00"]
    facing = q[26:107,snout,:3,:3]@bind[snout,:3,:3].T@np.array([0.,0.,1.])
    target = point[26:107]-q[26:107,snout,:3,3]*tail.SCALE
    cosine = (facing*target).sum(axis=1)/np.linalg.norm(target,axis=1)
    angle = np.degrees(np.arccos(np.clip(cosine,-1,1))).max()
    assert angle<7.,angle
    bounds = _records(model._source,"DATAANBV")[talon.CLIP]
    box = np.array(struct.unpack("<6f",bounds)).reshape(2,3)
    tips = {m.name:int(np.argmin(m.positions[:,1])) for m in model.meshes if m.name in ("sthl","sthr")}
    paths = {part:np.empty((count,3)) for part in tips}
    for frame,time in enumerate(t):
        for m in pose15.pose(model,talon.CLIP,time).meshes:
            assert np.isfinite(m.positions).all() and np.isfinite(m.normals).all()
            assert np.all(m.positions.min(0)>=box[0]) and np.all(m.positions.max(0)<=box[1])
            if m.name in tips:
                paths[m.name][frame] = m.positions[tips[m.name]]*tail.SCALE
    left,right = paths["sthl"],paths["sthr"]
    assert np.linalg.norm(right[26:107]-point[26:107],axis=1).max()<.055
    assert np.linalg.norm(left[72]-point[72])<.15
    # Measure changes in actual skinned positions as well as joint angles.
    def peak(n):
        return max(np.linalg.norm(np.diff(p,n=n,axis=0),axis=1).max() for p in paths.values())
    peaks = peak(1),peak(2),peak(3)
    assert np.all(np.asarray(peaks)<[.66,.19,.13]),peaks
    gap = _blade_gap(model,bind)
    print("CROSS PASS - blade step %.3f, second difference %.3f, third %.3f, "
          "clearance >= %.3f m at 89 samples, head offset <= %.2f deg"%(*peaks,gap,angle))
    for lower in ("dvl","stl","vc","bs"):
        for wings in (False,True):
            layers = ["vis_sth","vis_"+lower]+(["vis_wings"] if wings else [])
            active = set(pose15.visible(model,talon.CLIP,72/155,layers))
            assert {"sthl","sthr","basebody","basehead","baselegs"}<=active
            assert ("wings" in active)==wings
    return grip[26:107],left[26:107],right[26:107]


def _torso_distance(points,body):
    """Distance to the animated torso centreline, not a single joint height."""
    def segment(a,b):
        ab = b-a
        ap = points-a
        u = np.clip((ap*ab).sum(axis=1)/(ab*ab).sum(axis=1),0.,1.)
        return np.linalg.norm(ap-ab*u[:,None],axis=1)
    a,b,c = (body["bip01 spine"+suffix] for suffix in ("","1","2"))
    return np.minimum(segment(a,b),segment(b,c))


def _targets(game,grip,left,right):
    # These are examples whose encoded target motions have been inspected.
    # Testing a skeleton does not force the engine to select the target.
    contacts = []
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
            hold = _torso_distance(right,body)
            cut = _torso_distance(left,body)
            assert hold[0]<.13 and hold.max()<.21,name
            assert cut[46]<.12 and cut[45:48].max()<.18,name
            contacts.append((hold[0],cut[46],cut[45:48].max()))
    assert len(contacts)==9
    print("TALON CONTACT PASS - 9 DE skeletons, 81 held samples each, max torso offsets "
          "at capture %.3f m, cut %.3f m, across three cut frames %.3f m"%tuple(np.max(contacts,axis=0)))


def check(game,data):
    if not __debug__:
        raise RuntimeError("Enable assertions for release QA")
    legacy = published_190(data)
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
            if legacy:
                print("TALONS PASS -",path.stem,"verified 0.19.0 model and controller")
                continue
            held = _play(m)
            if reference is None:
                reference = held
                _targets(game,*held)
            else:
                for actual,expected in zip(held,reference):
                    np.testing.assert_allclose(actual,expected,atol=1.e-5)
            print("TALONS PASS -",path.stem,"156 poses, 9 events, 8 loadouts")


if __name__=="__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("game",type=Path)
    cli.add_argument("data",type=Path)
    args = cli.parse_args()
    check(args.game,args.data)
