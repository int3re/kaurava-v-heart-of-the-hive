"""Short lived, overlapping capillary knots on existing solo colony links."""
import numpy as np
from surface9 import sat, mix, noise
from terrain13 import _tga
from world3d import chunk,header,integer,string


SIZE = 128
WIDTH = 7.5


def skin(variant):
    # The world decal API gives a position, not a tangent. Give every knot
    # curved, tapered roots on all sides. Overlap the fleshy centres. The
    # visible direction of travel comes from the order of the world samples.
    rng = np.random.default_rng(192600+variant)
    line = np.arange(SIZE,dtype='f')+.5-SIZE/2
    x,z = np.meshgrid(line,line)

    def jitter(d):
        return noise(rng,x,z,d)

    u = x + 1.94*jitter(14) + .43*jitter(3)
    v = z + 1.94*jitter(14) + .43*jitter(3)
    r = np.hypot(u,v)
    angle = np.arctan2(v,u)
    grain = jitter(1.1)
    film = sat((37.5-r+3.1*jitter(13))/14)
    cords = np.zeros_like(u)
    rib = np.zeros_like(u)
    seam = np.zeros_like(u)
    sheath = np.zeros_like(u)
    for i in range(10):
        rad = (i+rng.uniform(-.27,.27)+.48*variant)*np.pi/5
        a,b = np.cos(rad),np.sin(rad)
        along = a*u+b*v
        reach = rng.uniform(43.,62.)
        t = sat(along/reach)
        width = rng.uniform(4.4,8.5)*(1-t**1.3)+.45
        curve = rng.uniform(-5.,5.)*np.sin(4.5*t)+2.4*np.sin(10*t+.54*i)
        d = (a*v-b*u-curve)/width
        taper = sat((reach-along)/4)*sat((along+4)/9)
        branch = np.sqrt(sat(1-d*d))*taper
        ribs = sat(.28+.74*np.cos(.85*along-2.9*np.abs(d)))
        rib = np.maximum(rib,branch*ribs*sat((width-2)*.6))
        cords = np.maximum(cords,branch)
        seam = np.maximum(seam,taper*np.exp(-np.square(4*d)))
        sheath = np.maximum(sheath,taper*np.exp(-.4*d*d))

    # A segmented keratin rim surrounds the soft, bifurcating vessels.
    curl = np.sin(7*angle+.04*r+variant)
    node = sat((16.4+3.1*curl-r)/9.)
    groove = np.exp(-np.square((r-12+1.9*curl)/2))
    nerve = np.exp(-np.square(5.1*(jitter(8)+.38*jitter(3))))
    surface = (1.3*cords+.52*rib+.14*seam+.5*node+.31*sheath-.19*groove+
               .19*film*nerve+.092*jitter(4)+.011*grain)
    dz,dx = np.gradient(surface)
    light = np.tanh(2.4*(dx+dz))
    specular = np.exp(-np.square((dx-.25)*6)-np.square((dz-.15)*7))
    colour = mix(np.array([41,12,22],'f'),[101,28,32],film+.13*grain)
    colour = mix(colour,[123,29,39],nerve*.68)
    colour = mix(colour,[49,15,28],sheath)
    colour = mix(colour,[111,26,38],cords)
    colour = mix(colour,[33,16,27],rib+.50*node)
    colour = mix(colour,[171,44,33],seam*.85+groove*.51)
    colour *= (.86+.37*light)[:,:,None]
    colour += ((19+29*cords)*specular+grain*3)[:,:,None]*np.array([1.,.79,.65])
    alpha = np.maximum(.44*film+.15*film*nerve,.44*sheath+.43*cords+.13*rib)
    alpha = np.maximum(alpha,.84*node)*sat((60.-np.hypot(x,z))/8)
    return np.clip(colour,0,210),sat(alpha)


def event(variant):
    values = {"spawn_outside_camera_view":"1.0", "decal":"k5\\root192_"+str(variant),
              "decal_offset":"0.0", "decal_lifetime":"10",
              "decal_fade_in":"2", "decal_fade_out":"2",
              "decal_texel_size":format(WIDTH/SIZE,".7f")}
    b = integer(len(values)) + b"".join(string(k)+string(v) for k,v in values.items())
    return header+chunk("FOLDEVCT",1,chunk("DATAEVNT",3,b,"k5_root192"))


def build(data):
    for sub in ("decals","events"):
        (data/"art"/sub/"k5").mkdir(parents=True,exist_ok=True)
    for v in (0,1):
        _tga(data/f"art/decals/k5/root192_{v}.tga",*skin(v))
        (data/f"art/events/k5/root192_{v}.events").write_bytes(event(v))
