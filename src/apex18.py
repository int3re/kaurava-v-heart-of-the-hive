"""Moloch Tyrant sculpt and four optional armour layers on the existing skeleton."""
from pathlib import Path
from dataclasses import replace
import numpy as np
import remesh15 as whm
import pose15
from world3d import chunk, parts, header, integer, pack, string, modelbounds
from living15 import Tissue

# Local regions of the installed body and weapon diffuse atlases (512 units).
BONE = (132,418,101,439,4)
TIP = (50,155,48,140,4)
CARAPACE = (390,453,411,436,7)
ARMOR = (293,95,355,67,6)
MEAT = (349,222,381,215,5)
TOOTH = (287,450,318,456,3)
HOOK = (314,455,349,457,3)
EYE = (228.5,358.4,231.3,357.7,.45)
HOSTS = {"basebody":4022, "basehead":1875, "sthl":719, "sthr":721, "stll":721, "stlr":721}
LAYERS = ("k5rage","k5plate","k5leap","k5gland")


def warp(body, model):
    head=next(m for m in model.meshes if m.name=="basebody")
    points=np.c_[body[:886],np.ones(886)]
    matrix=np.linalg.lstsq(points,head.positions[:886],rcond=None)[0]
    if np.max(abs(points @ matrix - head.positions[:886]))>.0001 or np.linalg.det(matrix[:3])<.10:
        raise ValueError("Unexpected Tyrant bind space")
    return matrix


def skull(model,space):
    head=Tissue(model,"basehead",space)
    # The old jaw's strip sampled the red skin between the upper plates.
    # Follow the existing 7-ring UV gradient into the worn ivory chart.
    uv=head.m.uv
    for first in (1095,1485):
        span=uv[first:first+72]
        assert np.allclose(span[[0,-1]]*512,[(240,18),(416,11)])
        t=(span[:,0]*512-240)/176
        edge=span[:,1]*512-(18-7*t)
        span[:,0]=(174-78*t)/512
        span[:,1]=(392+46*t+edge)/512
    for side in (-1,1):
        def q(x,y,z):
            return (-.118+side*x,y,z)
        def ridge(a,b,c,r,chart,bone="headbone07",aspect=.7,n=7):
            head.sweep([q(*a),q(*b),q(*c)],r,chart,aspect,n,bone)
        # A low orbital ridge with a narrow inset and a second sensory lobe.
        ridge((.087,4.2,1.087),(.27,4.3,1.04),(.404,4.43,.57),
              [.051,.079,.084,.073,.038],CARAPACE,aspect=1.05)
        ridge((.091,4.161,1.069),(.205,4.182,1.12),(.305,4.254,.96),
              [.025,.036,.034,.018],EYE,aspect=.67)
        ridge((.188,4.171,1.096),(.222,4.205,1.112),(.216,4.242,1.087),
              [.012,.014,.006],ARMOR,n=5)
        for i in range(3):
            y=4.07+.079*i
            ridge((.223,y,.90),(.392,y+.04,.825),(.514,y+.164,.46),
                  [.058,.078,.073,.047,.021],CARAPACE,aspect=.69)
        # Serrated cheek hooks, each with a separate dark root and enamel tip.
        ridge((.228,4.055,.938),(.398,3.98,1.036),(.465,3.793,1.186),
              [.072,.094,.084,.065,.044,.023],ARMOR,aspect=.92)
        ridge((.405,3.91,1.107),(.519,3.677,1.244),(.342,3.522,1.381),
              [.047,.063,.050,.030,.016],BONE,aspect=.76)
        # Lower jaw follows the mandible joint. Upper teeth remain on the skull.
        ridge((.146,3.555,.828),(.298,3.481,1.106),(.209,3.777,1.207),
              [.052,.074,.065,.042,.016],BONE,"headbone00")
        for i in range(3):
            x=.051+i*.044
            z=1.10-.045*i
            ridge((x,4.055,z),(x+.013,3.987,z+.036),(x+.004,3.912-.014*i,z+.032),
                  [.024,.020,.012],TIP,n=6)
        # The cranial blade's side rails move with the crest, not the mouth.
        ridge((.046,4.297,1.167),(.21,4.55,1.193),(.035,5.318,1.412),
              [.034,.056,.055,.048,.036,.019],CARAPACE,"headbone05")
    head.commit()


