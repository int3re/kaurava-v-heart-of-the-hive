"""Read back the delivered WHM tracks, project them through both local map cameras
and exercise the new Scaleform visibility actions. Requires the DE archives.
This is a numerical regression check, not an engine or save-game test.
"""
import argparse
from bisect import bisect_left
import math
from pathlib import Path
from chunks import parts, walk, vals, s
from gfx import tags
from world3d import C, R, ids, add, mul, unit
from metamap import I, order, footprint, project_raw

# Conservative world-unit enclosures including clouds, the third planet's
# rings and the three moons. Do not equate z ordering with screen clearance.
RADIUS = {
    'kaurava_i': .89, 'point kaurava ii': 1., 'point kaurava iii': 1.58,
    'point kaurava iv ': .77, 'point k ii moon ii': .21,
    'point k ii moon i': .21, 'point k iv moon i': .21,
}
FOCAL = 384 / math.tan(.89884454 / 2)


def tracks(model, label):
    part = next(d for k, n, _, d, _ in walk(model)
                if k == 'FOLDANIM' and n.rstrip(b'\0') == label.encode())
    b = next(d for k, _, _, d, _ in parts(part) if k == 'DATADATA')
    bounds = next(d for k, _, _, d, _ in parts(part) if k == 'DATAANBV')

    def vec(p, width):
        count, = vals(b, p, 'I')
        end = p + 4 + count * width * 4
        assert end <= len(b)
        return [vals(b, i, str(width)+'f') for i in range(p+4, end, width*4)], end

    def obj(p):
        key, p = s(b, p)
        pos, p = vec(p, 4)
        quat, p = vec(p, 5)
        return key, pos, quat, p

    frames, duration, count = vals(b, 0, 'IfI')
    p, bones, meshes, camera = 12, {}, {}, {}
    for _ in range(count):
        key, xyz, q, p = obj(p)
        bones[key] = (xyz, q, b[p])
        p += 1
    count, = vals(b, p, 'I')
    p += 4
    for _ in range(count):
        key, p = s(b, p)
        layout = vals(b, p, '3I')
        keys, p = vec(p+12, 2)
        meshes[key] = (layout, keys)
    count, = vals(b, p, 'I')
    p += 4
    for _ in range(count):
        key, xyz, q, p = obj(p)
        camera[key] = (xyz, q)
    assert p == len(b) and len(bounds) == 24
    return frames, duration, bones, meshes, camera, vals(bounds, 0, '6f')


def basis(q):
    x, y, z, w = unit(q)
    return ((1-2*(y*y+z*z), 2*(x*y+z*w), 2*(x*z-y*w)),
            (2*(x*y-z*w), 1-2*(x*x+z*z), 2*(y*z+x*w)),
            (2*(x*z+y*w), 2*(y*z-x*w), 1-2*(x*x+y*y)))


def lerp(seq, t, quat=False):
    end = bisect_left(seq, (t,))
    if not end:
        return seq[0][1:]
    if end == len(seq):
        return seq[-1][1:]
    a, b = seq[end-1:end+1]
    v = (t-a[0])/(b[0]-a[0])
    sign = -1 if quat and sum(x*y for x,y in zip(a[1:], b[1:])) < 0 else 1
    return tuple(x*(1-v)+y*sign*v for x,y in zip(a[1:], b[1:]))


def disk(view, w, radius):
    pos, axes = view
    delta = add(w, mul(pos, -1))
    x, y, z = [sum(a*b for a,b in zip(delta, v)) for v in axes]
    assert z > radius
    # Perspective tangent of a sphere, with the larger radius on the far
    # side of the projected centre. Comparing centre distances alone fails.
    k = math.hypot(x/z, y/z)
    r = radius / z
    extent = FOCAL * r * (math.sqrt(1+k*k-r*r)+r*k) / (1-r*r)
    return 512+FOCAL*x/z, 384-FOCAL*y/z, extent


