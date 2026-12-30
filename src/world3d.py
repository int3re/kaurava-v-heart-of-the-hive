"""Procedural world and five pickable areas in Relic's Chunky model format."""
from chunks import read,parts,walk,get,s,vals
import struct,math
from math import sin,cos,pi,sqrt
def pack(fmt,*v): return struct.pack('<'+fmt,*v)
def integer(x):return pack('I',x)
def string(x):
    b=x.encode('ascii') if type(x)==str else x
    return integer(len(b))+b
def chunk(tag,ver,d,n=b''):
    if type(n)==str:n=n.encode()+b'\0'
    return pack('8sIII',tag.encode(),ver,len(d),len(n))+n+d
header=b'Relic Chunky\r\n\x1a\x00'+integer(1)*2
IDENT=(1,0,0,0,1,0,0,0,1)
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def mul(a,k):return tuple(x*k for x in a)
def unit(v):return mul(v,1/sqrt(sum(x*x for x in v)))
def cross(a,b):
    x,y,z=a;u,v,w=b
    return y*w-z*v,z*u-x*w,x*v-y*u
C=(-.928,1.426,11.864)
R=.48
eye=(-3.42081475,4.82730865,18.2020874)
front=unit(add(eye,mul(C,-1)))
left=unit(cross((0,1,0),front))
up=cross(front,left)
ids=['k5_hive','k5_pool','k5_ruins','k5_wastes','k5_spores']
# The playable graph is a wheel. In clockwise screen order every outer
# province borders both of its actual neighbours and the Hive. The WHMs,
# picker polygons, map anchors and two zoomed overlays share these seams.
RIM=('k5_ruins','k5_pool','k5_wastes','k5_spores')
SECTORS=24
HIVE_ROWS=7
RIM_ROWS=36
def direction(turn,z):
    # Split the difference between the two viewing angles so the west
    # stays clear of the limb on approach and the east remains clickable.
    a=turn*pi/2
    az=a+.042*sin(3*a+9*z)+.021*sin(5*a-17*z)+.029*sin(4*z)
    return add(mul(hub,cos(z)),mul(add(mul(west,sin(az)),mul(north,cos(az))),sin(z)))
def boundary(turn):
    a=turn*pi/2
    return .365-.026*cos(4*a)+.014*sin(5*a)+.010*sin(9*a)-.040*sin(a)
def longitude(j,t):
    return RIM.index(ids[j])+t if j else 4*t
def site_normal(j):
    if not j:return hub
    turn,z={'k5_ruins':(.47,.82),'k5_pool':(1.485,.79),
            'k5_wastes':(2.515,.78),'k5_spores':(3.55,.858)}[ids[j]]
    return direction(turn,z)
def anchor(j):
    normal=site_normal(j)
    pos=add(C,mul(normal,R+.025))
    tangent=unit(cross(up,normal))
    v=cross(normal,tangent)
    return string('mrkr_'+ids[j]+'_cmd')+integer(0)+pack('12f',*tangent,*v,*normal,*pos)
def markers():
    return b''.join(anchor(i) for i in range(5))
def modelbounds(vs):
    lo=tuple(map(min,zip(*vs)));hi=tuple(map(max,zip(*vs)))
    c=mul(add(lo,hi),.5);r=mul(add(hi,mul(lo,-1)),.5)
    bvol=chunk('DATABVOL',2,pack('B15f',1,*c,*r,*IDENT))
    return c,r,bvol,pack('6f',*lo,*hi)
def geometry(j):
    vs=[];ns=[];uv=[];idx=[]
    cols,rows=(SECTORS,RIM_ROWS) if j else (4*SECTORS,HIVE_ROWS)
    for v in range(rows+1):
        for u in range(cols+1):
            t=longitude(j,u/cols)
            seam=boundary(t)
            z=seam+(pi-seam)*v/rows if j else seam*v/rows
            e=direction(t,z)
            ns.append(e);vs.append(add(C,mul(e,R)))
            dot=lambda axis:sum(a*b for a,b in zip(e,axis))
            uv.append((.5-.485*dot(left),.5+.485*dot(up)))
            if v and u:
                a=len(vs)-1;b=a-1;c=a-cols-1;d=c-1
                # A pole is a fan. Do not emit its second collapsed triangle.
                if j or v>1: idx.extend([d,c,a])
                if not j or v<rows: idx.extend([d,a,b])
    return vs,ns,uv,idx
