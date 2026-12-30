"""Living armour for Kaurava V. Authored in the actual bind space of each WHM.
Each new organ shares the skeleton, draw call and visibility track of its host.
"""
import numpy as np
from pathlib import Path
from math import sin, cos, pi
import remesh15 as whm
import organisms14 as org
import terrain15
from world3d import parts,chunk,header

# Strips on the installed textures, identified on the decoded diffuse UV charts.
# u, v at the root and tip, half span of the strip, all in 1/512 units.
HIDE=(323,97,354,55,12)
IVORY=(117,103,198,79,10)
FLESH=(44,454,82,492,11)
TOXIN=(77,276,60,359,9)
STEEL=(148,112,202,59,23)
FANG=(148,307,146,295,4)
VESSEL=(442,63,440,108,5)
ARMOUR=(309,111,354,68,9)
BONE=(240,18,416,11,5)
CLAW=(237,409,120,439,6)

def norm(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1.e-10)

class Tissue:
    def __init__(self,model,name,space=None):
        self.m=next(q for q in model.meshes if q.name==name)
        self.space=space
        self.n=len(self.m.positions)
        self.pieces=[]

    def sweep(self,ctrl,r,chart,aspect=.75,n=10,bone=None,guide=(0,0,1),flutes=.06):
        # A continuous quadratic Bezier spine, elliptical sections transported
        # along its tangents, closed by two poles. No duplicated seam vertices.
        a,b,c=np.array(ctrl,dtype='f8')
        k=len(r)
        t=np.linspace(0,1,k+2)[:,None]
        arc=a*(1-t)**2+2*b*t*(1-t)+c*t*t
        tangent=norm((b-a)*(1-t)+(c-b)*t)
        axis=np.cross(tangent[0],guide)
        if np.linalg.norm(axis)<.06:axis=np.cross(tangent[0],(1,0,0))
        data=[a]
        u,v,U,V,span=chart
        uv=[(u,v)]
        faces=[]
        for i,radius in enumerate(r):
            d=tangent[i+1]
            axis=norm(axis-d*np.dot(axis,d))
            other=np.cross(d,axis)
            q=(i+1)/(k+1)
            for j in range(n):
                theta=2*pi*j/n
                scale=radius*(1+flutes*cos(4*theta))
                data.append(arc[i+1]+scale*(axis*cos(theta)+other*(aspect*sin(theta))))
                uv.append((u+(U-u)*q+span*cos(theta),v+(V-v)*q+.44*span*sin(theta)))
                x=i*n+j+1
                y=i*n+(j+1)%n+1
                if i==0:faces.append((0,y,x))
                else:faces.extend(((x-n,y-n,x),(x,y-n,y)))
                if i==k-1:faces.append((x,y,n*k+1))
        data.append(c)
        uv.append((U,V))
        xyz=np.asarray(data)
        if self.space is not None:xyz=np.c_[xyz,np.ones(len(xyz))]@self.space
        uv=np.asarray(uv)/512
        f=np.asarray(faces,dtype='i4')
        a,b,c=xyz[f].transpose(1,0,2)
        normal=np.zeros_like(xyz)
        cross=np.cross(b-a,c-a)
        assert np.min(np.linalg.norm(cross,axis=1))>1.e-10,self.m.name
        for column in f.T:np.add.at(normal,column,norm(cross))
        normal=norm(normal)
        assert np.min(np.linalg.norm(normal,axis=1))>.999
        # Rigid spines use one anchor's original skin for the entire tooth.
        # This prevents a moving plate borrowing weights from a neighbouring one.
        if bone is None:
            ix=np.argmin(((self.m.positions-xyz[0])**2).sum(axis=1))
            idx=self.m.indices[ix]; weights=self.m.weights[ix]
        else:
            assert bone in dict(self.m.palette)
            idx=[dict(self.m.palette)[bone],255,255,255];weights=[1.,0.,0.,0.]
        self.pieces.append((xyz,normal,uv,np.tile(idx,(len(xyz),1)),np.tile(weights,(len(xyz),1)),f+self.n))
        self.n+=len(xyz)

    def commit(self):
        if not self.pieces:return
        m=self.m
        assert len(m.materials)==1 and self.n<65536
        for i,key in enumerate(('positions','normals','uv','indices','weights')):
            prior=getattr(m,key)
            setattr(m,key,np.vstack([prior]+[s[i] for s in self.pieces]).astype(prior.dtype))
        indices=np.vstack([m.faces]+[s[-1] for s in self.pieces])
        assert indices.size<=65535 and indices.max()<self.n
        m.materials[0].faces=indices.astype('<u2')

