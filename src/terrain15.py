"""Heart of the Hive — colony on the ruined ice refinery.

All buildings below are animated environmental scenery. Gameplay owns the two
real synapse nodes and the queen. Use anchors(h) for FX, where h is the final
257 x 257 byte heightfield; positions are in world metres and yaw is radians.
"""
from pathlib import Path
import math
import os
import random

import numpy as np
from world3d import chunk, parts, header, walk, vals, integer, pack
from surface9 import sat, mix, repeat, noise

ART=Path('art/ebps/races/tyranids/structures')
# Highest point of the original WHM bounding volume above each pivot.
HEIGHT={'capillarytower':19.98,'elitehive':9.29,'heavyhive':6.43,'hq':12.07,
        'magmavent':12.12,'reclamationpool':4.66,'relichive':7.93,
        'sporechimney':7.02,'stealerhive':3.72,'troophive':4.78,'warriorhive':4.82}
MODELS={key:'k5c_'+key for key in HEIGHT}
# Additional reserved land, mirrored around the crossroads. Width is 8 m per
# cell. The two sides can differ above ground while keeping identical lanes.
HALF=[
    (8,32,8,8,'exhale'),(32,8,8,8,'exhale'),(80,56,8,8,'clutch'),
    (24,72,16,16,'pool'),(80,16,24,16,'hatchery'),
    (64,16,8,8,'grow'),(8,64,16,8,'grow'),
    (64,-64,16,24,'foundry'),(32,-80,8,16,'cave'),
    (48,-48,8,8,'screen'),(104,-16,16,32,'spire'),(8,96,16,16,'warren')]
LOTS=HALF+[(-x-w,-z-h,w,h,k) for x,z,w,h,k in HALF]

# A different ecological role for each cluster. The saline return channel
# feeds the nursery from the north, hot fermentation vents flank the wrecked
# vehicle line, and the spore beds spread downwind into the ruined pipe racks.
# role / + side / - side / X / Z / yaw. Each role is unique per side.
COLONY=[
    ('court_brood','heavyhive','elitehive',81,48,2.88),
    ('court_crown','relichive','heavyhive',49,80,4.59),
    ('inner_left','troophive','warriorhive',20,44,.04),
    ('inner_right','warriorhive','troophive',44,20,1.56),
    ('western_furnace','capillarytower','capillarytower',73,-32,2.96),
    ('ambush_left','stealerhive','troophive',12,36,1.55),
    ('ambush_right','troophive','stealerhive',36,12,3.10),
    ('rear_clutch','troophive','warriorhive',84,60,3.15),
    ('brood_cistern','reclamationpool','reclamationpool',32,80,.11),
    ('outer_hive','hq','hq',94,24,0),
    ('east_chimney','sporechimney','troophive',68,20,1.57),
    ('north_chimney','warriorhive','sporechimney',12,68,.01),
    ('north_clutch','troophive','warriorhive',20,68,1.58),
    ('furnace_sink','reclamationpool','heavyhive',71,-56,-.1),
    ('furnace_throat','magmavent','sporechimney',68,-45,1.57),
    ('furnace_stack','sporechimney','magmavent',76,-45,3.14),
    ('convoy_feeder','stealerhive','troophive',36,-76,1.53),
    ('convoy_vent','magmavent','warriorhive',36,-68,-1.56),
    ('relay_clutch','troophive','stealerhive',52,-44,-1.52),
    ('east_spire','capillarytower','capillarytower',113,0,3.12),
    ('east_bed','warriorhive','stealerhive',111,11,1.57),
    ('east_vent','magmavent','sporechimney',115,-11,1.55),
    ('outfall_nest','elitehive','relichive',16,104,-1.45)]
def structures(sign=1):
    if sign not in (1,-1):raise ValueError('sign must be 1 or -1')
    return [(role,pos if sign==1 else neg,sign*x,sign*z,
             (a if sign==1 else a+math.pi)%(2*math.pi))
            for role,pos,neg,x,z,a in COLONY]

