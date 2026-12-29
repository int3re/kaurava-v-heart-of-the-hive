"""Read the actual generated Relic assets. This does not launch the game."""
from pathlib import Path
import struct
import numpy as np
from chunks import s as string, walk
import pose15
import remesh15 as whm
import titan19 as t


def _check_mesh(m):
    assert [s.name for s in m.meshes]==["body","larm","rarm","lleg","rleg"]
    assert len(m.bones)==42 and m.bones[28].parent==m.bones[17].parent==1
    total=0
    for s in m.meshes:
        mat,=s.materials
        assert mat.name==t.MATERIAL and 500<len(s.positions)<65536
        assert np.isfinite(s.positions).all() and np.isfinite(s.uv).all()
        assert 0<=s.uv.min()<=s.uv.max()<=1
        assert s.weights.min()>=0 and np.abs(s.weights.sum(1)-1).max()<2.e-6
        np.testing.assert_allclose(np.linalg.norm(s.normals,axis=1),1.,atol=.00002)
        assert np.all(np.isin(s.indices,[i for _,i in s.palette]+[255]))
        for name,i in s.palette:
            assert name==m.bones[i].name
        p=s.positions[mat.faces]
        area=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0])
        assert (np.linalg.norm(area,axis=1)>1.e-7).all()
        total+=len(mat.faces)
    assert 50000<total<115000
    return total


def _events(raw):
    name,p=string(raw,4)
    _,mode,n=struct.unpack_from("<IBI",raw,p)
    assert mode==1 and 0<n<32
    p+=9
    for _ in range(n):
        cue,p=string(raw,p)
        yield cue,round(struct.unpack_from("<f",raw,p)[0],4)
        p+=4


def _links(model,whe):
    marks,=[d for tag,n,v,d,_ in walk(model._source) if tag=="DATAMARK"]
    n,=struct.unpack_from("<I",marks)
    p=4
    sockets={}
    for _ in range(n):
        name,p=string(marks,p)
        parent,p=string(marks,p)
        values=np.frombuffer(marks,"<f4",12,p)
        np.testing.assert_allclose(np.linalg.det(values[:9].reshape(3,3)),1.,atol=1.e-6)
        sockets[name]=(parent,values[9:])
        p+=48
    assert n==len(sockets)==11 and p==len(marks)
    for label,i in (("marker_canon",17),("marker_canon_r",28)):
        parent,vec=sockets[label]
        assert model.bones[i].name==parent
        np.testing.assert_allclose(vec+t.GUN[i][1],t.GUN[i][2]+(0,0,.2),atol=1e-5)
    node={name.rstrip(b"\0").decode():d for tag,name,v,d,_ in walk(whe) if tag=="DATAMTON"}
    fx={name.rstrip(b"\0").decode():d for tag,name,v,d,_ in walk(whe) if tag=="DATAEVNT"}
    fire=list(_events(node["fire1"]))
    shots=[(a,b) for a,b in fire if a.startswith("fire_canon")]
    assert shots==[("fire_canon",0.),("fire_canon_r",.18)]
    assert [sec for key,sec in fire if key=="sound_canon"]==[0.,.18]
    for event,muzzle in (("fire_canon","marker_canon"),("fire_canon_r","marker_canon_r")):
        assert t.string(muzzle) in fx[event]
    for clip in ("melee1","melee2","melee3","move1","move_under","move_charge","fire1","die1","die2"):
        beats=list(_events(node[clip]))
        assert all(cue in fx and 0<=sec<pose15._tracks(model,clip)[2] for cue,sec in beats)
        if clip.startswith("melee"):
            assert [v for k,v in beats if k.startswith("melee_claw")]==[.87]*(1+(clip=="melee3"))
    # The long barrel cannot alter selection radius during recoil.
    data,=[d for tag,n,v,d,_ in walk(whe) if tag=="DATASEUI"]
    s=struct.unpack("<I19f",data)
    assert 4<s[1]<5.5 and 4<s[2]<6 and 5<s[6]<6