def nest(a):
    # The five carapace leaves flex independently. Every paired rib is bound
    # to its own plate. The largest neural sails are carried by the first pair.
    for i,(z,y,wide) in enumerate([(-1.6,6.53,4.2),(.05,6.42,4.4),(1.6,5.75,4.45),(3.45,4.83,4.27),(5.15,3.21,3.35)]):
        m=Tissue(a,'plate'+str(i+1))
        h=2.95-.34*i
        m.sweep([(0,y-.88,z-.22),(0,y+h*.68,z+.22),(0,y+h,z+1.86)],
                [.49,.62,.56,.45,.37,.31,.23,.17,.1],HIDE,1.44,12)
        for side in (-1,1):
            # Paired pale ridges curve down the overlapping chitin.
            m.sweep([(.14*side,y-.12,z),(wide*.86*side,y+.42,z+.3),
                     (wide*side, y-2.85,z+.64)],
                    [.08,.12,.17,.185,.21,.23,.23,.16,.085],IVORY,.65,8)
            m.sweep([(side*1.35,y-.77,z),(side*1.78,y+.6,z+.23),
                     (side*1.98,y+h*.61,z+1.51)],
                    [.29,.43,.42,.33,.23,.14,.08],HIDE,1.28)
        m.commit()
    for side,key in ((1,'spirel'),(-1,'spirer')):
        m=Tissue(a,key)
        for i in range(6):
            X=side*(5.4-.17*i+(.24 if side<0 else 0))
            Y=3.24+i*1.49
            Z=-4.85+.064*i
            w=1-.085*i
            m.sweep([(X,Y-.45,Z-(.18 if side<0 and i==5 else 0)),(X+side*2.35*w,Y,Z+.48),
                     (X+side*2.49*w,Y+2.35*w,Z+1.79*w)],
                    np.array([.46,.63,.61,.45,.34,.23,.14,.062])*w,IVORY,.54)
            # Pores are set low on the inner front rim of each spire.
            m.sweep([(X-.33*side*w,Y-.28,Z-.47*w+(.18 if side>0 and i==0 else 0)),(X-.48*side*w,Y+.14,Z-1.17*w),
                     (X-.37*side*w,Y+.75,Z-.56*w)],
                    np.array([.16,.22,.24,.21,.14])*w,TOXIN,.73,8)
        m.commit()
    m=Tissue(a,'body')
    for s in (-1,1):
        for j in range(4):
            z=-1.38+1.56*j
            # Broad root buttresses half buried in the refinery slab.
            m.sweep([(s*3.35,1.7,z),(s*5.7,2.4,z-.67),(s*(6.38+.23*(j%2)),-.5,z-1.64)],
                    [.48,.6,.54,.48,.38,.31,.24,.18,.1],HIDE,1.45)
            for k in range(2):
                x=s*(4.53+k*.59)
                m.sweep([(x-.08*s,-.18,z+.28),(x+s*.1,1.17,z-.12),(x,1.81-k*.38,z-.33)],
                        [.19,.33,.39,.39,.29,.16],FLESH,.93,8)
    m.commit()

