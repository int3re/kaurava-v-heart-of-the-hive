"""Fit the Soulstorm loading page to the campaign HUD.

The briefing shade is a DXP2 screen widget. The two rails and the actual
text are a DXP3 movie in a separate clipped widget. Change both coordinate
systems together and keep the progress well at its original physical size.
"""
import re
import struct
from pathlib import Path

import gfx
from selection import num, packbits, tag, u
from sga import SGA

SCREEN = "art/ui/screens/gameloadscreen.screen"
MOVIE = "art/ui/swf/loadingscreen.gfx"
TWIPS = 20
HEIGHT = 768 * TWIPS
MIDDLE = 432 * TWIPS
MARGIN = 52 * TWIPS


def _widget(raw, name, scale):
    # Only match direct children. Nested HitArea sizes are fractions of the
    # parent, and the trailing editor guide list also contains these names.
    start = raw.index(b'name = "' + name + b'"')
    left = raw.rindex(b"\n\t\t\t{\r\n", 0, start)
    right = raw.index(b"\n\t\t\t},", start)
    segment = raw[left:right]
    for attr, value in ((b"position", (1-scale)/2), (b"size", scale)):
        pattern = rb"(?m)^(\t{4}" + attr + rb" =\s*\{\s*)[-.0-9]+,"
        segment, count = re.subn(pattern, lambda m: m[1]+f"{value:.9f},".encode(), segment)
        if count != 1:
            raise ValueError(f"{name}: missing or duplicate {attr}")
    if name == b"briefingTextBackground":
        if segment.count(b"98,") != 1:
            raise ValueError("Check briefing alpha")
        segment = segment.replace(b"98,", b"140,")
    return raw[:left]+segment+raw[right:]


def _screen(raw, width):
    for name in (b"briefingTextBackground", b"Swf"):
        raw = _widget(raw, name, width / (1024*TWIPS))
    return raw


def _rect(left, right, top, bottom):
    fields = (left, right, top, bottom)
    n = max(16, 1 + max(abs(v).bit_length() for v in fields))
    return packbits(num(n, 5) + ''.join(num(v, n) for v in fields))


def _translate(x, y):
    n = max(2, 1+max(abs(x),abs(y)).bit_length())
    return num(n,5)+num(x,n)+num(y,n)


def _panel(symbol, depth, x, span, start, end):
    # One clipped bitmap fill per section from the original 3200 x 2400
    # texture. Crop the outer shadow so it cannot make a vertical seam.
    sx, sy = round(65536*span/(end-start)), round(65536*HEIGHT/2400)
    n = max(sx,sy).bit_length()+1
    matrix = packbits('1'+num(n,5)+num(sx,n)+num(sy,n)+'0'+_translate(-round(start*sx/65536),0))
    edges = '0001001'
    for v,y in ((span,0),(HEIGHT,1),(-span,0),(-HEIGHT,1)):
        bits = max(2, 1+abs(v).bit_length())
        edges += '11'+num(bits-2,4)+'0'+str(y)+num(v,bits)
    shape = u(symbol)+_rect(0,span,0,HEIGHT)+b'\x01\x43'+u(3)+matrix+b'\0\x10'+packbits(edges+'000000')
    return tag(32,shape)+tag(26,b'\x06'+u(depth)+u(symbol)+packbits('00'+_translate(x,0)))


def _movie(raw, width):
    if raw[:4]!=b'GFX\x08' or raw[8:17]!=_rect(0,20480,0,15360):
        raise ValueError("Unexpected Soulstorm loading stage")
    out = bytearray(raw[:8]+_rect(0,width,0,HEIGHT)+raw[17:21])
    flank = (width-MIDDLE)//2
    seen = []
    for i,k,d,p in gfx.tags(raw,21):
        if k==37:
            if d[:2]!=u(2) or d[2]>>3!=16:
                raise ValueError("Unexpected briefing text")
            out += tag(37, d[:2]+_rect(-40,width-2*MARGIN+40,-40,12100)+d[11:])
        elif k==26 and d.startswith(b'\x26\x01\x00\x02\x00') and d.endswith(b'TextBriefing\0'):
            out += tag(26,d[:5]+packbits('00'+_translate(MARGIN,1117))+b'TextBriefing\0')
        elif k==2 and d[:2]==u(4):
            out += _panel(4,2,0,flank,52,925)
            out += _panel(5,3,flank,MIDDLE,925,2275)
            out += _panel(6,4,flank+MIDDLE,width-MIDDLE-flank,2275,3148)
        elif k==26 and d==b'\x06\x02\0\x04\0\0':
            pass
        else:
            if k==1001 and struct.unpack_from('<4H',d)!=(3,14,3200,2400):
                raise ValueError("Unknown loading picture")
            out += raw[i:p+len(d)]
            continue
        seen.append(k)
    if seen!=[37,26,2,26]:
        raise ValueError(f"Unexpected loading timeline {seen}")
    struct.pack_into('<I',out,4,len(out)-8)
    return bytes(out)


def _width(data):
    from qa_native import lua, seq
    screen = lua(data/'art/ui/screens/gamescreen.screen').Screen
    bg, = [w for w in seq(screen.Widgets.Children) if w.name=='grpBackground']
    return round(bg.size[1]*1024*TWIPS)


def _original(game):
    return SGA(Path(game)/"DXP2/DXP2Data.sga").read(SCREEN), gfx.get("loadingscreen")


def build(game,data):
    screen,movie = _original(game)
    width = _width(data)
    (data/SCREEN).write_bytes(_screen(screen,width))
    (data/MOVIE).write_bytes(_movie(movie,width))
    check(game,data)


def check(game,data):
    from qa_native import settings, seq
    screen,movie = _original(game)
    width = _width(data)
    assert (data/SCREEN).read_bytes() == _screen(screen,width)
    assert (data/MOVIE).read_bytes() == _movie(movie,width)
    original = seq(settings(screen).Screen.Widgets.Children)
    for w,h in ((1024,768),(1920,1080),(2560,1440),(3440,1440)):
        tw = round(TWIPS*768*w/h)
        children = seq(settings(_screen(screen,tw)).Screen.Widgets.Children)
        assert len(children)==len(original)
        for old,new in zip(original,children):
            assert new.name==old.name and new.type==old.type
            assert new.size[2]==old.size[2] and new.position[2]==old.position[2]
            if new.name in ("Swf","briefingTextBackground"):
                left=(w-h*4/3)/2 + new.position[1]*h*4/3
                assert abs(left)<.1 and abs(left+new.size[1]*h*4/3-w)<.1
                if new.name=="briefingTextBackground":
                    assert new.Presentation.Art[1].colour[4]==140
            else:
                assert new.size[1]==old.size[1] and new.position[1]==old.position[1]
        clip = _movie(movie,tw)
        tags = list(gfx.tags(clip,12+len(_rect(0,tw,0,HEIGHT))))
        assert [d for _,k,d,_ in tags if k in (12,71,1001)] == [
            d for _,k,d,_ in gfx.tags(movie,21) if k in (12,71,1001)]
        assert sum(k==32 for _,k,_,_ in tags)==3 and tags[-1][1]==0
        regions = [d for _,k,d,_ in tags if k==26 and d[0]==6]
        assert len(regions)==3 and regions[1][3:5]==u(5)
        left=(tw-MIDDLE)//2
        assert regions[1][5:]==packbits('00'+_translate(left,0))
        assert abs((left+MIDDLE/2)*h/HEIGHT-w/2)<.1
    print("BRIEFING PASS | 4 layouts, centred progress, preserved text callback and original bitmap")