def mesh(name,vs,ns,uv,idx,mat):
    c,r,bvol,bbox=modelbounds(vs)
    b=pack('IB5I',2,1,len(vs)//3,0,0,len(vs),37)
    for arr in (vs,ns,uv): b+=b''.join(pack(str(len(v))+'f',*v) for v in arr)
    b+=pack('II',0,1)+string(mat)+integer(len(idx))+pack(str(len(idx))+'H',*idx)+pack('HHIIII',0,len(vs),0,0,0,0)
    return chunk('FOLDMSLC',1,chunk('DATADATA',2,b)+bvol,name)
def material():
    target='art/ui/3d_models/texture_share/k5_veins'
    # Preserve DE's channel layout. Redirect diffuse and emissive channels to the new texture.
    ext=chunk('FOLDSTXT',1,b'',target)
    template=next(d for k,n,v,d,p in walk(read('shakun_coast')) if k=='FOLDSHDR')
    m=b''
    for k,n,v,d,p in parts(template):
        if k=='DATACHAN' and vals(d,12,'I')[0]:
            old,end=s(d,12)
            if old.endswith('_spc'):
                ext+=chunk('FOLDSTXT',1,b'',old)
            else:
                d=d[:12]+string(target)+d[end:]
        m+=chunk(k,v,d,n)
    return ext+chunk('FOLDSHDR',1,m,'k5_skin')
# A separate corridor above the stock orbits. Both segments stop at their
# shared endpoint with zero velocity and acceleration. Only the second
# segment enters the visible frame, after Kaurava II has cleared the lane.
def transit(label,t):
    def ease(a,b):
        x=min(1.,max(0.,(t-a)/(b-a)))
        return x*x*x*(10+x*(-15+6*x))
    def between(a,b,u):
        if u==0:return a
        if u==1:return b
        return add(mul(a,1-u),mul(b,u))
    if label=='outro':
        # The exit camera starts below the map. Its motion is not a reversed intro.
        return between(C,(3.4,-8.6,13.8),ease(0,1))
    if label!='intro':raise ValueError(label)
    top=(3.20,5.75,7.40)
    if t<.66:
        return between((7.,15.2,6.6),top,ease(.28,.66))
    # Bend the last part away from II. The correction vanishes at both
    # endpoints, preserving the idle position, velocity and acceleration.
    x=ease(.66,1.)
    return add(between(top,C,x),mul((4.2,3.8,-3.3),x**5*(1-x)))
def flight_keys(label):
    # The stock map cameras use 322 ticks at 60 Hz and 161 at 30 Hz.
    # Both run for the same duration. Keep the end key exact on either path.
    frames=322
    return [(i/(frames-1),*transit(label,i/(frames-1))) for i in range(frames)]

# Outward axes, respectively the stock DATACAMS view and our attack view.
# The old straight push along the stock axis left Kaurava II behind V.
# Orbit to the west instead. The last radius retains the same apparent size.
OVERVIEW_BACK=unit((.041519156,.608760748,.792266692))
ATTACK_BACK=unit((-.74,.31,.59))

hub=unit(add(add(mul(front,.47),mul(ATTACK_BACK,.53)),mul(up,-.06)))
west=unit(cross((0,1,0),hub))
north=cross(hub,west)

def zoom_pose(t):
    u=t*t*(3-2*t)
    def angles(start):
        pitch=(1-u)*math.asin(start[1])+u*math.asin(ATTACK_BACK[1])
        yaw=(1-u)*math.atan2(start[0],start[2])+u*math.atan2(ATTACK_BACK[0],ATTACK_BACK[2])
        return pitch,yaw
    # Ease the *scale* of the planet, not just its distance. Keep the
    # planet's initial off-axis framing and centre it as the two axes align.
    pitch,yaw=angles(front)
    distance=math.dist(C,eye)**(1-u)*1.96**u
    position=add(C,mul((sin(yaw)*cos(pitch),sin(pitch),cos(yaw)*cos(pitch)),distance))
    pitch,yaw=angles(OVERVIEW_BACK)
    # Yaw about world Y, then pitch about local X. Unwrap at -pi so adjacent
    # quaternions remain in the same hemisphere as the stock overview.
    a,b=pitch/2,(yaw-pi)/2
    rotation=(sin(a)*cos(b),cos(a)*sin(b),-sin(a)*sin(b),cos(a)*cos(b))
    return position,rotation

def anim(name,label,bbox,planet):
    if not planet and label in ('intro','outro'):
        keys=flight_keys(label)
        d=pack('IfI',len(keys),len(keys)/60,1)+string(name)
        d+=integer(len(keys))+b''.join(pack('4f',*key) for key in keys)
        d+=pack('IB',0,1)
        # DATAANBV encloses the swept geometry. Static picking bounds, the
        # overview camera and the five resting commander markers stay put.
        axes=list(zip(*(k[1:] for k in keys)))
        bbox=pack('6f',*[op(axis)+direction*(R+.001)
                         for op,direction in ((min,-1),(max,1)) for axis in axes])
    else:
        d=pack('IfI',30,1.0,1)+string(name)+pack('IIB',0,0,1)
    d+=integer(1)+string(name)+pack('IIIIff',2,0,0,1,0,0 if planet else 1)
    d+=integer(1)+string('camera01')
    if label in ('camera_in','camera_out'):
        poses=[zoom_pose(i/30) for i in range(31)]
        if label=='camera_out':poses.reverse()
        for field,fmt in enumerate(('4f','5f')):
            d+=integer(len(poses))+b''.join(pack(fmt,i/30,*pose[field]) for i,pose in enumerate(poses))
    else:d+=pack('II',0,0)
    return chunk('FOLDANIM',3,chunk('DATADATA',2,d,label)+chunk('DATAANBV',1,bbox,label),label)
def whe(motions,c,r,planet):
    tree=actions=b''
    for key,label in motions.items():
        speed=1 if key in ['default','idle'] else 2
        mt=integer(1)+string(label)+pack('IBII',0,1,0,speed)+bytes(39)
        tree+=chunk('DATAMTON',4,mt,key)
        actions+=string(key)+integer(1)+string(key)+integer(3)+integer(0)
    ui=pack('I19f',1,r[0],r[2],c[0],c[2],*c,*r,*IDENT)
    defs=chunk('FOLDMTRE',3,tree)+chunk('DATAACTS',1,integer(len(motions))+actions)+chunk('DATASEUI',3,ui)
    return header+chunk('FOLDREBP',4,defs)
def build(data):
    path=data/'art/ui/3d_models';path.mkdir(parents=True,exist_ok=True)
    for j,name in enumerate(ids+['kaurava_v']):
        planet=j==5
        vs,ns,uv,idx=geometry(j%5)
        if planet:
            vs=[add(C,(0,0,0)),add(C,(.001,0,0)),add(C,(.001,.001,0))]
            ns,uv,idx=[front]*3,[(.5,.5)]*3,[0,1,2]
        c,r,vol,box=modelbounds(vs)
        sk=integer(1)+string(name)+pack('i7f',-1,*C,0,0,0,1)
        group=mesh(name,vs,ns,uv,idx,'k5_skin')
        group+=chunk('DATADATA',1,integer(1)+string(name)+pack('II',0,0))+vol
        anchors=markers() if planet else anchor(j)
        d=material()+chunk('DATASKEL',5,sk)+chunk('FOLDMSGR',1,group)
        d+=chunk('DATAMARK',1,integer(5 if planet else 1)+anchors)
        d+=chunk('DATACAMS',1,get('shakun_coast','DATACAMS'))
        motions={'default':'idle','die':'intro','thrown':'outro'}
        if planet:motions.update(camera_in='camera_in',camera_out='camera_out',idle='idle')
        for label in dict.fromkeys(motions.values()):d+=anim(name,label,box,planet)
        (path/(name+'.whm')).write_bytes(header+chunk('FOLDRSGM',4,d,name))
        (path/(name+'.whe')).write_bytes(whe(motions,c,r,planet))
    # Add commander anchors to the existing overview without changing the 31 stock markers.
    for model in ['meta_map_menu','meta_map_menu_low']:
        original=read(model)
        _,label,ver,body,_=next(r for r in parts(original,24) if r[0]=='FOLDRSGM')
        output=b''
        for k,n,v,d,p in parts(body):
            if k=='DATAMARK':d=integer(vals(d,0,'I')[0]+5)+d[4:]+markers()
            output+=chunk(k,v,d,n)
        (path/(model+'.whm')).write_bytes(header+chunk('FOLDRSGM',ver,output,label))
