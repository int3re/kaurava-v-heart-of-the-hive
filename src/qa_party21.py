"""Check the menu protocol without touching installation or save files.

Optional --stock reads the installed DXP3 menu. Optional --map reads a
private Kaurava V build. Neither test writes or exports a retail movie.
"""
from argparse import ArgumentParser
from pathlib import Path
import struct
import party21 as p

u=p.u
require=p.require
ACTIONS={"Mode":["Solo","Host","Cancel"],"Joining":["Cancel"],"Waiting":["Cancel"],
         "Roster":["Next","Prev","Refresh","Invite","Cancel"],"Empty":["Refresh","Cancel"],
         "Linked":[],"Lost":["Retry","Cancel"],"Notice":["Cancel"]}


def refused(fn, *args):
    try:
        fn(*args)
    except (ValueError,struct.error):
        return
    raise AssertionError("an incompatible movie was accepted")


def fixture(main, overhead=0):
    # A one-pixel stand-in is sufficient for checking button actions.
    font=13 if main else 291
    fmt=(b'\x01\0' if main else b'\x01\0\x01\0')
    tags=p.tag(57 if main else 71,b"FontDecor.swf\0"+fmt+u(font)+b"FontDecor\0")
    if main:
        tags+=p.geom(1,p.corners(1,1,0),"000000")
        for i,name in p.LAUNCH.items():
            raw=p.make_button(i,[(15,1,1,1)],p.fs("ButtonClicked",name)+p.fs("PlaySound","unchanged"))
            d=raw[6:]
            start=3+p.short(d,3)
            extra=b"\0\0\1\0"+p.fs("PlaySound","over")+b"\0"
            tags+=p.tag(34,d[:start]+u(len(d)-start)+d[start+2:]+extra)
    count=1 if main else 3
    body=p.bound(1024,768)+u(30*256)+u(count)+tags+p.SHOW*count+p.END
    return (b"GFX\x07" if main else b"GFX\x08")+struct.pack("<I",len(body)+8-overhead)+body


def validate(before,main):
    after=p.patch(before,main)
    records=list(p.segments(after))
    require(len(after)-struct.unpack_from("<I",after,4)[0]==len(before)-struct.unpack_from("<I",before,4)[0],
            "size convention")
    # New symbols must fit entirely before the first frame. Removing them and
    # undoing the three event substitutions must recover the original records.
    skip=False
    expected=list(p.segments(before))
    pos=0
    count=0
    seen=set()
    for _,k,d in records:
        if not skip and k in (32,34,37,39) and p.short(d)>800:
            require(expected[pos][1]==1,"late definition")
            skip=True; count+=1
        if skip:
            if k!=1:
                if k==26:
                    require(d[0]==38 and p.short(d,1)>=900, "bad root overlay")
                    field=d[10:].split(b'\0')[0]
                    require(field not in seen, "duplicate root clip")
                    seen.add(field)
                continue
            skip=False
        _,key,old=expected[pos]
        require(key==k,"tag order changed")
        if main and k==34 and p.short(d) in p.LAUNCH:
            button=p.short(d)
            name=p.LAUNCH[button]
            stock=p.fs("ButtonClicked",name)
            route=p.dispatch(name)
            a=3+p.short(d,3)
            require(d[a+4:a+4+len(route)]==route and d.count(stock)==1 and
                    d.count(p.fs("K5Party",name))==1, "wrong route")
            require(d[:a]+u(p.short(d,a)+len(stock)-len(route))+d[a+2:].replace(route,stock)==old,
                    "changed sound, hint or rollover")
        else:
            require(d==old,"unrelated campaign data changed")
        pos+=1
    require(len(expected)==pos and count==1 and not skip,"unexpected frame changes")
    expected_names={("K5"+s).encode() for s in (p.MAIN if main else p.MAP)}
    require(seen==expected_names,"missing root clips")
    for state in expected_names:
        require(p.set_field(state.decode(),"_visible",False) in after,"visible before handshake")
    require(p.set_field("","K5Ready",True) not in after,"untrusted self activation")
    refused(p.patch,after,main)
    refused(p.patch,before[:-5],main)
    refused(p.patch,before.replace(b"FontDecor.swf\0",b"WrongFont.swf\0",1),main)
    if main:
        for name in p.LAUNCH.values():
            wrong=before.replace(p.fs("ButtonClicked",name),p.fs("ButtonClicked","x"*len(name)))
            refused(p.patch,wrong,main)
    return len(after)-len(before)


def launcher(name, flag):
    """Interpret only the conditional dispatch sequence, tracking both jumps."""
    tape=p.dispatch(name)
    pc=0
    stack=[]
    sent=[]
    steps=0
    while pc<len(tape):
        steps+=1
        require(steps<20,"looping launcher")
        op=tape[pc]
        pc+=1
        arg=b""
        if op>=128:
            n=p.short(tape,pc)
            arg=tape[pc+2:pc+2+n]
            require(len(arg)==n,"truncated operand")
            pc+=2+n
        if op==0x96:
            if arg==b"\x05\x01":
                stack.append(True)
            else:
                require(arg[0]==0 and arg[-1]==0,"unsupported push")
                stack.append(arg[1:-1].decode("ascii"))
        elif op==0x1c:
            require(stack.pop()=="_root","bad object")
            stack.append({"K5Ready":flag})
        elif op==0x4e:
            member=stack.pop()
            stack.append(stack.pop()[member])
        elif op==0x66:
            right,left=stack.pop(),stack.pop()
            stack.append(type(left) is type(right) and left==right)
        elif op in (0x9d,0x99):
            if op==0x99 or stack.pop():
                pc+=struct.unpack("<h",arg)[0]
        elif op==0x83:
            sent.append(arg)
        else:
            raise ValueError(f"unsupported instruction {op}")
    cmd="K5Party" if flag is True else "ButtonClicked"
    require(pc==len(tape) and not stack and sent==[p.fs(cmd,name)[3:]],"bad launcher flow")


def test():
    for name in p.LAUNCH.values():
        for flag in (None,True,False,"true",1,{},[]):
            launcher(name,flag)
    for surface in (True,False):
        for size in (0,8):
            validate(fixture(surface,size),surface)
        for state in (p.MAIN if surface else p.MAP):
            blob,targets=p.sample(state,menu=surface)
            require(blob[:4]==b"FWS\x08" and struct.unpack_from("<I",blob,4)[0]==len(blob),
                    "test movie header")
            require(sorted(k for s,k in targets if s==state)==sorted(ACTIONS[state]),"control mismatch")
            active=[pt for (s,key),pt in targets.items() if s==state]
            require(len(set(active))==len(active),"overlapping target centers")
            for key in ACTIONS[state]:
                require(p.fs("K5Party",key) in blob,"missing command")
    print("MOVIE OK launchers=3 inputs=7 surfaces=2 states=11")


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--stock",type=Path,help="Path to installed DXP3Data.sga")
    cli.add_argument("--map",type=Path,help="Path to staged 0.18.2 metamap.gfx")
    args=cli.parse_args()
    test()
    if args.stock:
        from sga import SGA
        src=SGA(args.stock).read("art/ui/swf/metamap_mainmenu.gfx")
        print("MAIN OK added bytes",validate(src,True))
    if args.map:
        print("MAP OK added bytes",validate(args.map.read_bytes(),False))
