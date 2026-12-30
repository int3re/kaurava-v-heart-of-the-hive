"""Living resin on the ground around finished Tyranid structures."""
from pathlib import Path
import numpy as np
from surface9 import sat, mix, noise
from terrain13 import _tga
from world3d import chunk,header,integer,string

DIAMETERS=(16,21,26,31,36,41)
SRC=Path(__file__).with_name('K5Resin.scar')


def _roots(rng, x, z, count):
    """Tapered, jointed roots with real branch points in a warped ground plane."""
    flesh, plate, vein, skirt, sac, vent = [np.zeros_like(x) for _ in range(6)]

    def region(start, end, radius):
        # Bound each arc to a small patch with some margin for domain warp.
        low = np.clip(np.minimum(start, end) + 256 - radius - 25, 0, 512).astype(int)
        high = np.clip(np.maximum(start, end) + 256 + radius + 25, 0, 512).astype(int)
        return np.s_[low[1]:high[1], low[0]:high[0]]

    def bulb(center, direction, size, hollow):
        box = region(center, center, size*2)
        dx, dz = x[box]-center[0], z[box]-center[1]
        a = (dx*direction[0]+dz*direction[1])/(size*1.35)
        b = (dz*direction[0]-dx*direction[1])/size
        d = np.hypot(a, b)
        rim = np.sqrt(sat(1-d*d))
        skirt[box] = np.maximum(skirt[box], sat(1.7-d)*.75)
        if hollow:
            rim = .74*rim + .36*np.exp(-np.square((d-.64)*6))
            vent[box] = np.maximum(vent[box], sat((.53-d)*7))
        sac[box] = np.maximum(sac[box], rim)

    def root(origin, angle, reach, width, order):
        direction = np.array([np.cos(angle), np.sin(angle)], 'f')
        side = np.array([-direction[1], direction[0]], 'f')
        steps = max(5, int(reach/10))
        t = np.linspace(0, 1, steps+1, dtype='f')
        bend = np.sin(np.pi*t)*rng.uniform(-.17,.17) + np.sin(2*np.pi*t)*rng.uniform(-.07,.07)
        path = origin + reach*(t[:,None]*direction + bend[:,None]*side)
        phase = rng.uniform(-np.pi, np.pi)
        frequency = rng.uniform(.32,.44)
        for i, (start, end) in enumerate(zip(path, path[1:])):
            box = region(start, end, width*3)
            dx, dz = x[box]-start[0], z[box]-start[1]
            u, v = end-start
            w = sat((dx*u+dz*v)/(u*u+v*v))
            at = (i+w)/steps
            gauge = width*(1-at)**.85 + .48
            d = np.hypot(dx-w*u, dz-w*v)/gauge
            # The central vessel and the shell share a silhouette. Successive
            # plates overlap along the root but never cross over the red seam.
            swell = np.cos(frequency*reach*at + phase - 3.2*d)
            rib = sat((swell+.4)*1.16) * sat((gauge-2.8)*.45)
            cord = np.sqrt(sat(1-d*d))
            film = np.exp(-.46*d*d)
            core = np.exp(-np.square(d*3.1))
            plates = rib * sat((d-.22)*6) * sat((1.12-d)*5)
            plate[box] = np.maximum(plate[box], plates)
            vein[box] = np.maximum(vein[box], core)
            flesh[box] = np.maximum(flesh[box], cord)
            skirt[box] = np.maximum(skirt[box], film)
        if order == 2:
            return
        sign = rng.choice((-1, 1))
        for split in ((.31, .55, .77) if not order else (.53,)):
            fraction = split+rng.uniform(-.085,.085)
            index = round(fraction*steps)
            angle2 = angle + sign*rng.uniform(.39, 1.06)
            if not order:
                size = rng.uniform(4, 8)
                point = path[index] + side*sign*size
                bulb(point, direction, size, fraction < .5 or rng.random() < .4)
                bulb(point+direction*size*1.25, side, size*.48, False)
            root(path[index], angle2, (1-fraction)*reach*rng.uniform(.69,1.05),
                 width*(1-fraction)**.6*.61, order+1)
            sign = -sign

    offset = rng.uniform(-np.pi, np.pi)
    for i in range(count):
        angle = offset + (i + rng.uniform(-.30,.30))*2*np.pi/count
        root(np.zeros(2, 'f'), angle, rng.uniform(171, 248), rng.uniform(7, 14), 0)
    return flesh, plate, vein, skirt, sac, vent


