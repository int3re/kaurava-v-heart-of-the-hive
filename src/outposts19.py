"""Read the start and exclusion points for each eligible outpost from local DXP3."""
import math
import re
import struct
from pathlib import Path

from chunks import walk, s

# Stable slots in four disjoint profile records. A future campaign ordering
# change must not silently apply an earlier province's buildings to a new one.
GROUPS=(("Shakun_Coast","Vyasastan","Kaurav_City","Cerulea"),
        ("Trivian_Groves","Skerries","Rokclaw_Foothills","Forgotten_Isles"),
        ("Principian_Badlands","Broken_Lands","Kier_Harrad","Cape_of_Despair"),
        ("Gurmuns_Pass","Marconia","Parmenie","Parmenian_Steppe"))
KINDS=("strategic_point_flag.rgd","strategic_objective_struct.rgd","relic_struct.rgd","starting_position.rgd")


def layout(raw):
    rows=list(walk(raw))
    bp,=[d for tag,_,_,d,_ in rows if tag=="DATAEBPT"]
    grid,=[d for tag,_,_,d,_ in rows if tag=="DATAPRMP"]
    nx,nz,cell=struct.unpack_from("<IIf",grid)
    if nx not in (128,256) or nz not in (128,256) or cell!=2 or len(grid)!=20+nx*nz:
        raise ValueError("Check overseas play area")
    alltypes=[]
    p=4
    for _ in range(struct.unpack_from("<I",bp)[0]):
        name,p=s(bp,p)
        alltypes.append(name.lower().replace("\\","/").rsplit("/",1)[-1])
    if p!=len(bp):raise ValueError("Unexpected entity roster")
    fields=[[] for _ in KINDS]
    for tag,_,_,d,_ in rows:
        if tag!="DATAENTI":continue
        kind=alltypes[struct.unpack_from("<I",d,4)[0]]
        if kind in KINDS:
            x,z=struct.unpack_from("<f4xf",d,44)
            if not (abs(x)<=nx and abs(z)<=nz):raise ValueError("Out-of-range marker")
            fields[KINDS.index(kind)].append((x,z))
    for f in fields:
        if len(set(f))!=len(f):raise ValueError("Duplicate point")
    if len(fields[0])<8 or len(fields[3])<2:
        raise ValueError("Incomplete outpost")
    return nx,nz,fields


def sources(sp,keys):
    import hq17, gfx
    sp=Path(sp)
    owned={x for group in GROUPS for x in group}
    targets={keys[i] for i in hq17.eligible(sp,keys) if not keys[i].startswith("K5_")}
    if owned!=targets or len(owned)!=16:raise ValueError("Unknown overseas territory set")
    for bank,group in enumerate(GROUPS,1):
        for slot,key in enumerate(group,1):
            text=(sp/(key.lower()+".ter")).read_text("latin1")
            text=re.sub(r"--\[\[.*?\]\]|--[^\n]*","",text,flags=re.S)
            names=[]
            for field in ("MissionFileAttacking","MissionFileAttackingConquered","MissionFileDefending"):
                n,=re.findall(r'\b'+field+r'\s*=\s*"([a-zA-Z0-9_-]+)"',text)
                names.append(n.lower())
            if len(set(names))!=1:raise ValueError("Different maps between conquest and defence")
            name=names[0]+".sgb"
            data=(sp/name).read_bytes() if (sp/name).is_file() else gfx.a.read("scenarios/sp/"+name)
            yield bank,slot,keys.index(key),data


def _xy(coords):
    return ",".join("{%.3f,%.3f}"%q for q in coords)


def script(sp,keys):
    lines=["function K5Outpost19_Maps(site)"]
    groups={i:[] for i in range(1,5)}
    for bank,slot,site,data in sources(sp,keys):
        nx,nz,(flags,objectives,relics,starts)=layout(data)
        groups[bank].append((site,"{site=%d,points={nx=%d,nz=%d,flags=%d,objectives=%d,starts={%s},%s}}" %
                   (site,nx,nz,len(flags),len(objectives),_xy(starts),_xy(flags+objectives+relics))))
    for bank,rows in groups.items():
        lines.append("    if "+" or ".join("site=="+str(i) for i,_ in rows)+" then")
        lines.append("        return "+str(bank)+",{\n            "+",\n            ".join(f for _,f in rows)+"\n        }")
        lines.append("    end")
    return "\n".join(lines+["end"])
