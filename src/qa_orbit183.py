"""Read the installed game data and staged 0.18.3 tracks. No game process required."""
import argparse
import math
from pathlib import Path
from chunks import s, vals, walk
from gfx import get, tags
from metamap import I
from qa_orbit182 import (FOCAL, RADIUS, apply_visibility, basis, check_art, disk,
                         lerp, read_motion, sweep, tracks)
from world3d import C, R, add, ids, mul, unit

# Relative playback phase, seconds. A diagnostic perturbation, not a measured lag.
OFFSETS = tuple(i / 100 for i in range(-30, 31, 2))


def check_ui(movie):
    symbols, children = check_art(movie)
    stock = {I(d):d for _,k,d,_ in tags(get('metamap'),21) if k == 39}
    # Reversing the three local reference substitutions must recover the stock
    # layouts byte for byte, including clipping depths and all timing tags.
    original = {695:141, 696:203, 697:208}
    for ref, key in original.items():
        clone = bytearray(symbols[ref])
        clone[:2] = key.to_bytes(2,'little')
        for _,k,d,p in tags(symbols[ref],4):
            if k == 26 and d[0]&2 and I(d[3:]) in original:
                clone[p+3:p+5] = original[I(d[3:])].to_bytes(2,'little')
        assert clone == stock[key], ('zoom layout changed', key)
    frame, actions, labels, places = 1, {}, {}, []
    recovered = bytearray(symbols[217][:4])
    for at,k,d,p in tags(symbols[217],4):
        if k == 43:
            labels[d.rstrip(b'\0').decode()] = frame
        if k == 12 and b'_visible' in d:
            assert frame not in actions
            actions[frame] = d
            continue
        if k == 26 and d[0]&2 and I(d[3:]) in (208,697):
            places.append((frame,I(d[3:]),d[0],I(d[1:])))
            if I(d[3:]) == 697:
                d = d[:3] + (208).to_bytes(2,'little') + d[5:]
        recovered += symbols[217][at:p] + d
        if k == 1:
            frame += 1
    assert recovered == stock[217], 'stock overlay changed'
    assert places == [(1,208,0x26,1),(26,697,0x16,3)]
    assert labels == dict(enabled=1,disappear=2,disabled=10,appear=11,zoom_in_k_ii=26)
    assert set(actions) == {1,2,10,11,20}
    cases = 0
    # Interrupt either direction at every frame, then enter directly or
    # replay the entire opposite transition. Initial symbols are visible.
    def step(frame, expected):
        if frame in actions:
            apply_visibility(actions[frame], children)
        assert all(obj.get('_visible') is expected for obj in children.values()), frame
    for initial in (False, True):
        for interrupt in range(2,21):
            for obj in children.values():
                obj['_visible'] = initial
            step(10,False)
            step(1,True)
            for i in range(2,interrupt+1):
                step(i, i == 20)
            step(2,False)
            for i in range(11,21):
                step(i, i == 20)
            step(10,False)
            step(1,True)
            cases += 1
    print('OVERLAY PASS -',cases,'visibility sequences, 7 children, separate zoom, stock timing')