def synapse(a):
    m=Tissue(a,a.meshes[0].name)
    # Quills are borne by the moving central column, never by its feeder roots.
    for i,(y,z,w) in enumerate([(3.1,.75,2.4),(5.4,1.0,2.14),(7.7,.67,1.88),
                                 (10,.43,1.41),(12.3,.19,1.13),(14.6,-.33,.81),(16.65,-1.2,.43)]):
        bone='bone%02d'%(1+int(i*.82))
        for s in (-1,1):
            reach=2.7+.51*sin(i*.8)
            x=w*.72
            m.sweep([(x*s,y-.88,z),((x+reach+.8)*s,y+.09,z+.79),
                     ((x+reach)*s,y+3.09,z+1.49)],
                     [.36,.49,.59,.56,.47,.39,.29,.21,.13,.06],STEEL,.6,10,bone)
            # A polished tine grows through the inner curvature, with its
            # first two rings embedded in the swept spine (same skin weights).
            def center(t):
                return np.array([s*(x+(2*t-t*t)*reach+1.6*t*(1-t)),
                    y-.88*(1-t)**2+.18*t*(1-t)+3.09*t*t,z+1.58*t*(1-t)+1.49*t*t])
            m.sweep([center(.61),center(.82)+np.array([.04*s,0,0]),
                     center(1)+np.array([-.10*s,.17,.04])],
                     [.15,.18,.148,.098,.048],FANG,.8,8,bone)
            m.sweep([(s*x,y-.15,z),(s*(x+1.8),y+.09,z-.09),(s*(x+1.5),y+1.01,z+.61)],
                     [.16,.23,.3,.28,.22,.12],VESSEL,.91,9,bone)
    m.commit()

def tyrant(a,warp):
    # Both UI variants share the same armour plates, but have their own
    # skeletons, units and root transforms. Match them by homologous vertices.
    body=Tissue(a,'basebody',warp)
    head=Tissue(a,'basehead',warp)
    for s in (-1,1):
        def pt(x,y,z):return (-.118+s*x,y,z)
        for i in range(3):
            y=4.37+i*.15
            z=-.05-.46*i
            body.sweep([pt(.84,y,z),pt(1.48,y+.08,z-.19),pt(1.54,y+.54,z-.62)],
                       [.082,.147,.162,.13,.085,.047,.021],ARMOUR,1.39)
            body.sweep([pt(1.29,y+.15,z-.25),pt(1.51,y+.4,z-.55),pt(1.58,y+.58,z-.67)],
                       [.036,.073,.047,.021],BONE,.72,8)
        # Horn lips around the dorsal vents preserve their open tops.
        for j,z in enumerate([.118,-.536]):
            for k in range(3):
                y=5.38+.16*k
                x=.94+.059*k
                body.sweep([pt(x-.075,y-.115,z+.015),pt(x+.29,y+.07,z+.036),pt(x+.27,y+.28,z-.149)],
                           [.036,.079,.084,.063,.029],ARMOUR,.82,8)
        # Recurved jaw hooks and layered cheek armour on the moving skull.
        head.sweep([pt(.16,4.11,.90),pt(.415,3.68,1.19),pt(.22,3.49,1.27)],
                   [.063,.082,.075,.061,.043,.027,.014],BONE,.64,10,'headbone07')
        for k in range(3):
            y=4.05+.085*k
            head.sweep([pt(.15,y,.87),pt(.29,y+.025,.6),pt(.40,y+.28,.19-.065*k)],
                       [.056,.09,.092,.075,.045,.02],ARMOUR,.70,8,'headbone07')
        for i in range(3):
            # Layered shield flanges over the thorax. Narrow hard edges
            # leave the shoulder hinges and their weapon tracks clear.
            y=4.4+i*.18
            body.sweep([pt(.48,y,-.55),pt(.91,y+.39,-1.27),pt(1.09,y+.48,-2.14+.15*i)],
                       [.143,.249,.264,.217,.177,.125,.082,.04],ARMOUR,.50,12)
        for j in range(3):
            z=.11+j*.105
            y=4.25+.08*j
            head.sweep([pt(.168,y,z),pt(.43,y+.22,z-.12),pt(.40,y+.51-.04*j,z-.54+.03*j)],
                       [.051,.083,.073,.054,.03,.016],ARMOUR,1.3,9,'headbone05')
    for j in range(4):
        y=4.80-j*.26
        body.sweep([(-.118,y,-1.16),(-.118,y+.49,-1.78),(-.118,y+.57,-2.45)],
                   [.087,.153,.127,.1,.077,.045,.021],ARMOUR,.65,9)
    body.commit()
    head.commit()

def label(src,key):
    return header+b''.join(chunk(tag,ver,raw,key if tag=='FOLDRSGM' else ident)
                       for tag,ident,ver,raw,_ in parts(src,len(header)))

def colony_surface(raw):
    """Keep the original charts and split only visibly curved scenery edges."""
    model=whm.read(raw)
    # Scenery uses world metres. Do not skin new midpoints whose departure
    # from the original chord would be at most one centimetre.
    model.meshes=[whm._subdivide(m,min_curve=.01) for m in model.meshes]
    return whm.write(model)

