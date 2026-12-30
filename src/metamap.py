"""Add five territory buttons and expand the AVM1 territory index lookups in the installed map."""
import math,struct
from gfx import get,tags
from selection import u,tag,place,push,mat,block,bound,num,packbits
from world3d import (ids,C,R,front,add,mul,eye,cross,unit,left,up,site_normal,
                     boundary,direction,longitude,SECTORS)
order=['K5_Hive','K5_Pool','K5_Spores','K5_Ruins','K5_Wastes']
def I(d):return int.from_bytes(d[:2],'little')
def project_raw(w):
    fwd=unit((-.0415,-.6088,-.7923))
    right=unit(cross((0,1,0),fwd))
    up=cross(fwd,right)
    d=add(w,mul(eye,-1))
    dot=lambda a:sum(x*y for x,y in zip(a,d))
    f=384/math.tan(.89884454/2)/dot(fwd)
    return (512+f*dot(right),384-f*dot(up))
def project(w):
    return tuple(map(round,project_raw(w)))
def limb(t):
    # Project the camera's tangent circle, not a screen-aligned disc.
    # This preserves the subtle perspective tilt on the edge of the map.
    radius=R/math.dist(C,eye)
    normal=add(mul(left,-math.cos(t)),mul(up,math.sin(t)))
    ray=add(mul(front,radius),mul(normal,math.sqrt(1-radius**2)))
    return project_raw(add(C,mul(ray,R)))
def site(j):
    return project(add(C,mul(site_normal(j),R)))
def footprint(j):
    # Use the same vertices as the model on the inner seam. Continue each
    # radial frontier only to the tangency point of this perspective camera.
    def xy(t,z):
        return project_raw(add(C,mul(direction(t,z),R)))
    def horizon(t):
        lo,hi=boundary(t),math.pi
        for _ in range(24):
            mid=(lo+hi)/2
            if sum(a*b for a,b in zip(direction(t,mid),front))>R/math.dist(C,eye):
                lo=mid
            else:
                hi=mid
        return lo
    turns=[longitude(j,i/SECTORS) for i in range(SECTORS+1)] if j else [
           i/SECTORS for i in range(4*SECTORS+1)]
    arc=[xy(t,boundary(t)) for t in turns]
    if not j:return arc,arc
    def meridian(t):
        start,end=boundary(t),horizon(t)
        return [xy(t,start+(end-start)*k/24) for k in range(25)]
    near=meridian(turns[0])
    far=meridian(turns[-1])
    outline=near+[xy(t,horizon(t)) for t in turns[1:-1]]+far[::-1]+arc[-2::-1]
    return outline,near
def wedge(i,j,color):
    points=[(round(x*20),round(y*20)) for x,y in footprint(j)[0]]
    x,y=points[0]
    bits='000101'+num(16,5)+num(x,16)+num(y,16)+'1'
    for xx,yy in points[1:]:
        if (xx,yy)==(x,y):continue
        bits+='11'+num(14,4)+'1'+num((xx-x),16)+num((yy-y),16)
        x,y=xx,yy
    return tag(32,u(i)+bound(1024,768)+b'\1\0'+bytes.fromhex(color)+b'\x00\x10'+packbits(bits+'000000'))
def contour(i,j):
    from routes7 import line
    return line(i,[footprint(j)[1]],34,'d5b88bb5',(0,0))
def hotspot(j,name,centres):
    from routes7 import highlight
    i=600+j*4
    shape=wedge(i,j,'f6d79e52')+wedge(i+1,j,'ffe1a485')+highlight(j,centres)
    record=b''.join(bytes([flags])+u(ch)+u(dp)+mat()+b'\x04' for flags,ch,dp in [(10,i,1),(4,i+1,2),(6,620+j,3)])+b'\0'
    cmds=b''
    for flag,ev,sound in [(8,'Clicked','click'),(1,'RollOver','over'),(2,'RollOut','')]:
        def fs(cmd,arg):
            d=b'FSCommand:'+cmd.encode()+b'\0'+arg.encode()+b'\0'
            return b'\x83'+u(len(d))+d
        body=fs('Button'+ev,name)
        if sound:body+=fs('PlaySound','MetaMap/FE_MMSFX_territory_'+sound)
        code=push('_root')+b'\x1c'+push('TerritorySelectionEnabled')+b'\x4e\x12\x9d\x02\x00'+u(len(body))+body+b'\0'
        cmds+=u(len(code)+4 if sound else 0)+u(flag)+code
    # No Up artwork. The button now owns hit, hover and press states only.
    return shape+tag(34,u(i+2)+b'\0'+u(len(record)+2)+record+cmds),place(i+2,66+j,0,0,name)
