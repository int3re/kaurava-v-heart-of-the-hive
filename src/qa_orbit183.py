"""Read the installed game data and staged 0.18.3 tracks. No game process required."""
import argparse
from pathlib import Path
from gfx import get, tags
from metamap import I
from qa_orbit182 import apply_visibility, check_art, read_motion, sweep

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


def check(data, samples=2576):
    check_ui((data/'art/ui/swf/metamap.gfx').read_bytes())
    models = data/'art/ui/3d_models'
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