def mantle(model,space):
    body=Tissue(model,"basebody",space)
    for sign in (-1,1):
        def q(x,y,z):
            return (-.118+sign*x,y,z)
        def arch(a,b,c,r,chart,aspect,n=7):
            body.sweep([q(*a),q(*b),q(*c)],r,chart,aspect,n,"bodybone01")
        # Overlapping fan above the shoulder. Keep clear of the moving spiracles.
        for j in range(4):
            y=4.57+j*.117
            z=.183-.053*j
            arch((.043,y+.27,z),(.53,y+.23,z+.063),(.881,y-.089,z-.116),
                 [.068,.115,.129,.124,.097,.067,.034],CARAPACE,1.04)
            arch((.251,y+.258,z+.061),(.511,y+.212,z+.167),(.807,y-.006,z+.016),
                 [.019,.029,.026,.02,.012],MEAT,.66,6)
        # Lateral guards curl around the shoulder pivots.
        arch((.71,4.48,.018),(1.226,4.601,.333),(1.59,5.253,.038),
             [.122,.179,.19,.16,.135,.078,.043],ARMOR,.71,9)
        arch((1.328,4.855,.128),(1.50,5.019,.096),(1.59,5.276,.03),
             [.076,.092,.062,.032],BONE,.84)
        # Red tendons below the curved breastplates. Ends dive into the torso.
        for i,(y,z) in enumerate(((3.014,.365),(3.212,.476),(3.406,.548))):
            arch((.019,y-.02,z-.044),(.264,y+.024,z+.157),(.49+.049*i,y+.268,z-.191),
                 [.046,.072,.077,.064,.036],CARAPACE,.73)
            arch((.039,y-.064,z-.04),(.272,y-.038,z+.114),(.446,y+.168,z-.123),
                 [.026,.042,.041,.018],MEAT,.84,6)
    body.commit()


def talons(model,space):
    # Each weapon has its own visibility track and bone numbering. Keep
    # serrations on the cutting blade even when the shoulder rotates.
    for name in ("sthl","sthr","stll","stlr"):
        claw=Tissue(model,name,space)
        _,bone=max((np.ptp(claw.m.positions[claw.m.indices[:,0]==idx],axis=0)[1],b)
                   for b,idx in claw.m.palette)
        x={"sthl":-1.15146,"sthr":.88394,"stll":-1.05922,"stlr":.78204}[name]
        side=1 if x>0 else -1
        dy=0 if name[2]=="h" else -.87403
        def tooth(a,b,c,r,chart,n=6):
            claw.sweep([(x+side*u,y+dy,z) for u,y,z in (a,b,c)],r,chart,.68,n,bone)
        for j,(y,z) in enumerate(((2.18,1.13),(2.49,1.154),(2.81,1.17),
                                  (3.15,1.179),(3.51,1.195),(3.89,1.22),(4.31,1.232))):
            reach=.145+.016*j
            tooth((.01,y,z),(.071,y+.016,z+reach),(.08,y-.223,z+.88*reach),
                  [.034,.052,.026],TOOTH)
        tooth((.04,4.205,1.114),(.214,4.438,1.36),(.146,4.862,1.48),
              [.054,.091,.092,.068,.035],HOOK,7)
        claw.commit()


def sculpt(model,space):
    for m in model.meshes:
        if m.name in HOSTS and len(m.positions)!=HOSTS[m.name]:
            raise ValueError("Run apex18 once, immediately after living15")
    skull(model,space)
    mantle(model,space)
    talons(model,space)


