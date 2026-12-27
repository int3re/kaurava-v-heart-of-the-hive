"""Local UI delta for the retail Scaleform movie. All new button geometry is generated."""
import struct
def u(v):return struct.pack('<H',v)
def packbits(s):
    s+='0'*(-len(s)%8)
    return int(s,2).to_bytes(len(s)//8,'big')
def num(v,n):return format(v%(1<<n),f'0{n}b')
def bound(w,h):
    return packbits(num(16,5)+num(0,16)+num(w*20,16)+num(0,16)+num(h*20,16))
def mat(x=0,y=0):
    return packbits('00'+num(16,5)+num(x*20,16)+num(y*20,16))
def tag(k,d):
    return u((k<<6)|63)+struct.pack('<I',len(d))+d
def block(i,w,h,rgb):
    edges='000100'+'1'
    for v,y in [(w,0),(h,1),(-w,0),(-h,1)]:
        edges+='11'+num(14,4)+'0'+str(y)+num(v*20,16)
    return tag(32,u(i)+bound(w,h)+b'\1\0'+bytes.fromhex(rgb)+b'\x00\x10'+packbits(edges+'000000'))
def label(i,w,h,size,s,fg='fff6dfff',font=13,align=2):
    return tag(37,u(i)+bound(w,h)+b'\x8d\x31'+u(font)+u(size*20)+bytes.fromhex(fg)+bytes([align])+b'\0'*9+s.encode('utf8')+b'\0')
def place(i,depth,x,y,name=''):
    return tag(26,bytes([38 if name else 6])+u(depth)+u(i)+mat(x,y)+((name.encode()+b'\0') if name else b''))
def push(s):
    d=b'\0'+s.encode()+b'\0' if isinstance(s,str) else b'\x07'+struct.pack('<I',s)
    return b'\x96'+u(len(d))+d
def action():
    return push('tyranids_race')+push(1)+push('_root')+b'\x1c'+push('SelectRace')+b'\x52\x17\x00'
def button(i,items,code):
    rec=b''.join(bytes([flags])+u(ch)+u(dp)+mat(x,y)+b'\x04' for flags,ch,dp,x,y in items)+b'\0'
    return tag(34,u(i)+b'\0'+u(len(rec)+2)+rec+u(0)+u(4)+code)
def scaled(f,x,y):
    a=round(f*65536)
    return packbits('1'+num(18,5)+num(a,18)*2+'0'+num(16,5)+num(round(x*20),16)+num(round(y*20),16))
def select_frame(frame):
    code=push(frame)+push(1)+push('_root')+b'\x1c'
    for name in ('Button_anim','ButtonPanel','panel','K5Nids','ButtonBrood'):
        code+=push(name)+b'\x4e'
    return code+push('gotoAndStop')+b'\x52\x17'

def brood(original):
    """Reuse the retail template incl. its hover mask, rollover, tooltip and selected glow."""
    from gfx import tags
    file=b'k5portrait'
    result=tag(1001,u(203)+original[1001,132][2:8]+bytes([len(file)])+file)
    for k,i in [(2,133),(22,134),(34,135),(22,136),(39,137),(39,138),(39,139),(39,140)]:
        data=original[k,i]
        if k in (2,22):
            assert data.count(b'\x43'+u(132))==1
            data=data.replace(b'\x43'+u(132),b'\x43'+u(203))
        elif k==34:
            assert data[5:21]==bytes.fromhex('018500010000040e86000200000400a2')
            # Keep the retail click and hover sounds. Recalculate both action sizes
            # and the AVM1 pool / push sizes for the new race and tooltip strings.
            data=data.replace(u(133)+u(1),u(204)+u(1),1).replace(u(134)+u(2),u(205)+u(2),1)
            assert data[24:27]==b'\x88\x3b\x00'
            data=data.replace(b'chaos_marine_race',b'tyranids_race').replace(b'$3200030',b'$18145040')
            data=data[:20]+u(158)+data[22:25]+u(55)+data[27:]
            hover=20+158
            assert data[hover:hover+2]==u(109)
            data=data[:hover]+u(110)+data[hover+2:]
            data=data.replace(b'\x96\x16\x00\x00$18145040',b'\x96\x17\x00\x00$18145040')
        elif k==39:
            seq=data[:4]
            for at,t,rec,off in tags(data,4):
                if t==26 and rec[0]&2:
                    obj=int.from_bytes(rec[3:5],'little')
                    assert obj in (135,136,137,138,139)
                    rec=rec[:3]+u(obj+71)+rec[5:]
                    rec=rec.replace(b'ButtonChaos\0',b'ButtonBrood\0')
                seq+=u(t<<6) if t in (0,1) else tag(t,rec)
            data=seq
        result+=tag(k,u(i+71)+data[2:])
    return result

def patch():
    from gfx import get,tags
    b=get('raceselection')
    assert b[:4]==b'GFX\x08'
    pieces=list(tags(b,21))
    original={(k,int.from_bytes(d[:2],'little')):d for i,k,d,p in pieces if k in (2,22,34,37,39,1001)}
    movie=b[:21]
    attached=False
    for i,k,d,p in pieces:
        if k==12 and b'\x02race\0' in d:
            size=d.index(b'\x02race\0')+6
            count=int.from_bytes(d[size:size+2],'little')
            last=d.index(b'\x96\x04\x00\x08\x39\x04\x02\x9a\x01\x00\x00',size)
            assert last+11==size+2+count
            jump=push('K5')+push(1)+push('_root')+b'\x1c'
            for item in ('Sidebar','RightPanel','Summary','Stats','Elements'):jump+=push(item)+b'\x4e'
            jump+=push('gotoAndStop')+b'\x52\x17'
            jump+=select_frame('selected')
            eq=b'\x96\x02\x00\x04\x02'+push('tyranids_race')+b'\x49'
            code=select_frame('unselected')+eq+b'\x12\x9d\x02\x00'+u(len(jump))+jump
            d=d[:size]+u(count+len(code))+d[size+2:last]+code+d[last:]
        if k==39 and d[:2]==u(55):
            assert d[2:4]==u(9)
            # Add the tenth frame to the native title and body movie, keeping its fonts and background.
            for old,new,line in [(36,201,b'$18145040'),(38,202,b'$18145041$18145042$18145043$18145044')]:
                orig=original[37,old]
                if new==201:
                    movie+=label(201,249,28,16,'$18145040','ffff00ff',font=13)
                else:
                    movie+=tag(37,u(new)+orig[2:orig.index(b'$')]+line+b'\0')
            end=next(q for q,key,_,_ in tags(d,4) if key==0)
            frame=tag(28,u(1))+tag(28,u(2))+tag(43,b'K5\0')+tag(12,b'\x07\0')
            for q,key,rec,_ in tags(d,4):
                if q in (490,504):
                    assert key==26
                    frame+=tag(26,b'\x06'+rec[1:3]+u(201 if q==490 else 202)+rec[5:-2])
            d=d[:2]+u(10)+d[4:end]+frame+u(64)+d[end:]
        if k==26 and d.endswith(b'Button_anim\0'):
            d=d[:5]+scaled(.885,-460,8.5)+b'Button_anim\0'
        if k==39 and d[:2]==u(141):
            assert not attached
            attached=True
            movie+=brood(original)
            at=next(x for x,key,_,_ in tags(d,4) if key==1)
            d=d[:at]+tag(26,b'\x26'+u(41)+u(211)+scaled(.75031,-228.6,-136.25)+b'K5Nids\0')+d[at:]
        movie+=tag(k,d) if k not in (0,1) else u(k<<6)
    return movie[:4]+struct.pack('<I',len(movie))+movie[8:]
def build(data):
    f=data/'art/ui/swf/raceselection.gfx'
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_bytes(patch())
