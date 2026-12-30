"""Second motion, grounded frontend bind and a shared Moloch shell.

Run on the staged K5 Mod/Data after strike184. The Tyranids dependency
and installed game are never inputs to a write. No licensed binary assets
are stored here.
"""
from dataclasses import replace
from pathlib import Path
import struct
import numpy as np

import chitin18
import lore18
import pose15
import remesh15 as whm
import strike184 as tail
import strike19 as talon
from world3d import chunk, parts, header, integer, string, pack

BASE = tail.TROOPS/"hivetyrant.whm"
CAMPAIGN, FRONT, GEAR = map(Path,whm.MODELS)
FILES = (CAMPAIGN,FRONT,GEAR,BASE,CAMPAIGN.with_suffix(".whe"),BASE.with_suffix(".whe"))
IDLES = ("idle_2","idle_4","idle_6")
ROOT = "bodybone01"
REBIND = (ROOT,"sthlbone00","sthrbone02","dvllbone03","dvlrbone03")
SHELLS = ("baselegs","sthl","sthr")
TAIL_COUNT = 14
KNEE_COUNT = 4
CLAW_COUNT = 6


def _rest(model):
    tracks = pose15._tracks(model,"idle_4")[0]
    return {b.name:(pose15._sample(tracks[b.name][0],0,b.position),
                    pose15._sample(tracks[b.name][1],0,b.rotation,True)) for b in model.bones}


def _bind(model,rest):
    # Each changed shoulder is upstream of a *whole* mesh. Rebinding
    # only rigid families avoids baking mixed weights into a bent arm.
    before = pose15.world_matrices(model.bones)
    bones = [replace(b,position=tuple(rest[b.name][0]),rotation=tuple(rest[b.name][1]))
             if b.name in REBIND else b for b in model.bones]
    delta = pose15.world_matrices(bones) @ np.linalg.inv(before)
    if not 1.30 < before[0,1,3]-bones[0].position[1] < 1.40:
        raise ValueError("Unexpected or already grounded Tyrant menu rig")
    for m in model.meshes:
        ids = [i for _,i in m.palette] if m.palette else ([m.parent] if m.parent>=0 else [])
        if not ids:
            continue
        mat = delta[ids[0]]
        if np.max(abs(delta[ids]-mat))>1.e-6:
            raise ValueError("Rebind would split a weighted mesh: "+m.name)
        m.positions[:] = m.positions @ mat[:3,:3].T + mat[:3,3]
        m.normals[:] = m.normals @ mat[:3,:3].T
    return integer(len(bones))+b"".join(string(b.name)+pack("i7f",b.parent,*b.position,*b.rotation)
                                        for b in bones)


def _blend(keys,rest,default,n,rotation):
    # Preserve the sparse middle of each clip. Add a quarter second
    # ease into and out of the exact common pose at the two boundaries.
    if not len(keys) and np.allclose(default,rest,rtol=0,atol=1.e-7):
        return integer(0)
    edge = 8/(n-1)
    middle = keys[(keys[:,0]>edge+1.e-6)&(keys[:,0]<1-edge-1.e-6)]
    t = np.r_[np.arange(9)/(n-1),middle[:,0],1-np.arange(8,-1,-1)/(n-1)]
    rows = []
    for time in t:
        q = pose15._sample(keys,time,default,rotation)
        f = tail._ease(min(time,1-time)/edge)
        value = talon._mix(rest,q,f) if rotation else (1-f)*rest+f*q
        if rotation and rows and rows[-1]@value<0:
            value = -value
        rows.append(value)
    if np.max(abs(np.asarray(rows)-rows[0]))<1.e-7:
        t,rows = t[:1],rows[:1]
    return integer(len(t))+np.column_stack([t,rows]).astype("<f4").tobytes()


def _idle(model,rest,name,raw):
    frames,_,count = struct.unpack_from("<IfI",raw)
    tracks = pose15._tracks(model,name)[0]
    if count!=len(model.bones) or count!=len(tracks) or frames not in (81,121):
        raise ValueError("Unexpected menu idle format")
    out = bytearray(raw[:12])
    for b in model.bones:
        tr,rot = tracks[b.name]
        out += string(b.name)
        out += _blend(tr,rest[b.name][0],b.position,frames,False)
        out += _blend(rot,rest[b.name][1],b.rotation,frames,True)
        out += bytes([1])
    return bytes(out)+tail._visible_tracks(raw)


def _visibility(raw,rest):
    # Old two-frame equipment masks carry a separate high root at
    # Y=3.44. The model must stay grounded even if a mask is read first.
    i = 12+len(string(ROOT))
    if (raw[12:i]!=string(ROOT) or raw[i:i+4]!=integer(1)
            or raw[i+20:i+24]!=integer(1) or raw[i+44]!=1):
        raise ValueError("Malformed visibility root")
    pos,rot = rest[ROOT]
    return raw[:i]+pack("I4fI5f",1,0.,*pos,1,0.,*rot)+raw[i+44:]


