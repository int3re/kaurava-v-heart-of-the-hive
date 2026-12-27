"""Read-only comparison of local Necron mesh indices and team-colour patterns.

A WHM file can contain hidden gear variants. Count only triangles from the
actual material draw lists, never file sizes or a proxy field in the header.
Nothing in this report determines what the engine renders on a given frame.
"""
from argparse import ArgumentParser
from pathlib import Path
import struct
from chunks import walk
from sga import SGA

ORDER=(("DXP3","Definitive"),("DXP3","High"),("DXP2","Definitive"),("DXP2","High"))
ROOT="art/ebps/races/necrons/"


def checked(ok, error):
    if not ok:
        raise ValueError(error)


def triangles(raw):
    """Read one WHM v2 DATADATA under FOLDMSLC, checking the index ranges."""
    p=0

    def take(fmt):
        nonlocal p
        values=struct.unpack_from("<"+fmt,raw,p)
        p+=struct.calcsize("<"+fmt)
        return values

    def skip(n):
        nonlocal p
        checked(0<=n<=len(raw)-p,"truncated mesh")
        p+=n

    flags,used,_declared,reserved,bones=take("IBIII")
    checked(used==1 and reserved==0 and bones<=255,"unexpected mesh")
    for _ in range(bones):
        skip(take("I")[0]+4)
    vertices,form=take("II")
    checked(0<vertices<=65535 and form==(39 if bones else 37),"unexpected vertex layout")
    skip(vertices*(48 if bones else 32))
    zero,batches=take("II")
    checked(not zero and 0<batches<=len(raw)//16,"invalid batch count")
    result=0
    for _ in range(batches):
        skip(take("I")[0])
        count=take("I")[0]
        checked(count>0 and not count%3,"incomplete triangle")
        start=p
        skip(2*count)
        refs=struct.unpack_from(f"<{count}H", raw, start)
        first,span,extra=take("HHI")
        checked(not extra and min(refs)==first and max(refs)==first+span-1 and
                first+span<=vertices,"draw range")
        result+=count//3
    # In these remaster records the field at byte 5 often stores nVertices//3.
    # The material batches still provide a complete, validated index buffer.
    # One Pariah mesh also disagrees with that field even with flags=0.
    checked(flags in (0,2),"unexpected layout flags")
    checked(raw[p:]==bytes(12),"unexpected mesh tail")
    return result


def faces(blob):
    total=0
    for tag,_,version,raw,path in walk(blob):
        if tag=="DATADATA" and path=="/FOLDRSGM/FOLDMSGR/FOLDMSLC":
            checked(version==2,"unknown vertex format")
            total+=triangles(raw)
    checked(total>0,"empty WHM")
    return total


def resolution(blob):
    data=[d for t,_,_,d,path in walk(blob) if path=="/FOLDTPAT" and t=="DATAINFO"]
    checked(len(data)==1,"unknown colour pattern")
    w,h=struct.unpack("<II",data[0])
    checked(w>0 and h>0,"bad colour pattern size")
    return w,h


def report(game):
    def archive(module,group,level):
        return SGA(game/module/(module+"Data-"+group+"-"+level+".sga"))
    models=[archive(m,"Whm",t) for m,t in ORDER]
    merged=sorted({n for s in models for n in s.files if n.startswith(ROOT+"troops/") and n.endswith(".whm")})
    table={Path(n).stem:[faces(s.read(n)) if n in s.files else None for s in models] for n in merged}
    full=archive("DXP3","SharedTextures","Full")
    de=archive("DXP2","SharedTextures","Definitive")
    overlap={Path(n).name:(resolution(full.read(n)),resolution(de.read(n)))
             for n in sorted(set(full.files)&set(de.files))
             if n.startswith(ROOT+"texture_share/") and n.endswith(".wtp")}
    return table,overlap


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("game",type=Path)
    table,overlap=report(cli.parse_args().game)
    print("WHM draw lists (all variants),",", ".join(m+" "+t for m,t in ORDER))
    for label,counts in table.items():
        print(label,*[n if n else "-" for n in counts])
    print("WTP, DXP3 Full vs DXP2 Definitive")
    for label,pair in overlap.items():
        print(label,*pair)
