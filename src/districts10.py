"""Noncombat dressing for the three inner K5 routes. All solid landmarks stay inside
an existing block or beyond the playable apron. The occupied lanes are unchanged."""
from math import sin,cos,pi,hypot
import random


# North-east starts with an abandoned aid post, the opposite end of the route
# still has a manned garrison. These table entries replace the usual random
# infestation inside individual 16 m sectors, never the nearby passable lanes.
posts={
    1:{
        (-104,-40):('watch',0), (-88,-40):('pump',0),
        (-72,-40):('burst',0), (-56,-40):('field',0),
        (72,-40):('garage',2), (88,-40):('bus',2),
        (8,40):('burst',2), (40,8):('wreck',2),
        (72,40):('evac',2), (88,40):('aid',2), (104,40):('garage',2),
        (-24,-88):('ammo',0), (-40,-8):('field',0)
    },
    2:{
        (-40,-88):('ammo',-1), (-40,-72):('field',-1),
        (-40,-56):('quarantine',-1), (-40,-40):('hothouse',-1),
        (-40,72):('wreck',-1), (40,-24):('hothouse',1),
        (40,40):('quarantine',1), (40,56):('evac',1),
        (40,72):('garden',1), (40,88):('aid',1),
        (-88,-8):('watch',0), (72,-8):('bus',1),
        (88,8):('wreck',1), (-8,-56):('garden',0)
    }
}

