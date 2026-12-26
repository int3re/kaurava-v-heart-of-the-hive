"""Original K5 terrains and encounter layouts. Scenery uses a non-combat fern blueprint.
Do not place actual economic entities on top of support or resource markers."""
import math, struct, random, zlib
from pathlib import Path
from world3d import walk,vals,s,parts,string,chunk,integer,pack
import terrain15

seed='scenarios/sp/4p_gurmuns_pass.sgb'  # 4-player DXP3 chunk schema and marker names only
tags=['cistern','terraces','glasshouse','breakwater','masts']
biomes=[
    # ambient, direct light, direction, fog distances, haze, clusters, silhouettes
    ((.37,.32,.46,.99,.73,.60,-.522,-.536,.664,35,111),(94,66,92),47,tuple(terrain15.MODELS.values())),
    ((.31,.43,.475,.88,.744,.64,.415,-.544,.728,38,119),(63,105,107),40,('reclamationpool','magmavent','heavyhive')),
    ((.44,.405,.312,.964,.801,.543,-.66,-.48,-.578,32,109),(147,128,76),48,('sporechimney','troophive','stealerhive')),
    ((.38,.37,.398,1.02,.795,.61,-.535,-.415,.736,38,122),(99,89,87),30,('capillarytower','stealerhive','reclamationpool')),
    ((.356,.404,.521,.878,.668,.53,.74,-.455,.495,39,113),(77,86,109),32,('sporechimney','warriorhive','capillarytower'))]
def fern(source,model):
    b=bytearray(source.read('attrib/ebps/environment/paradise/tropical_fern01.rgd'))
    old=b'environment/paradise/TropicalFern01'
    assert len(b)==796 and b[755:790]==old and vals(b,700,'I')==(88,)
    path=('races/tyranids/structures/'+model).encode()
    off=(51+len(path)+1+3)//4*4
    b[755:792]=path.ljust(off-51,b'\x00')
    b[700:704]=integer(off)
    b[36:40]=integer(len(b)-44)
    b[48:52]=integer(len(b)-52)
    b[44:48]=integer(zlib.crc32(b[52:]))
    return b
def unpackbp(table):
    off=4
    names=[]
    for _ in range(vals(table,0,'I')[0]):
        name,off=s(table,off)
        names.append(name.lower())
    assert off==len(table)
    return names

import numpy as np
import port10
import terrain12
import terrain13
import terrain14
from collections import deque
from functools import lru_cache
# Each coordinate names the centre of one 16 m cell. The remaining areas are open.
# Hills, piers, nurseries and transmitter cells have independent footprints.
plans=[
 [], # The citadel has its own 8 m plots and roads, see terrain14.lots.
 [(1,5),(2,5),(3,5),(4,5),(7,5),(8,5),(9,5),(12,5),(13,5),(6,10),(7,10),(8,10),(2,10),(3,10),(11,10),(12,10),(13,10),(14,10),(5,7),(10,8),(6,2),(9,13)],
 [(5,2),(5,3),(5,4),(5,5),(5,9),(5,10),(5,11),(5,12),(10,3),(10,4),(10,5),(10,6),(10,10),(10,11),(10,12),(10,13),(2,7),(3,8),(12,7),(13,8),(7,4),(8,11)],
 [(6,1),(6,2),(6,3),(6,4),(9,11),(9,12),(9,13),(9,14),(2,6),(3,6),(4,6),(5,6),(10,9),(11,9),(12,9),(13,9),(4,9),(5,9),(10,6),(11,6),(7,7),(8,8)],
 [(3,5),(4,5),(5,6),(6,6),(9,9),(10,9),(11,10),(12,10),(5,2),(10,13),(5,11),(4,12),(11,3),(10,4),(8,3),(7,12),(2,9),(13,6),(1,6),(14,9)]]
