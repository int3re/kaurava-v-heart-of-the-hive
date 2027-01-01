"""Read back both installed Tyrants, DE targets, the menu and the pollen FX.

This checks the encoded files, without importing an executable, altering a
profile or claiming to validate the game's rendering and event scheduler.
"""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
import struct
import numpy as np

from sga import SGA
import battle_gear12 as gear
import pose15
import remesh15 as whm
import strike184 as strike
from world3d import walk, string


def _records(raw, chunk):
    result = {}
    for tag, name, _, data, _ in walk(raw):
        if tag == chunk:
            key = name.rstrip(b"\0").decode("ascii").lower()
            assert key not in result, key
            result[key] = data
    return result


class _Reader(BytesIO):
    def take(self, fmt):
        return struct.unpack("<"+fmt, self.read(struct.calcsize("<"+fmt)))

    def count(self):
        return self.take("I")[0]

    def text(self):
        return self.read(self.count()).decode("ascii")


def _motion(raw):
    stream = _Reader(raw)
    clips = [stream.text() for _ in range(stream.count())]
    choices = [(stream.text(),stream.take("f")[0]) for _ in range(stream.count())]
    assert stream.take("B") == (1,)
    events = [(stream.text(),stream.take("f")[0]) for _ in range(stream.count())]
    end = stream.count()
    stream.take("9f3B")
    assert not stream.read()
    return clips,choices,events,end


def _markers(raw):
    r = _Reader(next(b for k,_,_,b,_ in walk(raw) if k=="DATAMARK"))
    markers = {}
    for _ in range(r.count()):
        name, joint = r.text(), r.text()
        rows = np.array(r.take("12f")).reshape(4,3)
        m = np.eye(4)
        m[:3,:3],m[:3,3] = rows[:3].T,rows[3]
        markers[name] = joint,m
    assert not r.read()
    return markers


def _matrices(model, clip, times):
    tracks = pose15._tracks(model,clip)[0]

    def pose_at(t):
        result = []
        for b in model.bones:
            tr,rot = tracks.get(b.name.lower(),((),()))
            result.append(replace(b,position=pose15._sample(tr,t,b.position),
                                  rotation=pose15._sample(rot,t,b.rotation,True)))
        return pose15.world_matrices(result)
    return np.stack([pose_at(t) for t in times])


def check_menu(data):
    stem = data/"art/ui/3d_models/k5_frontend"
    motions = _records(stem.with_suffix(".whe").read_bytes(),"DATAMTON")
    clip,choices,cues,kind = _motion(motions["enter"])
    assert clip==["idle_6"] and not choices and kind==0
    assert len(cues)==1 and cues[0][0]=="k5_call" and abs(cues[0][1]-.08)<1.e-5
    m = whm.read(stem.with_suffix(".whm").read_bytes())
    raw = dict(pose15._clips(m))[clip[0]]
    count,duration,bones = struct.unpack_from("<IfI", raw)
    assert (count,bones)==(121,152) and abs(duration-121/30)<.001
    positions = _matrices(m,clip[0],np.linspace(0,1,count))[:,:,:3,3]
    height = positions[:,next(i for i,b in enumerate(m.bones) if b.name=="headbone05"),1]
    assert 1.3<height.min()<height.max()<1.65 and np.max(np.abs(np.diff(height)))<.04
    gap = []
    for idle in ("idle_2","idle_4","idle_6"):
        start = _matrices(m,idle,[0])[0,:,:3,3]
        gap.append(np.max(np.linalg.norm(start-positions[-1],axis=1)))
    assert max(gap)<.08 and gap[1]<.017
    print("ENTRY PASS - 121 samples, 3 idle handoffs, max joint gap %.4f, one call" % max(gap))


def _particle_load(raw):
    """Mean live sprites per loop using linear interpolation, no engine jitter."""
    from lupa.lua51 import LuaRuntime
    vm=LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
    vm.execute(raw)
    fx=vm.globals().fxtypes
    spray,ring=({p.name:p.value for p in fx[i].fx.properties.values()} for i in (1,2))
    assert spray["Emitter_Loop"]==1 and ring["Loop"]==0 and ring["Texture"]=="K5/POLLEN.TGA"
    assert ring["Duration"]<spray["Emitter_Duration"]
    rate=spray["Emitter_Rate"]
    knots=[(rate[i],rate[i+1]) for i in range(1,len(rate)+1,2)]
    assert knots[0][0]==0 and knots[-1][0]==1
    assert all(0<=a<b<=1 and x>=0 and y>=0 for (a,x),(b,y) in zip(knots,knots[1:]))
    mean=sum((b-a)*(x+y)*.5 for (a,x),(b,y) in zip(knots,knots[1:]))
    return mean*ring["Duration"]


