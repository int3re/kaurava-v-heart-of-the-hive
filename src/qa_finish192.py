"""Read back K5 finishers and verify motion, sync targets and gameplay isolation."""
from hashlib import sha256
import struct
import zlib
import numpy as np
import battle_gear12 as gear
import finish192 as f
from world3d import walk

import qa_tyrant19 as qa
from qa_strike184 import _records,_motion,_matrices,_markers
import pose15
from sga import SGA
import remesh15 as whm

def _targets(game,contacts):
    """Measure contact against animated DE targets at the authored scale."""
    results = []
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
            death = "syncdeath_4" if "syncdeath_4" in pose15.animations(target) else "sync_death_4"
            duration = pose15._tracks(target,death)[-1]
            t = np.arange(f.GRAB,f.TOSS+1)*f.SECONDS/((f.COUNT-1)*duration)
            poses = _matrices(target,death,np.minimum(t,1.))
            for stem,(grip,tooth) in contacts.items():
                root = grip@np.linalg.inv(marker)
                np.testing.assert_allclose(root[0,:3,:3],np.diag([-1,1,-1]),atol=.002)
                mats = root[:,None]@poses
                body = {b.name:mats[:,i,:3,3] for i,b in enumerate(bones) if b.name.startswith("bip01 ")}
                floor = min(pt[:,1].min() for pt in body.values())
                spine = body["bip01 spine2"][:,1]
                hold = qa._torso_distance(tooth,body)
                assert np.linalg.norm(root[0,[0,2],3]-[0,4])<.1 and abs(root[0,1,3])<.42
                assert floor>=0 and min(spine[20],spine[-1])>3.,(stem,name)
                assert hold[0]<.14 and hold.max()<.16,(stem,name)
                results.append((hold[0],hold.max()))
    assert len(results)==18
    print("BROW CONTACT PASS - 9 DE targets on 2 rigs, 69 held samples each, max offsets "
          "%.3f m at capture, %.3f m across lift and release"%tuple(np.max(results,axis=0)))


# 0.19.1 staged attributes, including the campaign balance changes.
_EXPECTED = {
    "carnifex": "a7780ac96fb814c4dcc9233fdfb5186c5f346c8451b012d4c72dea9013a89be0",
    "carnifex_skiller": "70aeea5cfd1f1a891b672e52d3e97be307ad91e81b7703bcfc361077b50db6f9",
}


def _attributes(data,stem):
    rgd = (data/f.ATTR/("tyranids_"+stem+".rgd")).read_bytes()
    body = gear._read(rgd)
    # Restore just the slot weight and CRC in memory. All original table order,
    # padding, global chances, timing, unit stats and weapon data must match.
    old = f._weight(body,1.,0.)
    assert len(old)==len(body) and sum(x!=y for x,y in zip(old,body))==2
    restored = rgd[:44]+struct.pack("<I",zlib.crc32(old))+rgd[48:52]+old
    assert sha256(restored).hexdigest()==_EXPECTED[stem],stem


