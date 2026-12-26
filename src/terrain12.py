"""Masts, Kaurava V. The rear battery, two repeater pads, and the old convoy road.

Terrain and cover use the same metre-space profile. Trenches are traversable
from either bank; the gun bays and wrecks are on the impassable grid instead.
"""
import math
from math import hypot, cos, sin, pi
import random

import numpy as np
from world3d import integer, pack

# Centre coordinates match the event positions in the campaign SCAR.
relays = [(-78, -6), (-6, -52)]
battery = [(-58, -66), (-76, -61)]
pickets = [(-58, 1), (1, -34), (-61, -53)]
# SW corner, width and depth. Round each footprint out to a cell boundary.
lots = [
    (-112, 8, 8, 16, 'mast'), (-120, -8, 8, 8, 'nest'),
    (-96, -40, 8, 8, 'battery'), (-96, -48, 8, 8, 'ammo'),
    (-56, -88, 8, 8, 'stores'), (-64, -88, 8, 8, 'ammo'),
    (-32, -80, 8, 8, 'nest'), (-32, -88, 8, 8, 'mast'),
    (-24, -120, 16, 8, 'stores'), (16, -128, 16, 8, 'wall'),
    (8, -56, 8, 8, 'energy'), (-48, 0, 8, 8, 'nest'),
    (-72, 32, 8, 16, 'mast'), (-96, 40, 8, 8, 'vore'),
    (-104, 32, 16, 8, 'wreck'), (-16, 24, 8, 8, 'wreck'),
    (-32, 80, 8, 16, 'energy'), (-16, 112, 16, 8, 'wall'),
    (16, 112, 16, 8, 'wreck'), (16, 72, 8, 8, 'mast'),
    (32, 64, 16, 8, 'wreck'), (56, 72, 8, 8, 'stores'),
    (64, 16, 8, 8, 'nest'), (112, 8, 8, 8, 'wreck'),
    (120, -24, 8, 16, 'wall'), (72, -56, 8, 8, 'vore'),
    (56, -48, 8, 8, 'wreck'), (32, -96, 8, 8, 'mast'),
    (-112, 120, 24, 8, 'wall'), (120, -112, 8, 24, 'wall')
]
# Broken fire trenches with traverses, saps and a casualty collecting point.
lines = [
    [(-58,8),(-58,-12),(-64,-18),(-64,-26),(-88,-26)],
    [(-10,-34),(10,-34),(16,-28),(16,-17),(30,-17)],
    [(-78,-54),(-54,-54),(-48,-60),(-32,-60)],
    [(-54,-12),(-30,-12),(-24,-6),(-16,-6)],
    [(-104,-11),(-104,2),(-96,10),(-78,10)],
    [(52,4),(52,20),(58,26)],
    [(12,54),(18,60),(50,60),(56,54),(74,54)],
    [(-8,34),(-8,44),(-14,50),(-26,50)],
    [(-88,52),(-72,52),(-64,60)],
    [(68,-40),(92,-40),(98,-34),(114,-34)],
    [(16,-90),(16,-78),(24,-70),(30,-70)]
]
# Scars in no-man's-land. Vary scale and cut their bowls into the heightfield.
scars = [
    (-39,17,5),(-15,13,6),(-4,19,3.8),(9,2,4.2),
    (20,-9,4),(-28,-53,4.8),(-102,-38,4.2),(32,-83,5),
    (-68,55,3.8),(-41,83,4.5),(79,-14,5.5),(102,-5,3),
    (20,42,4.5),(73,65,4.7),(61,15,3.8),(18,84,5),
    (91,48,5.2),(78,-33,3),(20,-44,3.9),(-78,36,3.3)
]