def check_spores(data):
    fx = data/"art/fx/k5"
    stamp=data.parent.parent/"k5-build.txt"
    current=stamp.is_file() and stamp.read_text('ascii').strip() in ("0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")
    for name in ("pollen","pollen_west"):
        raw = (fx/(name+".lua")).read_bytes()
        assert b'value="K5/POLLEN.TGA"' in raw and b'value="Data:art/fx/k5/pollen.tga"' not in raw
        assert b'0.17,0.155' in raw and b'0.21,5.5' in raw
        assert b'entry_00={0,0,0,0,0}' in raw and b'entry_03={1,0,0,0,0}' in raw
        events = (data/"art/events/k5"/(name+".events")).read_bytes()
        assert string("k5\\"+name) in events
        if current:
            import terrain13
            assert raw==terrain13._fx(name,False,-1 if name.endswith('_west') else 1)
            drift=_particle_load(raw)
            assert 11<drift<11.5
    if current:
        fruit=_particle_load((fx/"fruit.lua").read_bytes())
        assert 6.9<fruit<7.1
        print(f"SPORE BUDGET PASS | mean sprites per emitter: fields {drift:.3f}, hive {fruit:.3f}")
    raw = (fx/"pollen.tga").read_bytes()
    assert struct.unpack_from("<HHB",raw,12)==(128,128,32)
    pixels = np.frombuffer(raw,"u1",offset=18).reshape(128,128,4).astype(float)
    assert pixels[64,64,3]>240 and pixels[64,64,2]>220
    for limit in (0,0,0,0,.2,8):
        rim = max(pixels[[0,-1]].max(),pixels[:,[0,-1]].max())
        assert rim<=limit,(len(pixels),rim)
        n = len(pixels)//2
        pixels = pixels.reshape(n,2,n,2,4).mean(axis=(1,3))
    print("SPORE PASS - 2 winds, 4 RGBA edges at 6 scales and a bright centre")


def _sync(raw):
    root = gear._table(gear._read(raw))
    result = []
    for kind,ext in root.values():
        if kind!=100 or b"sk_id_04.lua" not in ext:
            continue
        for kind,block in gear._table(ext).values():
            if kind!=100 or b"sk_id_04.lua" not in block:
                continue
            for kind,record in gear._table(block).values():
                if kind==100 and b"sk_id_04.lua" in record:
                    fields = gear._table(record)
                    assert any(v[0]==3 and gear._string(v)=="SyncKill_4" for v in fields.values())
                    result.append([struct.unpack("<f",fields[h][1])[0]
                                   for h in (0x0186f17d,0x2a69d664,0xb0916e2f,0xf4a4c48e)])
    np.testing.assert_allclose(result,[[100.,5.2,3.5,6.5]],atol=1.e-5)


def _check_action(data,stem):
    path = data/strike.TROOPS/stem
    raw = path.with_suffix(".whe").read_bytes()
    actions = gear._actions(next(b for k,_,_,b,_ in walk(raw) if k=="DATAACTS"))
    if string("k5_talon_cross") in raw:
        assert actions["synckill_4_motion"]==([("k5_claw_finishes",0,"wep_sth"),("synckill_4",2,"")],[])
    else:
        assert actions["synckill_4_motion"]==([("synckill_4",3,"")],[])
    children = actions["synckill_4"][1]
    assert ("synckill_4_motion",3,"") in children
    assert {act for act,_,_ in children if act.startswith("vis_")}=={
        act for act,_,_ in actions["idle"][1] if act.startswith("vis_")}
    clips,alt,cues,kind = _motion(_records(raw,"DATAMTON")["synckill_4"])
    assert clips==["k5_tail_hook"] and not alt and kind==2
    assert len(cues)==8 and all(0<=time<5.2 for _,time in cues)
    assert [time for _,time in cues]==sorted(time for _,time in cues)
    events = _records(raw,"DATAEVNT")
    assert all(key in events for key,_ in cues)
    fields = {}
    for key in ("k5_hook","k5_slam","k5_release"):
        b = _Reader(events[key])
        fields[key] = {b.text():b.text() for _ in range(b.count())}
        assert not b.read()
    assert fields["k5_hook"]=={"attach_to_target_marker":"sync_kill_4_marker",
                               "attach_our_marker":strike.GRIP}
    assert fields["k5_slam"]["marker"]==strike.IMPACT
    assert fields["k5_release"]=={"detach_from_target":"yes","detach_marker_transform":strike.TOSS,
                                  "detach_velocity":"5"}
    assert [(k,round(time*155/5.2)) for k,time in cues if k.startswith("k5_")]==[
        ("k5_hook",26),("k5_slam",66),("k5_release",108)]
    rgd = gear.EBP if stem=="k5titan_fe" else gear.EBP.with_name("tyranids_hive_tyrant.rgd")
    actor = (data/rgd).read_bytes()
    assert ("races/tyranids/troops/"+stem).encode() in actor
    _sync(actor)
    return path.with_suffix(".whm").read_bytes()


