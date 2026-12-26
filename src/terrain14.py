"""Heart of the Hive — double-ended ice refinery, overrun by the swarm.

The two loading courts are identical in silhouette so either battle direction
can use the same map. SCAR lights only the living court and the two active
synapses. The neutral scenery never creates a second executable objective.
"""
from math import hypot, sin, cos, pi
import random

import numpy as np
from world3d import chunk, string, integer, pack, header, walk, vals
from terrain13 import smooth, _tga, _style
from surface9 import sat, mix, repeat, noise
import terrain15

# Two former coolant loops are now feeding one clutch. Positions in metres.
NEST=(56,56)
NODES=((56,-8),(-8,56))
SIGNS=(1,-1)
pads=[(x*s,z*s) for s in SIGNS for x,z in (NEST,*NODES)]
# Main vehicular approaches and the inter-node bypass. Side routes are also
# reachable by the largest vehicles; the final encounter has no forced choke.
routes=[
    [(-96,-96),(0,0),(96,96)],
    [(0,0),(30,-5),NODES[0],(56,24),NEST],
    [(0,0),(-5,30),NODES[1],(24,56),NEST],
    [(80,0),NODES[0]],[(0,82),NODES[1]],
    [NODES[0],(42,-30),(32,-45),(8,-56)],
    [(-96,96),(-54,106),(-44,90),(-8,90),(0,82)],[(96,-96),(108,-54),(80,0)]]
# Each rectangle is a *solid* plot in the 8m pathing grid. Its long edge is
# the local U axis. All details are composed in this frame, including lights.
half=[
    (72,40,16,16,'brood'),(40,72,16,16,'crown'),
    (16,40,8,8,'eggs'),(40,16,8,8,'eggs'),
    (72,16,8,16,'pipe'),(16,72,8,16,'gate'),
    (64,-40,16,16,'vent'),(16,-32,8,16,'wound'),
    (96,-8,8,16,'pipe'),(104,24,16,8,'silo'),
    (24,96,8,16,'silo'),(24,-112,16,8,'yard'),
    (40,-80,16,8,'convoy'),(16,-80,8,8,'bloom'),
    (112,-32,8,8,'bloom'), (80,-64,8,16,'pipe'),
    (-8,104,16,8,'mill'), (40,-64,16,8,'mill')]
lots=half+[(-x-w,-z-h,w,h,k) for x,z,w,h,k in half]