def check_zoom(models):
    """Read the actual camera keys. Bound angular clearance over each linear
    position interval, including times between keys. No renderer required."""
    planet = (models/'kaurava_v.whm').read_bytes()
    def camera(label):
        frames, duration, _, _, cameras, _ = tracks(planet, label)
        pos, rot = cameras['camera01']
        assert frames == 30 and duration == 1.
        for keys in (pos,rot):
            assert len(keys) == 31 and all(abs(k[0]-i/30) < 1e-6 for i,k in enumerate(keys))
        assert all(abs(math.hypot(*k[1:])-1) < 1e-6 for k in rot)
        assert all(math.dist(a[1:],b[1:]) < .03 for a,b in zip(rot,rot[1:]))
        return pos,rot
    pos,rot = camera('camera_in')
    for inward,outward in zip((pos,rot),camera('camera_out')):
        assert [k[1:] for k in inward] == [k[1:] for k in reversed(outward)]
    start = pos[0][1:],basis(rot[0][1:])
    end = pos[-1][1:],basis(rot[-1][1:])
    assert math.dist(disk(end,C,R),(512.,384.,201.09)) < .01
    # Check all five resting anchors against the visible hemisphere. Their
    # world coordinates must still be the same as those on the overview.
    markers = next(d for k,_,_,d,_ in walk(planet) if k == 'DATAMARK')
    assert vals(markers,0,'I') == (5,)
    offset = 4
    def dot(a,b):
        return sum(x*y for x,y in zip(a,b))
    def delta(a,b):
        return add(a,mul(b,-1))
    for name in ids:
        key,offset = s(markers,offset)
        parent,offset = s(markers,offset)
        assert key == 'mrkr_'+name+'_cmd' and not parent
        axis = unit(delta(vals(markers,offset,'12f')[9:],C))
        assert dot(axis,delta(end[0],C)) > R+.15, ('hidden commander',name)
        offset += 48
    assert offset == len(markers)
    segments = []
    previous = disk(start,C,R)
    for a,b in zip(pos,pos[1:]):
        origin = a[1:]
        for j in range(1,17):
            t = a[0]+(b[0]-a[0])*j/16
            point = lerp(pos,t)
            image = disk((point,basis(lerp(rot,t,True))),C,R)
            assert all(x < y for x,y in zip(previous,image)), ('zoom reversal',t)
            assert math.dist(previous[:2],image[:2])*480 < 565, ('zoom jerk',t)
            # Inflate each body by half the camera chord. Its apparent disc
            # from any point on that chord fits in this midpoint cone.
            segments.append((mul(add(origin,point),.5),math.dist(origin,point)/2))
            origin,previous = point,image
    def gap(eye,p,r,pad):
        v,w = delta(C,eye),delta(p,eye)
        angle = math.acos(max(-1.,min(1.,dot(unit(v),unit(w)))))
        return angle-math.asin((R+pad)/math.hypot(*v))-math.asin((r+pad)/math.hypot(*w))
    for name in ('meta_map_menu','meta_map_menu_low'):
        stock = (models/(name+'.whm')).read_bytes()
        assert any(k == 'DATAMARK' and d.endswith(markers[4:]) for k,_,_,d,_ in walk(stock))
        _,_,bones,_,cams,_ = tracks(stock,'intro')
        xyz,q = cams['camera01']
        assert math.dist(start[0],xyz[-1][1:]) < 1e-5
        assert all(math.dist(a,b)<1e-5 for a,b in zip(start[1],basis(q[-1][1:])))
        bodies = [(bones[k][0][-1][1:],r) for k,r in RADIUS.items()]
        clearance = min(gap(p,c,r,pad) for p,pad in segments for c,r in bodies)
        final = min(gap(end[0],c,r,0.) for c,r in bodies)
        assert clearance > .005 and final > .18, (name,clearance,final)
        # Either right of the attack viewport or below the stage. Test the
        # whole sphere against the two planes, including off-axis moons.
        for c,r in bodies:
            x,y,z = [dot(delta(c,end[0]),axis) for axis in end[1]]
            assert any(a-u*z > r*math.hypot(1,u) for a,u in
                       ((x,(795-512)/FOCAL),(-y,384/FOCAL))), (name,c)
        print('ZOOM PASS -',name,'min / final angular gap (degrees)',
              round(math.degrees(clearance),3),round(math.degrees(final),3))


def check(data, samples=2576):
    check_ui((data/'art/ui/swf/metamap.gfx').read_bytes())
    models = data/'art/ui/3d_models'
    marker = data.parent.parent/'k5-build.txt'
    if not marker.is_file() or not marker.read_text('ascii').startswith('0.18.'):
        check_zoom(models)
    for label in ('intro','outro'):
        keys = read_motion(models, label)
        for camera in ('meta_map_menu','meta_map_menu_low'):
            world, screen, speed = sweep(models, camera, label, keys, samples, OFFSETS)
            assert world > .1
            if label == 'intro':
                assert screen > 1., (camera,screen)
                assert 0 < speed < 510., (camera,speed)
    print('PHASE PASS -',4*len(OFFSETS)*(samples+1),'camera/model poses, offsets -300 to +300 ms')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path,help='KauravaNative/Mod/Data')
    check(parser.parse_args().data)