def _targets(game,grip):
    # The per-faction Definitive Edition archives also contain the WHE.
    # Rotate the facing infantry's marker onto the spike for every held
    # frame. Validate the animated skeleton, not just the static origin.
    for source,name in (("WXP","imperial_guard/troops/guardsmen"),
                        ("W40k","space_marines/troops/space_marine")):
        archive = SGA(game/source/(source+"Data-Whm-Definitive.sga"))
        stem = "art/ebps/races/"+name
        raw = archive.read(stem+".whm")
        assert b"sync_death_4" in archive.read(stem+".whe")
        bones = whm._bones(next(b for k,_,_,b,_ in walk(raw) if k=="DATASKEL"))
        model = whm.Model(bones,[],raw)
        parent,marker = _markers(raw)["sync_kill_4_marker"]
        assert not parent
        root = grip@np.linalg.inv(marker)
        assert np.linalg.norm(root[0,:3,3]-[0,0,3.5])<.14
        np.testing.assert_allclose(root[0,:3,:3],np.diag([-1,1,-1]),atol=.002)
        duration = pose15._tracks(model,"sync_death_4")[-1]
        assert duration>108*5.2/155
        t = np.arange(26,109)*5.2/(155*duration)
        matrices = root[:,None]@_matrices(model,"sync_death_4",t)
        pts = {b.name:matrices[:,i,:3,3] for i,b in enumerate(bones) if b.name.startswith("bip01 ")}
        assert min(p[:,1].min() for p in pts.values())>=0, name
        spine = pts["bip01 spine2"][:,1]
        assert spine[54-26]>3.5 and .18<spine[66-26]<.46 and spine[-1]>2
        print("CONTACT PASS -",name,"83 held samples, spine Y %.3f at impact"%spine[40])


def _encode_check(model):
    m = _markers(model._source)
    keys = (strike.GRIP,strike.TOSS,strike.IMPACT)
    assert [m[k][0] for k in keys]==[strike.TIP,"",""]
    for k in keys:
        frame = m[k][1][:3,:3]
        np.testing.assert_allclose(frame.T@frame,np.eye(3),atol=2.e-5)
        assert abs(np.linalg.det(frame)-1)<2.e-5
    raw = dict(pose15._clips(model))[strike.CLIP]
    count,duration,bones = struct.unpack_from("<IfI",raw)
    assert (count,bones)==(156,140) and abs(duration-5.2)<1.e-5
    assert whm.write(model)==model._source
    tracks,_,_ = pose15._tracks(model,strike.CLIP)
    assert set(tracks)=={b.name.lower() for b in model.bones}
    for xyz,rot in tracks.values():
        for seq in (xyz,rot):
            assert len(seq) in (1,156) and np.isfinite(seq).all() and seq[0,0]==0
            assert np.all(np.diff(seq[:,0])>0) and (len(seq)==1 or seq[-1,0]==1)
        np.testing.assert_allclose(np.linalg.norm(rot[:,1:],axis=1),1,atol=1.e-5)
        assert np.all((rot[1:,1:]*rot[:-1,1:]).sum(axis=1)>0)
    for slot in (*strike.CHAIN,strike.TIP):
        rot = tracks[slot][1][:,1:]
        threshold = np.cos(np.radians(21 if slot==strike.TIP else 16)/2)
        assert np.all((rot[1:]*rot[:-1]).sum(axis=1)>threshold),slot
    bounds = _records(model._source,"DATAANBV")[strike.CLIP]
    box = np.array(struct.unpack("<6f",bounds)).reshape(2,3)
    return m,box


