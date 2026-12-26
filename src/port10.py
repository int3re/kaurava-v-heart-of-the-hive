"""The breakwater. District edges align with 8 metre navigation cells.
The defenders use the SW approach. The avenue between the pylons stays open."""
from math import pi,cos,sin,hypot
import random
import numpy as np
from world3d import pack

# lower corner x,z and width, depth in metres
# Each lot is a solid piece of terrain. Low debris is outside only on the aprons.
lots=[
 (-72,16,24,16,'munitions'),(-88,32,16,8,'transport'),
 (-72,56,24,16,'tenement'),(-64,72,16,8,'chapel'),
 (-16,64,16,24,'power'),(-32,96,16,16,'factory'),
 (48,56,16,16,'tenement'),(64,48,16,8,'transport'),
 (80,32,16,8,'dispatch'),(112,16,16,16,'pier'),
 (56,-64,16,24,'factory'),(72,-48,16,8,'transport'),
 (88,-32,16,16,'power'),(32,-80,16,16,'tenement'),
 (16,-112,16,16,'pier'),(96,-128,24,8,'wall'),
 (-72,-56,16,16,'shrine'),(-112,-32,16,16,'dispatch'),
 (-72,-72,8,8,'wall'),(-120,-24,16,8,'transport'),
 (-128,72,8,24,'wall'),(120,72,8,16,'wall'),
 (-128,-120,8,24,'wall'),(56,-128,24,8,'wall'),
 (-32,16,8,16,'pillbox'),(16,-24,8,8,'pillbox')]
# New residential and industrial frontages. The aid station faces the arch.
lots+=[
 (-120,16,24,16,'workers'),(-96,16,16,16,'tenement'),(-64,32,16,8,'arcade'),
 (-120,-40,16,8,'arcade'),(-104,-48,16,16,'aid'),(-72,-40,16,8,'ambulance'),
 (64,32,16,8,'arcade'),(104,24,16,16,'workers'),
 (32,56,16,16,'workers'),(-56,80,16,8,'arcade'),
 (-16,96,16,16,'workers'),(-16,24,16,8,'arcade'),(-8,-40,16,8,'arcade'),
 (8,-64,16,16,'tenement'),(48,-80,16,16,'workers'),(72,-64,16,16,'munitions'),
 (80,-24,8,8,'pillbox'),(112,-32,16,16,'workers'),(-64,-128,24,8,'arcade'),
 (-40,120,24,8,'arcade'),(32,120,16,8,'wall'),(0,-128,24,8,'wall'),
 (120,-72,8,16,'wall'),(-128,40,8,24,'wall')]