# The stock zoom creates a second, unnamed masked instance of the map.
# Keep that view independent of the five new sectors and both warp links.
# These three layouts reuse the installed artwork by symbol reference.
ZOOM_LAYOUTS={141:695,203:696,208:697}
def zoom_layout(sprite):
    key=I(sprite)
    layout=bytearray(sprite)
    layout[:2]=u(ZOOM_LAYOUTS[key])
    for _,kind,raw,p in tags(sprite,4):
        if kind==26 and raw[0]&2 and I(raw[3:]) in ZOOM_LAYOUTS:
            layout[p+3:p+5]=u(ZOOM_LAYOUTS[I(raw[3:])])
    return tag(39,bytes(layout))

def surface_visible(visible):
    actions=bytearray()
    for name in (*order,'K5Roads','K5Atmosphere'):
        actions+=push('this')+b'\x1c'+push('Fill')+b'\x4e'+push(name)+b'\x4e'
        actions+=push('_visible')+push(int(visible))+b'\x4f'
    return tag(12,bytes(actions)+b'\0')

def gate_frontiers(sprite):
    """Gate map-only controls on the actual overlay timeline, including fast returns."""
    assert I(sprite)==217
    seen=set()
    out=bytearray(sprite[:4])
    label=None
    fading_in=False
    for at,kind,raw,p in tags(sprite,4):
        if kind==43:
            label=raw.rstrip(b'\0')
        elif kind==26 and raw[0]&2 and I(raw[3:])==208:
            if label==b'zoom_in_k_ii':
                # Preserve the mask depth, transform and anonymous placement.
                assert raw[0]==0x16 and I(raw[1:])==3
                raw=raw[:3]+u(ZOOM_LAYOUTS[208])+raw[5:]
                seen.add('zoom')
            else:
                assert label==b'enabled' and raw.endswith(b'Fill\0')
        elif kind==12 and fading_in and raw==b'\x07\x00':
            # The final Stop follows the last colour transform of "appear".
            # No timer, polling, or assumptions about render or movie frame rate.
            assert label is None
            label=b'settled'
            fading_in=False
        elif kind==1:
            if label in (b'enabled',b'disappear',b'disabled',b'appear',b'settled'):
                assert label not in seen
                seen.add(label)
                out+=surface_visible(label in (b'enabled',b'settled'))
                fading_in=label==b'appear'
            label=None
        out+=sprite[at:p]+raw
    assert not fading_in and seen=={b'enabled',b'disappear',b'disabled',b'appear',b'settled','zoom'}
    return bytes(out)
def lookups(d):
    from elite17 import expand_resets
    # Prepend independent short return paths. No change to the stock switch branch offsets.
    pool=d[5:3+I(d[1:])].split(b'\0')
    prefix={b'GetCommanderIcon':'commander_icon_',b'GetAttackArrow':'attack_arrow_',b'GetAIArrow':'ai_arrow_',b'GetTerritoryStrengthIcon':'TS_'}
    replacements=[]
    for func,pre in prefix.items():
        p=d.index(b'\x96\x02\x00\x08'+bytes([pool.index(func)])+b'\x8e')+5
        a=p+3+I(d[p+1:])
        assert b'_territoryIndex\0' in d[p:a] and d[a:a+5]==b'\x96\x02\x00\x04\x02'
        ext=b''
        for index,name in enumerate(order,31):
            body=b'\x96\x02\x00\x04\x01'+push('UIOverlay')+b'\x4e'+push('Fill')+b'\x4e'
            if pre=='attack_arrow_':body+=push('attackarrows')+b'\x4e'
            body+=push(pre+name.lower())+b'\x4e\x3e'
            ext+=b'\x96\x02\x00\x04\x02'+push(index)+b'\x49\x12\x9d\x02\x00'+u(len(body))+body
        replacements.append((a,ext))
    # GetRaceStronghold uses the race id (unlike the territory lookup above).
    # Index five is the stock neutral entry. The tenth playable race is 10.
    p=d.index(b'\x96\x02\x00\x08'+bytes([pool.index(b'GetRaceStronghold')])+b'\x8e')+5
    a=p+3+I(d[p+1:])
    assert b'_index\0' in d[p:a] and d[a:a+5]==b'\x96\x02\x00\x04\x02'
    body=b'\x96\x02\x00\x04\x01'+push('UIOverlay')+b'\x4e'+push('Fill')+b'\x4e'
    body+=push('stronghold_tyranids')+b'\x4e\x3e'
    replacements.append((a,b'\x96\x02\x00\x04\x02'+push(10)+b'\x49\x12\x9d\x02\x00'+u(len(body))+body))
    for a,ext in sorted(replacements,reverse=True):
        d=d[:a-2]+u(I(d[a-2:])+len(ext))+ext+d[a:]
    return expand_resets(d,'ClearAttackArrows')
