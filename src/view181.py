"""Local WHM viewer. Accept a current campaign or two historical previews."""
from dataclasses import replace
from pathlib import Path
import base64
import struct
import sys
import json
import numpy as np
import pose15 as p
import remesh15 as w
from world3d import walk
from chitin18 import SHARE,RSH
from biomorphs import slots
from apex18 import LAYERS
from math import ceil

def binary(b):
    return base64.b64encode(b).decode("ascii")

def sample(a,name,keys=None):
    tracks,_,duration=p._tracks(a,name)
    inv=np.linalg.inv(p.world_matrices(a.bones))
    if keys is None:
        keys=max(32,ceil(duration*(12 if name=='idle_1' else 36)))
    def frame(t):
        result=[]
        for bone in a.bones:
            tr,rot=tracks.get(bone.name.lower(),((),()))
            xyz=p._sample(tr,t,bone.position)
            q=p._sample(rot,t,bone.rotation,True)
            result.append(replace(bone,position=tuple(xyz),rotation=tuple(q/np.linalg.norm(q))))
        return (p.world_matrices(result)@inv)[:,:3].astype('<f4')
    return [duration,keys,binary(np.array([frame(k/keys) for k in range(keys+1)]).tobytes())]

def texture(path):
    attr,raw=[b for k,_,_,b,_ in walk(path.read_bytes()) if k in ('DATAATTR','DATADATA')]
    code,n,h,_=struct.unpack('<4I',attr)
    assert code==10 and n==h
    return [n,binary(raw[:n*n])]

def mesh(a,loadout=None):
    base=['vis_sth','vis_dvl'] if loadout is None else loadout
    idle='idle_1' if loadout is None else 'idle_all_1'
    gear=[slots[i][2] for i in range(6)]+['vis_'+s for s in LAYERS] if loadout is None else []
    switches={key:0 for key in p.visible(a,idle,.15,base)}
    for j,key in enumerate(gear):
        for part in p.visible(a,'idle_1',.15,base+[key]):
            switches.setdefault(part,1<<j)
    groups=[]
    for m in a.meshes:
        if m.name not in switches:continue
        jt=np.where(m.indices==255,0,m.indices)
        wt=m.weights/m.weights.sum(1,keepdims=True)
        data=np.column_stack((m.positions,m.normals,m.uv,jt,wt)).astype('<f4')
        assert np.isfinite(data).all() and jt.max()<len(a.bones)
        mats=[]
        for mat in m.materials:
            idx=2 if mat.name.endswith("k5_chitin1") else int(mat.name.endswith("weapon"))
            if loadout is not None:
                idx={'carnifex':0,'k5_elytron':1}[Path(mat.name).name]
            mats.append([idx,binary(mat.faces.astype('<u2').tobytes())])
        groups.append([switches[m.name],binary(data.tobytes()),mats])
    return groups

def write(info,html):
    template = Path(__file__).with_name('view181.html').read_text('utf-8')
    if template.count('/*K5DATA*/null') != 1:
        raise ValueError("Invalid local viewer template")
    text = template.replace('/*K5DATA*/null',json.dumps(info,separators=(',',':'),allow_nan=False))
    with html.open("xb") as target:
        target.write(text.encode('utf-8'))
    print(html.name,html.stat().st_size,"bytes",len(info["models"]),"models",len(info["clips"]),"clips")


def current(root,html):
    import strike19 as talon
    import strike184 as tail
    from tyrant19 import CAMPAIGN
    marker=(root.parent.parent/'k5-build.txt').read_text("ascii").strip()
    if marker not in ("0.19.1 preview","0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
        raise ValueError("Expected 0.19.1–0.21.3 Mod/Data")
    model = w.read((root / CAMPAIGN).read_bytes())
    clips = [sample(model,name) for name in ('idle_1','move','melee_1')]
    cues = []
    for name, grab, impact, release in (
            (talon.CLIP,talon.GRAB,talon.CUT,talon.RELEASE),
            (tail.CLIP,tail.GRAB,tail.SLAM,tail.RELEASE)):
        raw, = [raw for key,raw in p._clips(model) if key == name]
        count, = struct.unpack_from("<I",raw)
        if count != tail.COUNT or not 0 < grab < impact < release < count:
            raise ValueError("Unexpected finisher timing")
        # One sample per source key. Phase buttons seek to the exact joint pose.
        clips.append(sample(model,name,count-1))
        cues.append([grab,impact,release])
    textures = [texture(root / (SHARE+'k5titan_fe'+suffix+'.rsh')) for suffix in ('','weapon')]
    write(dict(bones=len(model.bones),clips=clips,textures=textures+[texture(root/RSH)],
               models=[mesh(model)],cues=cues,version=marker.split()[0]),html)


def carnifex(root,html):
    """Local-only horn throw preview, with the two sets of scything talons."""
    import broods192
    import finish192 as f
    from inputs19 import mod_inputs
    marker=(root.parents[1]/'k5-build.txt').read_text('ascii').strip()
    if marker not in ("0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
        raise ValueError('Expected 0.19.2–0.21.3 Mod/Data')
    model=w.read((root/f.TROOPS/'carnifex.whm').read_bytes())
    clips=[]
    focus=[]
    bone=next(i for i,b in enumerate(model.bones) if b.name=="carnifexneckhead")
    brow=np.array([-.183,3.2,3.096,1.])
    for action in ('idle_all_1','move_all_1','melee_attack_stfr_1',f.CLIP):
        blob=next(raw for key,raw in p._clips(model) if key==action)
        count,=struct.unpack_from("<I",blob)
        if action==f.CLIP and count!=f.COUNT:
            raise ValueError("Unexpected cast duration")
        clip=sample(model,action,count-1)
        clips.append(clip)
        frames=np.frombuffer(base64.b64decode(clip[2]),"<f4").reshape(count,len(model.bones),3,4)
        focus.append((frames[:,bone]@brow).round(4).tolist())
    skin=mod_inputs()/f.tail.ART/(SHARE+'carnifex.rsh')
    write(dict(bones=len(model.bones),clips=clips,textures=[texture(skin),texture(root/broods192.RSH)],
               models=[mesh(model,['vis_stfr','vis_stbk'])],cues=[[f.GRAB,76,f.TOSS]],
               brow=focus,version=marker.split()[0]),html)


def main(before,after,html):
    a,b=[w.read((root/w.MODELS[0]).read_bytes()) for root in (before,after)]
    assert a.bones==b.bones
    info=dict(bones=len(a.bones),clips=[sample(b,c) for c in ('idle_1','move','melee_1')],
              textures=[texture(before/(SHARE+'k5titan_fe'+suffix+'.rsh')) for suffix in ('','weapon')]+[texture(after/RSH)],
              models=[mesh(a),mesh(b)])
    write(info,html)
if __name__=='__main__':
    if len(sys.argv) not in (3,4):
        raise SystemExit("Pass 0.19.1–0.21.3 Mod/Data or both 0.18.0 and 0.18.1 Mod/Data, then a new .html path")
    target=Path(sys.argv[-1])
    if target.suffix.lower()!=".html":
        raise SystemExit("Viewer output must be an .html file")
    if len(sys.argv)==4 and sys.argv[1]=='--carnifex':
        carnifex(Path(sys.argv[2]),target)
    else:
        (current if len(sys.argv)==3 else main)(*map(Path,sys.argv[1:]))