def build(data):
    files=data/org.MODELS
    tower='capillarytower'
    for ext in ('.whe','.lua'):
        (files/('k5synapse'+ext)).write_bytes((org.ART/org.MODELS/(tower+ext)).read_bytes())
    # Always derive from the source rather than resubdividing on incremental builds.
    for stem,alias in terrain15.MODELS.items():
        raw=label((org.ART/org.MODELS/(stem+'.whm')).read_bytes(),alias)
        improved=colony_surface(raw)
        (files/(alias+'.whm')).write_bytes(improved)
    for name,payload,func in [
         ('k5nursery',org._scaled_model((org.ART/org.MODELS/'elitehive.whm').read_bytes()),nest),
         ('k5synapse',label((org.ART/org.MODELS/(tower+'.whm')).read_bytes(),'k5synapse'),synapse)]:
        refined=whm.read(whm.remesh(payload))
        func(refined)
        (files/(name+'.whm')).write_bytes(whm.write(refined))
    heroes=[data/p for p in whm.MODELS]
    items=[whm.read(p.read_bytes()) for p in heroes]
    def points(obj):
        return next(x.positions[:886] for x in obj.meshes if x.name=='basebody')
    ref=points(items[0])
    for path,a in zip(heroes,items):
        if whm._totals(a)[1]>27500:continue
        X=np.c_[ref,np.ones(len(ref))]
        warp=np.linalg.lstsq(X,points(a),rcond=None)[0]
        assert np.max(np.abs(X@warp-points(a)))<.0001
        tyrant(a,warp)
        path.write_bytes(whm.write(a))
    check(data)

def check(data):
    info=[]
    for stem,alias in list(terrain15.MODELS.items())+[('elitehive','k5nursery'),('capillarytower','k5synapse')]:
        src=org.ART/org.MODELS/stem
        dst=data/org.MODELS/alias
        for ext in ('.whe','.lua'):assert src.with_suffix(ext).read_bytes()==dst.with_suffix(ext).read_bytes()
        original=src.with_suffix('.whm').read_bytes()
        if alias=='k5nursery':original=org._scaled_model(original)
        before=whm.read(original)
        out=dst.with_suffix('.whm').read_bytes()
        if b'k5_pulse_' in out:
            # Reproduce the exact pre-pulse mesh for the original rigid
            # colony checks. Additional joints are tested by qa_pulse192.
            import living191, pulse192
            from inputs19 import mod_inputs
            assert alias=='k5c_'+stem and stem in living191.BUILDINGS
            ref,=[(base,donor) for rel,base,donor in living191.variants(mod_inputs(),stem)
                  if rel==dst.with_suffix('.whm').relative_to(data)]
            fixed,_=living191.graft(stem,*ref)
            assert pulse192.animate(stem,fixed)==out
            out=fixed
        a=whm.read(out)
        assert before.bones==a.bones and whm.write(a)==out
        def anim(b):return [(n,d) for t,n,r,d,p in org.walk(b) if t in ('FOLDANIM','DATAMARK','DATASKEL')]
        assert anim(original)==anim(out)
        assert len(a.meshes)==len(before.meshes)
        for old,m in zip(before.meshes,a.meshes):
            assert (m.name,m.parent,m.palette)==(old.name,old.parent,old.palette)
            assert m.faces.max()<len(m.positions) and m.faces.size<=65535
            if m.palette:
                assert np.allclose(m.weights.sum(axis=1),1,atol=.0002)
                assert set(m.indices.ravel())-set(dict(m.palette).values())<={255}
            assert np.isfinite(m.positions).all() and np.isfinite(m.uv).all()
            assert np.allclose(np.linalg.norm(m.normals,axis=1),1,atol=.0003)
            assert whm._boundary(old)==whm._boundary(m),m.name
        info.append((alias,whm._totals(before)[1],whm._totals(a)[1]))
    for p in whm.MODELS:
        hero=whm.read((data/p).read_bytes())
        assert whm._totals(hero)[1]>27500
    print('CHITIN PASS - 11 animated colony types, crown, nest, 3 tyrants.',info[-2:])