def anchors(h):
    return [dict(role=role,side=side,model=model,name=MODELS[model],x=x,z=z,
                 y=float(h[128+round(z/2),128+round(x/2)])*.25,
                 height=HEIGHT[model],yaw=angle)
            for side in (1,-1) for role,model,x,z,angle in structures(side)]

def models(data):
    """Private aliases keep the colony separate from all player buildings."""
    src=Path(os.environ['APPDATA'])/'Relic Entertainment/Dawn of War/Mods/Tyranids_Art/Tyranids_Art/Data'/ART
    dest=data/ART
    dest.mkdir(parents=True,exist_ok=True)
    for model,name in MODELS.items():
        raw=(src/(model+'.whm')).read_bytes()
        if not raw.startswith(header):raise ValueError(model)
        body=list(parts(raw,len(header)))
        assert sum(t=='FOLDRSGM' for t,*_ in body)==1
        # Rename only the group. Skeletons, named submeshes, authored
        # materials, state machines and the construction animations survive.
        (dest/(name+'.whm')).write_bytes(header+b''.join(
            chunk(tag,r,b,name if tag=='FOLDRSGM' else nm) for tag,nm,r,b,p in body))
        for ext in ('.whe','.lua'):
            (dest/(name+ext)).write_bytes((src/(model+ext)).read_bytes())

def scenery(add,marks):
    """Plant local animated WHE/WHM models, then trace egg rows and remnants
    of the industrial site. All solid props are on explicitly reserved land.
    Visible defensive pockets are on the *open* side of the walls.
    """
    C='imperial/corruption/corruption_'
    D='urban/dressing/dressing_'
    F='ambient_fx/'
    P='urban/pipes/pipes_'
    A=math.pi/2
    poses=[]
    for side in (1,-1):
        for role,model,x,z,yaw in structures(side):
            add('k5/'+MODELS[model],x,z,yaw)
            poses.append((x,z))
    for k,(l,b,w,h,role) in enumerate(LOTS):
        x,z=l+w/2,b+h/2
        side=1 if k<len(HALF) else -1
        rng=random.Random(15048+k*229)
        def put(name,u,v,a=0):
            assert abs(u)<w/2 and abs(v)<h/2,(role,u,v)
            add(name,x+side*u,z+side*v,a+(math.pi if side<0 else 0))
        def pod(u,v):
            put(C+'bubble_double_01',u,v,rng.uniform(0,6))
            for step in (0,1,2):
                r=.67+.44*step
                a=rng.uniform(0,6)
                px=u+math.cos(a)*r;pz=v+math.sin(a)*r
                if abs(px)<w/2-.2 and abs(pz)<h/2-.2:
                    put(C+'bubble_single_01',px,pz,a)
        def barrier(u,v,angle=0):
            put('urban/cover/cover_sandbags_01',u,v,angle)
            put(D+'woodcrate_01',u+.7,v+1.2,.25)
            put(D+'oildrum_down',u-1,v+1.35,-.65)
        # Each biological group sits on a vein mat. Never put a damageable
        # building, attack order, income flag or repair target here.
        marks.append((x,z,1,max(w,h)*2.12/512))
        if role=='hatchery':
            pod(-8,-5.7);pod(3,-6.2);pod(8,5.7)
            put(C+'tentacle_02',-9.4,3.8,-1)
            put(D+'powerpoles_down',-2,7)
            put(F+'steam_01',-6.1,-3.3)
            for u in (-8,-4,1,6,9):
                put(D+'oildrum_down',u,-7,.13*u)
        elif role=='foundry':
            # A row of cooling towers collapsed over the now living sludge
            # bed. The replacement organism vents beside the severed pipe.
            put(P+'building_01',5,-9,-A)
            put(P+'03m_01',5,-7,A)
            put(P+'support_01',5,-4)
            put(F+'steam_01',5,-3)
            put(D+'guard_debris_01',-4,-10,.24)
            put(C+'tentacle_04',-5.8,-6.7,-.31)
            put(F+'red_light_01',.3,1.3)
            pod(0,2);pod(-6,1.8);pod(.6,9.4)
        elif role=='spire':
            # The original pressure columns are now split by one tall tower.
            put(C+'bubblefield_01',-3,-9.6,.02)
            put(D+'powerpoles_01',-5,4,.65)
            put(C+'tentacle_04',-5.2,-4,.56)
            put(F+'wind_light_01',-4.1,4.2)
            pod(4,6);pod(-5,-12);pod(4.6,13)
            for r in (-8,3,11):
                put('paradise/volcanic_rock_small01',6.3,r,r*.44)
        elif role=='pool':
            put(P+'building_01',4.6,5.5,-A)
            put(P+'03m_01',4.6,4.6,-A)
            put(P+'support_01',4.6,1.6)
            put(F+'steam_01',4.5,1.2)
            put(D+'ruble_02',-4,5,A)
            put(C+'tentacle_02',-5.7,3.8,-1.2)
            put(C+'bubble_triple_01',1.9,-4.5,.4)
            pod(-5.4,-5.3);pod(5.2,-4.7)
        elif role=='warren':
            put(D+'powerpoles_down',3,6,.22)
            put(C+'tentacle_02',-5,3.3,-1.1)
            put(F+'wind_light_01',3.3,-5)
            put(D+'guard_debris_04',2.2,-4,.42)
            put('urban/cover/cover_rebar_01',5.9,5.7)
            pod(-4,-5);pod(5,2)
        elif role=='cave':
            put(D+'guard_debris_01',.7,1,.44)
            put(F+'smoke_01',1.8,.7)
            pod(-2.2,-.55);pod(2,5.9)
        elif role=='screen':
            barrier(-.8,-3.4,.22)
            pod(2.1,2.4)
        elif role=='grow':
            pod(-w*.36,-h*.34);pod(w*.36,h*.34)
            put(C+'bubble_double_01',.6,-2.8,-.4)
        else:
            assert role in ('clutch','exhale')
            pod(2.1,-2.6)
            put(C+'bubble_double_01',-2.2,2.3,.21)
            put(D+'oildrum_down',-2.8,-2.6,.49)
    return poses