def _poses(m):
    clips=pose15.animations(m)
    assert len(set(clips))==33
    count=0
    for name in clips:
        tracks,visibility,duration=pose15._tracks(m,name)
        assert len(tracks)==len(m.bones) and duration>.3
        for xyz,q in tracks.values():
            assert np.isfinite(xyz).all() and np.isfinite(q).all()
            assert np.all(np.diff(xyz[:,0])>0) and np.all(np.diff(q[:,0])>0)
            np.testing.assert_allclose(np.linalg.norm(q[:,1:],axis=1),1,atol=.0001)
            assert np.all(np.sum(q[1:,1:]*q[:-1,1:],axis=1)>0)
        if name.startswith(("idle","move","fire","melee")):
            for tr,q in tracks.values():
                np.testing.assert_allclose(tr[0,1:],tr[-1,1:],atol=1.e-4)
                np.testing.assert_allclose(q[0,1:],q[-1,1:],atol=1.e-4)
        times=np.linspace(0,1,7)
        if name=="move1":times=np.linspace(0,1,61)
        if name.startswith("melee") or name=="fire1":times=np.unique(np.r_[times,.87/duration if duration>1 else .5])
        if name.startswith("die"):times=np.linspace(0,1,22)
        for u in times:
            assert len(pose15.visible(m,name,u))==5
            sampled=pose15.pose(m,name,u)
            hull=np.vstack([s.positions for s in sampled.meshes])
            assert hull[:,1].min()>-.035 and hull[:,1].max()<14 and np.abs(hull[:,[0,2]]).max()<12,(name,u,hull.min(0))
            count+=1
            if name=="move1":
                for i,s in zip((14,25,6,10),sampled.meshes[1:],strict=True):
                    c=t.LIMBS[i][2]
                    j=int(np.argmin(m.meshes[1+(14,25,6,10).index(i)].positions[:,1]))
                    toe=s.positions[j]
                    np.testing.assert_allclose(toe,t._step(i,u,duration)+c,atol=.002)
                    phase=(u+t.LIMBS[i][3])%1.
                    if phase<.56:assert abs(toe[1]-.02)<.002
        if name in ("melee1","melee2","melee3"):
            at=pose15.pose(m,name,.87/duration)
            for i,j in enumerate((1,2),1):
                if name=="melee3" or name=="melee"+str(i):
                    tip=at.meshes[j].positions[m.meshes[j].positions[:,1].argmin()]
                    assert 0<=tip[1]<.05 and abs(tip[0])<1.2 and tip[2]>6.15,(name,tip)
    return count


def check(data):
    data=Path(data)
    m=whm.read((data/t.MODEL.with_suffix(".whm")).read_bytes())
    tris=_check_mesh(m)
    _links(m,(data/t.MODEL.with_suffix(".whe")).read_bytes())
    f=(data/(t.MATERIAL+".rsh")).read_bytes()
    chunks=list(walk(f))
    fields,=[d for k,n,v,d,_ in chunks if k=="DATAATTR"]
    assert struct.unpack("<4I",fields)==(10,512,512,10)
    bc,=[d for k,n,v,d,_ in chunks if k=="DATADATA"]
    assert len(bc)==sum(max(4,512>>i)**2 for i in range(10))
    assert np.all(np.frombuffer(bc,np.uint8).reshape(-1,16)[:,:8]==255)
    imgs=[(data/p).read_bytes() for p in t.ICONS]
    assert imgs[0]==imgs[1]!=imgs[2]==imgs[3]
    assert imgs[0][21::4]==imgs[2][21::4]
    assert all(len(b)==65554 and struct.unpack_from("<HHBB",b,12)==(128,128,32,8) for b in imgs)
    poses=_poses(m)
    print(f"HIEROPHANT PASS | {tris} triangles, 42 joints, {poses} poses, 33 clips, 2 muzzles, 4 paired icons")
