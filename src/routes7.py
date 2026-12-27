"""Kaurava V map art. Decorative clips have no mouse handlers or additional hit areas."""
from selection import u,tag,place,packbits,num,scaled
from gfx import tags
from math import cos,sin,pi
def I(b):return int.from_bytes(b[:2],'little')
# Original pulse clip origin = (363.4,149.9) + (129.95,236.95) in a 1024 x 768 movie.
ORIGIN=(493.35,386.85)
def curve(a,b,c,d):
    return [tuple(round((1-t)**3*x+3*(1-t)**2*t*y+3*(1-t)*t*t*z+t**3*w,2)
             for x,y,z,w in zip(a,b,c,d)) for t in (j/80 for j in range(81))]
def routes(centres):
    ruins=centres['k5_ruins']; wastes=centres['k5_wastes']
    # Depart around the limb of Kaurava V and approach the gate west of Kaurava I.
    upper=curve(ruins,(115,334),(109,191),(199,189))+curve((199,189),(266,187),(338,146),(444,155))[1:]
    # Do not cut through the neighbouring planet or the moon below it.
    lower=curve(wastes,(248,447),(469,376),(628,451))
    return upper,lower
def diamond(x,y,r):
    return [(x,y-r),(x+r*.82,y),(x,y+r),(x-r*.82,y),(x,y-r)]
def line(id,paths,width,colour,origin=ORIGIN):
    coords=[[(round((x-origin[0])*20),round((y-origin[1])*20)) for x,y in path] for path in paths]
    xs,ys=zip(*(p for line in coords for p in line))
    bounds=(min(xs)-width,max(xs)+width,min(ys)-width,max(ys)+width)
    rect=packbits(num(16,5)+''.join(num(n,16) for n in bounds))
    bits=''
    for pts in coords:
        x,y=pts[0]
        bits+='001001'+num(16,5)+num(x,16)+num(y,16)+'1'
        for a,b in pts[1:]:
            if (a,b)!=(x,y):
                bits+='11'+num(14,4)+'1'+num(a-x,16)+num(b-y,16)
                x,y=a,b
    return tag(32,u(id)+rect+bytes([0,1])+u(width)+bytes.fromhex(colour)+bytes([1])+packbits(bits+'000000'))
def clip(symbol,content):
    return tag(39,u(symbol)+u(1)+content+u(64)+u(0))
def arc(x,y,r):
    return [(x+cos(i*pi/16)*r,y+sin(i*pi/16)*r) for i in range(33)]
def hive(old):
    # The stock pulse and disabled animations must keep their frame labels.
    # Give the travelling army a white pin in the race colour, reserving
    # the square crest for the actual stronghold at the top of the planet.
    file=b'k5sigil'
    defs=tag(1001,u(630)+old[1001,174][2:8]+bytes([len(file)])+file)
    shape=old[2,173]
    assert shape.count(b'\x43'+u(172))==1
    defs+=tag(2,u(631)+shape[2:].replace(b'\x43'+u(172),b'\x43'+u(630)))
    # Round caps on concentric strokes keep this marker legible down to 720p.
    defs+=line(645,[[(12,17),(16,28),(20,17),(12,17)],[(13,18),(16,25),(19,18)],[(15,18),(16,23),(17,18)]],30,'fffceeff',(0,0))
    defs+=line(646,[arc(16,10.4,3.8)],108,'ffffffff',(0,0))
    defs+=line(647,[arc(16,10.4,2.4)],111,'b53930ff',(0,0))
    defs+=clip(632,b''.join(place(i,i-644,0,0) for i in range(645,648)))
    pulse=old[39,176][2:]
    assert pulse.count(u(173))==1
    defs+=tag(39,u(633)+pulse.replace(u(173),u(632)))
    # Scale the existing 32-unit emblem to fit the 16-unit square used
    # by retail fortress markers. The game controls its enabled state.
    border=[(-7.65,-7.65),(7.65,-7.65),(7.65,7.65),(-7.65,7.65),(-7.65,-7.65)]
    defs+=line(635,[border],19,'ffefdaff',(0,0))
    crest=tag(26,b'\x06'+u(1)+u(631)+scaled(.5,-8,-8))+place(635,2,0,0)
    defs+=clip(636,crest)
    active=old[39,150][2:]
    assert active.count(u(149))==2
    defs+=tag(39,u(637)+active.replace(u(149),u(636)))
    return defs