# Firing recesses, in metres. The long axis follows the surviving parapet.
BAYS=[(12,26,3,0),(26,12,0,3),(34,65,3,0),(79,10,3,0),
      (94,41,0,3),(39,99,0,3),(48,-33,3,0),(86,-35,0,3),
      (97,-17,0,2),(4,92,3,0),(-42,45,0,3),(25,-58,0,3),(32,-54,3,0)]
BAYS+=[(-x,-z,w,h) for x,z,w,h in BAYS.copy()]

def bay_distance(x,z):
    result=np.full_like(x,1e6)
    for u,v,w,h in BAYS:
        dx=np.maximum(abs(x-u)-w,0)
        dz=np.maximum(abs(z-v)-h,0)
        result=np.minimum(result,dx*dx+dz*dz)
    return np.sqrt(result)

def parapets(add):
    """Keep actual sandbags and torn crates on the reserved ledges. The
    adjoining trenches are walkable strips of light and heavy ground cover."""
    D='urban/dressing/dressing_'
    C='imperial/corruption/corruption_'
    W='urban/cover/cover_'
    for s in (1,-1):
        for i,(u,v,axis) in enumerate(((12,33,0),(33,12,1),(32,73,0),(81,17,0),
                                       (87,44,1),(31,101,1),(52,-41,0),(79,-34,1),
                                       (105,-11,1),(13,97,0),(-49,44,1),(33,-68,1))):
            a=s*math.pi/2 if axis else (0 if s==1 else math.pi)
            for k in (-2.28,0,2.28):
                x=u+(0 if axis else k);z=v+(k if axis else 0)
                add(W+'sandbags_01',x*s,z*s,a+.025*k)
            # The west face has been abandoned longer. Its firing step has
            # been split by clusters of eggs, with stubs of the original line.
            if (i+s)%3==0:
                add(C+'bubble_single_01',u*s,v*s,a)
            else:
                add(D+'oildrum_down',u*s,v*s,a+.63)