def ground(model):
    if len(model.bones)!=152 or model.bones[0].name!=ROOT:
        raise ValueError("Expected the 152-joint frontend")
    rest = _rest(model)
    skel = _bind(model,rest)

    def rewrite(data,anim=""):
        out = bytearray()
        for key,n,v,b,_ in parts(data):
            if key=="FOLDRSGM":
                b = rewrite(b)
            elif key=="DATASKEL":
                b = skel
            elif key=="FOLDANIM":
                b = rewrite(b,n.rstrip(b"\0").decode("ascii"))
            elif key=="DATADATA" and anim in IDLES:
                b = _idle(model,rest,anim,b)
            elif key=="DATADATA" and anim.startswith("vis_"):
                b = _visibility(b,rest)
            out += chunk(key,v,b,n)
        return bytes(out)
    return header+rewrite(whm.write(model)[len(header):])


def _plates(m,space,rows):
    """Closed bevels without new mesh slots. Each sweep supplies a surface
    in combat bind space and at most four named weights at each point."""
    nx,nt = 10,5
    vertices,uv,indices,weights,faces = [],[],[],[],[]
    palette = dict(m.palette)
    stride = nx+1
    size = stride*(nt+1)
    for surface in rows:
        start = len(vertices)
        for inner in (False,True):
            for t in np.linspace(0,1,nt+1):
                for a in np.linspace(-1,1,nx+1):
                    xyz,skin = surface(a,t,inner)
                    vertices.append(xyz)
                    uv.append((.035+t*(.24 if inner else .92),.5+.465*a))
                    active = [(palette[name],w) for name,w in skin.items() if w>1.e-7]
                    active.sort(key=lambda slot:-slot[1])
                    if not 1<=len(active)<=4:
                        raise ValueError("A plate exceeded the skin budget")
                    active.extend([(255,0.)]*(4-len(active)))
                    bones,values = zip(*active)
                    indices.append(bones)
                    weights.append(np.asarray(values)/sum(values))
        for j in range(nt):
            for i in range(nx):
                a = start+j*stride+i
                b,c,d = a+1,a+stride+1,a+stride
                faces.extend([(a,b,c),(a,c,d),(a+size,c+size,b+size),(a+size,d+size,c+size)])
        loop = [*(start+i for i in range(nx)),*(start+nx+i*stride for i in range(nt)),
                *(start+size-1-i for i in range(nx)),*(start+i*stride for i in range(nt,0,-1))]
        for a,b in zip(loop,loop[1:]+loop[:1]):
            faces.extend([(b,a,a+size),(b,a+size,b+size)])
    v = np.c_[vertices,np.ones(len(vertices))] @ space
    f = np.asarray(faces,dtype="i4")
    a,b,c = v[f].transpose(1,0,2)
    cross = np.cross(b-a,c-a)
    if np.min(whm._length(cross))<1.e-8 or len(m.positions)+len(v)>65535:
        raise ValueError("Invalid carapace surface")
    normal = np.zeros_like(v)
    for col in f.T:
        np.add.at(normal,col,whm._unit(cross))
    m.materials.append(whm.Material(chitin18.MAT,(len(m.positions)+f).astype("<u2")))
    for attr,values in zip(lore18.FIELDS,(v,whm._unit(normal),uv,indices,weights)):
        old = getattr(m,attr)
        setattr(m,attr,np.vstack([old,values]).astype(old.dtype))


def _tail(base):
    # Interpolate the actual dorsal vertices, including the native skin
    # at each joint. A rigid tail would open under the existing tail hook.
    ids = [188,204,1648,319,1661,299,1653,297,1654,313,125,126]
    x,y,z = base.positions[ids].T.astype("f8")
    if np.max(abs(x))>.005 or not np.all(np.diff(z)<-.30):
        raise ValueError("Expected the flex-tail vertex order from chitin18")
    bones = {i:name for name,i in base.palette}
    skin = [{bones[i]:v for i,v in zip(base.indices[j],base.weights[j]) if i!=255} for j in ids]
    roots = np.linspace(0,1,TAIL_COUNT+1)
    roots = 3.2+5.52*(roots+.125*roots*(1-roots))
    for start,stop in zip(roots,roots[1:]):
        def surface(a,t,inner,start=start,stop=stop):
            keel = np.exp(-(a/.235)**2)
            d = start+(stop-start)*(t*(1.17+.19*keel)-.25*a*a)
            d = max(-z[0],d)
            i = max(0,np.searchsorted(-z,d)-1)
            k = (d+z[i])/(z[i]-z[i+1])
            weights = {b:(1-k)*skin[i].get(b,0)+k*skin[i+1].get(b,0)
                       for b in sorted(skin[i].keys()|skin[i+1].keys())}
            top = (1-k)*y[i]+k*y[i+1]
            r = .223-.0186*(d-3.2)
            angle = a*(1.39-.16*t)
            lip = .88+.29*t+.08*np.sin(t*np.pi)
            if inner:
                lip -= .24+.06*np.sin(t*np.pi)
            vx = r*lip*np.sin(angle)
            vy = top+r*(.9*lip*np.cos(angle)-.9+.38*keel*t**1.5+.11*t)
            return (vx,vy,-d),weights
        yield surface