def organs(model,space):
    """Four separately switchable membranes. All use the body palette."""
    for name in LAYERS:
        crest=name=="k5rage"
        host=Tissue(model,"basehead" if crest else "basebody",space)
        bone="headbone05" if crest else "bodybone01"
        host.n=0
        for side in (-1,1):
            def shell(a,b,c,r,chart=CARAPACE,width=.9):
                host.sweep([(-.118+side*x,y,z) for x,y,z in (a,b,c)],r,chart,width,8,bone)
            if crest:
                # Two fluted half-crowns ride the moving skull, not the thorax.
                for j in range(3):
                    x=.46+.105*j
                    y=4.25+.085*j
                    shell((.15,y,.84),(.62,y+.17,.94),(x,y+.64,.57),
                          [.06,.12,.104,.082,.046],ARMOR,1.08)
                    shell((.414,y+.283,.841),(x+.062,y+.593,.69),(x-.092,y+.83,.512),
                          [.048,.059,.041,.018],BONE)
            elif name=="k5plate":
                # Jointed shoulder shells overlap the original shoulder hinges.
                for i in range(3):
                    x=.87+i*.09
                    y=4.19+i*.18
                    shell((x-.29,y+.13,.116),(x+.43,y+.37,.457),(x+.642,y-.178,.232),
                          [.11,.189,.218,.204,.156,.123,.064],ARMOR,1.32)
                    shell((x-.08,y+.28,.379),(x+.35,y+.396,.601),(x+.596,y-.11,.309),
                          [.03,.042,.041,.027],BONE,.7)
            elif name=="k5leap":
                # Swept dorsal vanes, behind the arms and below the wing joints.
                for j in range(3):
                    x=1.53-.29*j
                    y=5.81+.24*j
                    a,b,c=np.array([(.72,4.52,-.65),(.98+.23*j,5.12,-1.23),(x,y,-1.79)])
                    shell(a,b,c,
                          [.118,.182,.194,.153,.102,.069,.037],MEAT,1.26)
                    # Root the tip on the sixth ring even on the recurved inner vane.
                    root=(a+6*b+9*c)/16
                    shell(root,(x,y-.042,-1.71),(x+.152,y+.23,-2.14),
                          [.072,.098,.081,.05,.024],CARAPACE)
            else:
                for j in range(3):
                    x=.69+.125*j
                    y=3.47+.173*j
                    shell((x-.186,y-.116,.33),(x+.07,y+.127,.777),(x+.028,y+.38,.222),
                          [.072,.136,.17,.174,.149,.106,.045],(307,410,323,406,3),1.18)
                    shell((x-.081,y-.026,.55),(x+.15,y+.093,.827),(x+.039,y+.271,.478),
                          [.028,.039,.037,.023],ARMOR)
        xyz,normals,uv,indices,weights,faces=(np.vstack(items) for items in zip(*host.pieces))
        idx=dict(host.m.palette)[bone]
        prefix=pack("IBIII",0,1,len(faces),0,1)+string(bone)+integer(idx)
        mesh=replace(host.m,name=name,parent=-1,positions=xyz,normals=normals,uv=uv,indices=indices,
                     weights=weights,materials=[whm.Material(host.m.materials[0].name,faces)],
                     palette=((bone,idx),),_prefix=prefix)
        yield mesh


def tracks(b,active):
    # Keep every position/rotation byte, including the optional camera tail.
    p=12
    for _ in range(whm._u32(b,8)):
        _,p=whm._text(b,p)
        p+=4+16*whm._u32(b,p)
        p+=5+20*whm._u32(b,p)
    if whm._u32(b,p)!=28:
        raise ValueError("Unexpected Tyrant mesh track count")
    out=bytearray(b)
    out[p:p+4]=integer(28+len(LAYERS))
    p+=4
    for _ in range(28):
        key,p=whm._text(b,p)
        count=whm._u32(b,p+12)
        if active and key=="adrenal":
            assert count==1 and b[p+16:p+24]==pack("ff",0,1)
            out[p+20:p+24]=bytes(4)
        p+=16+8*count
    more=b"".join(string(name)+pack("4I2f",2,0,0,1,0,float(active==name)) for name in LAYERS)
    return bytes(out[:p])+more+b[p:]


def extend(blob,layers):
    def animation(source,active=None):
        return b"".join(chunk(k,v,tracks(b,active) if k=="DATADATA" else b,
                              "vis_"+active if active else n) for k,n,v,b,_ in parts(source))
    def group(source):
        out=[]
        for k,n,v,b,_ in parts(source):
            if k=="DATADATA":
                assert b[:4]==integer(28)
                for m in layers:
                    vertices=chunk("DATADATA",2,whm._encode(m,b""))
                    out.append(chunk("FOLDMSLC",1,vertices+modelbounds(m.positions)[2],m.name))
                b=integer(28+len(layers))+b[4:]+b"".join(string(m.name)+pack("Ii",0,-1) for m in layers)
            elif k=="DATABVOL":
                xyz=np.vstack([m.positions for m in layers])
                b=whm._expanded(b,xyz.min(0),xyz.max(0))
            out.append(chunk(k,v,b,n))
        return b"".join(out)
    top=[]
    for tag,label,ver,payload,_ in parts(blob,24):
        if tag=="FOLDRSGM":
            body=[]
            extra=[]
            for k,n,v,b,_ in parts(payload):
                if k=="FOLDMSGR":
                    b=group(b)
                elif k=="FOLDANIM":
                    if n==b"vis_adrenal\0":
                        extra=[chunk(k,v,animation(b,name),"vis_"+name) for name in LAYERS]
                    b=animation(b)
                body.append(chunk(k,v,b,n))
            assert len(extra)==4
            payload=b"".join(body+extra)
        top.append(chunk(tag,ver,payload,label))
    return header+b"".join(top)