def paint(out,x,z,cloud,grain):
    """Grow a dark red branching mat under each building, not a tiled square."""
    for side in (1,-1):
        for k,(role,model,u,v,a) in enumerate(structures(side)):
            # Local cutout prevents allocating a new full map per building.
            cx=round((u-x[0,0])*2);cz=round((v-z[0,0])*2)
            roi=np.s_[cz-53:cz+54,cx-53:cx+54]
            X=x[roi]-u;Z=z[roi]-v;no=cloud[roi]
            r=np.hypot(X,Z)
            q=np.arctan2(Z,X)+a+.065*no
            pulse=np.sin((6+k%3)*q+r*.14+.34*no)
            limit=(13 if model=='hq' else 10)+1.4*no+np.sin(3*q)*1.8+pulse*1.6
            rim=sat((limit-r+3.4)*.36)
            warm=np.array([88,30,57] if 'vent' not in role else [122,38,44],'f')
            strand=np.exp(-np.square(np.sin(9*q+r*.22)*(.46*r+2.3)))
            shell=warm+(no*13+grain[roi]*5)[:,:,None]
            shell=mix(shell,[176,86,75],strand*.88)
            out[roi]=mix(out[roi],shell,rim*.92)
            dx,dz=np.gradient((strand+.16*pulse)*rim)
            out[roi]+=((dx*.42-dz*.79)*71)[:,:,None]
    d=bay_distance(x,z)
    out[:]=mix(out,[63,52,54],sat(4.5-d)*.75)
    out[:]=mix(out,[175,143,108],sat(1-abs(d-4.1))*sat(.72+.24*grain))

def decals(save,x,z,haze,dust):
    """Variation of living skin, digestion spill, and a collapsed trench.
    Radial shapes stay inside a transparent margin under rotation.
    """
    X=x+7*haze;Z=z-7*haze
    r=np.hypot(X,Z);theta=np.arctan2(Z,X)
    for k,name in enumerate(('sinew','bile','spines')):
        n=(7,5,9)[k]
        q=theta+.19*np.sin(r*.033+k)+.048*np.cos(r*.063+theta*5)+.028*haze
        islands=127+19*np.cos(n*q)+25*np.sin(3*q+k)+13*haze
        reach=sat((islands-r+24)*.022)
        fibre=np.exp(-np.square(np.sin(n*q+k)*(.72+.068*r)))
        branch=np.exp(-np.square(np.sin((n*2+1)*q+.057*r+k)*(.9+.032*r)))
        groove=np.cos(r*.42+np.cos(n*q)*3+haze*1.6)
        lobes=sat((r-35)*.019)*sat((islands+38-r)*.017)
        veins=sat(fibre+.6*branch)*lobes*(.81+.22*groove)
        lip=np.exp(-np.square((r-islands)/8))
        tissue=fibre*.5+branch*.16+groove*.035+lip*.45+lobes*.6
        dy,dx=np.gradient(tissue*(1+.05*dust))
        base=np.array(([100,39,66],[74,47,51],[76,37,76])[k],'f')
        tone=base+(haze*15+dust*6)[:,:,None]
        tone=mix(tone,[31,20,36],sat(veins*2.7))
        tone=mix(tone,([210,79,80],[148,167,68],[177,98,133])[k],sat(veins*1.42+lip*.4))
        tone=mix(tone,[239,180,118],sat((veins+lip*.3-.7)*3))
        tone+=((dy*.51-dx*.79)*188)[:,:,None]
        save(name,tone,sat(.87*reach+veins*1.5+lip*.5)*sat((245-r)*.029))
    # Ribbed dugout with a light soil rim. Drawn with its major axis along
    # local X, it follows the actual cover strip for either orientation.
    d=np.hypot(np.maximum(abs(X)-78,0),Z*1.12)
    alpha=sat((136-d+8*haze)*.029)*sat((242-np.hypot(x,z))*.045)
    rim=np.exp(-((d-96)/16)**2)
    pit=sat((85-d)*.054)
    duck=(abs(x)<142)&(abs(z)<42)
    planks=sat((repeat(x,27)-1.9)*.58)
    col=np.array([76,57,58],'f')+(haze*25+dust*16)[:,:,None]
    col=mix(col,[26,20,31],pit*.74)
    col=mix(col,[114,85,75],duck*planks*sat(.8+haze*.36))
    col=mix(col,[186,146,101],rim*sat(.76+dust*.25))
    save('dugout',col,alpha*.85)

