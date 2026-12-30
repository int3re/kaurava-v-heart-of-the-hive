"""Moloch cranial shields, collar scales and breathing rims for the four K5 Tyrants.

All measurements use the combat bind space. FE models have their own transforms
and skeleton palettes. The native jaw, blade, eye mesh and loadout stay intact.
"""
import numpy as np
import chitin18
import lore18
import remesh15 as whm

AXIS = -.118
OLD_HEAD = 2341
SHIELDS = (1693,1767,1841,1915,2045,2119,2193,2267)
SKULL = "headbone05"
THORAX = "bodybone01"


def _remove_rolls(mesh):
    """The eight temporary round flutes in lore18 are separate rigid islands."""
    if len(mesh.positions)!=OLD_HEAD or len(mesh.materials)!=2:
        raise ValueError("K5 cranial base has changed")
    keep = np.ones(OLD_HEAD,bool)
    for start in SHIELDS:
        keep[start:start+74]=False
    if not np.all(mesh.indices[~keep,0]==dict(mesh.palette)[SKULL]):
        raise ValueError("Unexpected facial joint")
    remap = np.cumsum(keep)-1
    for part in mesh.materials:
        keep_tri=keep[part.faces]
        if np.any(keep_tri.any(1)!=keep_tri.all(1)):
            raise ValueError("Attempt to cut a continuous surface")
        part.faces = remap[part.faces[keep_tri.all(1)]].astype('<u2')
    for key in lore18.FIELDS:
        setattr(mesh,key,getattr(mesh,key)[keep].copy())


def _scale(sheet,nx,ny):
    """Fold a convex outer lip back to a thinner shield underneath."""
    v,uv,f=[],[],[]
    w=nx+1
    k=w*(ny+1)
    for underside in (False,True):
        for j in range(ny+1):
            t=j/ny
            for i in range(w):
                s=2*i/nx-1
                v.append(sheet(s,t,underside))
                uv.append((.054+t*(.24 if underside else .913),.5+.469*s))
    for j in range(ny):
        for i in range(nx):
            a=j*w+i
            b,c,d=a+1,a+w+1,a+w
            f.extend(((a,b,c),(a,c,d),(a+k,c+k,b+k),(a+k,d+k,c+k)))
    edge=[*range(nx),*(nx+j*w for j in range(ny)),*(k-1-i for i in range(nx)),
          *(k-w-j*w for j in range(ny))]
    for a,b in zip(edge,edge[1:]+edge[:1]):
        f.extend(((a,a+k,b+k),(a,b+k,b)))
    return np.array(v),uv,np.array(f)


def _forehead(i):
    # A shield straddles the sagittal blade. Beyond the brow its leading
    # edge sweeps backward into two hooked temples, clear of the lower jaw.
    def sheet(s,t,inside):
        a=np.sqrt(s*s+.0025)
        shoulder=np.sin(np.pi*t)
        keel=np.exp(-np.square(s/.155))
        width=(.298+.04*i)*(.73+.34*t+.064*shoulder)
        x=width*s*(1-.12*inside)
        z=1.14-.212*i-(.31+.013*i)*t-(.123+.127*t)*a**1.9+.08*keel*(1.-t)
        y=4.458+.105*i-.023*i*i+.183*t+.023*shoulder
        y+=.057*keel-.192*a**1.4-.041*a**6+.014*np.cos(12*s)*shoulder
        y-=inside*(.032+.072*(1-t*t)+.024*shoulder)
        return AXIS+x,y,z+.032*inside*(2*t-1)
    return _scale(sheet,14,7)


def _mantle(side,i):
    # Nested collar plates, seated behind the neck and under each forward
    # chimney. Attach to the thorax rather than the independently turning head.
    def sheet(s,t,inside):
        u=(s+1)/2
        arc=np.sin(np.pi*u)
        y=4.81+.142*i-.412*u+.048*u*u+.119*arc
        y+=.246*t*(.46+.48*arc)+.046*u**6
        x=.079+.045*i+(.74+.01*i)*u+(.024+.136*u)*t
        z=.076-.055*i+.196*t+.134*arc-.265*u**3
        z+=.017*np.sin(23*u)*np.sin(np.pi*t)-inside*(.028+.116*(1-t)+.043*arc)
        return AXIS+side*x,y,z
    return _scale(sheet,12,5)


def _vent(side):
    # A continuous loop around the mouth, with the original opening uncovered.
    # Wider leading lip, slightly fluted outside and dark inner throat.
    v,uv,f=[],[],[]
    n=36
    profile=((.65,-.162,.08),(.87,-.124,.22),(.97,-.064,.36),
             (1.,.017,.50),(.96,.069,.88),(.86,.073,.90),(.67,.013,.16),(.54,-.068,.09))
    for j,(radius,height,tint) in enumerate(profile):
        for k in range(n):
            angle=2*np.pi*k/n
            a,b=np.cos(angle),np.sin(angle)
            r=radius*(1+.029*np.cos(8*angle))
            x=1.101+.151*r*a*(1+.814*b*b)+.314*height
            y=5.865+height-.038*a+.061*b**6-.096*b+.014*np.cos(4*angle)
            z=-.213+.431*b*r
            v.append((AXIS+side*x,y,z))
            uv.append((tint,.50+.396*a))
            p=j*n+k
            q=j*n+(k+1)%n
            a1=((j+1)%len(profile))*n
            f.extend(((p,q,a1+(k+1)%n),(p,a1+(k+1)%n,a1+k)))
    return np.array(v),uv,np.array(f)


def _append(mesh,space,bone,items):
    mat=mesh.materials[-1]
    if mat.name!=chitin18.MAT or mesh.palette is None:
        raise ValueError("Missing Tyrant shell material")
    joint=dict(mesh.palette)[bone]
    triangles=[mat.faces]
    components=[[] for key in lore18.FIELDS]
    start=len(mesh.positions)
    for points,uv,faces in items:
        v=np.c_[points,np.ones(len(points))]@space
        a,b,c=v[faces].transpose(1,0,2)
        cross=np.cross(b-a,c-a)
        if whm._length(cross).min()<1.e-8 or start+len(v)>=65536:
            raise ValueError("Invalid crown topology")
        if np.sum((a-v.mean(0))*cross)<0:
            faces=faces[:,[0,2,1]]
            cross=-cross
        normal=np.zeros_like(v)
        for col in faces.T:
            np.add.at(normal,col,whm._unit(cross))
        attrs=(v,whm._unit(normal),uv,np.tile([joint,255,255,255],(len(v),1)),
               np.tile([1,0,0,0],(len(v),1)))
        for dest,part in zip(components,attrs):
            dest.append(part)
        triangles.append(start+faces)
        start+=len(v)
    for attr,parts in zip(lore18.FIELDS,components):
        old=getattr(mesh,attr)
        setattr(mesh,attr,np.vstack([old,*parts]).astype(old.dtype))
    mat.faces=np.vstack(triangles).astype('<u2')


def sculpt(model,space):
    head,=[m for m in model.meshes if m.name=="basehead"]
    body,=[m for m in model.meshes if m.name=="basebody"]
    if len(body.positions)!=6954 or not np.isfinite(space).all() or np.linalg.det(space[:3])<=0:
        raise ValueError("Unknown Tyrant pose")
    _remove_rolls(head)
    _append(head,space,SKULL,[_forehead(i) for i in range(4)])
    _append(body,space,THORAX,[_mantle(s,i) for s in (-1,1) for i in range(3)]+
            [_vent(s) for s in (-1,1)])