def enlarge(base):
    out=base.repeat(2,0).repeat(2,1)
    for x,z,w,h,kind in lots:
        assert all(t%8==0 for t in (x,z,w,h))
        u,v=(128+x)//8,(128+z)//8
        shape=out[v:v+h//8,u:u+w//8]
        assert shape.shape==(h//8,w//8) and not shape.any(), (x,z,kind)
        shape[:]=True
    return out

def gap(x,z):
    return min(hypot(max(a-x,0,x-a-w),max(b-z,0,z-b-h)) for a,b,w,h,k in lots)

def smooth(t):
    t=np.clip(t,0.,1.)
    return t*t*(3.-2.*t)

def profile(x,z):
    """Unsigned distances to the nearest trench, road and shell hole."""
    trench=np.full_like(x,1e6)
    for line in lines:
        for (u,v),(q,r) in zip(line,line[1:]):
            a=x-u
            b=z-v
            dx=q-u
            dz=r-v
            t=np.clip((a*dx+b*dz)/(dx*dx+dz*dz),0.,1.)
            trench=np.minimum(trench,(a-t*dx)**2+(b-t*dz)**2)
    hole=np.full_like(x,1e6)
    for u,v,r in scars:
        hole=np.minimum(hole,((x-u)**2+(z-v)**2)/(r*r))
    road=np.minimum(abs(z),np.maximum(abs(x-88),-z))
    road=np.minimum(road,np.maximum(abs(z-72),-x+49))
    road=np.minimum(road,np.maximum(abs(x+86),z+8))
    road=np.minimum(road,np.maximum(abs(z+66),abs(x+46)-36))
    return np.sqrt(trench),np.sqrt(hole),road

def relief(h,x,z):
    trench,hole,road=profile(x,z)
    # Step down from the broken ridge into the central approach. Broad banks
    # keep vehicle hulls above the ground at crossings and on the firestep.
    h=20+(h-20)*(.75-.39*smooth((7-road)/4))
    h=h+(20-h)*smooth((8-trench)/6)*.7
    h=h-1.42*smooth((4.6-trench)/3.4)+.43*np.exp(-((trench-4.9)/1.55)**2)
    h=h-1.26*smooth((1.1-hole)/.95)+.43*np.exp(-((hole-1.14)/.34)**2)
    for u,v in relays+battery:
        r=9 if (u,v) in relays else 6
        pad=smooth((r+6-np.hypot(x-u,z-v))/6)
        h=h*(1-pad)+20*pad
    return h

def terrain_types():
    # W40kData/game/defterraintypes.lua. Footfall 1 dirt, 2 rock.
    # Cover 1 light, 2 heavy. Independent of the nav blocking flag.
    z,x=np.mgrid[-64:65,-64:65]*2.
    trench,hole,road=profile(x,z)
    foot=np.where(road<5.4,2,1).astype('u1')
    cover=np.zeros_like(foot)
    cover[(trench<=4.2)|(hole<1.10)]=1
    cover[(trench<=2.40)|(hole<.59)]=2
    for u,v in relays+battery:
        pad=(x-u)**2+(z-v)**2<=(9 if (u,v) in relays else 6)**2
        foot[pad]=2
        cover[pad]=0
    size=pack('2I',129,129)
    return integer(2)+size+foot.tobytes()+size+cover.tobytes()

D='urban/dressing/dressing_'
F='ambient_fx/'
C='imperial/corruption/corruption_'
V='urban/military_vehicles/'
W='wasteland/setdress/'
A=pi/2

def scenery(add,plan,centre,marks,points):
    """Distinguish evacuated outposts, relay hardware and dormant Tyranid growths."""
    rng=random.Random(441147)
    placed=[]
    def scatter(x,z,count,r=3,brood=False):
        for k in range(count):
            angle=k*2.39+rng.random()*.52
            radius=rng.uniform(.66,1)*r
            obj=rng.choice([W+'rockdebris_02',W+'rock_sm_01',C+'bubble_double_01',
                            W+'plantlife_02',W+'rockdebris_03'] if brood else
                           [D+'oildrum_down',D+'ruble_01',D+'woodcrate_01',
                            D+'guard_debris_04',D+'corrugated_board_02'])
            add(obj,x+cos(angle)*radius,z+sin(angle)*radius,angle)
    def mast(x,z,a):
        add('urban/watchtower/watchtower_01',x,z,a)
        add(D+'powerpoles_01',x-2.7,z+2.7,a)
        add(F+'red_light_01',x+2.4,z+2.2)
        add(D+'sandbags_01',x+3.1,z-1,a*.05)
        add('all/razorwire_01',x-.15,z-3.1,.03)
        add(D+'oildrum_stack',x-2.5,z-2,.35)
    def nest(x,z,a):
        add(D+'bunker_01',x,z,a)
        add(D+'sandbags_01',x+3.32,z,.11)
        add('all/razorwire_01',x,z+3.31,.06)
        add(D+'lamppost_lit_01',x-3.12,z+2,pi)
        add(F+'blue_light_01',x-2.8,z+1.5)
        add(D+'guard_debris_01',x-.5,z-3,a)
    def wreck(x,z,a,fire):
        add(V+'chimera_02',x,z,a)
        add(D+'guard_debris_01',x+1,z+2.7,.3)
        add(D+'oildrum_down',x-2.3,z-1.6,a)
        add(D+'lamppost_down_01',x+3,z-1,pi-.22)
        if fire:
            add(F+'fire_01',x+1,z)
            add(F+'smoke_01',x+.6,z)
        else:
            add('all/carnage/carnage_guard_men_01',x+2.2,z-2.4,.51)
    def contamination(x,z,i):
        add(C+'tentacle_0'+str([4,7,9][i%3]),x+2,z-2,i*.47)
        add(C+'bubble_triple_01',x-1,z+2,1.3)
        if i%2:add(F+'steam_01',x-1,z+2)
        marks.append((x,z,1,rng.uniform(.062,.095)))
    # Keep tall growths out of the players' view of both active transmitters.
    kinds=['ammo','battery','shelter','wreck','hive','wreck','hive','shelter',
           'mast','mast','hive','hive','hive','energy','shelter','hive',
           'mast','hive','shelter','mast']
    for i,cell in enumerate(plan):
        x,z=centre(*cell)
        a=A*(i%4)
        typ=kinds[i]
        if typ=='hive':
            name=['capillarytower','warriorhive','sporechimney'][len(placed)%3]
            add('k5/'+name,x,z,rng.uniform(0,2*pi))
            placed.append((x,z))
            add(W+'tree_0'+str(i%3+1),x-5,z+4,a)
            marks.append((x,z,0,.052))
            contamination(x,z,i)
        elif typ=='mast':
            mast(x,z,a)
            add(D+'powerpoles_down',x+6,z+5,.1)
            contamination(x+3,z+1,i)
        elif typ=='wreck':
            wreck(x-1,z-1,a+.18,True)
            add(D+'shippingcontainer_03',x+5,z+3,.05)
            contamination(x,z+3,i)
        elif typ=='shelter':
            nest(x-1,z,a)
            add(D+'shippingcontainer_02',x+5,z-2,.15)
            add(D+'powerpoles_01',x-5,z+5,-.4)
            if i>=4:contamination(x+3,z-4,i)
        elif typ in ('battery','ammo'):
            add(D+'bunker_01' if typ=='battery' else D+'shippingcontainer_01',x,z,a)
            add(D+'sandbags_05',x,z-6,A)
            add(D+'lamppost_lit_01',x+6,z+4,A)
            add('all/razorwire_01',x-2,z+5,0)
            for k in range(4):
                add(D+'woodcrate_01',x-4,z-3+k*1.35,.04)
            add(D+'oildrum_stack',x+4,z-1,.24)
        else:
            add('urban/pipes/pipes_building_01',x,z,a)
            add('urban/pipes/smoke_stack_01',x+5,z-5)
            add(F+'steam_01',x+3,z+2)
            contamination(x+2,z,i)
        scatter(x,z,10,6.6,typ=='hive')
    for i,(l,b,w,h,kind) in enumerate(lots):
        x,z=l+w/2,b+h/2
        a=A if w>h else 0
        if kind=='mast':
            mast(x,z,A*(i%4))
            if i>5:contamination(x-1,z+1,i)
        elif kind=='nest':
            nest(x,z,A*(i%4))
        elif kind=='wreck':
            wreck(x,z,a+rng.uniform(-.27,.27),i%3!=0)
            if i%3==1:contamination(x,z,i)
        elif kind in ('stores','ammo'):
            add(D+'shippingcontainer_0'+str(1+i%3),x-2,z,a)
            for dx in (1,2.4):
                for dz in (-2.4,-1,1):
                    add(D+'woodcrate_01',x+dx,z+dz,rng.uniform(-.15,.15))
            add(D+'oildrum_stack',x+1,z+2.6,.02)
            add(D+'lamppost_lit_01',x+3.6,z-3.5,-A)
        elif kind=='battery':
            nest(x,z,pi)
            add(D+'banner_01',x-3,z+2,0)
        elif kind=='energy':
            add('urban/pipes/pipes_building_01',x,z,a)
            add(D+'powerpoles_01',x+3.5,z+2.4,A)
            add(F+'steam_01',x+1,z+1)
        elif kind=='vore':
            add(W+'tree_03',x-2,z-2,a)
            add(W+'rock_md_02',x+1.4,z-2,.12)
            contamination(x,z,i)
        elif kind=='wall':
            for j in range(max(w,h)//8):
                u=l+4+(8*j if w>h else 0)
                v=b+4+(8*j if w<h else 0)
                add('urban/defensive_wall/defensive_wall_broken_02',u,v,A-a)
        scatter(x,z,5,3.55,kind=='vore')
    # The road east of the pass is blocked by abandoned transports on its
    # shoulder. The inner road, mobile artillery and the offload apron stay clear.
    for x,z,a in [(53,69,.15),(100,35,.23),(75,30,-.3),(-33,-95,.09),
                  (-92,-49,-.07),(-52,-47,-.15),(-99,29,-.20),(64,-51,-.17)]:
        add(D+'roadsigns_02',x,z,a)
        add('all/razorwire_01',x,z+2,a)
        add(D+'oildrum_down',x+2,z-.6,a-.3)
    # Cap earthworks with sandbags. Leave deliberate breaches on all major axes,
    # and keep the objective circles and the scripted pads unobstructed.
    def free(x,z):
        return (min(hypot(x-u,z-v) for u,v in points)>8.0 and
                min(hypot(x-u,z-v) for u,v in relays)>11.8 and
                min(hypot(x-u,z-v) for u,v in battery)>8.0 and
                min(hypot(x-u,z-v) for u,v in pickets)>3.4 and
                abs(x)>5 and abs(z)>5 and abs(x-88)>5 and abs(z+66)>5)
    for i,line in enumerate(lines):
        for j,((u,v),(q,r)) in enumerate(zip(line,line[1:])):
            dx,dz=q-u,r-v
            length=hypot(dx,dz)
            a=math.atan2(dz,dx)
            nx,nz=-dz/length,dx/length
            if (nx+nz)<0:nx,nz=-nx,-nz
            for k in range(int(length/4)):
                t=(k+.5)/int(length/4)
                x,z=u+t*dx,v+t*dz
                ex,ez=x+nx*4.85,z+nz*4.85
                if free(ex,ez):
                    add(D+'sandbags_01',ex,ez,a-A)
                    if k%4==1:add(D+'shovel_01',ex-nx,ez-nz,a-.3)
                    if k%4==2:add(D+'groundspike_01',ex+.45*nx,ez+.45*nz,a)
                bx,bz=x-nx*3,z-nz*3
                if free(bx,bz) and k%3==1:
                    add(D+'woodcrate_01',bx,bz,a)
                    add(D+'oildrum_down',bx+.9,bz-.55,a+.2)
                if (i+j+k)%5==2 and free(x,z):
                    add(D+'guard_debris_04',x,z,a)
    for i,(x,z,r) in enumerate(scars):
        if i%4==1:add(F+'smoke_01',x,z)
        if i in (0,7,11,15):
            add(F+'fire_01',x,z)
            add(F+'smoke_01',x+.2,z)
        for k in range(4):
            a=k*1.54+rng.random()*.6
            px,pz=x+cos(a)*r,z+sin(a)*r
            add(W+'rockdebris_0'+str(k%3+1),px,pz,a)
    # Distant masts, collapsed battery revetments and the port skyline to SW.
    for side in range(4):
        for i in range(17):
            u,v=i*17-136,rng.uniform(135,144)
            x,z=[(u,v),(v,u),(-u,-v),(-v,-u)][side]
            if side>=2 and i>6:
                add(rng.choice(['urban/factory/factory_wall_04','urban/pipes/smoke_stack_01',
                    'urban/apartment/apartment_wall_broken_01']),x,z,A*side)
                if i%3==1:add(F+'smoke_01',x,z)
            else:
                add(rng.choice([W+'rock_lg_01',W+'rock_lg_02',W+'tree_01',
                    'k5/sporechimney','k5/capillarytower']),x,z,A*side)
            if i%4==0:
                add('single_player_dxp/spd_04/spd_04_watchtower_01',x+7,z+6)
                add(F+'wind_light_01',x*.83,z*.83)
    return placed

def paint(out,x,z,cloud,grain):
    """Align the radar and diffuse textures to the excavations and convoy route."""
    from surface9 import mix,sat
    # Compute once at the 0.5 m ground pitch, inside the playable apron.
    ix=np.s_[232:792,232:792]
    trench,hole,road=profile(x[ix],z[ix])
    colour=out[ix].copy()
    grit=cloud[ix]*13+grain[ix]*6
    dirt=grit[:,:,None]
    colour=mix(colour,[68,66,68]+dirt,sat(7-road)*.79)
    colour=mix(colour,[123,109,88]+dirt,sat(1.0-abs(road-5.3))*.67)
    colour=mix(colour,[33,31,34]+dirt,sat(1.8-abs(road-2))*.67)
    colour=mix(colour,[19,22,32]+dirt,sat((1.05-hole)*3)*.84)
    colour=mix(colour,[156,134,103]+dirt,sat(1-abs(1.14-hole)*5)*.8)
    d=trench+.021*grit
    colour=mix(colour,[39,27,25]+dirt,sat((4.8-d)*.75))
    colour=mix(colour,[72,62,54]+dirt,sat((2.3-d)*1.3))
    colour=mix(colour,[180,151,108]+dirt,sat(1.4-abs(d-4.9))*.75)
    for u,v in relays+battery:
        r=np.hypot(x[ix]-u,z[ix]-v)
        colour=mix(colour,[49,50,53]+dirt,sat(10-r)*.87)
        colour=mix(colour,[181,129,69]+dirt,sat(.86-abs(r-7.5))*.83)
    out[ix]=colour

def decals(data):
    """Timber steps, treads, shell strikes and radial signalling pads."""
    from surface9 import mix,noise,sat,repeat
    names=[]
    rng=np.random.default_rng(140377)
    folder=data/'art/decals/k5'
    px=np.arange(512,dtype='f')+.5-256
    x,z=np.meshgrid(px,px)
    def N(d):return noise(rng,x,z,d)
    fine=N(1.3)
    mid=N(8)
    coarse=N(34)
    grain=.35*coarse+.47*mid+.18*fine
    edge=sat((254-np.maximum(abs(x),abs(z)))/22)
    def save(name,col,alpha):
        arr=np.empty((*alpha.shape,4),'u1')
        arr[:,:,:3]=np.clip(col[:,:,::-1],0,255)
        arr[:,:,3]=(255*sat(alpha)*edge).astype('u1')
        (folder/(name+'.tga')).write_bytes(pack('BBB9xHHBB',0,0,2,512,512,32,8)+arr.tobytes())
        names.append('art/decals/k5/'+name)
    # 16 m-wide patch of duckboards with staggered broken slats and iron fasteners.
    u=x+mid*.54+np.sin(.02*z+x*.07)*1.1
    v=z+coarse*2.7
    a=np.floor(u/18)
    timber=np.sin(1.9*u+.72*mid+np.cos(z*.085)*.35)
    slat=repeat(u,18)
    length=45+np.sin(a*2.35)*5.5+np.sin(a*4.51)*4
    gap=np.maximum(abs(v)-length,2.4-slat)
    joist=abs(abs(v)-31)<4.8
    dirt=[42,34,32]+(grain*24+fine*4)[:,:,None]
    wood=[113,87,62]+(grain*19+fine*11+timber*8+9*np.sin(a*1.76))[:,:,None]
    dirt=mix(dirt,[67,47,37],joist*.88)
    dirt=mix(dirt,wood,sat(1-gap))
    dirt=mix(dirt,[159,143,120],(repeat(u-3.1,18)<1.17)*(gap<.1)*.52)
    dirt=mix(dirt,[28,25,24],(np.hypot(9-slat,abs(v)-31)<2.2)*.92)
    save('masts_planks',dirt,sat((106-abs(z)+grain*9)/48)*.95)
    # A divided ash road with intermittent amber line, scraped kerb and two tread bands.
    line=abs(z+.94*mid+2*np.sin(x*.021))
    wear=sat(.64+.46*grain+.19*fine)
    road=[69,67,65]+(grain*24+fine*9)[:,:,None]
    road=mix(road,[176,128,65],(abs(line-86)<2.6)*wear)
    road=mix(road,[200,189,145],(line<2.1)*(repeat(x,89)<22)*wear)
    grooves=abs(line-33)
    road=mix(road,[22,21,24],sat(13-grooves)*.67)
    road=mix(road,[111,96,79],(grooves<11)*(repeat(x+.22*grooves,9)<2.4)*wear)
    road=mix(road,[150,130,101],sat(3-abs(grooves-14))*wear*.38)
    save('masts_haul',road,sat((127-line+grain*18)/31)*.92)
    # Blast bowls, with a fretted lip and radial streaks of ejecta.
    a=np.arctan2(z,x)
    r=np.hypot(x,z)+13*grain+8*np.sin(8*a)+3*np.sin(14*a)
    streaks=np.maximum(0,np.cos(44*a+.17*mid)+np.sin(16*a))**3
    ash=[33,28,30]+(grain*21+fine*6)[:,:,None]
    ash=mix(ash,[97,79,63]+(grain*38)[:,:,None],sat((r-59)/48))
    ash=mix(ash,[166,124,81],sat(1-abs(r-116)/26)*wear*.79)
    ash=mix(ash,[28,25,30],sat(streaks*.48)*.7)
    save('masts_blast',ash,sat((210-r+streaks*6)/85)*.93)
    # Bright angular sectors identify the active mast pads and the gun carriage apron.
    r=np.hypot(x,z)
    a=np.arctan2(z,x)/pi*12
    seam=(repeat(a,1)<.021)|(abs(r-107)<1.4)
    iron=[74,73,71]+(grain*18+fine*7)[:,:,None]
    iron=mix(iron,[28,29,30],seam*.85)
    iron=mix(iron,[35,31,29],(abs(r-148)<14)*.9)
    iron=mix(iron,[240,168,74],(abs(r-148)<13)*(repeat(3*a-.047*r,1)<.24)*wear)
    iron=mix(iron,[197,193,172],((abs(r-128)<1.5)|(abs(r-166)<2.3))*wear)
    iron=mix(iron,[228,186,99],(abs(r-109)<7)*(repeat(a,6)<.2)*wear)
    save('masts_pad',iron,sat((209-r+grain*14)/34)*.94)
    return names

def layers():
    under=[]
    over=[]
    def lay(layer,x,z,k,size,a=0):
        layer.append((x,z,k,size/512,a))
    for x in range(-120,128,24):lay(under,x,0,6,29)
    for z in range(-84,128,24):
        if z>0:lay(under,88,z,6,29,A)
        if z<0:lay(under,-86,z,6,29,A)
    for x in (-76,-52,-28):lay(under,x,-66,6,29)
    for x in (60,84):lay(under,x,72,6,29)
    for line in lines:
        for (u,v),(q,r) in zip(line,line[1:]):
            dx,dz=q-u,r-v
            a=math.atan2(dz,dx)
            pieces=math.ceil(hypot(dx,dz)/14)
            for k in range(pieces):
                t=(k+.5)/pieces
                lay(over,u+t*dx,v+t*dz,5,16,a)
    for i,(x,z,r) in enumerate(scars):lay(over,x,z,7,4.2*r,-.32*i)
    for x,z in relays:lay(over,x,z,8,26)
    for x,z in battery:lay(over,x,z,8,19,.17)
    return under,over

def verify(data,fields,rows,names,starts,points):
    """Check the serialized grid, not just the input list of lots."""
    from world3d import vals
    assert fields['DATATTYP']==terrain_types()
    foot=np.frombuffer(fields['DATATTYP'],dtype='u1',count=129**2,offset=12)
    cover=np.frombuffer(fields['DATATTYP'],dtype='u1',offset=20+129**2).reshape(129,129)
    height=np.frombuffer(fields['DATAHMAP'],dtype='u1',offset=8).reshape(257,257)
    assert set(foot)=={1,2} and set(cover.ravel())=={0,1,2}
    assert len(points)==17
    for x,z in relays+battery:
        i,j=128+x//2,128+z//2
        assert np.all(height[j-2:j+3,i-2:i+3]==80),(x,z)
        assert not cover[j-64,i-64]
    for x,z in pickets:
        assert cover[64+z//2,64+x//2]==2,(x,z)
    for t,n,r,b,p in rows:
        if t!='DATAENTI':continue
        uid,ref=vals(b,0,'II')
        x,y,z=vals(b,44,'3f')
        if 'gameplay' in names[ref] or 'ambient_fx' in names[ref]:continue
        for u,v in relays+battery+pickets:
            reserve=11 if (u,v) in relays else 7 if (u,v) in battery else 3
            assert hypot(x-u,z-v)>reserve,(u,v,x,z,names[ref])
    # The large vehicle footprint has a continuous route to every objective,
    # including both firing pads. The rear squad has a narrower trench.
    clearance=np.frombuffer(fields['DATAPRMP'],dtype='u1',offset=20).reshape(128,128)
    def cell(pos):return tuple(int(64+i//2) for i in pos)
    for width in (7,5):
        todo=[cell(starts[0])]
        seen=set()
        while todo:
            x,z=todo.pop()
            if (x,z) in seen or min(x,z)<0 or max(x,z)>=128 or clearance[z,x]<width:
                continue
            seen.add((x,z))
            todo.extend(((x-1,z),(x+1,z),(x,z-1),(x,z+1)))
        required=starts+points+relays+battery+(pickets if width==5 else pickets[:2])
        for pos in required:
            assert cell(pos) in seen,(pos,width)
    for label in ('planks','haul','blast','pad'):
        key='art/decals/k5/masts_'+label
        assert key.encode() in fields['DATASMAP']
        assert (data/(key+'.tga')).stat().st_size==18+512*512*4
    print('MASTS PASS - 2 relay clearings, 2 artillery pads, 3 entrenched pickets and 17 reachable objectives')