def read_motion(models, label):
    baseline = None
    for name in ids:
        model = (models/(name+'.whm')).read_bytes()
        frames, dur, bones, meshes, cams, box = tracks(model, label)
        keys, rotation, enabled = bones[name]
        assert frames == len(keys) == 322 and abs(dur-322/60) < 1e-5
        assert rotation == [] and enabled == 1 and cams == {'camera01': ([], [])}
        assert meshes[name] == ((2, 0, 0), [(0., 1.)])
        assert keys[0][0] == 0 and keys[-1][0] == 1
        assert math.dist(keys[-1 if label == 'intro' else 0][1:], C) < 1e-5
        assert all(a[0] < b[0] for a,b in zip(keys, keys[1:]))
        for row in keys:
            for j, v in enumerate(row[1:]):
                assert box[j] < v-R and v+R < box[3+j]
        if baseline is None:
            baseline = keys
        assert keys == baseline, ('separated sector', name)
        idle = tracks(model, 'idle')
        assert idle[2][name] == ([], [], 1)
        assert idle[3][name] == ((2,0,0), [(0.,1.)])
    return baseline


def sweep(models, camera_name, label, keys, samples, delays=(0, -.1, .1)):
    f = (models/(camera_name+'.whm')).read_bytes()
    nf, dur, bones, _, cameras, _ = tracks(f, label)
    assert nf in (161, 322) and abs(dur-322/60) < 1e-5
    cam = cameras['camera01']
    old_gap, nearest, clearance, visible = math.inf, math.inf, math.inf, 0
    windows = {delay: [] for delay in delays}
    nominal = []
    for i in range(samples+1):
        t = i/samples
        view = (lerp(cam[0], t), basis(lerp(cam[1], t, True)))
        bodies = [(name, lerp(bones[name][0], t), rad) for name, rad in RADIUS.items()]
        bodies = [(name, p, rad, disk(view, p, rad)) for name, p, rad in bodies]
        ox, oy, orad = disk(view, C, R)
        if oy+orad >= 0 and oy-orad <= 768:
            old_gap = min(old_gap, *(math.hypot(ox-a,oy-b)-orad-r
                       for _,_,_,(a,b,r) in bodies))
        # Clamp samples outside playback to the first and last frames.
        for delay in delays:
            w = lerp(keys, t+delay/dur)
            x, y, r = disk(view, w, R)
            for name, p, rad, _ in bodies:
                d = math.dist(p,w)-rad-R
                assert d > 0, ('world', name, label, t, delay, d)
                clearance = min(clearance, d)
            if y+r < 0 or y-r > 768:
                continue
            assert label == 'intro' and t > .72, ('early', label, t, delay)
            windows[delay].append(i)
            if not delay:
                visible += 1
                nominal.append((x, y))
            for name, _, _, (a,b,rad) in bodies:
                gap = math.hypot(x-a,y-b)-r-rad
                assert gap > 0, ('overlap', name, t, delay, gap)
                nearest = min(nearest, gap)
        if t == 1 and label == 'intro':
            assert math.dist((ox,oy), project_raw(C)) < .2
    assert old_gap < -30, 'control case did not reproduce the fault'
    speed = 0.
    if label == 'intro':
        assert samples*.1 < visible < samples*.3
        for delay, frames in windows.items():
            assert frames and frames == list(range(frames[0], samples+1)), (
                'non-contiguous appearance', camera_name, delay, len(frames))
        speed = max(math.dist(a, b) for a, b in zip(nominal, nominal[1:])) * samples/dur
    else:
        assert not visible and not any(windows.values())
    print(camera_name, label, samples+1, 'poses per offset, min. world gap',
          round(clearance,3), 'min. visible gap', round(nearest,2) if visible else 'offscreen',
          'old', round(old_gap,2), 'peak', round(speed,1), 'stage units/s')
    return clearance, nearest, speed


