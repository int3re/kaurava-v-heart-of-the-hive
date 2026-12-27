"""Moloch surface study on top of the K5 lore sculpt, entirely offline.

One procedural keratin material shared by the shell islands in three WHMs.
The original flesh, guns, open vents, eyes and membranes keep their shaders.
"""
import argparse
from pathlib import Path
import struct
import numpy as np

import remesh15 as whm
from world3d import chunk, parts, header, string, walk, pack
import lore18
from apex18 import warp

SHARE = "art/ebps/races/tyranids/texture_share/"
MAT = SHARE + "k5_chitin1"
RSH = MAT + ".rsh"
TEMPLATE = SHARE + "k5titan_fe.rsh"
SIZE = 512
LAYERS = ("basehead", "basebody", "k5rage", "k5leap", "k5plate", "k5gland")


def keratin(n):
    """Directional growth lines terminate at the worn lip of a shell plate.

    U is the age of the strip, from the buried root to its exposed edge.
    V fans out from the low central keel. All distances are in UV space.
    """
    y,x=(np.indices((n,n),dtype="f8")+.5)/n
    sin=np.sin
    def band(z,width):
        return np.exp(-np.square(z/width))
    v=2*y-1
    u=x-.085*v*v+.012*sin(8*v+3*x)+.004*sin(63*v)
    # Uneven lamellae with narrow dark roots, a broad convex face and
    # a warmer abraded edge. Avoid a painted specular highlight.
    h=v*(1.08-.27*u)+.033*sin(6*u+2*v)+.016*sin(11*u+16*v)
    dust=sin(359*h+6*sin(13*u+31*v))*sin(251*u+34*v)
    fibres=(sin(166*h+sin(8*u))+sin(295*h+6*v)+.67*sin(88*h+3*sin(13*h)))/2.67
    grooves=band(.28+sin(112*h+1.6*sin(289*h)),.26)*np.clip(2*u-.24,0,1)
    growth=sin(67*u+1.6*sin(19*h)+.6*noise_phase(u,h))
    edge=np.clip((u-.56+.086*fibres)/.39,0,1)
    tip=band(u-.94+.014*fibres,.065)
    ridge=band(h,.104)
    base=17+30*x+14*edge+9*ridge+5*sin(14*h+4*x)+3*growth
    base+=fibres*(11+24*edge)-13*grooves+5*dust+22*tip-8*band(u-.74,.011)
    warm=tip*.7+.4*edge
    rgb=np.stack([base-1+14*warm,base+1+6*warm,base+4-5*warm],axis=2)
    return rgb.clip(6,194)


def noise_phase(u,h):
    return np.sin(133*h+u*5)+np.sin(199*h-u*3)


