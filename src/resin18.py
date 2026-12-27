"""Living resin on the ground around finished Tyranid structures."""
from pathlib import Path
import numpy as np
from surface9 import sat, mix, noise
from terrain13 import _tga
from world3d import chunk,header,integer,string

DIAMETERS=(16,21,26,31,36,41)
SRC=Path(__file__).with_name('K5Resin.scar')


def material(variant):
    # Grow a web from a nutrient-rich centre, taper its forks at the edge,
    # then light the wet ridges against a dark, porous membrane.
    rng=np.random.default_rng(18071+variant)
    u=np.arange(512,dtype='f')+.5-256
    x,z=np.meshgrid(u,u)
    def n(d):return noise(rng,x,z,d)
    fine=n(1.25)
    medium=n(9)
    ridges=n(31)*.72+n(15)*.37+medium*.2+n(4)*.11+fine*.045
    X=x+10*n(33)+3*medium
    Z=z+10*n(32)+3*n(10)
    r=np.hypot(X,Z)
    a=np.arctan2(Z,X)
    bends=.17*np.sin(.027*r+variant)+.065*np.cos(.058*r+2*a)
    arc=a+bends
    arms=9+2*variant
    warp=arms*arc+.41*np.sin(4*arc+1.6)+.19*np.sin(7*arc)
    stride=np.abs(np.sin(.5*warp))
    taper=sat((243-r)/164)
    root=stride*(1+.042*r)
    cord=np.exp(-np.square(root/(.17+1.08*taper)))
    fork=np.abs(np.sin(warp+1.55*np.sin(.046*r+arc)+.9*ridges))
    branch=np.exp(-np.square(fork*(3+.027*r)))
    thread=np.exp(-np.square((ridges-.21*medium)*10))
    lobes=17*np.sin(3*arc)+11*np.cos(5*arc+1)+7*np.cos(8*arc)
    skin=sat((158+lobes+20*ridges-r)/47)
    envelope=sat((233-r+8*medium)/26)*sat((250-np.hypot(x,z))/22)
    veins=np.maximum(cord,.55*branch+.24*thread)
    bead=.5+.5*np.cos(.23*r+4*medium+.13*ridges)
    blister=np.exp(-np.square((medium+.65*ridges-1.6)*2.1))
    height=1.6*cord+.77*branch+.14*thread+.82*ridges+.14*blister+.12*cord*bead+.025*fine
    dz,dx=np.gradient(height)
    slope=dx*.68+dz*.73
    light=sat(.48+1.9*slope)
    gloss=np.exp(-np.square((dx-.18)*8)-np.square((dz-.15)*8))
    alpha=envelope*sat(skin*.74+veins*(.72+.35*taper)+.22*thread+.08*blister)
    col=mix(np.array([37,6,16],'f'),[135,17,26],sat(.46+skin*.23+.25*ridges+.15*bead))
    col=mix(col,[179,34,32],cord*.82+branch*.3)
    col=mix(col,[235,86,57],thread*.31+cord*bead*.23)
    col*= (.36+1.19*light)[:,:,None]
    col+=((gloss*(95+29*bead)+9*fine)[:,:,None])*np.array([1,.84,.77],'f')
    return col,alpha


def event(variant,level):
    # A finite decal renews every 8 s. The last pulse fades after demolition,
    # even if a mission unloads or no longer schedules the campaign rule.
    fields={'spawn_outside_camera_view':'1.0','decal':'k5\\resin_'+str(variant),
            'decal_offset':'0.0','decal_lifetime':'9','decal_fade_in':'2',
            'decal_fade_out':'3','decal_texel_size':format(DIAMETERS[level-1]/512,'.7f')}
    payload=integer(len(fields))+b''.join(string(k)+string(v) for k,v in fields.items())
    return header+chunk('FOLDEVCT',1,chunk('DATAEVNT',3,payload,'k5_resin'))


def build(data):
    for sub in ('decals','events'):
        (data/'art'/sub/'k5').mkdir(exist_ok=True,parents=True)
    for variant in (0,1):
        _tga(data/f'art/decals/k5/resin_{variant}.tga',*material(variant))
        for level in range(1,len(DIAMETERS)+1):
            (data/f'art/events/k5/resin_{variant}_{level}.events').write_bytes(event(variant,level))
