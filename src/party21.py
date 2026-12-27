"""Opt-in campaign menu experiment for 0.21. No launch, injection or installer.

patch() takes bytes from a private build. sample() needs no game files. Both
use the exact same AVM1 controls, route checks and state names as front21.hpp.
"""
from functools import lru_cache
import struct
from selection import packbits, num, bound, tag, u, mat, push, place

LAUNCH = {39: "LoadCampaign", 50: "NewCampaign", 56: "ContinueCampaign"}
MAIN = ("Mode", "Joining", "Lost", "Notice", "Linked")
MAP = ("Roster", "Empty", "Waiting", "Lost", "Notice", "Linked")
SHOW, END = u(64), u(0)
C = "f1dec0"
GOLD = "d1aa6c"
GREY = "c5c6c3"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def short(payload, i=0):
    return struct.unpack_from("<H", payload, i)[0]


def segments(blob):
    # Keep untouched records byte-identical, including original short tags.
    start = 21
    while start < len(blob):
        word = short(blob, start)
        length = word & 63
        at = start + 2
        if length == 63:
            length = struct.unpack_from("<I", blob, at)[0]
            at += 4
        require(at + length <= len(blob), "truncated movie")
        yield start, word >> 6, blob[at:at + length]
        start = at + length


def fs(cmd, arg):
    text = ("FSCommand:" + cmd + "\0" + arg + "\0").encode("ascii")
    return b'\x83' + u(len(text)) + text


def boolean(value):
    return b'\x96\x02\0\x05' + bytes([int(value)])


ROOT = push("_root") + b"\x1c"
READY = ROOT + push("K5Ready") + b"\x4e" + boolean(True) + b"\x66"


def dispatch(name):
    # Only a *boolean true* supplied by the embedding movie host opts in.
    # Otherwise fall through to the exact retail ButtonClicked command.
    require(name in LAUNCH.values(), "unknown launcher")
    old, new = fs("ButtonClicked", name), fs("K5Party", name)
    jump = b"\x99\x02\0" + u(len(new))
    return READY + b"\x9d\x02\0" + u(len(old) + len(jump)) + old + jump + new


def route(d, name):
    start = 3 + short(d, 3)
    size = short(d, start)
    old = fs("ButtonClicked", name)
    new = dispatch(name)
    require(start >= 6 and size >= len(old) + 5 and start + size <= len(d) and
            short(d, start + 2) == 8 and d[start+4:start+4+len(old)] == old and
            d[start + size - 1] == 0 and d.count(old) == 1, "unfamiliar button")
    return (d[:start] + u(size + len(new)-len(old)) + u(8) + new +
            d[start + 4 + len(old):])


def set_field(obj, key, value):
    out = ROOT
    for part in obj.split("."):
        if part:
            out += push(part) + b"\x4e"
    return out + push(key) + (boolean(value) if type(value) is bool else push(value)) + b"\x4f"


def geom(i, vertices, color):
    # DefineShape3. Absolute start is followed by signed, straight edges.
    width = max(x for x, _ in vertices)
    height = max(y for _, y in vertices)
    rgba = bytes.fromhex(color + ("ff" if len(color) == 6 else ""))
    require(len(rgba) == 4 and 0 < width < 1638 and 0 < height < 1638, "invalid plate")
    path = "000101" + num(16, 5) + num(vertices[0][0]*20,16) + num(vertices[0][1]*20,16) + "1"
    for (x,y),(xx,yy) in zip(vertices,vertices[1:] + vertices[:1]):
        require((x,y)!=(xx,yy), "zero edge")
        path += "11" + num(14,4) + "1" + num((xx-x)*20,16) + num((yy-y)*20,16)
    return tag(32,u(i)+bound(width,height)+b"\x01\0"+rgba+b"\0\x10"+packbits(path+"000000"))


def corners(w,h,r):
    if r:
        return ((r,0),(w-r,0),(w,r),(w,h-r),(w-r,h),(r,h),(0,h-r),(0,r))
    return ((0,0),(w,0),(w,h),(0,h))


def make_button(i, shapes, code):
    records = b''.join(bytes([flags])+u(ch)+u(dp)+mat(x,y)+b'\x04'
                       for dp,(flags,ch,x,y) in enumerate(shapes,1))+b'\0'
    return tag(34,u(i)+b'\0'+u(len(records)+2)+records+u(0)+u(8)+code+b'\0')


