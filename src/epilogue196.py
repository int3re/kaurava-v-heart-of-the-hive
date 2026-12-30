"""Lay out the post-stronghold movie, loss picture and history in one viewport.

The host draws ctmMovieWidget *behind* the animated Scaleform shutters.
Only the two cut-outs are transparent. Stretching the Swf widget alone
would leave the video at its old coordinates under the metal surround.
"""
import hashlib
import re
import struct
import subprocess

import gfx
from briefing195 import _rect, _translate, _widget, _width
from selection import num, packbits, tag, u

NUGGET = ("art/ui/screens/metamapcampaignnugget.screen", "art/ui/swf/campaignnugget.gfx")
HISTORY = ("art/ui/screens/metamapmaphistory.screen", "art/ui/swf/history.gfx")
SOURCE = "9d759f031a881d93e4b23e94c273ccb86b4f244bafefa5d8a4e4e0bcd2593b06"
OLD_REEL = "39e1f5cb661f5bf91fdc727be3e5df074712cf038e5a9cd1b2db24d6a3815e19"
# 30 fps. Spire above the burning street, occupied ground, Tyrant at the breach.
# Times refer to the unmodified local master. No space shots, narration or music.
CUTS = ((3624, 3783), (3956, 4061), (4310, 4472))
FRAMES = sum(b-a for a,b in CUTS)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(master, target):
    if digest(master) != SOURCE or FRAMES != 426:
        raise ValueError("Check capture and shot boundaries before cutting the epilogue")
    start = CUTS[0][0]
    # One seek and one encoder. No intermediate frames or audio streams.
    selection = "+".join(f"between(n,{a-start},{b-start-1})" for a,b in CUTS)
    vf = (f"select='{selection}',setpts=N/(30*TB),scale=1280:720:flags=lanczos,"
          "setsar=1,format=yuv420p")
    subprocess.run(["ffmpeg","-v","error","-nostdin","-xerror","-n","-ss",f"{start/30:.6f}",
                    "-threads","4","-i",str(master),"-map","0:v:0","-map_metadata","-1",
                    "-an","-sn","-dn","-vf",vf,"-frames:v",str(FRAMES),"-r","30",
                    "-c:v","libvpx-vp9","-b:v","0","-crf","20","-deadline","good",
                    "-cpu-used","4","-threads","4","-tile-columns","1","-g","60",
                    "-flags:v","+bitexact","-fflags","+bitexact",str(target)],check=True)


def _matrix(x,y,sx=1,sy=1):
    a,b = round(sx*65536),round(sy*65536)
    n = 1+max(a,b).bit_length()
    return packbits("1"+num(n,5)+num(a,n)+num(b,n)+"0"+_translate(round(x*20),round(y*20)))


def _place(symbol,depth,x,y,sx=1,sy=1,label="",mask=0):
    flags = 6 | (32 if label else 0) | (64 if mask else 0)
    return tag(26,bytes([flags])+u(depth)+u(symbol)+_matrix(x,y,sx,sy)+
               (label.encode("ascii")+b"\0" if label else b"")+(u(mask) if mask else b""))


def _slice(symbol,texture,left,right,top,bottom,w,h):
    # Bitmap coordinates are in the logical 3200 by 2400 texture, even
    # when the local DE archive supplies a padded power-of-two DDS.
    ax,ay = round(65536*w/(right-left)),round(65536*h/(bottom-top))
    n = max(ax,ay).bit_length()+1
    matrix = packbits("1"+num(n,5)+num(ax,n)+num(ay,n)+"0"+
                      _translate(-round(left*ax/65536),-round(top*ay/65536)))
    edges = "0001001"
    for delta,vertical in ((w,0),(h,1),(-w,0),(-h,1)):
        bits = max(2,1+abs(delta).bit_length())
        if bits>17:
            raise ValueError("Slice exceeds SWF straight edge limit")
        edges += "11"+num(bits-2,4)+"0"+str(vertical)+num(delta,bits)
    return tag(32,u(symbol)+_rect(0,w,0,h)+b"\x01\x43"+u(texture)+matrix+
               b"\0\x10"+packbits(edges+"000000"))


def geometry(width):
    # Design pixels. Reserve a 16:9 upper opening on widescreen, widening
    # the text column separately. The lower aperture is about 2:1 at 1080p.
    extra = width/20 - 1024
    if not -.1 <= extra <= 3072:
        raise ValueError("Expected campaign aspect ratio between 4:3 and 16:3")
    footage = min((1055*16/9-1585)*.32, max(0,extra)*.5)
    column = extra-footage
    return column,footage