def _bc2(rgb):
    """Encode the new opaque material in the same BC2 layout as the rig."""
    n=max(4,len(rgb))
    if n!=len(rgb):
        rgb=np.repeat(np.repeat(rgb,4//len(rgb),axis=0),4//len(rgb),axis=1)
    blocks=rgb.reshape(n//4,4,n//4,4,3).transpose(0,2,1,3,4).reshape(-1,16,3)
    level=blocks.sum(2)
    i=np.arange(len(blocks))
    scale=np.array([31.,63.,31.])
    def endpoint(index):
        q=np.rint(blocks[i,index]*scale/255).astype('<u4')
        return (q[:,0]<<11)|(q[:,1]<<5)|q[:,2], q*(255/scale)
    a,A=endpoint(level.argmax(1))
    b,B=endpoint(level.argmin(1))
    table=np.stack([A,B,(2*A+B)/3,(A+2*B)/3],axis=1)
    errors=((blocks[:,:,None,:]-table[:,None,:,:])**2).sum(3)
    bits=errors.argmin(2).astype('<u4')<<(2*np.arange(16,dtype='<u4'))
    out=np.full((len(i),4),0xffffffff,dtype='<u4')
    out[:,2]=a|(b<<16)
    out[:,3]=bits.sum(1,dtype='<u4')
    return out.tobytes()


def pigment():
    values=keratin(SIZE)
    while True:
        yield _bc2(values)
        n=len(values)
        if n==1:
            break
        values=values.reshape(n//2,2,n//2,2,3).mean(axis=(1,3))


def material(template):
    # Reuse the game's channel *structure*. Build all surface data from
    # equations, including the 2x2 and 1x1 mip blocks.
    old=TEMPLATE[:-4].encode("ascii")
    assert len(old)==len(MAT) and template.count(old)==4
    attr,=[raw for k,_,_,raw,_ in walk(template) if k=="DATAATTR"]
    assert struct.unpack("<4I",attr)==(10,SIZE,SIZE,10)
    setting,=[raw for k,_,_,raw,_ in walk(template) if k=="FOLDSHDR"]
    setting=setting.replace(old,MAT.encode("ascii"))
    atlas=chunk("FOLDIMAG",1,chunk("DATAATTR",2,attr)+chunk("DATADATA",2,b"".join(pigment())))
    texture=chunk("FOLDTXTR",1,chunk("DATAHEAD",1,pack("2I",6,1))+atlas,MAT)
    return header+chunk("FOLDSHRF",1,texture+chunk("FOLDSHDR",1,setting,MAT),MAT)


def register(blob):
    # Insert alongside the two external shader bindings. No new mesh slot.
    out=[]
    count=0
    for tag,n,v,b,_ in parts(blob,len(header)):
        if tag=="FOLDRSGM":
            rows=[]
            for key,name,version,body,_ in parts(b):
                rows.append(chunk(key,version,body,name))
                if key=="DATASSHR":
                    count+=1
                    if count==2:
                        rows.append(chunk("DATASSHR",2,string(MAT),MAT))
            b=b"".join(rows)
        out.append(chunk(tag,v,b,n))
    if count!=2 or MAT.encode() in blob:
        raise ValueError("Unexpected Tyrant material bindings")
    return header+b"".join(out)


def islands(m):
    """Gather complete pieces so no UV seam can run across a triangle."""
    parent=list(range(len(m.positions)))
    def find(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for a,b,c in m.faces:
        parent[find(b)]=find(a)
        parent[find(c)]=find(a)
    out={}
    for i in range(len(parent)):
        out.setdefault(find(i),[]).append(i)
    return out.values()


def chart(m,ids,body):
    first=ids[0]
    if m.name=="basebody" and first in (36,61,501):
        x,y,z=body[ids].T
        x=np.abs(x+.118)
        if first==36:
            return np.stack([.134+.39*(1.02+z*.65)-.20*x,.08+.74*x],axis=1).clip(.035,.97)
        return np.stack([.16+.86*(y-4.2),.12+x*.75],axis=1).clip(.035,.97)
    if first<{"basebody":2034,"basehead":1095}.get(m.name,0):
        return None
    start=tuple(np.rint(m.uv[first]*512).astype(int))
    if start not in {(309,111),(293,95),(390,453)}:
        return None
    # A closed sweep has two poles and N rings. Fan the lines from the
    # root to the lip, projecting an unbroken UV across the underside too.
    sides={42:8,72:10,98:12,65:9,47:9,74:9,56:9,38:9}[len(ids)]
    count=(len(ids)-2)//sides
    assert ids[-1]-first+1==len(ids) and sides*count+2==len(ids)
    i=np.arange(count*sides)
    theta=(2*np.pi/sides)*(i%sides)+.24
    u=.035+.958*(1+i//sides)/(count+1)
    v=.50+.443*np.cos(theta)
    return np.vstack(([.035,.5],np.stack([u,v],axis=1),[.993,.5]))


def coat(m,body):
    if m.name not in LAYERS:
        return
    assert len(m.materials)==1
    select=np.zeros(len(m.positions),dtype=bool)
    for ids in islands(m):
        uv=chart(m,ids,body)
        if uv is not None:
            m.uv[ids]=uv
            select[ids]=True
    assert select.any()
    # Contiguous, non-overlapping material ranges for the old renderer.
    f=m.faces
    cover=select[f]
    assert (cover.all(1)==cover.any(1)).all()
    order=np.argsort(select,kind="stable")
    inverse=np.argsort(order)
    for attr in lore18.FIELDS:
        setattr(m,attr,getattr(m,attr)[order].copy())
    coated=cover.all(1)
    groups=[]
    for take,name in ((~coated,m.materials[0].name),(coated,MAT)):
        if take.any():
            groups.append(whm.Material(name,inverse[f[take]].astype('<u2')))
    m.materials=groups


def scutes(m,space):
    """Four ridged scutes between the breathing stacks. Each scute is a
    single closed surface on the dorsal bone, with a tucked lower lip."""
    vs,tex,faces=[],[],[]
    nx,nt=20,10
    for j in range(4):
        base=len(vs)
        for side in range(2):
            for row in range(nt+1):
                t=row/nt
                for i in range(nx+1):
                    a=i*2/nx-1
                    h=np.sqrt(a*a+.006)
                    width=(.953-.072*j)*(.83+.18*np.sin(np.pi*t))
                    x=width*a
                    z=.295-.383*j-(.62+.033*j)*t+.326*h-.165*a*a-.13*t*np.exp(-(a/.22)**2)
                    mid=5.544-.24*(z+.61)**2-.39*max(0,z+.31)
                    y=mid-.78*abs(x)**1.05-.20*x*x
                    # Firm keel and soft paired folds radiating to the edges.
                    y+=.071*np.exp(-(a/.17)**2)
                    y+=.058*np.sin(np.pi*h)**2
                    y+=.016*np.sin(29*h+2*t)*np.sin(np.pi*h)
                    y+=.205*t-.112-.126*(h**4)+.065*np.sin(np.pi*t)*h-.044*h*np.cos(8*a)
                    if side:
                        y-=.13+.075*np.sin(np.pi*t)
                        z+=.042*(2*t-1)
                        x*=.94
                    vs.append((x-.118,y,z))
                    tex.append((.035+t*(.92 if not side else .23),.5+.471*a))
        stride=nx+1
        off=stride*(1+nt)
        for r in range(nt):
            for c in range(nx):
                i=base+r*stride+c
                a,b,c,d=i,i+1,i+stride+1,i+stride
                faces.extend([(a,b,c),(a,c,d),(a+off,c+off,b+off),(a+off,d+off,c+off)])
        loop=[*(base+i for i in range(nx)),*(base+nx+i*stride for i in range(nt)),
              *(base+off-1-i for i in range(nx)),*(base+i*stride for i in range(nt,0,-1))]
        for a,b in zip(loop,loop[1:]+loop[:1]):
            faces.extend([(b,a,a+off),(b,a+off,b+off)])
    v=np.c_[vs,np.ones(len(vs))]@space
    f=np.array(faces,dtype='i4')
    a,b,c=v[f].transpose(1,0,2)
    normals=np.zeros_like(v)
    cross=np.cross(b-a,c-a)
    assert np.min(whm._length(cross))>1.e-8
    for col in f.T:
        np.add.at(normals,col,whm._unit(cross))
    assert m.materials[-1].name==MAT
    start=len(m.positions)
    values=(v,whm._unit(normals),tex,np.tile([dict(m.palette)["bodybone01"],255,255,255],(len(v),1)),
            np.tile([1,0,0,0],(len(v),1)))
    for attr,new in zip(lore18.FIELDS,values):
        old=getattr(m,attr)
        setattr(m,attr,np.vstack([old,new]).astype(old.dtype))
    last=m.materials[-1]
    last.faces=np.vstack([last.faces,start+f]).astype('<u2')


def flex_tail(m,space):
    """Split long edges between tail joints, accounting for UV twins.
    Bias the new bands towards the common hinge to round the bend."""
    # The original FE export rounded two copies of the same seam vertex
    # to opposite sides of its 1e-5 grid. Share position and skin only.
    for attr in ("positions","weights","indices"):
        field=getattr(m,attr)
        assert np.allclose(field[301],field[309],atol=4e-6,rtol=0)
        field[309]=field[301]
    world=m.positions.astype("f8")
    xyz=(world-space[3])@np.linalg.inv(space[:3])
    f=m.faces.astype("i4")
    a,b=f.ravel(),f[:,(1,2,0)].ravel()
    end_zone=xyz[319,2]+1.29
    take=(np.maximum(xyz[a,2],xyz[b,2])<end_zone)&(np.abs(xyz[a,2]-xyz[b,2])>.63)
    pairs=np.sort(np.stack([a[take],b[take]],axis=1),axis=1)
    unique,inverse=np.unique(pairs,axis=0,return_inverse=True)
    lo,hi=unique.T
    valid,ids,weights=whm._blend(m,lo,hi)
    # Every affected joint has a shared bone. Keep its continuous weights
    # at the ends and tighten only the interpolated centre of each span.
    if not valid.all():
        raise ValueError("Unexpected tail skin influences")
    pos=.5*(world[lo]+world[hi])
    midnorm=whm._unit(m.normals[lo]+m.normals[hi])
    uv=.5*(m.uv[lo]+m.uv[hi])
    weights**=1.64
    weights/=weights.sum(axis=1,keepdims=True)
    split=np.full(len(a),-1,dtype='i4')
    split[take]=len(world)+inverse.ravel()
    for attr,new in zip(lore18.FIELDS,(pos,midnorm,uv,ids,weights)):
        old=getattr(m,attr)
        setattr(m,attr,np.vstack([old,new]).astype(old.dtype))
    faces,_=whm._triangulate(f,split.reshape(-1,3),m.positions)
    m.materials[0].faces=faces.astype('<u2')

def refine(model,body):
    space=warp(body,model)
    for i,m in enumerate(model.meshes):
        coat(m,body)
        if m.name=="basebody":
            scutes(m,space)
        if m.name=="baselegs":
            flex_tail(m,space)
        if m.name in ("baselegs","sthl","sthr","dvlr","dvll"):
            model.meshes[i]=whm._refine(m,480 if m.name!="baselegs" else 1150)
    return whm.write(model)


def build(src,dst):
    if not __debug__:
        raise RuntimeError("Enable assertions for WHM builds")
    src=Path(src).resolve(strict=True)
    dst=Path(dst).resolve()
    if dst.exists() or dst.is_relative_to(src):
        raise ValueError("Choose a new directory outside the source tree")
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        stage=Path(temp)/"Sculpt"
        lore18.build(src,stage)
        result={RSH:material((src/TEMPLATE).read_bytes())}
        body=None
        for path in whm.MODELS:
            source=(stage/path).read_bytes()
            model=whm.read(register(source))
            if body is None:
                body=next(m.positions.copy() for m in model.meshes if m.name=="basebody")
            blob=refine(model,body)
            if whm.write(whm.read(blob))!=blob:
                raise ValueError("WHM round trip failed")
            result[path]=blob
    dst.mkdir(parents=True,exist_ok=False)
    for path,raw in result.items():
        dest=dst/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as f:
            f.write(raw)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("src",type=Path,help="0.18.0-preview.1 Mod/Data")
    cli.add_argument("dst",type=Path,help="new separate output directory")
    args=cli.parse_args()
    build(args.src,args.dst)