class Plates:
    def __init__(self, menu, device=False):
        self.menu, self.device = menu, device
        self.defs = bytearray()
        self.next = 800
        self.clicks = {}
        self.poly = lru_cache(maxsize=256)(self._poly)
        self.text = lru_cache(maxsize=200)(self._text)

    def alloc(self):
        self.next += 1
        return self.next

    def _poly(self, points, color):
        i = self.alloc()
        self.defs += geom(i, points, color)
        return i

    def box(self,w,h,color,r=0):
        return self.poly(corners(w,h,r),color)

    def _text(self,w,h,size,string,fg=C,align=2):
        i = self.alloc()
        font = 1 if self.device else (13 if self.menu else 291)
        flags = b"\x8d" + bytes([48 if self.device else 49])
        field = (u(i)+bound(w,h)+flags+u(font)+u(size*20)+bytes.fromhex(fg+"ff")+
                 bytes([align])+bytes(9)+string.encode("utf8")+b"\0")
        self.defs += tag(37, field)
        return i

    def sprite(self,content):
        i = self.alloc()
        self.defs += tag(39,u(i)+u(1)+content+SHOW+END)
        return i

    def button(self,items,code):
        i = self.alloc()
        self.defs += make_button(i,items,code)
        return i

class Clip:
    def __init__(self,p,page='',origin=(0,0)):
        self.p, self.page, self.origin = p,page,origin
        self.depth, self.body = 0, bytearray()

    def put(self,asset,x,y,name=""):
        self.depth += 1
        self.body += place(asset,self.depth,x,y,name)

    def done(self):
        return self.p.sprite(self.body)

    def rect(self,x,y,w,h,color,r=0):
        self.put(self.p.box(w,h,color,r),x,y)

    def polygon(self,x,y,points,color):
        self.put(self.p.poly(tuple(points),color),x,y)

    def txt(self,x,y,w,size,string,color=C,name=""):
        self.put(self.p.text(w,size+10,size,string,color),x,y,name)

    def gem(self,x,y,r,color):
        self.polygon(x-r,y-r,[(0,r),(r,0),(2*r,r),(r,2*r)],color)

    def badge(self,cx,cy,double=False):
        # Original fleet insignia. The paired spines point at one common star.
        for shift in ((-19,19) if double else (0,)):
            x,y = cx+shift,cy+(5 if double else 0)
            for direction in (-1,1):
                shape=[(2,6),(15,0),(13,14),(6,25),(4,24),(9,9)]
                points=[(16+direction*u,v) for u,v in shape]
                self.polygon(x-16,y-14,points,GOLD)
                self.polygon(x-16,y-20,[(16+direction*u,v) for u,v in
                             [(2,8),(12,3),(7,10),(2,12)]],C)
            self.polygon(x-3,y-10,[(0,8),(3,0),(6,8),(3,29)],C)
        self.gem(cx,cy-24,4,"e87664")

    def button(self,x,y,w,h,text,key,accent=False,caption="",second=""):
        items=[]
        for flag,edge,fill,ink in [
            (9,"966647" if accent else "716557","542329" if accent else "242427",C),
            (2,"ffdb8d","80363b" if accent else "42383a","fff2d6"),
            (4,"bf894e","39191c","f5c27c")]:
            b=Clip(self.p)
            b.rect(0,0,w,h,edge,7)
            b.rect(1,1,w-2,h-2,"130f14",6)
            b.rect(3,3,w-6,h-6,fill,5)
            b.rect(10,4,w-20,1,"ffffff2b")
            b.rect(10,h-6,w-20,2,"0000004a")
            if caption:
                b.badge(w//2,49,key=="Host")
                b.txt(4,82,w-8,25,text,ink)
                b.rect(45,124,w-90,1,"9c806479")
                b.gem(w//2,124,3,GOLD)
                b.txt(2,137,w-4,16,caption,"e8d8c6")
                b.txt(2,160,w-4,16,second,"e8d8c6")
            else:
                size=18 if w>=155 else 20
                if key in ("Prev","Next"):
                    pts=[(0,9),(10,0),(14,0),(7,9),(14,18),(10,18)]
                    if key=="Next":
                        pts=[(14-u,v) for u,v in pts]
                    b.polygon(w//2-7,h//2-9,pts,ink)
                else:
                    b.txt(1,(h-size)//2-4,w-2,size,text,ink)
            items.append((flag,b.done(),0,1 if flag==4 else 0))
        action=dispatch(key) if key in LAUNCH.values() else fs("K5Party",key)
        if key not in LAUNCH.values():
            action+=fs("PlaySound","MetaMap/FE_MMSFX_button_click")
        self.put(self.p.button(items,action),x,y,"Act"+key)
        self.p.clicks[self.page,key]=(x+w//2+self.origin[0],y+h//2+self.origin[1])

    def foil(self):
        # Modal backdrop covers wider viewports and blocks stock buttons.
        for x in (-1024,0,1024):
            self.put(self.p.button([(15,self.p.box(1024,768,"010409a5"),0,0)],b""),x-152,-147)
        for pad,color in [(-7,"01010688"),(-3,"000000c4"),(0,"aca090"),(1,"3c393a"),
                          (4,"14131a"),(7,"705b49"),(8,"222128"),(11,"14151a")]:
            self.rect(pad,pad,720-2*pad,474-2*pad,color,17)
        self.rect(17,17,686,47,"291e22",8)
        self.rect(17,60,686,1,"885841")
        self.rect(19,63,682,1,"443431")
        for x in (24,696):
            for y in (23,451):
                self.gem(x,y,6,"110d12")
                self.gem(x,y-1,4,"97816a")
                self.gem(x,y,2,"51483f")
        for side in (-1,1):
            for j in range(7):
                x=360+side*(203+j*13)
                self.polygon(x,34,[(0,10),(4,0),(10,0),(6,10)],
                             ("845045","73413b","6d3936","633531","572c2e","4d292a","42272a")[j])
        self.txt(110,27,500,16,"КАУРАВА  V     /     СЕРДЦЕ УЛЬЯ",GOLD)
        self.rect(63,377,594,1,"58453c")
        self.gem(360,377,7,"151519")
        self.gem(360,377,4,GOLD)

    def cancel(self,text="Назад"):
        self.button(260,396,200,49,text,"Cancel")

    def dynamic(self,y=176):
        if self.page=="Roster":
            self.txt(133,y+5,454,19,"",C,"Title")
        else:
            self.txt(50,y,620,24,"",C,"Title")
        self.txt(70,y+51,580,17,"",GREY,"Detail")

def overlay(p,state):
    clip=Clip(p,state,(152,147))
    if state=="Linked":
        clip.rect(0,0,292,40,"9d7d54",6)
        clip.rect(1,1,290,38,"17191ef7",5)
        clip.gem(24,20,6,"9ed7ad")
        clip.txt(38,7,246,16,"",C,"Title")
        return place(clip.done(),908,366,9,"K5Linked")
    clip.foil()
    titles={"Mode":"Режим кампании", "Roster":"Пригласить друга",
            "Empty":"Друзей в сети нет", "Waiting":"Ждём ответа",
            "Joining":"Подключение", "Notice":"Кампания", "Lost":"Связь потеряна"}
    clip.txt(30,78,660,30,titles[state])
    if state=="Mode":
        clip.button(47,141,303,207,"В одиночку","Solo",False,
                    "Весь рой под вашим","командованием")
        clip.button(370,141,303,207,"Вдвоём","Host",True,
                    "Общий флот-улей","У каждого свои отряды")
        clip.cancel()
    elif state=="Roster":
        clip.txt(50,130,620,16,"Выберите одного друга из Steam",GREY)
        clip.button(60,186,54,55,"","Prev")
        clip.button(606,186,54,55,"","Next")
        clip.dynamic(182)
        clip.button(117,291,215,56,"Обновить","Refresh")
        clip.button(345,291,258,56,"Пригласить","Invite",True)
        clip.cancel("Играть одному")
    elif state=="Empty":
        clip.badge(360,171,True)
        clip.txt(30,221,660,18,"Друг появится здесь, когда войдёт в сеть Steam.",GREY)
        clip.button(241,288,238,58,"Обновить","Refresh",True)
        clip.cancel("Играть одному")
    elif state in ("Waiting","Joining"):
        clip.badge(360,166,True)
        clip.dynamic(205)
        clip.txt(30,315,660,17,"На подключение отведено 90 секунд.",GOLD)
        clip.cancel("Отменить")
    elif state=="Lost":
        clip.dynamic()
        clip.button(241,288,238,58,"Подключиться","Retry",True)
        clip.cancel("В меню" if p.menu else "Играть одному")
    elif state=="Notice":
        clip.badge(360,166)
        clip.dynamic(216)
        clip.cancel("Понятно")
    else:
        raise ValueError("unrecognised page")
    return place(clip.done(),900+list(titles).index(state),152,147,"K5"+state)


def pages(p):
    states=MAIN if p.menu else MAP
    placed=b''.join(overlay(p,state) for state in states)
    hidden=b''.join(set_field("K5"+state,"_visible",False) for state in states)
    return placed,hidden


def patch(movie,menu):
    """Produce private in-memory GFX fixtures only. No side effects on disk."""
    require(len(movie)>=21,"truncated movie header")
    overhead=len(movie)-struct.unpack_from("<I",movie,4)[0]
    require(movie[:4]==(b'GFX\x07' if menu else b'GFX\x08') and
            overhead in (0,8) and
            movie[8:17]==bound(1024,768) and short(movie,19)==(1 if menu else 3),
            "unexpected movie")
    require(b'K5Party\0' not in movie and b'K5Ready\0' not in movie, "already patched")
    out=bytearray(movie[:21])
    pieces=list(segments(movie))
    require(pieces[-1][1:]==(0,b'') and sum(int(k==1) for _,k,_ in pieces)==short(movie,19),
            "unexpected timeline")
    p=Plates(menu)
    placed,hidden=pages(p)
    seen=set()
    inserted=False
    font=False
    for start,k,d in pieces:
        if k in (57,71) and d.startswith(b'FontDecor.swf\0'):
            font=d.endswith(u(13 if menu else 291)+b'FontDecor\0')
        if k in (2,6,7,10,11,14,20,21,22,32,33,34,35,36,37,39,46,48,75,83,84,1001):
            require(not (800 < short(d) <= p.next), "character ID in use")
        if k in (26,28,70):
            depth=short(d,{26:1,28:0,70:2}[k])
            require(depth<900, "unsupported foreground")
        if menu and k==34 and short(d) in LAUNCH:
            button=short(d)
            require(button not in seen,"duplicate launcher")
            seen.add(button)
            out+=tag(34,route(d,LAUNCH[button]))
            continue
        if k==1 and not inserted:
            require(font,"FontDecor must be imported")
            out+=p.defs+placed+tag(12,hidden+b'\0')
            inserted=True
        out+=movie[start:start+len(d)+(6 if (short(movie,start)&63)==63 else 2)]
    require(inserted and (not menu or seen==LAUNCH.keys()),"missing menu entry")
    return bytes(out[:4])+struct.pack("<I",len(out)-overhead)+bytes(out[8:])


def sample(state="Mode",ready=True,menu=None,name="Север",detail="В сети    1 / 3"):
    """Build a standalone test movie with no retail symbols or artwork."""
    if menu is None:
        menu=state not in ("Roster","Empty","Waiting")
    require(state in ("",)+(MAIN if menu else MAP), "wrong surface")
    p=Plates(menu,device=True)
    stage=Clip(p)
    stage.rect(0,0,1024,768,"11161f")
    stage.rect(0,0,1024,300,"181924")
    stage.rect(0,0,1024,95,"211820")
    stage.txt(0,34,1024,22,"КАУРАВА  V    /    ПРОВЕРКА ИНТЕРФЕЙСА",GOLD)
    for i,button in enumerate(LAUNCH.values()):
        stage.button(332,263+85*i,360,61,("Загрузить","Начать","Продолжить")[i],button,i==1)
    stage.txt(0,695,1024,16,"0.21     /     ТЕСТОВЫЙ ЭКРАН     /     ВНЕ ИГРЫ",GREY)
    placed,hide=pages(p)
    code=b"\x07"+hide
    if ready is not None:
        code+=set_field("","K5Ready",ready)
    if state:
        target="K5"+state
        if state not in ("Mode","Empty"):
            code+=set_field(target+".Title","text",name)
            if state!="Linked":
                code+=set_field(target+".Detail","text",detail)
        code+=set_field(target,"_visible",True)
    face=b"_serif"
    font=tag(48,u(1)+b'\0\0'+bytes([len(face)])+face+u(0)+u(2))
    body=bound(1024,768)+u(30*256)+u(1)+tag(9,b"\x13\x15\x1e")+font
    body+=p.defs+stage.body+placed+tag(12,code+b'\0')+SHOW+END
    require(p.next<4096,"unexpected symbol growth")
    return b"FWS\x08"+struct.pack("<I",len(body)+8)+body,p.clicks