def _surround(width,history):
    # Slice the top rail independently to keep its skull centred. Keep
    # the portrait, metal divider, all four corners and end caps intact.
    column,footage = geometry(width)
    extra = column+footage
    unit = 1 if history else .64
    atlas, symbol = (10,11) if history else (11,12)
    header = [(0,0),(100,0),(1490,extra/2),(1710,extra/2),(3100,extra),(3200,extra)]
    body = ([(0,0),(890,0),(3070,extra),(3200,extra)] if history else
            [(0,0),(104,0),(1440,column),(1620,column),(3080,extra),(3200,extra)])
    shapes = bytearray()
    display = bytearray()
    depth = 0
    for top,bottom,parts in ((0,112,header),(112,2400,body)):
        y = round(top*6.4/unit)
        h = round(bottom*6.4/unit)-y
        for (start,dx),(end,ex) in zip(parts,parts[1:]):
            x = round((start*.32+dx)*20/unit)
            w = round((end*.32+ex)*20/unit)-x
            depth += 1
            # Subpixel antialiasing can leave the scene visible between
            # adjacent opaque strips. Bleed one pixel under the next piece.
            bleed = round(20/unit)
            shapes += _slice(100+depth,atlas,start,end,top,bottom,
                             w+(bleed if end<3200 else 0),h+(bleed if bottom<2400 else 0))
            display += _place(100+depth,depth,x/20,y/20)
    return bytes(shapes)+tag(39,u(symbol)+u(1)+display+tag(1,b"")+tag(0,b""))


def _video(width):
    column,footage = geometry(width)
    left = 1557*.32+column
    right = 3143*.32+column+footage
    # Let video run four logical pixels under the frame. The 4:3 fallback
    # crops the sides rather than squeezing the creatures horizontally.
    h = (1205-150)*.32+8
    w = h*16/9
    return (min((left+right-w)/2,width/20-w-1),150*.32-4,w,h)


def _screen(raw,width,history):
    raw = _widget(raw,b"Swf",width/20480)
    if history:
        return raw
    x,y,w,h = _video(width)
    pos = ((1024-width/20)/2+x)/1024,y/768
    for name,pair in ((b"position",pos),(b"size",(w/1024,h/768))):
        pattern = rb'(?m)^(\t{4}'+name+rb' =\s*\{\s*)[-.\d]+,(\s*)[-.\d]+,'
        def replace(m):
            return m[1]+f"{pair[0]:.9f},".encode()+m[2]+f"{pair[1]:.9f},".encode()
        before,split,after = raw.partition(b'name = "ctmMovieWidget"')
        if not split or not re.search(pattern,after[:680]):
            raise ValueError("Missing video rectangle")
        raw = before+split+re.sub(pattern,replace,after,count=1)
    return raw


def _positions(width,history):
    column,footage = geometry(width)
    extra = column+footage
    if history:
        return {
            (0,1,30): _place(30,1,0,0,label="screen"),
            (30,1,29): _place(29,1,0,0,label="animation"),
            (29,1,7): _place(7,1,-35,-3.5,.9525,.9525,"TerritoryIconMovie"),
            (29,7,9): None, # tooltip hotspot, shifted below with its ClipActions
            (29,9,11): _place(11,9,0,0),
            (29,14,23): _place(23,14,798.2+extra,700.75,.5,.5,"ButtonBack"),
            (29,21,24): _place(24,21,205.2,692.2,label="Back"),
            (29,23,26): _place(26,23,30.4,264.7,1,1.010925,"History"),
            (29,24,27): _place(27,24,278.65,57.8,1,1.010925,"Description"),
            (29,25,28): _place(28,25,-248,354.45,label="TextToolTip"),
        }
    # The outer 'animation' origin is the top left of the metal plate.
    origin = 778.5 + column/.64
    span = 793 + footage/.64
    stretch = span/793
    size = 1.20*max(span/4096,461/2048)
    return {
        (0,1,37): _place(37,1,0,0,label="Nugget"),
        (37,1,36): _place(36,1,0,0,.64,.64,"animation"),
        (36,1,8): _place(8,1,origin-39*stretch,34.2,stretch,1,"door"),
        (36,8,9): _place(9,8,origin-45*stretch,0,stretch,1,mask=11),
        (36,9,10): _place(10,9,origin+(span-4096*size)/2,619,size,size,"DefeatImage"),
        (36,12,13): _place(13,12,0,0),
        (36,16,16): _place(16,16,41,89.5,label="Text"),
        (36,17,35): _place(35,17,1277.55+extra/.64,1090.4,1.5,1.5,"ButtonBackContinue"),
    }


def _offset(b):
    return 12+(5+4*(b[8]>>3)+7)//8