def blocked():
    grid=np.zeros((32,32),bool)
    for x,z,w,h,k in lots+terrain15.LOTS:
        assert all(t%8==0 for t in (x,z,w,h))
        u,v=(128+x)//8,(128+z)//8
        shape=grid[v:v+h//8,u:u+w//8]
        assert shape.shape==(h//8,w//8) and not shape.any(), (x,z,k)
        shape[:]=True
    return grid

def gap(x,z):
    return min(hypot(max(a-x,0,x-a-w),max(b-z,0,z-b-h)) for a,b,w,h,k in lots+terrain15.LOTS)

def bays(x,z):
    # Recessed half-moons of smashed retaining wall, a light cover margin
    # and heavy cover under the lip. No cover under a capture point.
    result=np.full_like(x,1e4)
    for s in SIGNS:
        for i,k,a in [(56,-8,-.4),(56,56,-.72),(-8,56,1.9)]:
            dx=x*s-i;dz=z*s-k
            radius=17 if i==k else 14.5
            edge=abs(np.hypot(dx,dz)-radius)
            end=np.maximum((radius*.81-dx*cos(a)-dz*sin(a)),0)
            result=np.minimum(result,np.hypot(edge,end))
    return np.minimum(result,terrain15.bay_distance(x,z))

def relief(x,z):
    # A shallow crucible, four furnace ridges, then dry raised spawning
    # platforms. The reinforcement zones are flattened by the common builder.
    h=20+.6*np.cos(.15*x)*np.cos(.2*z)+.27*np.cos(.27*(x+z))
    h-=2.2*np.exp(-((x*x+z*z)/480))
    h+=2.3*np.exp(-((abs(x-z)-95)/21)**2)
    for s in SIGNS:
        h+=1.38*np.exp(-((x-s*56)**2+(z-s*56)**2)/1500)
    d=bays(x,z)
    h-=.75*smooth((4.8-d)/3.2)
    h+=.27*np.exp(-((d-5.3)/1.9)**2)
    for u,v in pads:
        core=u==v
        w=smooth(((26 if core else 21)-np.hypot(x-u,z-v))/11)
        h+=((22 if core else 20)-h)*w
    return h

def terrain_types():
    z,x=np.mgrid[-64:65,-64:65]*2.
    d=bays(x,z)
    foot=np.full(x.shape,4,'u1')
    foot[(abs(x-z)<11)|(abs(x+z)<8)|(abs(np.hypot(x,z)-82)<7)]=2
    cover=np.zeros_like(foot)
    cover[d<4.7]=1
    cover[d<2.3]=2
    for u,v in pads:
        clear=(x-u)**2+(z-v)**2<(13 if u==v else 10)**2
        foot[clear]=3
        cover[clear]=0
    cover[:128,:128][blocked().repeat(4,0).repeat(4,1)]=0
    size=pack('2I',129,129)
    return integer(2)+size+foot.tobytes()+size+cover.tobytes()

def scenery(add,marks):
    """Furnace walls run along local U. Art pivots of elevated pipework
    are at the left socket, so each surviving pipe has two real supports."""
    rng=random.Random(14401)
    A=pi/2
    P='urban/pipes/pipes_'
    T='urban/factory/factory_'
    D='urban/dressing/dressing_'
    C='imperial/corruption/corruption_'
    F='ambient_fx/'
    R='urban/russ_destroyed/russ_destroyed_'
    bases=terrain15.scenery(add,marks)
    terrain15.parapets(add)
    for i,(l,b,w,h,k) in enumerate(lots):
        x,z=l+w/2,b+h/2
        a=(A if h>w else 0)+(pi if i>=len(half) else 0)
        c,s=round(cos(a)),round(sin(a))
        def put(path,u,v,t=0):
            X=x+u*c-v*s;Z=z+v*c+u*s
            assert l<X<l+w and b<Z<b+h,(path,k,X,Z)
            add(path,X,Z,a+t)
            if path.startswith('k5/'):bases.append((X,Z))
        def roe(u,v):
            put(C+'bubble_quad_01',u,v,rng.uniform(0,6))
            put(C+'bubble_double_01',u+.79,v-.84,rng.uniform(0,6))
            put(F+'red_light_01',u+.16,v)
        def twist(u,v):
            put(C+'tentacle_04',u,v,rng.uniform(0,6))
            put(C+'bubble_triple_02',u-1.6,v+.32,rng.uniform(0,6))
        def dust(u,v):
            put(D+'ruble_02',u,v,A+.18)
            put(D+'twistedmetal_01',u+.4,v+.6,.3)
        if k in ('brood','crown','vent'):
            # These ribbed cauldrons flank the large nest. Only the SCAR
            # objectives carry the bright amber crown and uplink pulses.
            put(T+'wall_05',-6,1)
            put(T+'corner_01',-6,-5)
            put(D+'powerpoles_down',4,6,.16)
            put(C+'bubble_triple_02',4,5,.2)
            roe(-3.2,-4.5)
            twist(-3.7,3.8)
            put(F+'steam_01',2.2,-4)
            put(F+'wind_light_01',-4,-2)
            put('paradise/volcanic_rock_small01',4.6,-4.6)
            marks.append((x,z,0,.043))
        elif k=='eggs':
            roe(-2.2,-1.8)
            put(C+'bubble_single_01',1.8,2.1,-.7)
            put(F+'steam_01',1.4,-1.8)
        elif k=='pipe':
            put(P+'10m_01',-5,.4)
            for u in (-4.8,4.8):put(P+'support_01',u,.4,A)
            put(P+'building_01',-6.1,.4,pi)
            put(P+'03m_01',4.9,.4)
            put(F+'steam_01',5.9,.55)
            put(F+'blue_light_01',5,-.4)
            twist(3.6,-.9)
            put(D+'oildrum_stack',-1,-1.5,.1)
            put(D+'oildrum_down',1,-1.8,.29)
            put(C+'bubble_triple_01',-1,2.1,.4)
        elif k=='gate':
            put(T+'door_frame_01',0,1.4,A)
            put(T+'door_03',0,1.4,A)
            put(T+'wall_02',5,1.4,A)
            put(T+'wall_03',-4,1.4,A)
            put(D+'powerpoles_down',3,2)
            put(D+'oildrum_stack',-4.9,-1.5)
            put(F+'yellow_light_01',-4,-1.1)
            roe(.3,-1.1)
        elif k=='mill':
            put(T+'wall_01',0,1.9,A)
            put(T+'corner_01',5.9,1.9)
            put(T+'corner_01',-5.9,1.9)
            dust(-3,0)
            put(D+'woodcrate_01',4,-1.9,.28)
            put(F+'fire_01',-4,.3)
            put(F+'smoke_01',-4,.3)
            twist(2,.3)
        elif k=='convoy':
            put(R+'onside_01',-1,-.4,-.54)
            put(R+'bits_01',2,-.25,-.2)
            put(D+'lamppost_down_01',-6,-1,.1)
            put(F+'fire_01',-.32,.16)
            put(F+'smoke_01',-.32,.16)
            put('urban/cover/cover_roadchunk_01',5,1,.04)
            put(C+'tentacle_09',-4,1,.7)
        elif k=='wound':
            put(T+'wall_05',1,1.6,-A)
            put(T+'wall_03',-3,1.6,A)
            put(D+'lamppost_down_01',-5,-2.5,-.16)
            dust(-2.9,.6)
            twist(4,1.2)
            roe(1.7,-1.8)
            put(F+'steam_01',2,-2)
        elif k=='silo':
            put('urban/pipes/smoke_stack_01',-3,-1.3)
            put(P+'building_01',2.1,.4)
            put(P+'03m_01',3.3,.4)
            put(P+'support_01',5.6,.4,A)
            put(F+'smoke_01',-3,.6)
            put('urban/cover/cover_rebar_01',4,.3,.2)
            roe(-.4,-1.7)
        elif k=='yard':
            put(D+'shippingcontainer_02',3,.5,A)
            put(T+'wall_05',-4,2,A)
            put(D+'oildrum_stack',-5,-1)
            put(D+'lamppost_lit_01',-1,1.7,pi)
            put(F+'blue_light_01',-1,1.4)
            put(D+'woodcrate_01',-3,-2,.1)
            put(C+'tentacle_09',1.7,-1.5,.84)
        else:
            assert k=='bloom'
            put('urban/cover/cover_roadchunk_01',.3,.6)
            twist(.54,1.2)
            roe(.64,-1.3)
            put(F+'steam_01',-1.7,-.95)
        marks.append((x,z,1,.068 if k in ('brood','crown','vent') else .039))
    # A broken refinery skyline outside the board. The roofless bays repeat
    # their spacing but not the surviving stacks or the organic overgrowth.
    for i in range(4):
        a=i*A;c=round(cos(a));s=round(sin(a))
        def edge(path,u,v,t=0):
            add(path,c*u-s*v,s*u+c*v,t+a)
        for q in range(-7,8):
            u,v=q*17,rng.uniform(139,144)
            if (i+q)%5==0:
                edge('k5/'+terrain15.MODELS['capillarytower'],u,v,rng.random()*6)
                edge(C+'bubble_quad_01',u+4,v-5,.7)
                edge(F+'red_light_01',u,v-4)
            elif (i+q)%4==0:
                edge(T+'wall_bent_02',u,v,.18)
                edge(C+'tentacle_04',u,v-5,.27)
                edge(F+'steam_01',u+6,v-3)
            elif (i+q)%3==0:
                edge('urban/pipes/smoke_stack_00',u,v)
                edge('urban/pipes/smoke_stack_01',u+7,v+1)
                edge(F+'smoke_01',u+6,v-.4)
            else:
                edge(T+'wall_01',u,v,A)
                edge(T+'corner_01',u+6,v)
                edge(D+'ruble_02',u+5,v-4,A)
            if q%2:edge('k5/'+terrain15.MODELS['relichive'],u-2,v+16,rng.random()*6)
    return bases

def paint(out,x,z,cloud,grain):
    """Snowmelt and a double tramway give way to a network of warm arteries."""
    # The playable ground and a 32 m apron need fine detail.
    a=np.s_[192:832,192:832]
    out,x,z,cloud,grain=(v[a] for v in (out,x,z,cloud,grain))
    r=np.hypot(x,z)
    cold=cloud*.39+grain*.19
    wear=sat(.71+cold)
    seam=np.minimum(repeat(x,8),repeat(z,8))
    out[:]=mix(out,[59,57,65],sat((.7-seam)*1.6)*wear*.67)
    out[:]=mix(out,[181,174,166],sat(.45+cloud*.8)*.35)
    d=np.minimum.reduce([abs(x-z)*.7071,abs(x+z)*.7071,abs(r-82)])
    out[:]=mix(out,[45,49,60],sat((9.5-d)*.61)*(.89+.11*wear))
    out[:]=mix(out,[189,148,74],sat((1-abs(d-7.7))*1.6)*wear)
    out[:]=mix(out,[23,26,32],sat(1.3-abs(d-3.1))*.82)
    out[:]=mix(out,[153,164,168],sat(.67-abs(d-3.1))*wear)
    out[:]=mix(out,[179,193,195],sat(1.4-d)*(repeat(r,9)<2.3)*wear)
    # Snow packs against the empty press housings. Warm coloured meltwater
    # follows the live conduits; the troughs of the outer ring stay cold.
    for l,b,w,h,k in lots:
        zone=(np.maximum(abs(x-l-w*.5)-w*.5,abs(z-b-h*.5)-h*.5))
        edge=sat((10-zone+cloud*3)*.17)
        if k in ('brood','crown','vent','wound','eggs','bloom'):
            out[:]=mix(out,[65,25,48],edge*.91)
        else:
            out[:]=mix(out,[46,42,49],edge*.8)
            out[:]=mix(out,[195,201,200],sat(2.4-abs(zone-5+cloud*2.7))*.56*wear)
    # A conduit from each lateral synapse feeds a single raised clutch.
    pulse=np.zeros_like(x)
    for s in SIGNS:
        for i,k in ((x*s,z*s),(z*s,x*s)):
            t=(k+8)/64
            line=i-56+2.7*np.sin(t*7)+cloud*1.1
            g=sat((1.06-t)*12)*sat((t+.06)*12)
            body=np.exp(-(line/9)**2)*g
            branch=np.sin(k*.65+abs(line)*1.04+cloud*.45)
            sinew=np.exp(-((line-1.6*np.sin(k*.52))/.94)**2)
            vein=(sinew+.52*np.exp(-((line+2.4)/.84)**2)+.18*branch)*body
            pulse=np.maximum(pulse,vein)
            out[:]=mix(out,[83,27,51],sat(body*1.42)*.93)
            out[:]=mix(out,[46,21,37],sat(vein*2+.15)*body)
        for u,v in (NEST,*NODES):
            radial=np.hypot(x-u*s,z-v*s)
            q=np.arctan2(z-v*s,x-u*s)
            ridge=np.cos(q*(9 if u==v else 6)+radial*.19+.22*cloud)
            apron=sat((1.68-radial/(19 if u==v else 14)+ridge*.20+cloud*.12)*2)
            out[:]=mix(out,[52,20,45],apron*.92)
            pulse=np.maximum(pulse,sat((ridge-.82)*4)*apron*.56)
    out[:]=mix(out,[179,65,58],pulse)
    out[:]=mix(out,[243,148,72],sat((pulse-.68)*3))
    dy,dx=np.gradient(pulse)
    out+=((dy*.4-dx*.79)*89)[:,:,None]
    # Scoured shell cavities and the dark, traversable firestep inside each.
    b=bays(x,z)+cold*.43
    out[:]=mix(out,[48,31,42],sat(4.5-b)*.69)
    out[:]=mix(out,[174,114,90],sat(1.15-abs(b-4.1))*wear)
    out+=((cloud*12+grain*6)[:,:,None])
    terrain15.paint(out,x,z,cloud,grain)

def decals(data):
    """High frequency nacre, radially ribbed birth sac, keratin and old iron."""
    folder=data/'art/decals/k5'
    folder.mkdir(parents=True,exist_ok=True)
    names=[]
    def save(name,col,alpha):
        name='cradle_'+name
        _tga(folder/(name+'.tga'),col,alpha)
        names.append('art/decals/k5/'+name)
    rng=np.random.default_rng(14086)
    u=np.arange(512,dtype='f')+.5-256
    x,z=np.meshgrid(u,u)
    N=lambda d:noise(rng,x,z,d)
    dust=N(1.2)
    haze=.61*N(37)+.33*N(16)+.28*N(6)+.14*dust
    for heart in (True,False):
        lobes=11 if heart else 6
        X=x+5*haze;Z=z+5*N(17)
        r=np.hypot(X,Z);q=np.arctan2(Z,X)
        # Interleaved sclerites close around a glowing recessed throat.
        turn=lobes*q+.013*r+haze*.19
        teeth=(.5+.5*np.cos(turn))**.45
        edge=133+37*teeth+8*haze+12*np.cos(3*q+.3)
        chitin=sat((edge-r)*.18)*sat((r-73)*.064)*teeth
        spoke=np.exp(-np.square(np.sin(.5*turn+.44)*(.75+.046*r)))
        sheath=sat((219-r+13*haze)*.029)
        ribs=.5+.5*np.cos(r*.38+teeth*3+1.6*haze)
        groove=sat((r-83)*.089)*sat((edge-r)*.046)*ribs
        slit=np.exp(-((r-80+5*np.sin(turn))/8)**2)
        relief=chitin*(1+.18*groove+.23*spoke+.06*dust)+.68*slit+.21*spoke
        dy,dx=np.gradient(relief)
        shine=sat((dy*.52-dx*.81)*3.9)
        tone=[131,43,61] if heart else [111,44,86]
        col=np.array([49,21,43],'f')+(haze*15+dust*8)[:,:,None]
        col=mix(col,tone,chitin*1.08)
        col=mix(col,[198,111,82],sat(shine+teeth*groove*.4))
        col=mix(col,[255,159,69] if heart else [236,104,144],slit*.84+spoke*.44)
        col+=((dy*.57-dx*.76)*182+groove*8+haze*8)[:,:,None]
        alpha=sat(.74+.52*chitin+.36*spoke)*sheath*sat((246-r)*.05)
        save('nest' if heart else 'ganglion',col,alpha)
    # Repeated collars, sockets and a translucent nerve in each feeder hose.
    X=x+4*haze;Z=z+15*np.sin(x*.022)+7*N(27)
    radius=abs(Z)
    ribbed=repeat(X-radius*.48,39)
    ridges=np.exp(-((ribbed-8)/4.2)**2)
    artery=np.exp(-((Z+6*np.sin(x*.048))/15)**2)
    mass=np.exp(-(radius/64)**2)
    relief=mass*(.6*artery+.31*ridges+.41+.04*dust)
    dy,dx=np.gradient(relief)
    col=np.array([61,19,42],'f')+(haze*12+dust*6)[:,:,None]
    col=mix(col,[149,52,61],mass)
    col=mix(col,[209,131,105],ridges*mass*.8)
    col=mix(col,[250,129,57],artery*(.7+.23*np.cos(x*.17)))
    col+=((dy*.52-dx*.81)*282+haze*10)[:,:,None]
    save('artery',col,sat(1.5*mass)*sat((256-abs(x))*.012)*.92)
    # The original loading court can still be read beneath the infestation.
    r=np.hypot(x,z);q=np.arctan2(z,x)
    score=np.minimum(repeat(x,60),repeat(z,60))
    wear=sat(.66+haze*.38+.21*dust)
    col=np.array([70,68,72],'f')+(haze*19+dust*10)[:,:,None]
    col=mix(col,[24,22,28],sat((2.8-score)*.77))
    for k in (98,109,168,190):
        col=mix(col,[27,27,35],sat(5-abs(r-k)))
        col=mix(col,[176,167,151],sat(2-abs(r-k-4))*wear)
    col=mix(col,[220,166,69],(abs(r-178)<8)*(np.sin(60*q-r*.082)>.1)*wear)
    col=mix(col,[182,176,168],(abs(r-124)<2)*wear)
    col=mix(col,[162,111,71],(abs(r-149)<4)*(np.cos(q*16)>.75)*wear)
    save('silo',col,sat((240-r+7*haze)*.029)*.95)
    # Keep an open centre. The renderer may draw the iron ring last,
    # regardless of decal order, concealing the underlying organism.
    save('rim',col,sat((240-r+7*haze)*.029)*sat((r-125+haze*5)/35)*.92)
    terrain15.decals(save,x,z,haze,dust)
    return names

def layers():
    low=[(0,0,8,54/512,0)]
    high=[]
    for s in SIGNS:
        a=(pi if s<0 else 0)
        for i,k in (NEST,*NODES):
            core=i==k
            low.append((i*s,k*s,9,(61 if core else 46)/512,a))
            high.append((i*s,k*s,5 if core else 6,(50 if core else 38)/512,a))
        for t in (8,24,40):
            low.append((56*s,t*s,7,24/512,a+pi/2))
            low.append((t*s,56*s,7,24/512,a))
        for u,v in ((80,0),(0,82)):
            low.append((u*s,v*s,8,34/512,a))
    for x,z,w,h,k in lots:
        if k in ('vent','eggs','wound','brood','crown','bloom'):
            low.append((x+w/2,z+h/2,2 if k=='vent' else 3,(max(w,h)*2.1)/512,.49))
    return low,high+terrain15.layers()

def radar(mini):
    for x,z,w,h,k in lots+terrain15.LOTS:
        zone=mini[256+2*z:256+2*(z+h),256+2*x:256+2*(x+w)]
        zone*=.48

# Pulse groups are indexed by objective, allowing the mission to extinguish
# one strand after its synapse dies without restarting the other effects.
SCAR = """
K5PulseGroups=K5PulseGroups or {{},{},{}}
K5PulseSign=K5PulseSign or 0
-- Do not put this signed coordinate table in the Lua save state.
-- DE serializes every global, including the capital when playing other maps.
function K5_GetVents()
    return @K5_VENTS@
end
function K5HiveFX(sign, first, second, heart)
    if type(World_FXEventLooping)~="function" or type(World_Pos)~="function" then return end
    local ventsForSide=K5_GetVents()[sign]
    local living={first~=false,second~=false,heart~=false}
    local points={
        {{56,21,-8},{56,21,6},{56,21,22},{56,22,38}},
        {{-8,21,56},{6,21,56},{22,21,56},{38,22,56}},
        {{50,23,50},{62,23,50},{50,23,62},{62,23,62}}
    }
    for i=1,3 do
        local group=K5PulseGroups[i]
        if not living[i] or K5PulseSign~=sign then
            if type(World_FXEventDestroy)=="function" then
                for k=1,table.getn(group) do pcall(World_FXEventDestroy,group[k]) end
                group={}
            end
        end
        if living[i] and table.getn(group)==0 then
            local event="data:Art/Events/k5/nerve"
            if i==3 then event="data:Art/Events/k5/brood" end
            local vents=ventsForSide[i]
            for k=1,table.getn(vents) do
                local p=vents[k]
                local ok,id=pcall(World_FXEventLooping,"data:Art/Events/k5/"..p[1],World_Pos(p[2],p[3],p[4]))
                if ok and type(id)=="number" and id>=0 then table.insert(group,id) end
            end
            for k=1,table.getn(points[i]) do
                local p=points[i][k]
                local ok,id=pcall(World_FXEventLooping,event,World_Pos(sign*p[1],p[2],sign*p[3]))
                if ok and type(id)=="number" and id>=0 then table.insert(group,id) end
            end
        end
        K5PulseGroups[i]=group
    end
    K5PulseSign=sign
    print("K5HiveFX "..table.getn(K5PulseGroups[1]).." "..table.getn(K5PulseGroups[2]).." "..table.getn(K5PulseGroups[3]))
end
"""

def _pulse(heart):
    # A two-beat pulse rather than continuous sparks. Hot amber globules
    # breathe above the clutch. Synapse motes are a colder rose.
    drift=1 if heart else .6
    m=2.7 if heart else 1.8
    rate=(0,1,.1,8,.21,1,.29,5,.44,1,1,1) if heart else (0,0,.12,4,.26,1,.36,3,.54,0,1,0)
    seq='ARRAY_TIMEFLOAT';vec='ARRAY_TIMEVECTOR3';txt='STRING'
    z=(0,0,1,0)
    spray=_style('SPRAY',[
        ('Emitter_Duration','FLOAT',3.7),('Emitter_Loop','BOOL',1),('Emitter_ScaleSpeed','BOOL',0),
        ('Emitter_Direction','INT',0),('Emitter_InheritVelocity','FLOAT',0),('Emitter_Drag','FLOAT',.29),
        ('Emitter_Rate',seq,rate),('Emitter_Rate_LOD%',seq,z),('Emitter_Deviation',seq,(0,23,1,36)),
        ('Emitter_Volume',vec,((0,m,.4,m),(1,m,.4,m))),
        ('Emitter_Offset',vec,((0,0,0,0),(1,0,0,0))),
        ('Particle_Speed',seq,(0,.38,.42,1.3,1,.38)),('Emitter_RotRate',seq,z),
        ('Particle_Fx',txt,'ember'),('Particle_Dynamics','INT',0),
        ('Gravwell_Strength',seq,z),('Particle_Scale',seq,(0,.62,.48,1.35,1,.62))])
    colors=((0,248,134,76,0),(.18,255,209,94,211),(.39,255,132,54,170),(1,134,28,64,0)) if heart else (
        (0,217,60,127,0),(.2,250,115,157,191),(.46,245,73,125,124),(1,138,33,83,0))
    ring=_style('RING',[
        ('Radius',seq,(0,.18,.28,.52 if heart else .39,.8,.29,1,.09)),
        ('Offset',vec,((0,0,0,0),(.3,-.24*drift,.5,.5),(.7,.5*drift,1.56,0),(1,.7,2.4,-.54))),
        ('SpinX',seq,z),('SpinY',seq,z),('SpinZ',seq,(0,.32,1,.06)),
        ('Colour','ARRAY_TIMECOLOUR',colors),('RadiusEpsilon','FLOAT',.08),
        ('RateEpsilon','FLOAT',.1),('SpinEpsilonX','FLOAT',0),
        ('SpinEpsilonY','FLOAT',0),('SpinEpsilonZ','FLOAT',.2),
        ('SpinRandom','BOOL',1),('Duration','FLOAT',3.42),('UseMesh','BOOL',0),
        ('UseDepthTest','BOOL',1),('UseDepthSort','BOOL',1),('Loop','BOOL',0),
        ('Billboard','BOOL',1),('SelfIlluminated','BOOL',1),('Blending','INT',2),
        ('Texture',txt,'K5/EMBER.TGA'),('Mesh',txt,'Data:art/fx/box.sgm'),
        ('Spawn_Fx',txt,''),('BirthSpawn_Fx',txt,''),('RandomBitmap','BOOL',0),('SortOrder','INT',1)])
    return ('fxtypes={\n {effect="root",fx='+spray+'},\n {effect="root>ember",fx='+ring+'}\n}\n').encode('ascii')

def particles(data):
    fx=data/'art/fx/k5'
    events=data/'art/events/k5'
    for folder in (fx,events):folder.mkdir(parents=True,exist_ok=True)
    for name in ('brood','nerve'):
        payload=(integer(2)+string('fx')+string('k5\\'+name)
                 +string('spawn_outside_camera_view')+string('1.0'))
        ev=chunk('DATAEVNT',3,payload,'K5_'+name)
        (events/(name+'.events')).write_bytes(header+chunk('FOLDEVCT',1,ev))
        (fx/(name+'.lua')).write_bytes(_pulse(name=='brood'))
    u=np.arange(128,dtype='f')+.5-64
    x,z=np.meshgrid(u,u)
    r=np.hypot(x,z)/64
    # STYLE_RING blending 2 adds RGB directly. A white image with only an
    # alpha falloff produces square cards in DE. As in stock spark textures,
    # bake the glow into RGB and leave a completely black outer gutter.
    core=np.exp(-((x/10)**2+(z/16)**2))
    halo=.47*np.exp(-((r/.43)**2))
    glow=sat((core+halo)*smooth((.92-r)/.26))
    rgb=(glow[:,:,None]*np.array([242,235,222],'f')).astype('u1')
    _tga(fx/'ember.tga',rgb,glow)

def verify(data,fields,rows,names,starts,points):
    """Check all four starts, the six deployment pads and both wave paths."""
    h=np.frombuffer(fields['DATAHMAP'],dtype='u1',offset=8).reshape((257,257))
    assert fields['DATATTYP']==terrain_types()
    dz,dx=np.gradient(h[64:193,64:193].astype('f')*.25)
    assert np.hypot(dx,dz).max()<2.5
    cover=np.frombuffer(fields['DATATTYP'],dtype='u1',offset=20+129**2).reshape((129,129))
    assert set(cover.ravel())=={0,1,2}
    assert len(points)==17
    z,x=np.mgrid[-64:65,-64:65]*2.
    for u,v in pads:
        assert gap(u,v)>=16
        core=u==v
        flat=np.hypot(x-u,z-v)<=(14 if core else 10)
        assert np.all(h[64:193,64:193][flat]==(88 if core else 80)),(u,v)
        assert not cover[64+v//2,64+u//2]
        assert min(hypot(u-x,v-z) for x,z in points)>24
    for t,n,r,b,p in rows:
        if t!='DATAENTI':continue
        uid,ref=vals(b,0,'II')
        x,y,z=vals(b,44,'3f')
        if 'gameplay' in names[ref] or max(abs(x),abs(z))>128:continue
        assert gap(x,z)==0,(x,z,names[ref])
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
    for p in starts+points+pads:
        assert cell(p) in seen,p
    for route in routes:
        for p,q in zip(route,route[1:]):
            for s in SIGNS:
                for a,b in np.linspace(p,q,160)*s:
                    assert cell((a,b)) in seen,(a,b)
    for name in ('brood','nerve'):
        ev=(data/'art/events/k5'/(name+'.events')).read_bytes()
        assert ('k5\\'+name).encode() in next(b for t,n,r,b,p in walk(ev) if t=='DATAEVNT')
        fx=(data/'art/fx/k5'/(name+'.lua')).read_bytes()
        assert b'STYLE_SPRAY' in fx and b'STYLE_RING' in fx
    ember=(data/'art/fx/k5/ember.tga').read_bytes()
    pixels=np.frombuffer(ember,'u1',offset=18).reshape((128,128,4))
    assert not any(edge.any() for edge in (pixels[:4],pixels[-4:],pixels[:,:4],pixels[:,-4:]))
    assert pixels[64,64,:3].min()>200 and len(np.unique(pixels[:,:,0]))>100
    for label in ('nest','ganglion','artery','silo'):
        key='art/decals/k5/cradle_'+label
        assert key.encode() in fields['DATASMAP']
        assert (data/(key+'.tga')).stat().st_size==18+512*512*4
    print('HIVE PASS - 6 level pads, 4 starts, all assault routes clear in both directions, 17 objectives.')
