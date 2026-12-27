"""Offline viewer generator for the two local K5 preview builds."""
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

def sample(a,name):
    tracks,_,duration=p._tracks(a,name)
    inv=np.linalg.inv(p.world_matrices(a.bones))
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

def mesh(a):
    base=['vis_sth','vis_dvl']
    gear=[slots[i][2] for i in range(6)]+['vis_'+s for s in LAYERS]
    switches={key:0 for key in p.visible(a,'idle_1',.15,base)}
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
            mats.append([idx,binary(mat.faces.astype('<u2').tobytes())])
        groups.append([switches[m.name],binary(data.tobytes()),mats])
    return groups

def main(before,after,html):
    a,b=[w.read((root/w.MODELS[0]).read_bytes()) for root in (before,after)]
    assert a.bones==b.bones
    info=dict(bones=len(a.bones),clips=[sample(b,c) for c in ('idle_1','move','melee_1')],
              textures=[texture(before/(SHARE+'k5titan_fe'+suffix+'.rsh')) for suffix in ('','weapon')]+[texture(after/RSH)],
              models=[mesh(a),mesh(b)])
    tpl=Path(__file__).with_name('view181.html').read_text('utf-8')
    with html.open("xb") as target:
        target.write(tpl.replace('/*K5DATA*/null',json.dumps(info,separators=(',',':'))).encode('utf-8'))
    print(html.name,html.stat().st_size,len(info['models'][0]),len(info['models'][1]))
if __name__=='__main__':
    if len(sys.argv)!=4:
        raise SystemExit("Pass 0.18.0 Mod/Data, 0.18.1 Mod/Data, then a new .html path")
    target=Path(sys.argv[3])
    if target.suffix.lower()!=".html":
        raise SystemExit("Viewer output must be an .html file")
    main(*map(Path,sys.argv[1:]))