def _movie(raw,width,history):
    offset = _offset(raw)
    if raw[:4]!=b'GFX\x08' or offset!=(21 if history else 22):
        raise ValueError("Unexpected epilogue stage")
    column,_ = geometry(width)
    positions = _positions(width,history)
    texts = {26:width-20*62,27:width-20*312} if history else {16:round((692+column/.64)*20)}
    framed = []
    def visit(source,at,outer):
        out = bytearray()
        for i,k,d,p in gfx.tags(source,at):
            ident = int.from_bytes(d[:2],"little")
            if k==39 and ident in ((29,30) if history else (36,37)):
                out += tag(39,d[:4]+visit(d,4,ident))
            elif k==37 and ident in ((18,22) if history else (23,27,30,33)):
                # Dynamic text is selectable by default. It consumed clicks
                # in the centre of Back and Continue, above the stock hit art.
                end = 2+(5+4*(d[2]>>3)+7)//8
                if d[end:end+2]!=bytes((0x8d,0x21)):
                    raise ValueError("Unexpected caption flags")
                out += tag(37,d[:end+1]+bytes([0x31])+d[end+2:])
            elif k==26 and d[0]&2 and (key:=(outer,*struct.unpack_from("<HH",d,1))) in positions:
                replacement = positions.pop(key)
                if replacement is None:
                    # Preserve dynamic hover scripts, including exit cleanup.
                    if not d.startswith(bytes.fromhex("8607000900cd1120070e43e8b8ecf9")):
                        raise ValueError("History tooltip changed")
                    replacement = tag(26,d[:5]+_matrix(38,164.4,2.13379,.44098)+d[15:])
                elif d[0]&32:
                    if not any(d.endswith(label+b"\0") and replacement.endswith(label+b"\0")
                               for label in (b"screen", b"animation", b"TerritoryIconMovie", b"ButtonBack",
                                             b"Back", b"History", b"Description", b"TextToolTip", b"Nugget",
                                             b"door", b"DefeatImage", b"Text", b"ButtonBackContinue")):
                        raise ValueError("Unexpected display object name")
                out += replacement
            elif k==2 and ident==(11 if history else 12):
                out += _surround(width,history)
                framed.append(ident)
            elif k==37 and ident in texts:
                h = {16:19737,26:7916,27:2664}[ident]
                end = 2+(5+4*(d[2]>>3)+7)//8
                out += tag(37,d[:2]+_rect(-40,texts.pop(ident),-40,h)+d[end:])
            else:
                out += source[i:p+len(d)]
        return out
    result = bytearray(raw[:8]+_rect(0,width,0,15360)+raw[offset-4:offset])
    result += visit(raw,offset,0)
    if positions or texts or len(framed)!=1:
        raise ValueError(f"Incomplete screen patch {positions.keys()} {texts.keys()} {framed}")
    struct.pack_into("<I",result,4,len(result)-8)
    return bytes(result)


def _assets(archive,width,pair):
    history = pair==HISTORY
    screen,movie = map(archive.read,pair)
    return _screen(screen,width,history),_movie(movie,width,history)


def build(data):
    for pair in (NUGGET,HISTORY):
        for path,blob in zip(pair,_assets(gfx.a,_width(data),pair)):
            (data/path).write_bytes(blob)


def check(data):
    from qa_native import settings, seq
    for pair in (NUGGET,HISTORY):
        original = gfx.a.read(pair[1])
        def actions(b):
            rows = list(gfx.walk(b,_offset(b)))
            assert rows[-1][2]==0 and len(b)-8==struct.unpack_from("<I",b,4)[0]
            return [(k,d) for _,_,k,d,_ in rows if k in (12,34,43,71,1001)]
        reference = actions(original)
        for path,actual in zip(pair,_assets(gfx.a,_width(data),pair)):
            assert (data/path).read_bytes()==actual
        for w,h in ((1024,768),(1920,1080),(2560,1440),(3440,1440)):
            tw = round(w*15360/h)
            page,movie = _assets(gfx.a,tw,pair)
            widgets = {v.name:v for v in seq(settings(page).Screen.Widgets.Children)}
            def box(widget):
                left = (w-h*4/3)/2 + widget.position[1]*h*4/3
                top = widget.position[2]*h
                return left,top,left+widget.size[1]*h*4/3,top+widget.size[2]*h
            left,top,right,bottom = box(widgets["Swf"])
            assert max(abs(left),abs(top),abs(right-w),abs(bottom-h)) < .1
            assert movie[8:_offset(movie)-4]==_rect(0,tw,0,15360)
            assert actions(movie)==reference
            if pair==NUGGET:
                l,t,r,b = box(widgets["ctmMovieWidget"])
                col,extra = geometry(tw)
                assert abs((r-l)/(b-t)-16/9)<.001
                x1,x2 = (1558*.32+col)*h/768,(3143*.32+col+extra)*h/768
                assert l<x1<x2<r and t<150*h/2400 and 1205*h/2400<b<1262*h/2400
                assert 0<l<r<w
    print("EPILOGUE PASS | 2 full-width screens, 4 layouts, movie bleed and stock actions")


def check_reel(reel):
    if digest(reel)==OLD_REEL:
        raise ValueError("Obsolete still of the standard")
    meta = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-i",str(reel),
                           "-t","0","-f","null","-"],check=True,capture_output=True).stderr
    assert b"Video: vp9" in meta and b"1280x720" in meta and b"30 fps" in meta
    assert b"Audio:" not in meta and b"00:00:14.20" in meta
    print("REEL PASS | 3 in-engine shots, 1280x720, 30 fps, no audio")