def build(data):
    ready={}
    reference=None
    for rel in whm.MODELS:
        path=Path(data)/rel
        source=path.read_bytes()
        model=whm.read(source)
        if reference is None:
            reference=next(m for m in model.meshes if m.name=="basebody").positions.copy()
        space=warp(reference,model)
        sculpt(model,space)
        out=whm.write(model)
        assert list(whm._rig(source))==list(whm._rig(out))
        if rel!=whm.MODELS[1]:
            out=extend(out,list(organs(model,space)))
            fresh=whm.read(out)
            assert fresh.bones==model.bones and whm.write(fresh)==out
        ready[path]=out
    for path,blob in ready.items():
        path.write_bytes(blob)


def check(data):
    tables=[]
    for rel in whm.MODELS:
        raw=(Path(data)/rel).read_bytes()
        model=whm.read(raw)
        assert whm.write(model)==raw
        by_name={m.name:m for m in model.meshes}
        assert set(HOSTS)<=by_name.keys()
        present=rel!=whm.MODELS[1]
        assert set(LAYERS)&by_name.keys()==(set(LAYERS) if present else set())
        if present:
            for clip in pose15.animations(model):
                _,opacity,_=pose15._tracks(model,clip)
                assert len(opacity)==32
                assert all(opacity[k].tolist()==[[0.,float(clip=="vis_"+k)]] for k in LAYERS)
                if clip in ("vis_"+k for k in LAYERS):
                    shown={k for k,keys in opacity.items() if keys[:,1].max()>0}
                    assert shown=={"basehead","basebody","baselegs",clip[4:]}
            weapons=["vis_sth","vis_dvl"]
            original=set(pose15.visible(model,"idle_1",.15,weapons))
            for mask in range(16):
                chosen={k for i,k in enumerate(LAYERS) if mask&(1<<i)}
                shown=pose15.visible(model,"idle_1",.15,weapons+["vis_"+k for k in sorted(chosen)])
                assert set(shown)==original|chosen
            assert sum(len(by_name[k].faces) for k in LAYERS)<=5000
        tables.append(by_name)
        extra=0
        for name,n in HOSTS.items():
            mesh=by_name[name]
            assert len(mesh.positions)>n and len(mesh.materials)==1
            faces=mesh.faces[np.min(mesh.faces,axis=1)>=n]
            extra+=len(faces)
            assert np.all(mesh.weights[n:,0]==1) and np.all(mesh.indices[n:,1:]==255)
            assert np.allclose(np.linalg.norm(mesh.normals[n:],axis=1),1.,atol=.0002)
            assert 0<mesh.uv[n:].min() and mesh.uv[n:].max()<1
            assert np.isfinite(mesh.positions).all() and mesh.faces.size<65536
            if name.startswith("st"):
                assert len(set(mesh.indices[n:,0]))==1
                assert model.bones[mesh.indices[n,0]].name.startswith(name)
            edges=np.sort(np.vstack([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]]),axis=1)
            assert np.all(np.unique(edges,axis=0,return_counts=True)[1]==2)
        assert 3500<=extra<=6400,extra
        matrix=warp(tables[0]["basebody"].positions,model)
        for name,n in HOSTS.items():
            a=tables[0][name].positions[n:]
            b=by_name[name].positions[n:]
            assert np.max(abs(np.c_[a,np.ones(len(a))]@matrix-b))<.0001
    print("APEX PASS - three compatible Tyrants, six hosts, %d baseline triangles added, 32 loadout tests"%extra)