def roads(centres):
    # Use the same endpoints as the warp lanes. Keep the two long diagonals
    # clear of the commander's pointer and the high-contrast junction at centre.
    nodes=dict(centres,k5_hive=(191,235))
    h,p,s,r,w='k5_hive','k5_pool','k5_spores','k5_ruins','k5_wastes'
    paths={
        (h,p):[],(h,s):[],(h,r):[],(h,w):[],
        (p,r):[],(s,w):[],
        (p,w):[(141,272),(154,292),(171,304),(188,306)],
        (s,r):[(235,258),(233,280),(221,298),(202,302)]
    }
    return {edge:[nodes[edge[0]],*via,nodes[edge[1]]] for edge,via in paths.items()}

def breathe(i,obj):
    # A slow, seamless 3.2-second alpha cycle at the native movie's 60 fps.
    frames=192
    seq=bytearray(u(i)+u(frames))
    for frame in range(frames):
        alpha=round(169-77*cos(2*pi*frame/frames))
        trans=packbits('01'+num(10,4)+num(256,10)*3+num(alpha,10))
        objref=b'\x0e'+u(1)+u(obj)+b'\0' if frame==0 else b'\x09'+u(1)
        seq+=tag(26,objref+trans)+u(64)
    return tag(39,bytes(seq)+u(0))

def surface(centres,limb,frontiers=()):
    defs=bytearray()
    content=bytearray()
    def layer(i,paths,width,rgba):
        defs.extend(line(i,paths,width,rgba,(0,0)))
        content.extend(place(i,i-649,0,0))
    # The star lights the upper-right rim. Feather outward across a few
    # translucent strokes projected onto the true tangent of the 3-D sphere.
    ring=[limb(i*pi/64) for i in range(129)]
    light=[limb(.10+i*.019) for i in range(104)]
    night=[limb(3.28+i*.021) for i in range(123)]
    # Subpixel falloff keeps the edge soft at both 1080p and 2160p. Use
    # progressively warmer, shorter arcs around the sun-facing crescent.
    haze=bytearray()
    for j in range(16):
        i=670+j
        width=478-26*j
        colour='4c92d0' if j<9 else '63b7de'
        defs+=line(i,[ring],width,colour+format(3+j,'02x'),(0,0))
        haze+=place(i,j+1,0,0)
    defs+=clip(650,haze)
    content.extend(place(650,1,0,0))
    layer(651,[ring],75,'75c9e72b')
    layer(652,[ring],62,'81d1f232')
    layer(653,[ring],52,'89dcf539')
    layer(654,[ring],45,'b9edff59')
    layer(655,[ring],17,'dffaff9b')
    layer(656,[night],67,'5b4c9425')
    layer(657,[light],85,'ffcb9833')
    layer(658,[light],22,'fff7d9a1')
    sun=bytearray()
    for j in range(9):
        i=686+j
        defs+=line(i,[light[3*j:len(light)-3*j]],260-20*j,'fea7650c',(0,0))
        sun+=place(i,j+1,0,0)
    defs+=clip(659,sun)
    defs+=breathe(660,659)
    defs+=clip(661,content+place(660,10,0,0))
    # The southern pass has a short overpass; no additional route junction
    # at that crossing. Pair each stroke with a thin dark roadbed.
    content.clear()
    paths=list(roads(centres).values())
    nodes=set([p[0] for p in paths]+[p[-1] for p in paths])
    patches=[arc(x,y,1.05) for x,y in sorted(nodes)]
    for i,group in ((662,paths[:-1]),(664,paths[-1:])):
        layer(i,group,49,'172032eb')
        layer(i+1,group,18,'f4f8eaf4')
    layer(666,patches,72,'111e2bf0')
    layer(667,patches,44,'fff9dfff')
    seams=b''.join(place(i,j+1,0,0) for j,i in enumerate(frontiers))
    defs+=clip(668,seams+content)
    items=place(661,65,0,0,'K5Atmosphere')+place(668,71,0,0,'K5Roads')
    items+=place(637,98,163,212,'stronghold_tyranids')
    return bytes(defs),items
def patch(sprite,centres):
    assert I(sprite)==141
    paths=routes(centres)
    ends=[pt for path in paths for pt in (path[0],path[-1])]
    rings=[diamond(x,y,5.5) for x,y in ends]
    drawings=line(640,paths,98,'396f9859')+line(641,paths,31,'c6f4fffb')
    drawings+=line(642,rings,70,'182532ff')+line(643,rings,30,'ffe2a3ff')
    # Nest the new strokes alongside the retail plate so alpha, show/hide, zoom
    # and frame changes continue to be driven by the existing movie clip.
    content=place(140,1,0,0)+b''.join(place(i,i-638,0,0) for i in range(640,644))
    drawings+=tag(39,u(644)+u(1)+content+u(64)+u(0))
    off=next(p for _,key,d,p in tags(sprite,4) if key==26 and d[:5]==bytes([6])+u(1)+u(140))
    return drawings,sprite[:off+3]+u(644)+sprite[off+5:]
