"""Shared menu and race preview. A grounded threat display, then idle."""
from pathlib import Path
from world3d import chunk, parts, integer, string, header, pack, walk
import struct

SOUND = r"speech\races\tyranids\hivetyrant\selection"
PANEL = Path("art/ui/3d_models")
ART = Path("Tyranids_Art/Tyranids_Art/Data")
from inputs19 import ASSETS
TEXTURE = ASSETS / "ui17/k5portrait.dds"

def _motion(name, clip, cue=False, end=False):
    # WHE v4 one-shot. The clock of the motion is local to this screen.
    event = string("k5_call") + pack("f",.08) if cue else b""
    body = integer(1)+string(clip)+pack("IBI",0,1,int(cue))+event
    return chunk("DATAMTON",4,body+pack("I9f3B",2 if end else 0,0,0,0,0,.18,0,0,0,0,0,0,0),name)

def controller(base,*,grounded=True):
    event = chunk("DATAEVNT",3,integer(1)+string("sound")+string(SOUND),"k5_call")
    clause = chunk("DATACLAS",2,integer(1)+string("screen_exit")+bytes(6),"not_screen_exit")
    cond = chunk("DATACOND",1,integer(1)+string("not_screen_exit"),"not_screen_exit")
    # The combat charge holds the head at Y=4.2, but the menu rig idles
    # at Y=1.48. The natural look-around has the same feet and eye line
    # as idle_4. Keep a single voice cue on entry and no looping vocals.
    extra = _motion("enter","idle_6" if grounded else "charge",True) + _motion("exit","idle_4",end=True)
    def use(name):return string(name)+integer(3)
    def track(name,*motions):return string(name)+integer(len(motions))+b"".join(use(m) for m in motions)+integer(0)
    actions = (integer(4)+string("default")+integer(0)+integer(2)
               +string("race_enter")+integer(0)+string("not_screen_exit")+string("race_exit")+integer(2)
               +track("race_enter","enter","idle_shared","vis_default")+track("race_exit","exit","vis_default")
               +track("idle","idle_shared","vis_default"))
    result=header
    for k,n,v,b,_ in parts(base,24):
        if k=="FOLDREBP":
            inner=chunk("FOLDEVCT",1,event)+chunk("FOLDCLST",1,clause)+chunk("FOLDCONL",1,cond)
            for tag,key,version,p,_ in parts(b):
                if tag=="FOLDMTRE":p+=extra
                elif tag=="DATAACTS":p=actions
                else:assert tag=="DATASEUI"
                inner+=chunk(tag,version,p,key)
            b=inner
        result+=chunk(k,v,b,n)
    return result

def check_visibility(raw,whm):
    # WHE has separate namespaces for motion tracks and child actions.
    # A motion in the child list is silently ignored by the game.
    from battle_gear12 import _actions
    bits=list(walk(raw))
    acts=_actions(next(body for tag,_,_,body,_ in bits if tag=="DATAACTS"))
    motions={n.rstrip(b"\0").decode():p for k,n,_,p,_ in bits if k=="DATAMTON"}
    for key,(clips,children) in acts.items():
        assert all(m in motions for m,_,_ in clips),key
        assert all(a in acts for a,_,_ in children),key
    assert acts["default"]==([], [("race_enter",0,"not_screen_exit"),("race_exit",2,"")])
    for key in ("race_enter","race_exit","idle"):
        assert acts[key][0].count(("vis_default",3,""))==1,key
    animated={n.rstrip(b"\0") for k,n,_,_,_ in walk(whm) if k=="FOLDANIM"}
    for clip in ("vis_sth","vis_dvl","vis_spikestail"):
        assert string(clip) in motions["vis_default"] and clip.encode() in animated,clip


def build(mods,data):
    model=data/PANEL/"k5_frontend.whe"
    base=(mods/ART/PANEL/"tyranids_frontend.whe").read_bytes()
    model.write_bytes(controller(base))
    (data/"art/ui/swf/k5portrait.dds").write_bytes(TEXTURE.read_bytes())
    check(mods,data)

def check(mods,data,*,grounded=True):
    voice=mods/ART/"sound"/SOUND.replace("\\","/")
    clips=list(voice.glob("selection *.fda"))
    assert len(clips)==7 and all(p.stat().st_size>10000 for p in clips)
    p=data/PANEL
    b=(p/"k5_frontend.whe").read_bytes()
    check_visibility(b,(p/"k5_frontend.whm").read_bytes())
    assert b==controller((mods/ART/PANEL/"tyranids_frontend.whe").read_bytes(),grounded=grounded)
    assert b.count(SOUND.encode())==1 and b.count(b"k5_call")==2
    assert b"k5_call" not in (p/"k5_wargear.whe").read_bytes()
    assert (string("charge") not in b)==grounded and string("idle_6") in b
    names={c.rstrip(b"\0") for k,c,_,_,_ in walk((p/"k5_frontend.whm").read_bytes()) if k=="FOLDANIM"}
    assert {b"charge",b"idle_4",b"idle_2",b"idle_6"}<=names
    d=(data/"art/ui/swf/k5portrait.dds").read_bytes()
    assert d==TEXTURE.read_bytes() and struct.unpack_from("<II",d,12)==(512,512) and d[84:88]==b"DXT5"
    print("CHOICE PASS - framed portrait,", "grounded threat" if grounded else "legacy charge", "-> idle, one selection sound event with 7 variants")