def _knees(side):
    upper,lower = ("legbone19","legbone20") if side>0 else ("legbone14","legbone13")
    for j in range(KNEE_COUNT):
        def surface(a,t,inner,j=j):
            # Reverse X so X cross the descending sweep faces forward.
            h = np.exp(-(a/.24)**2)
            y = 2.296-.238*j-.284*t+.072*a*a-.06*h*t
            x = .69+.44*(2.29-y)
            z = -.405+.305*(2.29-y)-.095*max(0.,1.62-y)
            radius = .316-.018*j
            lip = .07*t+.043*h-.16*a*a-.044-.108*inner
            x = x if side>0 else -.208-x
            u = .79-.34*(2.29-y)
            return (x-radius*a*(.86+.14*np.sin(np.pi*t)),y,z+lip),{upper:u,lower:1-u}
        yield surface


def _blades(right):
    bone = "sthrbone00" if right else "sthlbone02"
    x = .883 if right else -1.15
    for j in range(CLAW_COUNT):
        def surface(a,t,inner,j=j):
            y = 4.36-.276*j-.342*t+.083*a*a
            edge = np.interp(y,[2.52,2.79,3.43,3.66,3.9,4.1,4.43],
                             [1.207,1.25,1.27,1.28,1.33,1.34,1.29])
            r = .156-.011*j
            taper = 1.-.13*t
            lip = .046*t+.027*np.exp(-(a/.29)**2)-.022-.068*inner
            return (x-r*taper*a,y,edge-.092*a*a+lip),{bone:1.}
        yield surface


def _mesh(model,name):
    return next(m for m in model.meshes if m.name==name)


def sculpt(model,source):
    # Frontend bind space has a different origin, scale, yaw and bone IDs.
    # The first four hundred indexed points precede the per-model tessellation.
    old = _mesh(source,"basebody").positions[:400]
    actual = _mesh(model,"basebody").positions[:400]
    coords = np.c_[old,np.ones(len(old))]
    space = np.linalg.lstsq(coords,actual,rcond=None)[0]
    if np.max(abs(coords@space-actual))>.0001 or np.linalg.det(space[:3])<.10:
        raise ValueError("Unknown Tyrant bind space")
    legs = _mesh(model,"baselegs")
    if len(legs.faces)!=(4726 if len(model.bones)==140 else 4716) or len(legs.materials)!=1:
        raise ValueError("Expected the chitin18 Tyrant before the armour pass")
    _plates(legs,space,[*_tail(_mesh(source,"baselegs")),*_knees(1),*_knees(-1)])
    for name in ("sthl","sthr"):
        _plates(_mesh(model,name),space,_blades(name=="sthr"))
    # Round the highly curved wing fingers and trailing hooks, preserving
    # open/closed state, membrane creases, UV chart pairs and hard joints.
    i = next(i for i,m in enumerate(model.meshes) if m.name=="wings")
    model.meshes[i] = whm._refine(model.meshes[i],1400)
    import crown191
    crown191.sculpt(model,space)


def regular_model(raw,campaign):
    """Share the finished common geometry but keep all skirmish logic,
    marker sets, visibility clips and hardpoints on the original model."""
    model = whm.read(chitin18.register(raw))
    other = whm.read(campaign)
    if model.bones!=other.bones or len(model.meshes)!=28 or len(other.meshes)!=32:
        raise ValueError("Campaign and skirmish Tyrant rigs differ")
    for dest,src in zip(model.meshes,other.meshes):
        if (dest.name,dest.parent,dest.palette)!=(src.name,src.parent,src.palette):
            raise ValueError("Unexpected shared mesh binding: "+dest.name)
        if dest.materials[0].name!=src.materials[0].name:
            raise ValueError("Unexpected shared material: "+dest.name)
    model.meshes = other.meshes[:28]
    return talon.model_patch(whm.write(model))


def build(data):
    if not __debug__:
        raise RuntimeError("Enable assertions for WHM builds")
    data = Path(data)
    source = {path:(data/path).read_bytes() for path in FILES}
    ready = {}
    base = whm.read(source[CAMPAIGN])
    for path in (CAMPAIGN,FRONT,GEAR):
        model = whm.read(source[path])
        sculpt(model,base)
        ready[path] = talon.model_patch(whm.write(model)) if path==CAMPAIGN else ground(model)
    ready[BASE] = regular_model(source[BASE],ready[CAMPAIGN])
    for rel in (CAMPAIGN,BASE):
        controller = rel.with_suffix(".whe")
        ready[controller] = talon.controller_patch(source[controller])
    for path,raw in ready.items():
        if path.suffix==".whm" and whm.write(whm.read(raw))!=raw:
            raise ValueError("WHM round trip failed for "+str(path))
    for path,raw in ready.items():
        (data/path).write_bytes(raw)