def material(variant):
    rng = np.random.default_rng(18071+variant)
    centers = np.arange(512, dtype='f')+.5-256
    x, z = np.meshgrid(centers, centers)

    def n(d):
        return noise(rng, x, z, d)

    grain = n(1.4)
    folds = .64*n(19)+.30*n(8)+.12*n(3)
    xw = x+4.4*n(32)+1.16*n(7)+.24*grain
    zw = z+4.4*n(29)+1.16*n(7)+.24*n(2.1)
    flesh, plate, vein, skirt, sac, vent = _roots(rng, xw, zw, (8, 10)[variant])
    dist = np.hypot(xw, zw)
    angle = np.arctan2(zw, xw)
    edge = 170 + 18*np.sin(3*angle+variant) + 11*np.cos(5*angle) + 20*folds - dist
    film = sat(edge/69)
    halo = sat((edge+55)/70)
    # Smaller capillaries are embedded in the translucent film and fade with
    # it. They cannot leave freestanding bright dots outside the footprint.
    mesh = np.exp(-np.square(8.3*(folds+.24*n(30))))
    trace = sat((edge+70)/52) * np.exp(-np.square(9.8*(.75*n(26)+.22*n(8)+.24*folds)))
    tissue = np.maximum(flesh, .99*sac)
    relief = (1.14*tissue + .33*skirt + .28*plate + .19*vein - .78*vent +
              (.31*folds+.12*mesh)*halo + .18*trace + .022*grain)
    dz, dx = np.gradient(relief)
    slope = dx*.73+dz*.68
    light = np.tanh(4*slope)
    gloss = np.exp(-np.square((dx-.14)*10)-np.square((dz-.13)*10))
    col = mix(np.array([41,12,25], 'f'), [112,29,39], .48+.26*folds+.18*film)
    col = mix(col, [164,49,56], .44*mesh*halo+.4*trace)
    col = mix(col, [67,16,30], skirt)
    col = mix(col, [135,26,38], flesh)
    col = mix(col, [167,39,42], vein*.72)
    col = mix(col, [35,17,30], .89*plate*(1-.55*vein))
    col = mix(col, [168,37,42], sac)
    col = mix(col, [24,5,13], vent)
    col *= (.93+.53*light)[:,:,None]
    col += (gloss*(32+51*tissue)+grain*3)[:,:,None]*np.array([1,.84,.73], 'f')
    bright = np.maximum(0, col-152)
    col -= bright*bright/(bright+112)
    # Dense membrane close to the source, only thin wet tips at long range.
    # Preserve the ground at crossings and keep a transparent filtering rim.
    alpha = .60*film + .17*halo + .14*mesh*halo + .30*trace
    alpha = np.maximum(alpha, .42*skirt+.44*tissue+.07*plate)
    alpha *= sat((248-np.hypot(x,z))/28)
    return np.clip(col,0,222), sat(alpha)


def event(variant,level):
    # One second of overlap at the 8 s renewal. Both ramps span that overlap,
    # so a mature patch shouldn't blink as one pulse replaces the other.
    fields={'spawn_outside_camera_view':'1.0','decal':'k5\\resin_'+str(variant),
            'decal_offset':'0.0','decal_lifetime':'9','decal_fade_in':'1',
            'decal_fade_out':'1','decal_texel_size':format(DIAMETERS[level-1]/512,'.7f')}
    payload=integer(len(fields))+b''.join(string(k)+string(v) for k,v in fields.items())
    return header+chunk('FOLDEVCT',1,chunk('DATAEVNT',3,payload,'k5_resin'))


def build(data):
    for sub in ('decals','events'):
        (data/'art'/sub/'k5').mkdir(exist_ok=True,parents=True)
    for variant in (0,1):
        _tga(data/f'art/decals/k5/resin_{variant}.tga',*material(variant))
        for level in range(1,len(DIAMETERS)+1):
            (data/f'art/events/k5/resin_{variant}_{level}.events').write_bytes(event(variant,level))