def _carnifex(mods,data,stem,m):
    _attributes(data,stem)
    original = (mods/f.tail.ART/f.TROOPS/(stem+".whe")).read_bytes()
    raw = (data/f.TROOPS/(stem+".whe")).read_bytes()
    assert f._controller(original)==raw
    actions = gear._actions(next(b for k,_,_,b,_ in walk(raw) if k=="DATAACTS"))
    main,layers = actions["synckill_4"]
    assert main==[(f.CLIP,3,"")] and len(layers)==6
    motions = _records(raw,"DATAMTON")
    events = _records(raw,"DATAEVNT")
    clips,choices,cues,end = _motion(motions[f.CLIP])
    assert clips==[f.CLIP] and not choices and end==2
    assert len(cues)==9 and all(k in events for k,_ in cues)
    for k,i in (("k5_brow_attach",f.GRAB),("k5_brow_detach",f.TOSS)):
        assert abs(dict(cues)[k]-i*f.SECONDS/(f.COUNT-1))<.00001
    expected = {"ccst":"crushingclaws","stst":"scythingtalonsback","dvds":"deathspitter",
                "dvdv":"devourerback","stvc":"venomr","stbs":"barbedstranglerr"}
    assert {key[4:] for key,_,_ in layers}==set(expected)
    for key,_,condition in layers:
        assert condition=="weapon_"+key[4:]
        vis = _motion(motions[key])[0]
        active = pose15.visible(m,f.CLIP,.4,vis)
        assert "model_head" in active and "model_"+expected[key[4:]] in active
    assert struct.unpack_from("<I",dict(pose15._clips(m))[f.CLIP])[0]==f.COUNT
    assert abs(pose15._tracks(m,f.CLIP)[-1]-f.SECONDS)<.00001
    marks = _markers(m._source)
    assert marks[f.GRIP][0]==m.bones[16].name and not marks[f.RELEASE][0]
    poses = _matrices(m,f.CLIP,np.linspace(0,1,f.COUNT))
    assert np.isfinite(poses).all()
    np.testing.assert_allclose(poses[0],poses[-1],atol=.00001)
    # The independent foot controllers and the IK toe must translate together.
    for toe,controller in ((4,111),(110,112)):
        pair = poses[:,:,:3,3][:,[toe,controller]]
        travel = pair-pair[0]
        np.testing.assert_allclose(travel[:,0],travel[:,1],atol=.0001)
        assert travel[:,0,1].min()>-.001 and travel[:,0,1].max()>.34
    scale = f.SCALES[stem]
    head = poses[:,16]
    grip = head@marks[f.GRIP][1]
    np.testing.assert_allclose(grip[f.TOSS,:3,3],marks[f.RELEASE][1][:3,3],atol=.0001)
    grip[:,:3,3] *= scale
    np.testing.assert_allclose(grip[f.GRAB,:3,3],[0,1.34,4],atol=.0001)
    assert np.max(np.linalg.norm(np.diff(grip[:,:3,3],axis=0),axis=-1))<.5
    # Measure an actual skinned vertex at the brow, independently of GRIP.
    mesh = next(a for a in m.meshes if a.name=="model_head")
    i = np.argmin(np.linalg.norm(mesh.positions-[-.183,3.200,3.096],axis=-1))
    assert mesh.indices[i,0]==16 and mesh.weights[i,0]>.999
    ref = pose15.world_matrices(m.bones)[16]
    tooth = (head@np.linalg.inv(ref)@np.r_[mesh.positions[i],1.])[:,:3]*scale
    active = slice(f.GRAB,f.TOSS+1)
    return grip[active],tooth[active]


_IMPACTS = {
    "1": (56,57,127,133), "2": (60,120), "3": (62,63),
    "st": (10,13,15,28,40,46,63,78,94,104,118), "rc": (11,12,49,56,64,72,91,120),
    "ds": (22,35,94,96,117), "dv": (18,20,58,65,70,85,107), "vc": (56,57,58,115,116),
}


def _accents(stem,src,m):
    stealer = stem=="genestealer"
    changed = f.STEALER if stealer else f.WARRIOR
    clips = dict(pose15._clips(m))
    originals = dict(pose15._clips(src))
    assert {k for k in clips if clips[k]!=originals[k]}==set(changed)
    for key in changed:
        assert clips[key][:12]==originals[key][:12]
        count, = struct.unpack_from("<I",clips[key])
        variant = key[-1] if stealer else key.split("_")[2]
        times = np.array([0,*_IMPACTS[variant],count-1])/(count-1)
        old = _matrices(src,key,times)
        new = _matrices(m,key,times)
        # The tail whips independently during a Warrior bite.
        bones = list(range(121)) if stealer else [i for i in range(len(m.bones)) if not 106<=i<=111]
        np.testing.assert_allclose(old[:,bones],new[:,bones],atol=.0001)
        tracks,visibility,_ = pose15._tracks(m,key)
        base,prior,_ = pose15._tracks(src,key)
        assert tracks.keys()==base.keys() and visibility.keys()==prior.keys()
        for mesh,keys in prior.items():
            np.testing.assert_array_equal(keys,visibility[mesh])
        # Ensure no attached target ever travels with a newly moved joint.
        for i,b in enumerate(m.bones):
            if b.name not in tracks:
                continue
            if (stealer and (i<24 or 46<=i<=53)) or (not stealer and i not in (5,8,14,106,107,108,109,110,111)):
                for original,current in zip(base[b.name],tracks[b.name]):
                    np.testing.assert_array_equal(original,current)
        j = 54 if stealer else 5
        a = np.linspace(0,1,24)
        delta = _matrices(m,key,a)[:,j]-_matrices(src,key,a)[:,j]
        assert abs(delta).max()>.10,key


def check(mods,data,game=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for release QA")
    contacts = {}
    for stem in f.STEMS:
        path = f.TROOPS/(stem+".whm")
        m = whm.read((data/path).read_bytes())
        assert whm.write(m)==m._source
        if stem in f.SCALES:
            contacts[stem] = _carnifex(mods,data,stem,m)
        else:
            src = whm.read((mods/f.tail.ART/path).read_bytes())
            _accents(stem,src,m)
    if game is not None:
        _targets(game,contacts)
    print("FINISH PASS - 2 Carnifex casts, 12 weapon layers, slot-only RGD changes, "
          "10 synchronized motion accents with locked impact frames")