starts=[(96,96),(-96,-96),(-96,96),(96,-96)]
homeids=[1024,1001,1116,1136]
# Only point positions in pairs. Markers near the bases are deliberately spread out.
centres=[[(0,0),(0,82),(0,-82)],[(0,0),(-80,0),(80,0)],[(0,0),(-88,-28),(88,28)],[(6,54),(-6,-54),(0,0)],[(0,0),(-55,18),(55,-18)]]
relics=[[(-80,0),(80,0)],[(-7,92),(7,-92)],[(0,-96),(0,96)],[(-100,0),(100,0)],[(0,-90),(0,90)]]
# An open centre in the port leaves a lane for transports.
plans[3][-2:]=[(7,6),(8,9)]
def centre(ix,iz):return 16*ix-120,16*iz-120
def blocked(j):
    if j==0:return terrain14.blocked()
    cells=np.zeros((16,16),bool)
    for x,z in plans[j]:cells[z,x]=True
    if j in (1,2):return terrain13.enlarged(j,cells)
    if j==4:return terrain12.enlarge(cells)
    return port10.enlarge(cells) if j==3 else cells
def near(x,z,j):
    if j==0:return terrain14.gap(x,z)
    d=min(math.hypot(max(0,abs(x-i)-8),max(0,abs(z-k)-8)) for i,k in map(lambda a:centre(*a),plans[j]))
    if j in (1,2):return min(d,terrain13.gap(j,x,z))
    if j==4:return min(d,terrain12.gap(x,z))
    return min(d,port10.gap(x,z)) if j==3 else d
def check_grid(j):
    grid=blocked(j)
    n=len(grid)
    seen=set()
    todo=deque([(1,1)])
    while todo:
        x,z=todo.popleft()
        if (x,z) in seen or not (0<=x<n and 0<=z<n) or grid[z,x]:continue
        seen.add((x,z))
        todo.extend([(x-1,z),(x,z-1),(x+1,z),(x,z+1)])
    assert len(seen)==n*n-grid.sum(),(j,len(seen))
    return len(seen)