def guard_post(add,j,x,z):
    role,turn=posts[j][x,z]
    A=pi/2
    c,s=round(cos(A*turn)),round(sin(A*turn))
    rng=random.Random(74117+37*x+z+j)
    D='urban/dressing/dressing_'
    F='ambient_fx/'
    P='urban/pipes/pipes_'
    H='single_player_dxp/spo_03/spo_03_pumphouse_'
    C='urban/conservatory/'
    V='imperial/corruption/corruption_'
    N='paradise/'
    def put(model,u,v,a=0):
        assert abs(u)<=7.6 and abs(v)<=7.6
        add(model,x+c*u-s*v,z+s*u+c*v,turn*A+a)
    def crates(u,v):
        for i,k in enumerate((0,1,2)):
            put(D+'woodcrate_01',u+1.31*k,v+rng.uniform(-.17,.17),rng.uniform(-.18,.18))
        put(D+'oildrum_stack',u+1,v+1.6,.18)
    def lamp(u,v,colour):
        put(D+'lamppost_lit_01',u,v,pi)
        put(F+colour+'_light_01',u,v-.75)
    def fence():
        for u in (-4.2,0,4.2):
            put(D+'sandbags_01',u,5.25,A+rng.uniform(-.05,.05))
        put('all/razorwire_01',-2.7,6.85,-.03)
        put(D+'roadsigns_02',6.9,5.1,.05)
    if role=='watch':
        put('urban/watchtower/watchtower_01',-2,-2,.1)
        put(D+'banner_01',-5,0,A)
        put(D+'powerpoles_01',-6,-5,.08)
        put(D+'shippingcontainer_01',5,-3,.03)
        lamp(1,2,'yellow')
        crates(2,1.8)
        fence()
    elif role=='field':
        # No gameplay turret here. The Guard abandoned the emplaced guns.
        put(D+'bunker_01',-2,-1,.12)
        put(D+'banner_01',-5,.6,A)
        put(D+'sandbags_03',3.3,-4.2,.27)
        put('all/all_tank_trap_01',5.9,-4.1,.28)
        lamp(-5.3,-2.1,'red')
        crates(2,1)
        fence()
    elif role=='pump':
        put(H+'wall_01',0,-2.2)
        put(H+'pipe_01',-4,-.23,-A)
        put(P+'building_01',1,4.9)
        put(F+'steam_01',-3,3.8)
        put(D+'guard_debris_01',4,4,.35)
        lamp(-6,4.4,'red')
    elif role=='burst':
        put(H+'wall_broken_02',.1,-1.2)
        put(H+'pipe_01',2.45,-1.7)
        put(V+'tentacle_04',2.2,3.3,-.59)
        put(V+'tentacle_09',4,1.2,.4)
        put(V+'bubble_quad_01',4.4,4.4,.15)
        put(V+'bubble_double_01',-2,4,0)
        put(D+'powerpoles_down',6,2,.22)
        put(F+'steam_01',1.8,4)
        put(F+'red_light_01',2,3)
    elif role=='garage':
        put(P+'building_01',-5,-3)
        put(P+'10m_01',-5,-3)
        put(P+'support_01',.5,-3)
        put(P+'bend_03',7,-3,pi)
        put(F+'steam_01',4.5,-2.6)
        put(D+'shippingcontainer_03',-2,3.7,A)
        put(D+'oildrum_stack',3,2,.08)
        put(D+'roadsigns_03',5,4.5,-.4)
        lamp(-6,2.4,'yellow')
    elif role=='ammo':
        for q in (-4.6,-.7,3.3):
            put(D+'shippingcontainer_0'+str(rng.randint(1,3)),q,-2.8,.07)
        put(D+'powerpoles_01',6.7,-3.1)
        lamp(6,3,'yellow')
        crates(-5,2)
        crates(0,3.1)
        put(D+'roadsigns_01',-6.5,4.55,.14)
    elif role=='quarantine':
        put(C+'conservatory_gate_01',0,-3.1)
        put(C+'planter_edge_01',-3,2)
        put(D+'bench_01',-3,1.6,.1)
        put(D+'lamppost_down_01',4.1,2.4,pi)
        put(D+'guard_debris_01',-.5,1.4,.72)
        lamp(-5.6,2,'red')
        fence()
    elif role=='hothouse':
        put(C+'conservatory_wall_bent_01',-2.2,-4.5)
        put(C+'conservatory_centre_beam_01',3.7,-1.7)
        put(C+'planter_edge_01',-3,5)
        put(C+'planter_corner_01',5,5,A)
        put(N+'carnivorous_plant04',-1.6,1.6,.3)
        put(V+'bubble_triple_01',2.3,3,.18)
        put(V+'tentacle_09',3.8,2.8,.81)
        put(D+'woodcrate_01',-5.3,5.8)
        put(D+'oildrum_down',-3.8,5.6,.36)
        put(F+'wind_light_01',1,2.6)
    elif role=='garden':
        put(C+'conservatory_corner_01',-5,-4)
        put(C+'conservatory_wall_01',1.6,-4.5)
        put(C+'planter_edge_01',-1,4.95)
        put(C+'planter_corner_01',4.5,5,A)
        put(N+'carnivorous_plant02',2,1.4,.88)
        put(V+'bubble_triple_01',-3,1,.65)
        put(D+'lamppost_down_01',1.5,3.1,pi)
        put(D+'oildrum_down',5.3,2.3,1.1)
        put(F+'wind_light_01',-3,0)
    elif role=='evac':
        # The last queue, dropped belongings and a broken barrier at the loading bay.
        put(D+'roadsigns_01',-5.8,4.35,.04)
        put(D+'roadsigns_02',5.3,4.75,-.16)
        for u in (-4,.5):
            put(D+'bench_01',u,1,-.04)
            put(D+'bench_01',u,-3,-.17)
        put(D+'shippingcontainer_02',5,-2.6,.18)
        put(D+'woodcrate_01',2.7,2.5,-.72)
        put(D+'woodcrate_01',-4.25,-.6,.26)
        put(D+'guard_debris_04',-1.6,2.6,.51)
        put(D+'sandbags_01',-3,6.22,A)
        put(D+'sandbags_01',2.65,5.85,A-.31)
        lamp(-6.5,-4.6,'blue')
    elif role=='aid':
        put(D+'bunker_01',-3,-2,.15)
        put(D+'shippingcontainer_01',3.7,-2.18,-.09)
        put(D+'bench_01',1.5,4.9,.05)
        put(D+'banner_01',-5,-3.9,.84)
        put(D+'roadsigns_03',6.3,4.5,-.52)
        crates(-5.7,2.35)
        lamp(.3,1.8,'blue')
    elif role in ('bus','wreck'):
        # The hulk is environmental scenery: it neither fires nor stands in a lane.
        put('urban/military_vehicles/chimera_02',-.8,-.4,A+.21)
        put(D+'guard_debris_02',-4.2,-5,.05)
        put(D+'oildrum_down',3.05,3.85,.85)
        put(D+'lamppost_down_01',5.6,.7,pi)
        put(D+'roadsigns_03',-6.33,4,.1)
        put('all/carnage/carnage_guard_men_01',-3.5,4.4,-.09)
        if role=='wreck':
            put(F+'fire_01',-2,1.12)
            put(F+'smoke_01',-1,1.85)
            put(V+'tentacle_09',4,-4,.64)
            put(V+'bubble_triple_01',5.63,-3,.3)
        else:
            lamp(5.58,-4.37,'blue')
            crates(2.4,-5.84)
    else:
        raise ValueError(role)
    for k in range(8):
        t=k*pi/4+.2
        r=rng.uniform(6,7.3)
        part=(rng.choice([N+'tropical_fern01',N+'tropical_fern02',
              'jungle/jungle_dressing/jungle_drybush_01']) if j==2 else
              rng.choice([D+'ruble_01',D+'oildrum_down',D+'guard_debris_04']))
        put(part,r*cos(t),r*sin(t),t)