# The industrial road at z=0 and the gate avenue must remain clear.
gate=(-80,-60)
def enlarge(base):
    result=base.repeat(2,0).repeat(2,1)
    for x,z,w,h,kind in lots:
        assert all(t%8==0 for t in (x,z,w,h))
        u,v=(128+x)//8,(128+z)//8
        shape=result[v:v+h//8,u:u+w//8]
        assert shape.shape==(h//8,w//8)
        shape[:]=True
    return result

def gap(x,z):
    return min(hypot(max(a-x,0,x-a-w),max(b-z,0,z-b-h)) for a,b,w,h,k in lots)
def dressing(add):
    rng=random.Random(51917)
    D='urban/dressing/dressing_'
    U='urban/'
    F='ambient_fx/'
    A=pi/2
    def wreck(x,z,a,lit):
        add(U+'military_vehicles/chimera_0'+str(rng.choice([1,2])),x,z,a)
        add(D+'oildrum_down',x+2.7,z-2.1,a+.46)
        add(D+'twistedmetal_01',x-2.2,z+2.8,a+.79)
        if lit:
            add(F+'fire_01',x-.75,z+.3)
            add(F+'smoke_01',x-1,z+.3)
    def rubble(x,z,n,R):
        for i in range(n):
            angle=rng.random()*pi*2;rad=rng.uniform(.8,R)
            k=rng.choice([U+'gothic_slums/gothic_random_bricks',D+'ruble_02',D+'ruble_01',D+'ruble_03',U+'cover/cover_rebar_01',
                D+'twistedmetal_01',D+'woodcrate_01',D+'corrugated_board_01',D+'oildrum_01'])
            add(k,x+rad*cos(angle),z+rad*sin(angle),rng.random()*pi*2)
    for i,(l,b,w,h,typ) in enumerate(lots):
        x,z=l+w/2,b+h/2
        a=A if h>w else 0
        if typ in ('tenement','power','factory') and w>=16:
            add('urban/apartment/apartment_wall_broken_02',x+w/2-2,z+2,A)
            add('urban/cathedral_deco/cathedral_deco_rubble_01',x+w/2-4,z-4,-A)
        if typ in ('tenement','factory','chapel','power','munitions'):
            wall,corner,junk={
              'tenement':('apartment/apartment_wall_broken_03','apartment/apartment_corner_01','apartment/apartment_wall_broken_01'),
              'factory':('factory/factory_wall_04','factory/factory_corner_01','factory/factory_wall_fall_01'),
              'chapel':('cathedral_deco/cathedral_deco_wall_01','cathedral_deco/cathedral_deco_corner_01','cathedral_deco/cathedral_deco_rubble_01'),
              'power':('government/government_broken_01','government/government_corner_01','government/government_rubble_01'),
              'munitions':('factory/factory_wall_02','factory/factory_corner_01','factory/factory_wall_fall_01')}[typ]
            add(U+corner,l+3,b+h-3,pi)
            add(U+wall,x+2,b+h-3,0)
            add(U+junk,l+3,z-2,-A)
            if typ=='power':add('urban/pipes/smoke_stack_01',l+w-4,b+4,0)
            if typ=='munitions':
                for off in (-4,1,6):add(D+'shippingcontainer_02',x+off,z-3,A)
            if typ=='chapel':add(U+'dressing/statue_human_01',x+3,z-2,.35)
            if typ=='tenement':
                add(U+'gothic_slums/gothic_slums_rubble_02',x+3,z-3,.6)
                add('imperial/corruption/corruption_tentacle_04',x-3,z-4,i*.77)
            if i%2==0:
                add(F+'fire_01',x+.6,z+1.1)
                add(F+'smoke_01',x,z+1)
            else:add(F+'steam_01',x,z-2)
            rubble(x,z,11,min(w,h)*.47)
        elif typ=='workers':
            add(U+'gothic_slums/gothic_slums_0'+str([1,2,3,5,6][i%5]),x+2,z+2,A*(i%4))
            add(U+'apartment/apartment_corner_02',l+3,b+3,A)
            add(U+'gothic_slums/gothic_slums_rubble_01',x+2,z-4,-.23)
            add(D+'lamppost_lit_01',l+w-2,b+2,pi)
            add(D+'bench_01',x+2,b+1.6,.15)
            add(D+'oildrum_down',l+w-2,z+2,.28)
            if i%2==1:
                add(F+'fire_01',x-3,z-3)
                add(F+'smoke_01',x-3,z-3)
            else:add('imperial/corruption/corruption_tentacle_04',x-4,z-1,1.27)
            rubble(x,z,10,6)
        elif typ=='arcade':
            add(U+'apartment/apartment_wall_broken_02',l+3,z+1,.04)
            add(U+'apartment/apartment_door_01',l+8,z+1,0)
            add(U+'apartment/apartment_wall_bent_01',l+13,z+1,-.09)
            add(D+'lamppost_down_01' if i%2 else D+'powerpoles_01',x+3,z-2.4,.05)
            add(D+'woodcrate_01',x-4,z-2,.35)
            rubble(x,z,6,3)
        elif typ=='ambulance':
            add(D+'sandbags_01',x-1,z+2,.16)
            add(D+'woodcrate_01',x+3,z-1,.21)
            add(D+'lamppost_lit_01',x+6,z+1,pi)
            add(D+'bench_01',x,z-1,-.17)
            rubble(x,z,4,3)
        elif typ=='shrine':
            # Leave the approach visible from the southern camera.
            add(U+'cathedral_deco/cathedral_deco_corner_01',l+w-3,b+4,A)
            add(U+'cathedral_deco/cathedral_deco_rubble_01',x-2,z+2,pi)
            add(U+'dressing/statue_human_01',x+1,z-3,.35)
            add(F+'fire_01',x+5,z+4)
            add(F+'smoke_01',x+5,z+4)
            rubble(x,z,10,6)
        elif typ=='aid':
            add(U+'government/government_broken_02',l+4,z,pi)
            add(U+'government/government_rubble_01',x+1,z+5,0)
            add(D+'banner_01',x+6,z+3,-A)
            add(D+'sandbags_03',x+3,z-5,-.05)
            add(D+'lamppost_lit_01',x+5,z-5,-A)
            add(F+'blue_light_01',x+6,z-4)
            for k in range(3):
                add(D+'woodcrate_01',x+k*1.6,z-3,.12*k)
                add(D+'oildrum_01',x-2,z+1.5*k,0)
            rubble(x-2,z,7,5)
        elif typ=='transport':
            wreck(x-3,z,.5+i*.2,i%3!=0)
            add(D+'shippingcontainer_03',x+4,z+1,-.28)
            add(D+'lamppost_down_01',x+4,z-2,.3)
            rubble(x,z,5,4)
        elif typ=='dispatch':
            add(D+'bunker_01',x,z,a+pi)
            add(D+'banner_01',x+4,z+1,pi)
            add('all/razorwire_02',x-2,z+3,.22)
            add(D+'sandbags_03',x+2,z+3,0)
            add(D+'oildrum_stack',x+2,z-3,0)
            rubble(x,z,4,3.8)
        elif typ=='pier':
            for j in range(3):add(D+'shippingcontainer_0'+str(j+1),x-5+j*5,z+2,A)
            add(D+'powerpoles_01',x+3,z-3,-.25)
            add(D+'oildrum_stack',x-3,z-3,1)
            rubble(x,z,7,5)
        elif typ=='pillbox':
            add(D+'sandbags_02',x,z-.3,.2)
            add('all/razorwire_01',x,z+2,.2)
            add(D+'roadsigns_02',x-2,z-2,-.25)
            add(D+'woodcrate_01',x+1,z-2,.12)
        else:
            for j in range(max(w,h)//8):
                u=l+4+(8*j if w>h else 0);v=b+4+(8*j if w<h else 0)
                add(U+'defensive_wall/defensive_wall_broken_0'+str(1+j%2),u,v,a)
                rubble(u,v,3,3)
    # Last line. The crossing itself remains navigable.
    x,z=gate
    add(D+'gatehouse_archway_01',x,z,0)
    for side in (-1,1):
        u=x+side*11
        add(U+'defensive_wall/defensive_wall_corner_01',u,z+1,A*side)
        add(D+'banner_01',u,z+4,pi)
        add(D+'lamppost_lit_01',u-side*1.6,z+3.1,side*.4)
        add(F+'blue_light_01',u-side*2,z+2)
        for k in range(3):
            add('all/all_tank_trap_01',u+side*3*k,z+8+k*.7,-.2)
            add(D+'sandbags_01',u+side*3*k,z+5+k*.7,0)
    # Block interiors are reached from the existing breakwater; leave the cross streets open.
    for i,(x,z) in enumerate([(-84,-23),(-52,-24),(-22,-81),(22,74),(49,24),(86,25)]):
        add(D+'lamppost_lit_01',x+4,z-6,pi if i%2 else 0)
        add(D+'roadsigns_01',x-4,z-5,-.4)
        add('all/razorwire_02',x,z-5,.08)
        rubble(x+1,z-3,4,4)
    # Street furniture frames the approaches without closing a production pad.
    for i,(x,z) in enumerate([(-110,15),(-37,-16),(38,14),(74,16),(15,68),(-15,-100),(-16,-65),(-51,16),(101,18),(43,-16)]):
        add(D+'lamppost_lit_01',x,z,.17 if z<0 else pi)
        add(D+'ruble_01',x-1,z+.8,rng.random()*pi)
        add(D+'oildrum_down' if i%2 else D+'corrugated_board_01',x+2,z,rng.random()*pi)
    for i,(x,z) in enumerate([(-117,120),(-99,127),(111,-118),(112,119),(-54,120),(123,54),(-116,-81),(70,-116),(-72,110),(75,127)]):
        add(D+'ruble_03',x,z,-.66)
        add(D+'lamppost_down_01',x+2,z-1,.88)
        add(D+'corrugated_board_01',x,z+1,.78)
    # Horizon, including the evacuated dockyard and the blackened hab blocks.
    for i in range(4):
        for k in range(15):
            u,v=k*19-136,137+rng.uniform(0,7)
            x,z=[(u,v),(v,u),(-u,-v),(-v,-u)][i]
            add(U+rng.choice(['gothic_slums/gothic_slums_03','factory/factory_wall_04','government/government_broken_01','apartment/apartment_wall_broken_01']),x,z,A*i)
            if (i+k)%4==2:add(F+'smoke_01',x,z)

def textures(data):
    """Tileable strips of cracked paving, scorched impacts and wheel marks."""
    from surface9 import sat,noise,mix
    root=data/'art/decals/k5'
    px=(np.arange(512,dtype='f')+.5)-256
    x,z=np.meshgrid(px,px)
    rng=np.random.default_rng(601)
    def N(d):return noise(rng,x,z,d)
    fine=N(1.1)
    dust=N(51)*.73+N(13)*.32+N(4)*.21
    edge=sat((250-np.maximum(abs(x),abs(z)))/48)
    names=[]
    def write(name,rgb,alpha):
        arr=np.empty((512,512,4),'u1')
        arr[:,:,:3]=np.clip(rgb[:,:,::-1],0,255)
        arr[:,:,3]=(255*sat(alpha)*edge).astype('u1')
        (root/(name+'.tga')).write_bytes(pack('BBB9xHHBB',0,0,2,512,512,32,8)+arr.tobytes())
        names.append('art/decals/k5/'+name)
    slab=np.array([87,78,71],dtype='f')+(23*dust+13*fine)[:,:,None]
    X=x+N(6)*1.75+N(34)*.6
    Z=z+N(7)*1.55
    line=(abs((X+22)%44-22)<1.5)|(abs((Z+32)%64-32)<1.7)
    slab=mix(slab,[23,20,20],line*.85)
    slab=mix(slab,[33,31,34],sat(.74-np.abs(N(24)*8+N(3))))
    slab=mix(slab,[137,122,98],sat((fine+N(5)*.8-1)*.52))
    write('port_blocks',slab,.86+fine*.18)
    r=np.hypot(X,Z)+N(11)*6+dust*8
    out=np.array([36,31,32],dtype='f')+(dust*14+fine*10)[:,:,None]
    out=mix(out,[127,99,69],sat(1-abs(r-87)/25)*sat(.58+fine*.28))
    out=mix(out,[25,21,24],sat(1-r/88))
    out=mix(out,[76,54,51],sat(dust+.3))
    write('port_ash',out,sat((200-r)*.009+fine*.07))
    skid=(abs(abs(Z+np.sin(x/110)*16)-42)<14)&(abs((X+5)%10-5)<3.7)
    write('port_tracks',np.full_like(out,19),skid*sat(.79+.23*dust+fine*.23))
    return names
def layers(centre,plan):
    under=[];over=[]
    rng=random.Random(976)
    for x,z,w,h,kind in lots:
        u,v=x+w/2,z+h/2
        under.append((u,v,5,(max(w,h)+19)/512,0))
        over.append((u,v,6,rng.uniform(17,30)/512,rng.uniform(-6,0)))
        if kind in ('tenement','power','chapel'):over.append((u+2,v-2,2,33/512,rng.uniform(-6,0)))
    for i,a in enumerate(plan):
        x,z=centre(*a)
        under.append((x,z,5,33/512,0))
    for x,z in [(-92,119),(-114,92),(-90,-113),(-50,-116),(94,113),(114,91),(111,-90),(79,-114),(117,34),(-112,33),(-43,109),(20,-91),(7,96),(17,0),(-107,-15),(87,-13)]:
        under.append((x,z,5,39/512,0))
        over.append((x+1,z-1,6,16/512,rng.uniform(-2,0)))
    for x,z in [(-79,-45),(-25,0),(13,6),(78,-65),(-12,87),(26,60),(-107,-25),(-46,86),(96,78),(5,-112)]:
        over.append((x,z,6,rng.uniform(12,21)/512,rng.uniform(-4,0)))
    for x,z,a in [(-81,-60,pi/2),(-79,-32,pi/2),(-55,0,.03),(-30,-1,-.12),(58,-79,.22),(78,-50,pi/2),(2,40,pi/2),(87,82,.07),(55,78,-.14)]:
        over.append((x,z,7,35/512,a))
    return under,over