def apply_visibility(code, children):
    # Execute just the small AVM1 subset emitted by the extra frame actions.
    stack, at = [], 0
    scope = {'this': {'Fill': children}}
    while at < len(code):
        op = code[at]
        at += 1
        if not op:
            assert at == len(code) and not stack
            return
        if op == 0x96:
            n = I(code[at:])
            arg = code[at+2:at+2+n]
            at += n+2
            if arg[0] == 0:
                assert arg[-1] == 0
                stack.append(arg[1:-1].decode())
            else:
                assert arg[0] == 7 and len(arg) == 5
                stack.append(vals(arg,1,'I')[0])
        elif op == 0x1c:
            stack.append(scope[stack.pop()])
        elif op == 0x4e:
            field = stack.pop()
            stack.append(stack.pop()[field])
        else:
            assert op == 0x4f
            value, field, target = stack.pop(), stack.pop(), stack.pop()
            assert field == '_visible' and value in (0,1)
            target[field] = bool(value)
    raise AssertionError('missing ActionEnd')


def check_art(movie):
    assert movie[:4] == b'GFX\x08' and vals(movie,4,'I')[0] == len(movie)
    symbols = {I(d):d for _,k,d,_ in tags(movie,21) if k in (32,34,39)}
    children = {name:{} for name in (*order, 'K5Roads', 'K5Atmosphere')}
    fill = {I(d[3:]):d for _,k,d,_ in tags(symbols[208],4) if k==26 and d[0]&2}
    roads = {I(d[3:]):I(d[1:]) for _,k,d,_ in tags(symbols[668],4) if k==26}
    assert all(i in roads for i in range(662,668))
    assert fill[668].endswith(b'K5Roads\0')
    for j,key in enumerate(ids):
        name = next(k for k in order if k.lower() == key)
        sym = 600+4*j
        button = symbols[sym+2]
        assert fill[sym+2].endswith(name.encode()+b'\0')
        at = 5
        for flags, ref in [(10,sym),(4,sym+1),(6,620+j)]:
            assert button[at] == flags and not (flags & 1)
            assert I(button[at+1:]) == ref
            assert button[at+5:at+11] == bytes.fromhex('200000000004')
            at += 11  # flags + id + depth + 5-byte matrix + identity CXFORM
        assert button[at] == 0 and at+1 == 3+I(button[3:])
        for event in ('Clicked','RollOver','RollOut'):
            assert ('FSCommand:Button'+event+'\0'+name+'\0').encode() in button
        assert sym+3 in roads and roads[sym+3]<roads[662]
        assert bytes.fromhex('d5b88bb5') in symbols[sym+3]
        assert len(footprint(j)[1]) >= 25
        import routes7, metamap
        centres={name:metamap.site(i) for i,name in enumerate(ids)}
        assert symbols[620+j]==routes7.highlight(j,centres)[6:]
    return symbols, children


def check_ui(movie):
    symbols, children = check_art(movie)
    labels = {}
    frames = list(tags(symbols[217],4))
    for j,(_,k,d,_) in enumerate(frames):
        if k == 43:
            _, op, code, _ = frames[j+1]
            assert op == 12
            labels[d.rstrip(b'\0').decode()] = code
    for label in ('enabled','disabled','appear','disappear','disabled','enabled',
                  'zoom_in_k_ii','appear','disappear','enabled'):
        apply_visibility(labels[label],children)
        assert all(obj.get('_visible') is (label in ('appear','enabled'))
                   for obj in children.values())
    print('Overlay PASS - five frontiers, no Up artwork, five sets of button events, visibility transitions')


def check(data, samples=2576):
    check_ui((data/'art/ui/swf/metamap.gfx').read_bytes())
    models = data/'art/ui/3d_models'
    for label in ('intro','outro'):
        keys = read_motion(models, label)
        for camera in ('meta_map_menu','meta_map_menu_low'):
            sweep(models, camera, label, keys, samples)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('data', type=Path, help='KauravaNative/Mod/Data')
    check(cli.parse_args().data)