def colonies(j,add,centre,cells):
    assert j in (0,1,2,4)
    rng=random.Random(920110+j)
    P='urban/pipes/pipes_'
    D='urban/dressing/dressing_'
    V='imperial/corruption/corruption_'
    C='urban/conservatory/'
    F='ambient_fx/'
    N='paradise/'
    A=pi/2
    for i,cell in enumerate(cells):
        x,z=centre(*cell)
        if (x,z) in posts.get(j,{}):
            guard_post(add,j,x,z)
            continue
        ring=1 if (x*z>=0) else -1
        a=A if j==2 else (0 if j==1 else (A if abs(z)<abs(x) else 0))
        c,s=round(cos(a)),round(sin(a))
        def put(name,u,v,b=0):
            assert max(abs(u),abs(v))<=7
            add(name,x+u*c-v*s,z+v*c+u*s,a+b)
        if j==0:
            # Outer conduit, vent banks and a pulsing nest on the inner rim.
            v=6 if (x*s-z*c)<0 else -6
            put(P+'10m_01',0,v,A)
            put(P+'support_01',3,v,A)
            put(P+'bend_01',-5,v,pi)
            put(V+'bubble_triple_01',1,-v,.21)
            if i%2==1:put(V+'tentacle_04',-4,-v,.8*i)
            if i%4==0:put(F+'steam_01',-5,v)
            scatter=[N+'volcanic_rock_small01',V+'bubble_double_01',D+'twistedmetal_01']
        elif j==1:
            # Loading platforms interrupted by breached holding tanks.
            put('urban/concrete_fence/concrete_fence_end_01',-6,5,A)
            put(P+'03m_01',-5,2,-A)
            if i%3==0:
                put(P+'building_01',3,-5,pi)
                put(F+'steam_01',2,-4)
            elif i%3==1:
                put(D+'shippingcontainer_02',3,-5,.13)
                put(D+'oildrum_stack',-3,-5)
            else:
                put(V+'tentacle_04',3,-5,-.31)
                put(V+'bubble_quad_01',-2,-5)
            put(D+'powerpoles_01',-6,-6,.06)
            scatter=[D+'oildrum_down',D+'corrugated_board_01',V+'bubble_double_01']
        elif j==2:
            # Greenhouse trellises are still visible under the new spore beds.
            put(C+'planter_edge_01',0,-6,0)
            put(C+'planter_corner_01',-5,-6,A)
            put(C+'conservatory_corner_01' if i%3==0 else N+'tropical_tree_destroyed01',-5,5,.12)
            put(N+'carnivorous_plant0'+str(1+i%3),2,-4,.23*i)
            if i%3==1:put(V+'tentacle_04',-4,-4,.4*i)
            scatter=[N+'tropical_fern01',N+'tropical_fern02','jungle/jungle_dressing/jungle_drybush_01',V+'bubble_double_01']
        else:
            # Last listening posts. Some are held, others have fallen silent.
            if i%3==2:
                put('urban/military_vehicles/chimera_02',2,-5,.34)
                put(D+'lamppost_down_01',-4,-5,.73)
                put(F+'smoke_01',2,-4)
            elif i%3==1:
                put(D+'bunker_01',-4,-4,.15)
                put(D+'banner_01',-6,-1,.37)
            else:
                put(D+'shippingcontainer_03',3,-5,-.35)
                put(D+'oildrum_stack',-4,-5,.28)
            put(D+'sandbags_02',1,6,.22)
            put('all/razorwire_02',-4,6,.22)
            put(D+'powerpoles_01',6,1,-.38)
            scatter=[D+'oildrum_down',D+'twistedmetal_01',N+'volcanic_rock_small01',D+'woodcrate_01']
        for k in range(6 if j!=2 else 11):
            angle=k*2.4+.2*i
            r=rng.uniform(4.4,6.99)
            put(rng.choice(scatter),r*cos(angle),r*sin(angle),angle*ring)
    # Bespoke perimeter skyline. Stagger the low, middle and tall silhouettes.
    skyline={0:['k5/capillarytower','urban/pipes/smoke_stack_01',P+'building_01'],
             1:['urban/factory/factory_wall_04','urban/pipes/smoke_stack_01',D+'shippingcontainer_02'],
             2:[N+'tropical_tree_group01',C+'conservatory_wall_bent_01',N+'tropical_tree_destroyed01'],
             4:['urban/defensive_wall/defensive_wall_broken_02',D+'powerpoles_01','urban/factory/factory_corner_01']}[j]
    for side in range(4):
        for k in range(14):
            u,v=k*19-122+rng.uniform(-2,2),rng.uniform(134,139)
            x,z=[(u,v),(v,u),(-u,-v),(-v,-u)][side]
            add(skyline[(k+side)%3],x,z,A*side)
            if (k+side)%4==2:add(F+['steam_01','steam_01','wind_light_01','','smoke_01'][j],x+1,z-1)
