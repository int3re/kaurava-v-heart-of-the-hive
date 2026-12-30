"""Pool and Spore Fields. Broken floodgates and paired propagation houses.

Grid units are metres. A lot reserves the whole footprint for static props.
Keep the relics, induction platform and reinforcement markers as open islands.
"""
import math
import random
from math import hypot, sin, cos, pi
import numpy as np
from world3d import chunk, string, integer, pack, header, walk, vals

# SW corner in 8 m steps. A half-turn echoes the older mirrored irrigation plan.
half={
    1:[(-72,56,16,8,'pier'),(-40,56,16,8,'breach'),
       (-16,56,16,8,'flume'),(24,56,8,8,'pump'),(56,56,16,8,'pier'),
       (-48,80,8,8,'bloom'),(-32,104,8,8,'pump'),(32,112,8,8,'nest'),
       (-120,0,8,16,'stack'),(-112,24,16,8,'pier'),(-72,24,8,8,'flume'),
       (-24,16,8,8,'intake'),(56,24,8,8,'nest'),
       (80,24,16,8,'breach'),(112,24,8,16,'stack')],
    2:[(-32,104,16,8,'nursery'),(-24,80,8,16,'gate'),
       (16,96,8,16,'bed'),(16,80,16,8,'fallen'),
       (-64,64,8,16,'orchard'),(-88,40,8,16,'rack'),
       (-64,24,8,8,'bed'),(-32,48,8,16,'fallen'),
       (-24,56,8,8,'mist'),(16,40,8,16,'rack'),
       (56,56,8,16,'bed'),(56,32,8,8,'mist'),(80,48,8,8,'orchard'),
       (104,24,8,8,'mist'),(112,8,8,16,'bed'),(-112,8,8,16,'orchard'),
       (-48,0,16,8,'nursery'),(16,0,8,8,'mist')]
}
lots={j:rows+[(-x-w,-z-h,w,h,k) for x,z,w,h,k in rows] for j,rows in half.items()}
events={1:[(0,0)],2:[(0,-96),(0,96)]}