def _play(model):
    m,box = _encode_check(model)
    tip = next(i for i,b in enumerate(model.bones) if b.name==strike.TIP)
    rest = _matrices(model,"melee_idle",[0])[0]
    grip = []
    for frame,t in enumerate(np.linspace(0,1,156)):
        pose = pose15.pose(model,strike.CLIP,t)
        mats = pose15.world_matrices(pose.bones)
        if frame in (0,155):
            np.testing.assert_allclose(mats,rest,atol=.00002)
        for mesh in pose.meshes:
            assert np.isfinite(mesh.normals).all() and np.isfinite(mesh.positions).all()
            assert np.all(mesh.positions.min(0)>=box[0]) and np.all(mesh.positions.max(0)<=box[1])
        point = mats[tip]@m[strike.GRIP][1]
        point[:3,3] *= .7
        grip.append(point)
    grip = np.stack(grip)
    p = grip[:,:3,3]
    # The descending strike is fastest in the last tenth of a second.
    speed = np.linalg.norm(np.diff(p,axis=0),axis=1)
    assert speed[26:63].max()<.5 and speed[66:108].max()<.5
    assert .50<speed[63:66].max()<.60 and np.all(np.diff(p[63:67,1])<0)
    assert speed[66]<.08
    assert np.linalg.norm(np.diff(p,axis=0),axis=1).max()<1.6
    assert 3.9<p[54,1]<4.1 and .30<p[66,1]<.37
    np.testing.assert_allclose(p[108],m[strike.TOSS][1][:3,3]*.7,atol=.0001)
    np.testing.assert_allclose(p[66,[0,2]],m[strike.IMPACT][1][[0,2],3]*.7,atol=.0001)
    assert m[strike.IMPACT][1][1,3]==0
    assert (p[109]-p[107])@m[strike.TOSS][1][:3,0]>.4
    return grip[26:109]


def _gear(model):
    count = 0
    for top,arms in (("sth",("sthl","sthr")),("dvh",("dvhl","dvhr")),("bw",("bwsword","bwwhip"))):
        for lower,weapons in (("dvl",("dvll","dvlr")),("stl",("stll","stlr")),
                              ("vc",("vcgun",)),("bs",("bsgun",))):
            for wings in (False,True):
                layers = ["vis_"+top,"vis_"+lower]+(["vis_wings"] if wings else [])
                active = set(pose15.visible(model,strike.CLIP,66/155,layers))
                assert {"basebody","basehead","baselegs",*arms,*weapons}<=active,(layers,active)
                assert ("wings" in active)==wings
                count += 1
    return count


def check(game,mods,data):
    if not __debug__:
        raise RuntimeError("Enable assertions for release QA")
    check_menu(data)
    check_spores(data)
    installed = mods/strike.ART/strike.TROOPS/"hivetyrant"
    reference = None
    talons = b"k5_talon_cross" in (data/whm.MODELS[0]).read_bytes()
    if talons:
        import qa_tyrant19
        legacy = qa_tyrant19.published_190(data)
    for stem in ("hivetyrant","k5titan_fe"):
        raw = _check_action(data,stem)
        assert talons==(b"k5_talon_cross" in raw)
        if stem=="hivetyrant":
            expected = strike.model_patch(installed.with_suffix(".whm").read_bytes())
            controller = strike.controller_patch(installed.with_suffix(".whe").read_bytes())
            if talons:
                import tyrant19
                if not legacy:
                    expected = tyrant19.regular_model(expected,(data/whm.MODELS[0]).read_bytes())
                controller = tyrant19.talon.controller_patch(controller)
            if not talons or not legacy:
                assert raw==expected
            assert (data/strike.TROOPS/"hivetyrant.whe").read_bytes()==controller
        model = whm.read(raw)
        grip = _play(model)
        if reference is None:
            reference = grip
            _targets(game,reference)
        else:
            np.testing.assert_allclose(grip,reference,atol=1.e-5)
        print("SYNCKILL PASS -",stem,"156 poses, 8 events, 3 markers,",_gear(model),"loadouts")
    if talons:
        qa_tyrant19.check(game,data)


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("game","mods","data"):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    check(args.game,args.mods,args.data)