def nav(j):
    check_grid(j)
    walls=blocked(j)
    n=len(walls);step=128//n
    mask=walls.repeat(step,0).repeat(step,1)
    imp=np.where(mask,7,2).astype('u1')
    pr=np.zeros_like(imp)
    ok=~mask
    for _ in range(4):
        pr[ok]+=2
        pad=np.pad(ok,1,constant_values=False)
        ok=np.logical_and.reduce([pad[r:r+128,c:c+128] for r in range(3) for c in range(3)])
    pr[~mask]-=1
    def ix(x,z):return 2+x+n*z
    ids=np.arange(2,n*n+2,dtype='<u2').reshape((n,n)).repeat(step,0).repeat(step,1)
    head=pack('2If',128,128,2)
    pas=head+ids.tobytes()+integer(n*n+2)
    pas+=b''.join(pack('HHBB6IHI',1,i,0,0,0,0,1,1,0,0,0,0) for i in [0,1])
    groups=bytearray([0,0])
    for z in range(n):
        for x in range(n):
            u,v=x*step,z*step
            group=int(not walls[z,x])
            groups.append(group)
            links=[]
            for a,b in [(x-1,z),(x,z-1),(x+1,z),(x,z+1)]:
                if 0<=a<n and 0<=b<n:
                    border=pr[v:v+step,u+(step-1 if a>x else 0)] if a!=x else pr[v+(step-1 if b>z else 0),u:u+step]
                    width=int(border.max()) if group and not walls[b,a] else 0
                    links.append(pack('2H',ix(a,b),width))
            pas+=pack('HHBB6IHI',1,ix(x,z),group,group,u,v,step,step,u+step//2,v+step//2,int(pr[v:v+step,u:u+step].max()),len(links))+b''.join(links)
    pas+=(integer(n*n+2)+groups)*2
    return {'DATAIMAP':head[:8]+mask.astype('u1').tobytes(),'DATAIMPA':head+imp.tobytes(),
        'DATAPRMP':head+pack('2I',1,7)+pr.tobytes(),'DATAPASM':pas}
def terrain(j):
    z,x=np.mgrid[-128:129,-128:129]*2.
    r=np.hypot(x,z)
    hills=[lambda:5*np.cos((r-66)*.049)+2.5*np.sin(.043*x)*np.sin(.041*z),
        lambda:4.7*np.tanh((np.abs(z)-47)/12)+1.4*np.sin(x*.08),
        lambda:2*np.cos(x*.074)+1.35*np.sin(z*.062),
        lambda:2.9*np.tanh((np.abs(x)-48)/13)+.7*np.sin(z*.05),
        lambda:3.3*np.sin(.043*(x-z))+2.6*np.cos(.067*(x+.36*z))]
    h=20+hills[j]()+.6*np.sin(x*.17+z*.035)*np.cos(z*.135)
    for ix,iz in plans[j]:
        u,v=centre(ix,iz)
        h+=([5,-2,1.4,.15,4][j])*np.exp(-.018*((x-u)**2+(z-v)**2))
    if j==0:h=terrain14.relief(x,z)
    if j in (1,2):h=terrain13.relief(j,h,x,z)
    if j==4:h=terrain12.relief(h,x,z)
    for u,v in starts:
        q=np.clip((np.hypot(x-u,z-v)-29)/(11 if j==0 else 19),0,1)
        h=h*q+20*(1-q)
    h+=np.clip((np.maximum(abs(x),abs(z))-128)/28,0,1)*(9+4*np.sin(x*.14)*np.cos(z*.1))
    return np.clip(np.round(h*4),1,250).astype('u1')
def high(h,x,z):
    return float(h[128+round(z/2),128+round(x/2)])/4
def economy(j):
    support=[]
    for x,z in starts:
        sx,sz=x//96,z//96
        for u,v in [(54*sx,106*sz),(108*sx,54*sz)]:
            candidates=[(a,b) for a in range(u-18,u+19,2) for b in range(v-18,v+19,2) if max(abs(a),abs(b))<117 and near(a,b,j)>=13 and min(math.hypot(a-i,b-k) for i,k in starts+centres[j]+relics[j]+support)>30]
            support.append(min(candidates,key=lambda q:math.hypot(q[0]-u,q[1]-v)))
    for u,v in [(36,31),(-36,-31),(34,-30),(-34,30)]:
        candidates=[(a,b) for a in range(u-18,u+19,2) for b in range(v-18,v+19,2) if near(a,b,j)>=11 and min(math.hypot(a-i,b-k) for i,k in starts+centres[j]+relics[j]+support)>29]
        if candidates:support.append(min(candidates,key=lambda q:math.hypot(q[0]-u,q[1]-v)))
    return support


def components(source,data,j,h,views):
    rng=random.Random(38166+j)
    env=data/'attrib/ebps/environment/k5'
    env.mkdir(parents=True,exist_ok=True)
    records={};refs=[];placed=[];marks=[]
    def add(path,x,z,ang=0,uid=None):
        path='data:attrib\\ebps\\environment\\'+path.replace('/','\\')+'.rgd'
        if path not in refs:refs.append(path)
        key=uid or (2000+len(records))
        assert key not in records
        c,u=math.cos(ang),math.sin(ang)
        y=high(h,x,z)
        d=pack('2I12f',key,refs.index(path),c,0,u,0,1,0,-u,0,c,x,y,z)
        sub=chunk('DATAENTI',2001,d)+chunk('DATAEBED',2000,integer(0))+chunk('DATASEBD',2000,b'\x01')
        records[key]=chunk('FOLDENTY',2000,sub)
    for i,(x,z) in enumerate(starts):add('gameplay/starting_position',x,z,0,homeids[i])
    for key,points in [('strategic_point_flag',economy(j)),('strategic_objective_struct',centres[j]),('relic_struct',relics[j])]:
        for x,z in points:add('gameplay/'+key,x,z)
    models=biomes[j][-1]
    for model in models:(env/(model+'.rgd')).write_bytes(fern(source,model))
    pieces=[
      ['single_player/ms02/pump_house_access_01','urban/pipes/pipes_10m_01','urban/pipes/smoke_stack_01'],
      ['urban/pipes/pipes_10m_01','single_player/ms02/pump_house_access_01','urban/concrete_fence/concrete_fence_end_01'],
      ['urban/conservatory/conservatory_wall_bent_01','urban/conservatory/conservatory_wall_01','urban/conservatory/conservatory_wall_01'],
      ['urban/defensive_wall/defensive_wall_01','urban/dressing/dressing_shippingcontainer_02','urban/apartment/apartment_wall_broken_02'],
      ['urban/pipes/smoke_stack_01','urban/dressing/dressing_lamppost_01','pavonis/control_tower01']][j]
    if j==0:
        terrain15.models(data)
        clusters=terrain14.scenery(add,marks)
        placed.extend((x,high(h,x,z),z) for x,z in clusters)
    if j==4:
        points=starts+economy(j)+centres[j]+relics[j]
        clusters=terrain12.scenery(add,plans[j],centre,marks,points)
        placed.extend((x,high(h,x,z),z) for x,z in clusters)
    from districts10 import posts
    for i,(ix,iz) in enumerate(plans[j] if j!=4 else ()):
        x,z=centre(ix,iz)
        if (x,z) in posts.get(j,{}):
            # Dedicated Guard post replaces the random pile, retaining its blockers.
            if posts[j][x,z][0] in ('burst','wreck','hothouse','garden'):marks.append((x,z,1,.078))
            continue
        turn=math.pi/2 if (ix+1,iz) in plans[j] or (ix-1,iz) in plans[j] else 0
        if i%4!=3 and (j!=3 or i%3!=1):
            add('k5/'+models[(i+i//4)%3],x,z,rng.random()*6.28)
            placed.append((x,high(h,x,z),z))
            marks.append((x,z,0,.053))
        else:
            add(pieces[i//4%3],x,z,turn)
        side=1 if rng.random()<.5 else -1
        if i%4==0 or j==3 or (j==2 and i%2==0):
            add(pieces[(i+1)%3],x+side*5,z+4,turn)
        # Exterior props only. Do not assign new combat units to the strategic owner.
        if j==3:
            if i in (0,5,8,12,16,19):
                add('urban/military_vehicles/chimera_0'+str(1+i%2),x-5,z-3,turn+.24)
                add('ambient_fx/fire_01',x-4,z-3)
                add('ambient_fx/smoke_01',x-5,z-3)
            elif i%3==0:add('ambient_fx/fire_large_01',x+3,z-3)
        elif j==1 and i%3==0:add('ambient_fx/steam_01',x+4,z+1)
        elif j==2 and i%4==0:add('ambient_fx/wind_med_01',x+3,z+1)
        for k in range(6):
            a=rng.uniform(-3.14,3.14)
            u=x+rng.uniform(3.2,7)*math.cos(a)
            v=z+rng.uniform(3.2,7)*math.sin(a)
            part=rng.choice(['imperial/corruption/corruption_bubble_double_01','paradise/volcanic_rock_small01',
                    'imperial/corruption/corruption_tentacle_09' if k<3 else 'urban/dressing/dressing_ruble_02','paradise/volcanic_rock_small01','urban/dressing/dressing_twistedmetal_01',
                    'urban/dressing/dressing_ruble_02','jungle/jungle_dressing/jungle_drybush_01'])
            add(part,u,v,a)
        marks.append((x,z,1,rng.uniform(.09,.15)))
    if j==3:
        for i in range(-7,8):
            for side in (-1,1):
                add('urban/apartment/apartment_wall_broken_02',i*16,side*133)
                add('urban/pipes/smoke_stack_01',side*144,i*16)
                if i%4==1:add('ambient_fx/smoke_01',i*16,side*132)
    for k in range(4 if j not in (0,4) else 0):
        for i in range(-8,9):
            u,v=i*17+rng.uniform(-4,4),rng.uniform(138,162)
            x,z=[(u,v),(v,u),(-u,-v),(-v,-u)][k]
            add(rng.choice(pieces+['k5/'+models[0],'k5/'+models[1]]),x,z,rng.choice([0,math.pi/2]))
    if j==3:port10.dressing(add)
    elif j in (1,2):
        from districts10 import colonies
        colonies(j,add,centre,plans[j])
        terrain13.scenery(j,add)
    if views is not None:views.extend(placed[::2]+placed[1::2])
    decal=['art/decals/tyranids/tyranid_hq_grnd','art/decals/tyranids/tyranid_miasma_permanent_40']
    from surface9 import film
    decal+=film(data,j)
    if j==0:
        decal+=terrain14.decals(data)
        terrain14.particles(data)
    if j in (1,2):
        decal+=terrain13.decals(data,j)
        terrain13.particles(data,j)
    if j==3:decal+=port10.textures(data)
    if j==4:decal+=terrain12.decals(data)
    # Streets interleaved with organic overlays, kept clear of the deployment pads.
    paving=[]
    def lay(x,z,k,width,angle):paving.append((x,z,k,width/512,angle))
    for ix,iz in (plans[j] if j!=4 else clusters):
        x,z=centre(ix,iz) if j!=4 else (ix,iz)
        lay(x,z,2+rng.randrange(2),rng.uniform(34,46),rng.uniform(-6.28,0))
    roads=[]
    if j==1:roads=[(x,z,4,36/512,0) for z in (-40,40) for x in range(-112,113,32)]
    if j==2:roads=[(x,z,4,34/512,math.pi/2) for x in (-40,40) for z in range(-112,113,32)]
    if j==3:
        roads=[(x,z,4,34/512,0) for z in (-80,0,80) for x in range(-112,113,32)]
        roads.extend((0,z,4,34/512,math.pi/2) for z in range(-112,113,32))
    tiles=roads+paving+[(x,z,k,scale,rng.uniform(-6.28,0)) for x,z,k,scale in marks]
    if j==0:
        under,over=terrain14.layers()
        tiles=under+tiles+over
    if j in (1,2):
        under,over=terrain13.layers(j)
        tiles=under+tiles+over
    if j==3:
        under,over=port10.layers(centre,plans[j])
        tiles=under+tiles+over
    if j==4:
        under,over=terrain12.layers()
        tiles=under+tiles+over
    def wrapped(items):return integer(len(items))+b''.join(items)
    return {'DATAEBPT':wrapped([string(q) for q in refs]),
      'FOLDENTL':b''.join(records[k] for k in sorted(records)),
      'DATAEINF':b''.join(pack('2I',k,int(k==1001)) for k in sorted(records)),
      'DATASMAP':wrapped([string(q)+integer(100+i) for i,q in enumerate(decal)]),
      'DATAENTY':wrapped([pack('2I4f',i+1,100+k,x,z,size,rotation) for i,(x,z,k,size,rotation) in enumerate(tiles)])}
def marker(d,h,j):
    name,i=s(d,4);kind,off=s(d,i)
    if name.startswith('start'):
        a,b=name[5:].split('_')
        slot=int(b)-1000;index=int(a)-1
    elif name.startswith('mkr_clear_hq'):
        slot=int(name[-1]);index=0
    else:
        assert name.startswith('MM_Reinforcement'),name
        slot=0;index=int(name[16:])
    u,v=starts[slot]
    ring=[(8,10),(15,5),(3,17),(14,13),(22,7),(7,22),(20,17),(12,23),(24,13),(-9,9),(10,-8),(-9,17),(17,-9),(-10,-10),(-17,5),(4,-17),(-17,-6)]
    dx,dz=ring[index]
    x=u-dx*(u//96);z=v-dz*(v//96)
    assert near(x,z,j)>3,(name,x,z)
    return d[:off]+pack('3f',x,high(h,x,z),z)+d[off+12:]
def build(source,data,j,views=None):
    raw=source.read(seed)
    name='4p_k5_'+tags[j]
    h=terrain(j)
    sp=data/'scenarios/sp'
    sp.mkdir(parents=True,exist_ok=True)
    light,fog,*_=biomes[j]
    updates=nav(j)|components(source,data,j,h,views)
    updates['DATAHMAP']=pack('2I',257,257)+h.tobytes()
    terrain_id=[4,3,1,2,4][j]
    updates['DATATTYP']=integer(2)+pack('2I',129,129)+bytes([terrain_id])*129**2+pack('2I',129,129)+bytes(129**2)
    if j==0:updates['DATATTYP']=terrain14.terrain_types()
    if j in (1,2):updates['DATATTYP']=terrain13.terrain_types(j,h)
    if j==4:updates['DATATTYP']=terrain12.terrain_types()
    updates['DATAWCLR']=bytes.fromhex('c08000c0')*129**2
    tex=['snow_02','concrete_03','jungle_ground_03','cement_ground02','wasteland_sand_rough01'][j]
    updates['DATADSHD']=integer(1)+string('art/scenarios/textures/detail/'+tex)+integer(1)
    updates['DATADETT']=integer(256)+integer(1)*256
    updates['FOLDANMS']=b''
    updates['DATADATA']=integer(0)
    def rebuild(body):
        out=[]
        for tag,nm,ver,b,_ in parts(body):
            if tag in updates:b=updates[tag]
            elif tag in ('FOLDSCEN','FOLDSMEG','FOLDWSTC','FOLDTERR','FOLDTFAC','FOLDDECL','FOLDCHAN','FOLDMSTC','FOLDPFDR','FOLDMECF','FOLDSCAR','FOLDSMKR','FOLDSMKF','FOLD\x00NAM'):b=rebuild(b)
            elif tag=='DATAEFFC':
                b=pack('11f',*light)+bytes((*fog,255))+b[48:]
                if j==1:b=terrain13.water_colour(b)
            elif tag=='DATASMKD':b=marker(b,h,j)
            elif tag=='DATAWMHD':b=b[:16]+pack('I',9)+('$'+str(18145002+j)).encode('utf-16le')+pack('I',9)+('$'+str(18145100+j)).encode('utf-16le')+b[-4:]
            out.append(chunk(tag,ver,b,nm))
        return b''.join(out)
    result=raw[:24]+rebuild(raw[24:])
    (sp/(name+'.sgb')).write_bytes(result)
    from surface9 import ground
    ground(sp/name,j,h,plans[j],centre,starts)
    print(name,len(updates['FOLDENTL'])//141,'entities',check_grid(j),'connected sectors',flush=True)
    return name


def verify(sp):
    geometry=set(); paths=set(); markers=set(); maps=set()
    for j,key in enumerate(tags):
        prefix='4p_k5_'+key
        raw=(sp/(prefix+'.sgb')).read_bytes()
        rows=list(walk(raw)); fields={t:b for t,n,r,b,p in rows}
        geometry.add(fields['DATAHMAP'])
        paths.add(fields['DATAPASM'])
        h=terrain(j)
        assert fields['DATAHMAP'][8:]==h.tobytes()
        for k,b in nav(j).items():assert fields[k]==b
        names=unpackbp(fields['DATAEBPT'])
        entities={};points=[];bases=[]
        for t,n,r,b,p in rows:
            if t=='DATAENTI':
                uid,ref=vals(b,0,'II')
                assert uid not in entities
                x,y,z=vals(b,44,'3f')
                entities[uid]=names[ref]
                if 'gameplay' in names[ref]:
                    assert near(x,z,j)>=8,(key,x,z)
                    assert high(h,x,z)==y
                    if 'starting_position' in names[ref]:bases.append(uid)
                    else:points.append((x,z))
            if t=='DATASMKD':
                mk,off=s(b,4);pos=s(b,off)[1]
                x,y,z=vals(b,pos,'3f')
                assert near(x,z,j)>3 and abs(x)<128 and abs(z)<128
        assert set(bases)==set(homeids)
        assert sorted(entities)==[i for i,v in struct.iter_unpack('<II',fields['DATAEINF'])]
        assert len(points)>=13 and len(set(points))==len(points)
        assert sum(t=='DATASMKD' for t,n,r,b,p in rows)==68
        assert all(any('/k5/'+model+'.rgd' in name.replace('\\','/') for name in names) for model in biomes[j][-1])
        if j==0:
            terrain14.verify(sp.parents[1],fields,rows,names,starts,points)
            terrain15.verify(sp.parents[1],fields,rows,names,starts,points)
        if j in (1,2):terrain13.verify(sp.parents[1],j,fields,rows,names,starts,points)
        if j==4:terrain12.verify(sp.parents[1],fields,rows,names,starts,points)
        markers.add(tuple(points))
        for extra in ('root_%d_0'%j,'root_%d_1'%j,'colony_%d'%j):
            assert (sp.parents[1]/'art/decals/k5'/(extra+'.tga')).stat().st_size==18+512*512*4
        for ext,size in [('.tga',1024),('_icon.tga',512),('_mm.tga',512)]:
            pix=(sp/(prefix+ext)).read_bytes()
            assert len(pix)==18+size*size*4 and vals(pix,12,'HH')==(size,size)
            if ext=='.tga':maps.add(pix)
    assert len(geometry)==len(paths)==len(markers)==len(maps)==5
    print('K5 MAPS PASS - 5 separate heightfields, textures, navigation graphs and objective layouts. 340 campaign markers and 20 HQ slots.')