def patch():
    import routes7
    b=get('metamap')
    assert b[:4]==b'GFX\x08'
    movie=b[:21]
    old={(k,I(d)):d for _,k,d,_ in tags(b,21) if k in (1001,2,39)}
    pos=[site(j) for j in range(5)]
    print('K5 projection',project(C),pos)
    attached=False
    for i,k,d,p in tags(b,21):
        if k==12 and b'GetCommanderIcon\0' in d:d=lookups(d)
        if k==37 and d.endswith(b'$3211060\0'):
            assert I(d[14:])==700
            d=d[:14]+u(570)+d[16:]  # all four states of the End Turn label
        if k==39 and I(d) in ZOOM_LAYOUTS:movie+=zoom_layout(d)
        if k==39 and I(d)==141:
            defs,d=routes7.patch(d,dict(zip(ids,pos)))
            movie+=defs
        if k==39 and I(d)==201:
            # The fixed crest and moving army now have separate symbols.
            movie+=routes7.hive(old)
            at=next(q for q,key,_,_ in tags(d,4) if key==0)
            ext=tag(12,b'\x07\x00')+tag(43,b'commander_icon_tyranids_race\0')+place(633,1,0,0,'Icon')+tag(1,b'')
            d=d[:2]+u(I(d[2:])+1)+d[4:at]+ext+d[at:]
            # New slots start blank until the engine assigns a commander to them.
            blank=tag(12,b'\x07\x00')+tag(1,b'')
            movie+=tag(39,u(634)+u(I(d[2:])+1)+blank+d[4:])
        if k==39 and I(d)==217:d=gate_frontiers(d)
        if k==39 and I(d) in (203,208):
            off=next(q for q,key,_,_ in tags(d,4) if key==1)
            ext=b''
            if I(d)==208:
                # UIOverlay.Fill is at the stage origin. Depths 66..70 lie
                # between the map furniture and the pulsing route graphic.
                occupied={I(rec[1:]) for _,t,rec,_ in tags(d,4) if t==26}
                occupied.update(I(rec[2:]) for _,t,rec,_ in tags(d,4) if t==70)
                assert not occupied.intersection([*range(65,72),98]) and not attached
                # Static frontiers travel with the road overlay, never in the
                # button's Up state. Keep the existing guard and route depths.
                frontiers=[603+j*4 for j in range(len(ids))]
                movie+=b''.join(contour(i,j) for j,i in enumerate(frontiers))
                defs,item=routes7.surface(dict(zip(ids,pos)),limb,frontiers)
                movie+=defs
                ext+=item
                for j,name in enumerate(ids):
                    defs,item=hotspot(j,next(t for t in order if t.lower()==name),dict(zip(ids,pos)))
                    movie+=defs
                    ext+=item
                attached=True
            for j,name in enumerate(ids):
                x,y=pos[j]
                # Fortress, routes and hit area share a single anchor. The
                # moving army stays above the square instead of covering it.
                cap=8 if name=='k5_hive' else 0
                if I(d)==203:ext+=place(202,80+j,x-15,y-26-cap,'attack_arrow_'+name)
                else:
                    ext+=place(634,360+j,x-16,y-31-cap,'commander_icon_'+name)
                    ext+=place(204,366+j,x,y-cap,'ai_arrow_'+name)
                    ext+=place(207,372+j,x+5,y+7+cap,'TS_'+name)
            d=d[:off]+ext+d[off:]
        movie+=tag(k,d) if k not in [0,1] else u(k<<6)
    assert attached
    return movie[:4]+struct.pack('<I',len(movie))+movie[8:]
def build(data):
    (data/'art/ui/swf/metamap.gfx').write_bytes(patch())