def enlarged(j,base):
    out=base.repeat(2,0).repeat(2,1)
    for x,z,w,h,k in lots[j]:
        assert all(t%8==0 for t in (x,z,w,h))
        u,v=(128+x)//8,(128+z)//8
        shape=out[v:v+h//8,u:u+w//8]
        assert shape.shape==(h//8,w//8) and not shape.any(), (j,x,z,k)
        shape[:]=True
    return out

def gap(j,x,z):
    return min(hypot(max(a-x,0,x-a-w),max(b-z,0,z-b-h)) for a,b,w,h,k in lots[j])


# Pad-to-pad movement is possible for the largest vehicle footprint even with the
# bulkheads in place. These centre lines also define the colour of the radar.
routes={
    1:[(-80,0),(-56,9),(-28,9),(0,0),(28,-9),(56,-9),(80,0)],
    2:[(0,-96),(8,-74),(8,-42),(0,0),(-8,42),(-8,74),(0,96)]
}

def smooth(a):
    t=np.clip(a,0.,1.)
    return t*t*(3.-2.*t)

def water_distance(x,z):
    # Four offsets for the spillways. A dry raised service road passes through
    # the centre of the collector well. The channel depths taper at both ends.
    dist=np.full_like(x,1e6)
    for u,v,length,width in ((54,12,30,7),(89,-19,23,6),(8,25,15,4.7)):
        for f in (-1,1):
            # Rounded channels align to the pumping units and broken valves.
            dx=np.maximum(abs(x-f*u)-length,0)
            dz=z-f*v+.58*np.sin(x*.27)+.4*np.sin(x*.09)
            dist=np.minimum(dist,np.hypot(dx,dz)-width)
    return dist

def pads(j):
    return events[j] if j==2 else [(0,0),(-80,0),(80,0)]

def close_to_lot(x,z,lots):
    # Signed rectangle distance at every terrain vertex, zero inside a plot.
    return np.sqrt(np.minimum.reduce(
        [np.square(np.maximum(abs(x-(a+w/2))-w/2,0))+
         np.square(np.maximum(abs(z-(b+d/2))-d/2,0)) for a,b,w,d,k in lots]))

def cover_bays(j):
    if j==1:
        row=[(-66,17,7,3),(-17,10,5,3),(18,20,6,3),(60,50,8,2.4),
             (-100,19,6,2.7),(20,59,3.8,4.4),(-49,61,6.6,3.1)]
    else:
        row=[(-10,87,3.2,6),(10,102,3,6),(-18,50,3,6),(10,35,6,3),
             (-55,47,3,7),(62,41,3,7),(-62,4,4,3.7),(-49,91,5,4)]
    return row+[(-x,-z,w,h) for x,z,w,h in row]

def bay_distance(j,x,z):
    # Firesteps in the salt banks, and sheltered lengths of tree nursery.
    return np.sqrt(np.minimum.reduce(
        [np.square(np.maximum(abs(x-u)-max(w-h,0),0))+
         np.square(np.maximum(abs(z-v)-max(h-w,0),0)) for u,v,w,h in cover_bays(j)]))

def relief(j,h,x,z):
    d=bay_distance(j,x,z)
    if j==1:
        # Keep the centre above the water plane; wading channels are shallow
        # and both platforms at the far objectives have dry access ramps.
        rim=smooth((abs(z)-35)/35)
        h=8.5+11.5*rim+(.45+.63*rim)*(h-20-4.7*np.tanh((abs(z)-47)/12))
        edge=water_distance(x,z)
        flood=smooth((5-edge)/8)*smooth((close_to_lot(x,z,lots[j])+1)/4)
        h=h*(1-flood)+(3.7+.17*np.cos(x*.21)*np.sin(z*.39))*flood
        h+=.52*np.exp(-np.square((edge-5)/2.3))
        # The upper spillways run dry at high elevation. A shallow lined
        # channel here avoids cutting a vertical cliff through the approach.
        apron=np.maximum(abs(abs(z)-72)-3,abs(x)-58)
        h-=1.1*smooth((4-apron)/5)
        for _ in range(2):
            h=(h*4+np.roll(h,1,0)+np.roll(h,-1,0)+np.roll(h,1,1)+np.roll(h,-1,1))/8
        h-=.78*smooth((5-d)/3.8)
        platform=8.5
    else:
        # Broad ridges around the hothouses, low sheltered irrigation beds.
        h=20+(h-20)*.77
        h-=.95*smooth((4.8-d)/3.3)
        h+=.36*np.exp(-np.square((d-5.3)/1.9))
        platform=20
    for u,v in pads(j):
        weight=smooth((15-np.hypot(x-u,z-v))/7.5)
        h=h*(1-weight)+platform*weight
    return h

def terrain_types(j,h):
    z,x=np.mgrid[-64:65,-64:65]*2.
    d=bay_distance(j,x,z)
    h=h[64:193,64:193]
    foot=np.full(x.shape,1 if j==1 else 3,'u1')
    cover=np.zeros_like(foot)
    cover[d<4.2]=1
    cover[d<=2.25]=2
    if j==1:
        foot[abs(abs(z)-40)<10]=2
        foot[h<20]=4
        cover[h<20]=0
    else:
        foot[abs(abs(x)-40)<11]=2
        foot[abs(x)<9]=1
    for u,v in pads(j):
        clear=(x-u)**2+(z-v)**2<7**2
        foot[clear]=2
        cover[clear]=0
    size=pack('2I',129,129)
    return integer(2)+size+foot.tobytes()+size+cover.tobytes()

def water_colour(b):
    # The seed uses GenericWaves. Only tint the water, keep its animated shader.
    assert b[52:64]==b'GenericWaves'
    return b[:68]+bytes((53,91,73,255))+b[72:]

# SCAR is appended by the mission builder. A wind change replaces the six
# emitters instead of stacking them. Cosmetics never decide capture or victory.
SCAR = """
K5TerrainHandles=K5TerrainHandles or {}
function K5TerrainFX(isPool, wind)
    if type(World_FXEventLooping)~="function" or type(World_Pos)~="function" then return end
    if table.getn(K5TerrainHandles)>0 and type(World_FXEventDestroy)~="function" then return end
    for i=1,table.getn(K5TerrainHandles) do
        pcall(World_FXEventDestroy,K5TerrainHandles[i])
    end
    K5TerrainHandles={}
    local name="k5/pollen"
    local jets={{-10,21,89},{10,21,102},{-15,22,47},{10,21,-89},{-10,21,-102},{15,22,-47}}
    if isPool then
        name="k5/vapour"
        jets={{-18,9,16},{18,9,-16},{-60,5,-12},{60,5,12},{-82,5,18},{82,5,-18}}
    elseif wind and wind<0 then name="k5/pollen_west" end
    local path="data:Art/Events/"..name
    for i=1,table.getn(jets) do
        local v=jets[i]
        local ok,id=pcall(World_FXEventLooping,path,World_Pos(v[1],v[2],v[3]))
        if ok and type(id)=="number" and id>=0 then
            table.insert(K5TerrainHandles,id)
        elseif i==1 then
            print("K5Terrain first event "..path.." "..tostring(ok).." "..type(id).." "..tostring(id))
        end
    end
    print("K5Terrain "..name.." "..table.getn(K5TerrainHandles))
end
"""

# Optional film test only. Compare the stock SCAR and UI spellings with
# our local event at the same coordinates. Remove the controls immediately.
PROBE = r"""
function K5TerrainProbe(isPool)
    if type(World_FXEventDestroy)~="function" then return end
    local pos=World_Pos(-10,21,89)
    local name="pollen"
    if isPool then pos=World_Pos(-18,9,16) name="vapour" end
    local paths={
        "data:Art/Events/Gameplay/Objective_Beacon_Red",
        [[data:art\events\order_confirm_events\objective_ping_loop.events]],
        "data:Art/Events/k5/"..name,
        [[data:art\events\k5\]]..name..".events",
        [[data:art\events\k5\]]..name
    }
    for i=1,table.getn(paths) do
        local ok,id=pcall(World_FXEventLooping,paths[i],pos)
        print("K5Probe "..paths[i].." "..tostring(ok).." "..type(id).." "..tostring(id))
        if ok and type(id)=="number" and id>=0 then pcall(World_FXEventDestroy,id) end
    end
end
"""

def _tga(path,rgb,alpha):
    size=alpha.shape[0]
    arr=np.empty((size,size,4),'u1')
    arr[:,:,:3]=np.clip(rgb[:,:,::-1],0,255)
    arr[:,:,3]=(255*np.clip(alpha,0,1)).astype('u1')
    path.write_bytes(pack('BBB9xHHBB',0,0,2,size,size,32,8)+arr.tobytes())

def _style(style,properties):
    def value(x):
        if isinstance(x,str):return '"'+x+'"'
        if isinstance(x,tuple):
            return '{'+','.join(('entry_%02d='%i if isinstance(q,tuple) else '')+value(q)
                                for i,q in enumerate(x))+'}'
        return str(x)
    lines=['{style="STYLE_'+style+'",properties={']
    for i,(name,code,q) in enumerate(properties):
        lines.append(' property_%02d={name="%s",type="VARTYPE_%s",value=%s},'%(i,name,code,value(q)))
    return '\n'.join(lines+['}}'])

def _fx(name,mist,wind):
    # Local units in metres and seconds. Pollen drifts in short gusts; denser
    # vapour pulses upwards before condensing above the cold water.
    vector='ARRAY_TIMEVECTOR3'
    seq='ARRAY_TIMEFLOAT'
    fl='FLOAT';num='INT';yes='BOOL';txt='STRING'
    area=(1.9,.45,1.9) if mist else (5.4,1.05,4.6)
    vol=((0,)+area,(1,)+area)
    # Keep the gust peak and the full wind trajectory. Emit fewer grains
    # during the lull and let the last grains fade before the next cycle.
    rate=(0,1.2,.26,2.1,.69,.65,1,1.2) if mist else (0,1.4,.21,5.5,.57,2.5,.83,.85,1,1.4)
    spd=(0,.85,.55,1.48,1,.85) if mist else (0,.51,.5,1.1,1,.51)
    zeroes=(0,0,1,0)
    origin=((0,0,0,0),(1,0,0,0))
    spray=_style('SPRAY',[
        ('Emitter_Duration',fl,4.3),('Emitter_Loop',yes,1),('Emitter_ScaleSpeed',yes,0),
        ('Emitter_Direction',num,0),('Emitter_InheritVelocity',fl,0),('Emitter_Drag',fl,.28),
        ('Emitter_Rate',seq,rate),('Emitter_Rate_LOD%',seq,zeroes),
        ('Emitter_Deviation',seq,(0,28,1,33) if mist else (0,72,1,58)),
        ('Emitter_Volume',vector,vol),('Emitter_Offset',vector,origin),('Particle_Speed',seq,spd),
        ('Emitter_RotRate',seq,zeroes),('Particle_Fx',txt,'drift'),('Particle_Dynamics',num,0),
        ('Gravwell_Strength',seq,zeroes),('Particle_Scale',seq,(0,.85,.33,1.06,1,.85))])
    if mist:
        radius=(0,.91,.46,1.6,1,2.7)
        offset=((0,0,0,0),(.46,.19,.3,.17),(1,1.1,1.1,.35))
        colour=((0,165,208,184,0),(.26,192,218,191,116),(.55,138,178,169,66),(1,79,140,132,0))
    else:
        radius=(0,.025,.17,.155,.71,.12,1,.035)
        offset=((0,-1.7*wind,0,-.25),(.44,.67*wind,.4,.7),(.78,2.36*wind,.91,.6),(1,3.8*wind,1.55,0))
        colour=((0,0,0,0,0),(.22,247,205,120,207),(.71,209,148,74,143),(1,0,0,0,0))
    ring=_style('RING',[
        ('Radius',seq,radius),('Offset',vector,offset),('SpinX',seq,zeroes),
        ('SpinY',seq,zeroes),('SpinZ',seq,(0,.26,1,.18)),
        ('Colour','ARRAY_TIMECOLOUR',colour),('RadiusEpsilon',fl,.22 if mist else .022),
        ('RateEpsilon',fl,.12),('SpinEpsilonX',fl,0),('SpinEpsilonY',fl,0),('SpinEpsilonZ',fl,.31),
        ('SpinRandom',yes,1),('Duration',fl,3.9 if mist else 4.1),('UseMesh',yes,0),
        ('UseDepthTest',yes,1),('UseDepthSort',yes,1),('Loop',yes,0),('Billboard',yes,1),
        ('SelfIlluminated',yes,1),('Blending',num,1 if mist else 2),
        ('Texture',txt,'Data:art/fx/k5/vapour.tga' if mist else 'K5/POLLEN.TGA'),
        ('Mesh',txt,'Data:art/fx/box.sgm'),('Spawn_Fx',txt,''),('BirthSpawn_Fx',txt,''),
        ('RandomBitmap',yes,0),('SortOrder',num,1)])
    return ('fxtypes={\n {effect="root",fx='+spray+'},\n {effect="root>drift",fx='+ring+'}\n}\n').encode('ascii')

def particles(data,j):
    from surface9 import noise,sat
    fx=data/'art/fx/k5'
    events=data/'art/events/k5'
    for folder in (fx,events):folder.mkdir(parents=True,exist_ok=True)
    mist=j==1
    for name in (['vapour'] if mist else ['pollen','pollen_west']):
        # A local, marker-free event placed by World_FXEventLooping.
        # Like the campaign objective beacons, these must be created even
        # when the camera starts on a base far away from the field.
        payload=(integer(2)+string('fx')+string('k5\\'+name)
                 +string('spawn_outside_camera_view')+string('1.0'))
        ev=chunk('DATAEVNT',3,payload,('K5_'+name+'\0').encode())
        (events/(name+'.events')).write_bytes(header+chunk('FOLDEVCT',1,ev))
        (fx/(name+'.lua')).write_bytes(_fx(name,mist,-1 if name.endswith('_west') else 1))
    u=np.arange(128,dtype='f')+.5-64
    x,z=np.meshgrid(u,u)
    r=np.hypot(x,z)/64
    if mist:
        rng=np.random.default_rng(945)
        veil=.56+.21*noise(rng,x,z,19)+.13*noise(rng,x,z,7)+.06*noise(rng,x,z,3)
        _tga(fx/'vapour.tga',np.full((128,128,3),255),sat((1-r)*1.25)*sat(veil))
    else:
        # The additive FX pass can sample RGB even at alpha zero. Fade
        # every channel at the rim, including at the lower mip levels.
        # The same mask is shared by the hive chimneys and short bursts.
        u,v=x/64,z/64
        cell=np.hypot((u+.08*v*v)/.85,(v-.045)/1.07)
        core=np.exp(-10*cell*cell)
        haze=np.exp(-4.6*r*r)
        rim=sat((.87-r)/.36)
        rim=rim*rim*(3-2*rim)
        light=sat(.90*core+.17*haze)*rim
        tone=np.stack((255*light, (197+58*core)*light, (131+106*core)*light),axis=2)
        _tga(fx/'pollen.tga',tone,sat(.92*core+.32*haze)*rim)

def scenery(j,add):
    """View from the NW end of each run, mirrored on the exit bank."""
    rng=random.Random(96002+j)
    C='urban/conservatory/'
    H='single_player_dxp/spo_03/spo_03_pumphouse_'
    B='urban/defensive_wall/defensive_wall_'
    P='urban/pipes/pipes_'
    F='ambient_fx/'
    N='paradise/'
    D='urban/dressing/dressing_'
    V='imperial/corruption/corruption_'
    A=pi/2
    for i,(l,b,w,h,k) in enumerate(lots[j]):
        x,z=l+w/2,b+h/2
        a=(A if h>w else 0)+(pi if i>=len(half[j]) else 0)
        c,s=round(cos(a)),round(sin(a))
        radius=max(w,h)/2
        def put(name,u,v,r=0):
            assert abs(u)<radius and abs(v)<4,(k,u,v)
            add(name,x+u*c-v*s,z+v*c+u*s,r+a)
        def lamp(x,z,colour):
            put(D+'lamppost_lit_01',x,z,pi)
            put(F+colour+'_light_01',x,z-.32)
        def blossom(x,z):
            put(V+'bubble_double_01',x,z,rng.uniform(0,6))
            put(F+'steam_01' if j==1 else F+'wind_light_01',x,z)
        if k=='pier':
            # Concrete bulkheads are immediately upstream of the original works.
            put(H+'wall_01',0,0)
            for u in (-6.2,5.6):put(H+'pipe_01',u,0)
            put(D+'powerpoles_01',-6.4,1.9)
            put(D+'roadsigns_02',6.9,-2.5)
            lamp(4.5,-2.25,'red')
        elif k=='breach':
            put(H+'wall_broken_02',-.25,0)
            put(H+'pipe_01',-1.6,.1)
            put(P+'building_01',3.3,1)
            put(V+'tentacle_04',2,-1,.12)
            put(V+'tentacle_07',5,.1,-.4)
            put('k5/reclamationpool',4.4,-1.2,.03)
            blossom(-.5,-2.5)
            lamp(-5,-2.8,'blue')
        elif k=='flume':
            if radius>4:
                put(P+'10m_01',-5,0)
                for u in (-6.1,5.2):
                    put(P+'building_01',u,0)
                    put(D+'oildrum_stack',u,-2)
                put(P+'support_01',0,0)
                put(D+'powerpoles_01',-4,2)
                put('all/razorwire_01',2,-2.7)
            else:
                put(P+'building_01',-1.6,0)
                put(P+'03m_01',-1.5,0)
                put(P+'support_01',1.8,0)
            blossom(-1,-2)
        elif k=='stack':
            put('urban/pipes/smoke_stack_00',-3,-1.3)
            put(H+'pipe_01',4,.1)
            put(F+'steam_01',4,1.6)
            put(D+'powerpoles_01',3,-1.7)
            lamp(-6,-2.75,'yellow')
            put(D+'shippingcontainer_02',4,-.4,A)
        elif k=='pump':
            put(P+'building_01',-1.1,0)
            put(P+'support_01',1,0)
            put(V+'tentacle_04',1.7,-1.71)
            put(D+'oildrum_stack',-2.25,2.1)
            blossom(-1.3,-1.6)
        elif k=='nest':
            put(D+'bunker_01',0,-.8)
            put(D+'banner_01',-2.7,1.6,pi)
            put(D+'sandbags_01',.3,3.2,A)
            put('all/razorwire_01',0,2.25)
            put('all/carnage/carnage_guard_men_01',-1,1.3,.7)
        elif k=='bloom':
            put('k5/magmavent',0,0,a)
            put(V+'tentacle_09',-2,-1,.4)
            blossom(2.4,-1)
        elif k=='intake':
            put(P+'building_01',-2.4,0)
            put(P+'03m_01',-2.5,0)
            put(P+'support_01',1.5,0)
            put(V+'bubble_triple_01',2.4,2.1)
            lamp(-3.1,-3.1,'blue')
            put(D+'sandbags_01',0,-3.15,A)
        elif k=='gate':
            put(C+'conservatory_gate_01',0,0)
            put(C+'planter_edge_01',-3,3)
            put(C+'planter_corner_01',1.9,3,A)
            put(D+'roadsigns_03',5,2.8)
            put(V+'tentacle_04',-5,1,.97)
            put(N+'carnivorous_plant02',3,-1,.43)
            lamp(6.75,2,'yellow')
            blossom(-3,-.25)
        elif k=='nursery':
            put(C+'conservatory_centre_beam_01',-2,0)
            put(C+'conservatory_corner_01',5.7,-1,A)
            put(C+'planter_edge_01',.1,3)
            put(N+'carnivorous_plant03',3.2,-.25,.25)
            put(N+'tropical_tree_destroyed01',-5.8,-1)
            put(D+'guard_debris_01',-5.4,1)
            blossom(1,-2)
        elif k=='bed':
            put(C+'conservatory_wall_bent_01',0,-1.3)
            put(C+'planter_edge_01',0,3.15)
            if radius>4:
                put(C+'conservatory_corner_01',-5.3,-.9)
                put(N+'carnivorous_plant04',3.2,-.1,.19)
                lamp(6.6,2.7,'yellow')
            else:
                put(N+'carnivorous_plant03',-1,1)
            blossom(-2.2,1.8)
        elif k=='fallen':
            put(C+'conservatory_wall_bent_01',-.5,-.4)
            put(V+'tentacle_04',-2,1.9,.45)
            put(V+'tentacle_09',1,1.65,-.45)
            put(N+'tropical_tree_destroyed01',-6,1)
            put(D+'lamppost_down_01',5,1.1,pi)
            put(D+'guard_debris_02',-4,.3,pi)
            put('all/carnage/carnage_guard_men_01',4.5,-.4)
            blossom(1.3,-1.8)
        elif k=='mist':
            put(N+'carnivorous_plant04',0,0,.37*i)
            put(V+'bubble_triple_01',-1.7,2.1)
            put(F+'yellow_light_01',0,-.5)
            blossom(1.8,1.6)
        elif k=='orchard':
            put(N+'tropical_tree_medium01',-1.8,1.2,.1*i)
            put(N+'carnivorous_plant02',1.7,-1.1,.61)
            put(V+'tentacle_09',-2,-1.5)
            if radius>4:put(N+'tropical_tree_medium02',5,1.4,.74)
            blossom(1,-2.4)
        elif k=='rack':
            for q in (-4,4):
                put(C+'conservatory_wall_01',q,-.9)
                put(C+'planter_edge_01',q,3)
            put('k5/sporechimney',-.6,-.6)
            put(V+'tentacle_04',3.8,.4,-.3)
            put(D+'oildrum_down',5.9,-.9,.4)
            blossom(-4,1.7)
        else:
            raise ValueError(k)
        # Scatter is only along the inside lip, leaving every approach passable.
        for n in range(9 if radius>4 else 6):
            u=rng.uniform(-radius+.6,radius-.6)
            v=rng.uniform(2.1,3.52)*(1 if n%2==0 else -1)
            piece=rng.choice([D+'ruble_01',D+'oildrum_down',V+'bubble_double_01',
                  'wasteland/setdress/rockdebris_02',D+'woodcrate_01'] if j==1 else
                  [N+'tropical_fern01',N+'tropical_fern02','jungle/jungle_dressing/jungle_drybush_01',
                   V+'bubble_double_01','jungle/jungle_dressing/jungle_dressing_plant_01'])
            put(piece,u,v,rng.uniform(0,6.28))
    # Water spray and air currents have their own scene anchors. None of these
    # effects require a SCAR script in skirmish or when the wind is stopped.
    for sign in (-1,1):
        if j==1:
            for x,z in [(46,12),(69,12),(88,-19),(6,25)]:
                add(F+'steam_01',sign*x,sign*z)
                add('snow/fx_snow/puddle_drops_light_5x5',sign*x,sign*z)
            for n in range(-8,9):
                add('urban/pipes/smoke_stack_00' if n%4==0 else H+'wall_01',
                    n*14,139*sign,pi if sign>0 else 0)
        else:
            for x,z in [(-9,92),(10,95),(20,58),(-12,63)]:
                add(F+'wind_light_01',sign*x,sign*z)
            for n in range(-9,10):
                add(N+'tropical_tree_group01' if n%4 else C+'conservatory_gate_01',
                    139*sign,n*14,A*sign)

def paint(j,out,x,z,cloud,grain):
    """Align the composite sheet and tactical map with the new cover."""
    from surface9 import mix,sat,repeat
    rect=np.s_[228:796,228:796]
    x=x[rect];z=z[rect]
    colour=out[rect].copy()
    grit=(cloud[rect]*14+grain[rect]*6)[:,:,None]
    if j==1:
        flow=water_distance(x,z)
        fringe=abs(flow-1.6)+.25*cloud[rect]
        colour=mix(colour,[30,57,58]+grit*.65,sat((6-flow)/6)*.8)
        colour=mix(colour,[25,82,80]+grit*.5,sat((1-flow)/2.3))
        colour=mix(colour,[167,178,132]+grit,sat(.86-fringe)*.78)
        apron=np.maximum(abs(abs(z)-72)-3,abs(x)-58)
        colour=mix(colour,[68,67,62]+grit,sat((2-apron)*.76)*.81)
        colour=mix(colour,[172,138,84],sat(1-abs(apron))*.62)
        walkway=abs(z+9*np.sin(np.clip(x*.059,-1.57,1.57)))
        colour=mix(colour,[77,77,70]+grit,sat(7-walkway)*.86)
        colour=mix(colour,[176,138,76]+grit,sat(1-abs(walkway-6))*sat(.55+grain[rect]*.18))
        colour=mix(colour,[39,37,38]+grit,(repeat(x,5)<.2)*(walkway<6.2)*.73)
    else:
        bed=abs(abs(x)-40)
        aisle=abs(x+8*np.sin(z*.036))
        colour=mix(colour,[62,77,44]+grit,sat((9-bed)/7)*.6)
        colour=mix(colour,[149,134,91]+grit,sat(6-aisle)*.66)
        colour=mix(colour,[104,121,63]+grit,sat(5-abs(aisle-9))*sat(.57+.41*cloud[rect]))
        colour=mix(colour,[245,180,51],sat(.46+grain[rect]*.8)*(bed<17)*.25)
    for x0,z0 in pads(j):
        r=np.hypot(x-x0,z-z0)
        colour=mix(colour,[66,73,71]+grit,sat(12-r)*.88)
        colour=mix(colour,[193,165,94]+grit,sat(1-abs(r-10))*.75)
    d=bay_distance(j,x,z)
    colour=mix(colour,([40,41,40] if j==1 else [35,59,25])+grit,sat((4.5-d)/2)*.85)
    colour=mix(colour,([174,146,101] if j==1 else [178,167,61])+grit,sat(1-abs(d-4))*.61)
    for a,b,w,h,k in lots[j]:
        rim=np.maximum(abs(x-a-w/2)-w/2,abs(z-b-h/2)-h/2)
        colour=mix(colour,[35,31,34]+grit*.7,sat(1-rim)*.67)
    out[rect]=colour

def decals(data,j):
    """Hand-positioned colonies, pulse lines and cover edges in the game world."""
    from surface9 import mix,sat,noise,repeat
    u=np.arange(512,dtype='f')+.5-256
    x,z=np.meshgrid(u,u)
    rng=np.random.default_rng(5768+j)
    def N(d):return noise(rng,x,z,d)
    dust=N(39)*.58+N(15)*.27+N(6)*.22
    speck=N(1.3)
    chunk=dust+.19*speck
    edge=sat((251-np.maximum(abs(x),abs(z)))/22)
    dirt=(dust*18+speck*10)[:,:,None]
    refs=[]
    def save(label,rgb,alpha):
        key='art/decals/k5/'+('basin_' if j==1 else 'nursery_')+label
        _tga(data/(key+'.tga'),rgb,sat(alpha)*edge)
        refs.append(key)
    # Segmented tendrils ramify out from the centre of each broken conduit.
    spread=13+100*sat((x+180)/420)
    veins=np.zeros_like(x)
    for n in range(-2,3):
        q=x/97+n*4.44
        centre=spread*n*.73+11*np.sin(1.4*q)+8*np.cos(2.78*q)
        rad=(10-abs(n)*2.65)*(.81+.27*np.cos(4.4*q))
        thin=np.exp(-np.square((z-centre+3.6*dust)/rad))
        for sign in (-1,1):
            t=repeat(x+16*n,111)/43
            twig=centre+sign*(t*t*24+1.4*np.sin(q*7.7))
            thin=np.maximum(thin,.8*np.exp(-np.square((z-twig+4*dust)/2.45))*sat(1.54-t))
        veins=np.maximum(veins,thin)
    dy,dx=np.gradient(veins)
    relief=dy*.75+dx*.32
    sheen=(np.sin(x*.42+z*.15+dust*2.7)*.21+.8)
    resin=(np.array([139,35,59] if j==1 else [151,54,33])+dirt+((relief*128)+(veins*23*sheen))[:,:,None])
    resin=mix([25,14,30]+dirt*.38,resin,sat((veins-.12)*1.25))
    resin=mix(resin,[248,171,90],sat(sheen*veins+relief*.91-.74)*2.37)
    save('veins',resin,sat(veins*4.4)*sat((250-abs(x))/47))
    # Collector core / lattice under the two greenhouse relics.
    r=np.hypot(x,z)
    turn=np.arctan2(z,x)*12/pi
    wear=sat(.71+chunk*.48)
    grid=repeat(turn,2)<.024
    plate=([75,71,63] if j==1 else [76,86,67])+dirt
    plate=mix(plate,[31,27,29],(grid|(abs(r-94)<2.7)|(abs(r-172)<2.5))*wear)
    band=abs(r-157)
    if j==1:
        plate=mix(plate,[31,29,25],(band<12)*.92)
        plate=mix(plate,[208,153,66],(band<11)*(repeat(turn*2-r*.04,1)<.23)*wear)
        plate=mix(plate,[122,164,154],(abs(r-190)<3)*wear)
        plate=mix(plate,[42,42,38],(repeat(x,12)<3)*(abs(z)<62)*(r>62)*.69)
    else:
        panes=(repeat(turn,2)<.09)|(repeat(r,26)<1.9)
        plate=mix(plate,[106,156,135],(band<47)*wear*.67)
        plate=mix(plate,[40,46,34],panes*(band<51)*.88)
        plate=mix(plate,[196,167,83],((band<2)|(abs(r-193)<3))*wear)
        plate=mix(plate,[247,184,80],sat((speck+2*dust-2.25)*2)*.85)
    save('core',plate,sat((224-r+chunk*11)/36)*.94)
    # A grate on the valve apron or a carpet of fallen pollen and glass.
    rim=np.maximum(abs(x)-145,abs(z)-60)+dust*7
    if j==1:
        earth=[58,52,48]+dirt
        bars=(repeat(x,13)<3)|(repeat(z,41)<3)
        earth=mix(earth,[20,22,22],(rim<1)*.86)
        earth=mix(earth,[116,108,87]+dirt,(rim<3)*bars*wear)
        earth=mix(earth,[194,153,75],(abs(rim-8)<4)*wear)
        earth=mix(earth,[117,110,93],sat(1-abs(rim-21)/12)*wear)
        save('grit',earth,sat((63-rim)/51)*.91)
        water=[21,66,61]+dirt*.59
        ripple=abs(np.sin(.14*z+.09*x+2*dust))
        water=mix(water,[69,135,125],sat(ripple-.66)*1.7)
        water=mix(water,[177,204,154],sat((.85-abs(abs(z)-116+dust*19)/12))*wear)
        water=mix(water,[134,47,51],sat(dust-.31)*.8)
        save('foam',water,sat((165-abs(z)+dust*27)/49)*.84)
    else:
        pollen=sat((speck+1.9*chunk-1.25)*1.75)
        glass=(repeat(x+z*.3+dust*13,44)<2)|(repeat(z-x*.6,66)<2.4)
        earth=[54,61,39]+dirt
        earth=mix(earth,[108,163,148],sat(dust+.45)*.7)
        earth=mix(earth,[173,209,204],glass*sat(speck)*.84)
        earth=mix(earth,[230,178,75],pollen*.9)
        save('grit',earth,sat((69-rim)/60)*.89)
        crust=[135,106,38]+dirt
        grains=np.zeros_like(x)
        for n in range(390):
            cx,cz=rng.integers(10,502,size=2)
            v=np.s_[cz-6:cz+7,cx-6:cx+7]
            grain=np.maximum(0,1-np.hypot(x[v]+256-cx,z[v]+256-cz)/rng.uniform(1,5.6))
            grains[v]=np.maximum(grains[v],grain)
        crust=mix(crust,[252,204,75],sat(grains*2.1))
        crust=mix(crust,[255,249,148],sat(grains*4-2.2))
        save('pollen',crust,sat(grains*2.5+.24*pollen)*sat((228-r+dust*33)/85))
    return refs

def layers(j):
    under=[]
    over=[]
    def lay(target,x,z,index,scale,a=0):
        target.append((x,z,index,scale/512,a))
    for sign in (-1,1):
        turn=pi if sign<0 else 0
        if j==1:
            for x,z in [(36,12),(69,12),(87,-19)]:
                lay(under,x*sign,z*sign,8,35)
            for x,z,angle in [(39,16,-.32),(85,-22,.12),(18,-31,.49),(-68,26,-.77),(-8,21,1.0)]:
                lay(over,x*sign,z*sign,5,39,angle+turn)
        else:
            for x,z in [(0,96),(-15,85),(22,83),(-16,56),(59,34),(68,47),(90,13)]:
                lay(over,x*sign,z*sign,8,36)
            for x,z,angle in [(-18,92,-.1),(26,88,.19),(21,45,-.4),
                              (-42,26,.58),(78,-11,.38),(-57,67,-.82)]:
                lay(over,x*sign,z*sign,5,42,angle+turn)
    for x,z in pads(j):lay(over,x,z,6,31)
    for x,z,w,h in cover_bays(j):lay(over,x,z,7,18,pi/2 if h>w else 0)
    for x,z,w,h,k in lots[j]:
        if k in ('mist','bloom','fallen','breach','intake','rack'):
            lay(over,x+w/2,z+h/2,3,29)
    return under,over

def verify(data,j,fields,rows,names,starts,points):
    """Check sector output and the full-width routes used by attack waves."""
    h=np.frombuffer(fields['DATAHMAP'],dtype='u1',offset=8).reshape((257,257))
    assert fields['DATATTYP']==terrain_types(j,h)
    dz,dx=np.gradient(h[64:193,64:193].astype('f')*.25)
    assert np.hypot(dx,dz).max()<2.5 # relief per 2 m sample
    cover=np.frombuffer(fields['DATATTYP'],dtype='u1',offset=20+129**2).reshape((129,129))
    assert set(cover.ravel())=={0,1,2}
    assert len(points)==17 and set(pads(j)).issubset(points)
    for x,z in pads(j):
        assert h[128+z//2,128+x//2]==(34 if j==1 else 80)
        assert not cover[64+z//2,64+x//2]
    for t,n,r,b,p in rows:
        if t!='DATAENTI':continue
        uid,ref=vals(b,0,'II')
        x,y,z=vals(b,44,'3f')
        if 'gameplay' in names[ref] or 'ambient_fx' in names[ref]:continue
        for u,v in pads(j):
            assert hypot(x-u,z-v)>10,(j,u,v,x,z,names[ref])
    clearance=np.frombuffer(fields['DATAPRMP'],dtype='u1',offset=20).reshape(128,128)
    def cell(pos):return tuple(int(64+i//2) for i in pos)
    todo=[cell(starts[0])]
    seen=set()
    while todo:
        x,z=todo.pop()
        if (x,z) in seen or min(x,z)<0 or max(x,z)>=128 or clearance[z,x]<7:continue
        seen.add((x,z))
        todo.extend(((x-1,z),(x+1,z),(x,z-1),(x,z+1)))
    assert len(seen)==np.count_nonzero(clearance==7)
    for p in starts+points+routes[j]:
        assert cell(p) in seen,(j,p)
    for p,q in zip(routes[j],routes[j][1:]):
        for a,b in np.linspace(p,q,64):
            assert clearance[cell((a,b))[::-1]]>=5,(j,a,b)
    for name in (['vapour'] if j==1 else ['pollen','pollen_west']):
        event=(data/'art/events/k5'/(name+'.events')).read_bytes()
        fx=(data/'art/fx/k5'/(name+'.lua')).read_bytes()
        ev=next(b for t,n,r,b,p in walk(event) if t=='DATAEVNT')
        assert ('k5\\'+name).encode() in ev
        assert string('spawn_outside_camera_view')+string('1.0') in ev
        assert b'STYLE_SPRAY' in fx and b'STYLE_RING' in fx
        assert (data/'art/fx/k5'/(name.split('_')[0]+'.tga')).stat().st_size==18+128**2*4
    for label in ('veins','core','grit','foam' if j==1 else 'pollen'):
        key='art/decals/k5/'+('basin_' if j==1 else 'nursery_')+label
        assert key.encode() in fields['DATASMAP']
        assert (data/(key+'.tga')).stat().st_size==18+512*512*4
    print(('BASIN' if j==1 else 'SPORES')+' PASS - 17 objectives, 4 starts, all wide routes connected, cover and emitters verified')