def layers():
    # 9 is the perforated remnant of the loading platform. 10–13 are the
    # three feeder skins and the cover strip authored above.
    out=[]
    for side in (1,-1):
        for role,model,u,v,a in structures(side):
            index=11 if model in ('reclamationpool','magmavent') else (
                  12 if model in ('elitehive','relichive','sporechimney','capillarytower') else 10)
            scale=41 if model=='hq' else 35 if HEIGHT[model]>6 else 28
            out.append((u,v,index,scale/512,a+.64))
    for u,v,w,h in BAYS:
        out.append((u,v,13,16/512,math.pi/2 if h else 0))
    return out


def verify(data,fields,rows,names,starts,points):
    """Validate the exported entities, their blueprint type and routes under
    siege. The occupancy disks below include turning room for large vehicles."""
    from battle_gear12 import _read,_table,_string,TYPE
    for model,alias in MODELS.items():
        raw=(data/'attrib/ebps/environment/k5'/(alias+'.rgd')).read_bytes()
        assert ('races/tyranids/structures/'+alias).encode() in raw
        ext={_string(_table(b)[TYPE]).split('\\')[-1] for kind,b in _table(_read(raw)).values()}
        assert ext=={'type_ext.lua','sim_entity_ext.lua','entity_blueprint_ext.lua'},(model,ext)
        for suffix in ('.whe','.whm','.lua'):
            assert (data/ART/(alias+suffix)).stat().st_size>0
    h=np.frombuffer(fields['DATAHMAP'],dtype='u1',offset=8).reshape((257,257))
    expected={(q['x'],q['y'],q['z'],q['name']) for q in anchors(h)}
    actual=[]
    for tag,n,r,b,p in rows:
        if tag!='DATAENTI':continue
        uid,ref=vals(b,0,'II')
        path=names[ref].replace('\\','/')
        if '/environment/k5/k5c_' not in path:continue
        x,y,z=vals(b,44,'3f')
        if max(abs(x),abs(z))<128:actual.append((x,y,z,Path(path).stem))
    assert set(actual)==expected and len(actual)==len(expected)==46
    cover=np.frombuffer(fields['DATATTYP'],dtype='u1',offset=20+129**2).reshape((129,129))
    for u,v,dx,dz in BAYS:
        assert cover[64+v//2,64+u//2]==2,(u,v)
    for decal in ('rim','sinew','bile','spines','dugout'):
        tex='art/decals/k5/cradle_'+decal
        assert tex.encode() in fields['DATASMAP']
        assert (data/(tex+'.tga')).stat().st_size==18+512*512*4
    z,x=np.mgrid[-64:64,-64:64]*2+1
    clearance=np.frombuffer(fields['DATAPRMP'],dtype='u1',offset=20).reshape(128,128)
    def cell(pos):
        u,v=pos
        return 64+int(v//2),64+int(u//2)
    for side in (-1,1):
        for size in (10,12,14):
            closed=clearance<7
            for u,v,r in ((56,56,size+6),(56,-8,10),(-8,56,10)):
                closed[(x-u*side)**2+(z-v*side)**2<r*r]=True
            todo=[cell((-96*side,-96*side))]
            seen=set()
            while todo:
                j,k=todo.pop()
                if min(j,k)<0 or max(j,k)>=128 or (j,k) in seen or closed[j,k]:continue
                seen.add((j,k))
                todo.extend([(j+1,k),(j-1,k),(j,k+1),(j,k-1)])
            assert len(seen)==np.count_nonzero(~closed),(side,size)
            assert all(cell(pos) in seen for pos in starts+points)
    print('COLONY PASS - 46 noncombat structures, 11 visual models, 26 firesteps, 6 siege layouts.')
