"""Short WHE-local discharges. No timers in SCAR, projectiles or gameplay modifiers."""
from pathlib import Path
import struct
import numpy as np
from chunks import s as read_string
from world3d import chunk, parts, header, string, integer, pack
from air15 import spray_effect
from terrain13 import _tga
import mother19
import titan19

FX = Path("art/fx/k5")
CONTROLLERS = (mother19.MODELS / (mother19.UNIT+".whe"), titan19.MODEL.with_suffix(".whe"))
NAMES = ("acid192", "ova192", "ichor192")
CUES = (
    {"idle_all_1": (("k5_exhale",2.18),), "idle_all_3": (("k5_exhale",3.42),),
     "die_normal_all_1": (("k5_break",1.04),("k5_exhale",1.24))},
    {"idle4": (("k5_exhale",2.67),),
     "die1": (("k5_break",.98),("k5_exhale",1.22)),
     "die2": (("k5_break",1.31),("k5_exhale",1.58))}
)


def effect(name):
    if name=="acid192":
        return spray_effect(.49,.16,.13,"ACID192",(0,82,.35,54,.85,0,1,0),
                            ((0,232,255,158,183),(.19,186,255,69,235),(.62,147,193,35,135),(1,113,143,28,0)),
                            (0,.4,.19,.62,.65,.25,1,.085),
                            ((0,0,0,0),(.18,0,.03,.64),(.68,.02,-.15,1.42),(1,.05,-.76,1.7)),
                            fire=True,loop=False)
    if name=="ova192":
        return spray_effect(2.35,.72,.68,"OVA192",(0,2,.14,15,.53,8,.95,0,1,0),
                            ((0,243,92,60,0),(.24,252,159,95,172),(.72,250,109,66,100),(1,120,54,30,0)),
                            (0,.065,.3,.19,.75,.13,1,.07),
                            ((0,0,.18,0),(.32,.08,1.36,-.19),(.72,.57,1.92,-.6),(1,1.05,2.38,-1.06)),
                            loop=False)
    if name=="ichor192":
        return spray_effect(.86,.29,.63,"ICHOR192",(0,72,.19,63,.68,11,1,0),
                            ((0,90,8,7,58),(.12,191,25,14,231),(.5,124,10,7,166),(1,75,7,7,0)),
                            (0,.32,.28,.74,.62,.56,1,.14),
                            ((0,0,0,0),(.36,.13,.69,.11),(.72,.39,.31,.2),(1,.64,-1.52,.23)),
                            mist=True,fire=True,loop=False)
    raise ValueError(name)


def texture(name):
    y,x=(np.indices((128,128))-63.5)/64
    angle=np.arctan2(y,x)
    if name=="ova192":
        r=np.hypot(x*1.6,y*1.32)*(1+.09*np.cos(7*angle))
        a=.53*np.exp(-3*r*r)+.65*np.exp(-((r-.61)/.095)**2)+.32*np.exp(-((r-.85)/.095)**2)
    elif name=="acid192":
        r=np.hypot(1.7*x,y*1.27)
        a=.97*np.exp(-3.4*r*r)+.34*np.exp(-((r-.58)/.13)**2)
        for u,v,radius in ((.41,.4,.09),(-.39,.14,.12),(.25,-.61,.083),(-.15,.72,.086)):
            a+=.79*np.exp(-((x-u)**2+(y-v)**2)/radius**2)
    elif name=="ichor192":
        r=np.hypot(x,y)*(1+.23*np.cos(angle*5)+.07*np.cos(angle*11))
        a=np.exp(-(r*2.85)**2)+.6*np.exp(-((r-.44)/.07)**2)
    else:
        raise ValueError(name)
    # Bound both colour and coverage to a disc even on additive blend paths.
    alpha=np.clip(a,0,1)*np.clip((.91-np.hypot(x,y))*8,0,1)
    rgb=np.sqrt(alpha)[...,None]*[255,250,230]
    return rgb,alpha


def motion(raw,cues):
    clip,p=read_string(raw,4)
    _,mode,n=struct.unpack_from("<IBI",raw,p)
    if mode!=1 or n>32:
        raise ValueError("Unexpected motion event format in "+clip)
    end=p+9
    beats=[]
    for _ in range(n):
        key,end=read_string(raw,end)
        beats.append((key,struct.unpack_from("<f",raw,end)[0]))
        end+=4
    beats.extend(cues)
    beats.sort(key=lambda pair:pair[1])
    return raw[:p+5]+integer(len(beats))+b"".join(string(k)+pack("f",v) for k,v in beats)+raw[end:]


def controller(raw,titan):
    if b"k5_exhale" in raw or not raw.startswith(header):
        raise ValueError("Expected a clean controller")
    new=bytearray(header)
    left=dict(CUES[titan])
    barrels={"fire_canon","fire_canon_r"} if titan else set()
    for typ,name,v,d,_ in parts(raw,24):
        if typ=="FOLDREBP":
            body=bytearray()
            for group,key,ver,blob,_ in parts(d):
                if group in ("FOLDEVCT","FOLDMTRE"):
                    entries=bytearray()
                    for tag,label,version,record,_ in parts(blob):
                        node=label.rstrip(b"\0").decode("ascii")
                        if tag=="DATAMTON" and node in left:
                            record=motion(record,left.pop(node))
                        if tag=="DATAEVNT" and node in barrels:
                            old=string("tyranids\\biovore_muzzle_combo")
                            if record.count(old)!=1:
                                raise ValueError("Unknown emitter on "+node)
                            record=record.replace(old,string("k5\\acid192"))
                            barrels.remove(node)
                        entries+=chunk(tag,version,record,label)
                    if group=="FOLDEVCT":
                        for event,fx,marker in (("k5_break","ichor192","marker_chest_front"),
                                                ("k5_exhale","ova192","marker_neck_front")):
                            socket=marker if titan else "waist"
                            payload=integer(2)+string("marker")+string(socket)+string("fx")+string("k5\\"+fx)
                            entries+=chunk("DATAEVNT",3,payload,event)
                    blob=bytes(entries)
                body+=chunk(group,ver,blob,key)
            d=bytes(body)
        new+=chunk(typ,v,d,name)
    if left or barrels or new.count(b"k5_exhale")!=1+len(CUES[titan]):
        raise ValueError("Missing or repeated emitter")
    return bytes(new)


def build(data):
    for name in NAMES:
        (data/FX/(name+".lua")).write_bytes(effect(name))
        _tga(data/FX/(name+".tga"),*texture(name))
    for titan,path in enumerate(CONTROLLERS):
        path=data/path
        path.write_bytes(controller(path.read_bytes(),titan))
