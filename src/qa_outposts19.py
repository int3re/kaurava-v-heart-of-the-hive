"""Independent SGB fixtures and cross-VM defence on all 16 overseas maps."""
from itertools import permutations
import re
import struct
from chunks import walk
import outposts19 as mod


def _distance(a,b):
    return sum((x-y)**2 for x,y in zip(a,b,strict=True))


def _positions(w,d,starts,blockers):
    def offset(pos,u,v):
        x,z=pos
        return x+(u if x<=0 else -u), z+(v if z<=0 else -v)
    def allowed(p):
        return (abs(p[0])<w-8 and abs(p[1])<d-8 and
                all(_distance(p,q)>169 for q in blockers))
    for home,foe in sorted(permutations(starts,2),key=lambda p:-_distance(*p)):
        if _distance(home,foe)<16384:continue
        for u in range(16,54,4):
            for v in range(0,40,4):
                if u*u+v*v>4096:continue
                a,b=offset(home,u,v),offset(foe,u,v)
                if allowed(a) and allowed(b) and _distance(a,foe)>6400 and _distance(b,home)>6400:
                    return home,foe,a,b
    raise AssertionError("No unobstructed footprint")


def fixtures(sp,keys):
    import invasion9
    for bank,slot,site,raw in mod.sources(sp,keys):
        rows=list(walk(raw))
        bps=invasion9.unpackbp(next(d for tag,_,_,d,_ in rows if tag=="DATAEBPT"))
        w,d=next(struct.unpack_from("<II",blob) for tag,_,_,blob,_ in rows if tag=="DATAPRMP")
        shots={key:[] for key in mod.KINDS}
        for tag,_,_,row,_ in rows:
            if tag!="DATAENTI":continue
            label=bps[struct.unpack_from("<I",row,4)[0]].replace("\\","/").rsplit("/",1)[1].lower()
            if label in shots: shots[label].append(struct.unpack_from("<f4xf",row,44))
        flags,objs,relics,starts=shots.values()
        home,foe,(x,z),(newx,newz)=_positions(w,d,starts,flags+objs+relics)
        assert len(flags)>=12 and len(starts)>=4
        def pos(p):return "{%.6f,%.6f}"%p
        script=('return {site=%d,slot=%d,bank=%d,key="K5Outpost19_%d",home=%s,foe=%s,'
                'objectives=%d,flags={%s},x=%.6f,z=%.6f,newX=%.6f,newZ=%.6f}' %
                (site,slot,bank,bank,pos(home),pos(foe),len(objs),",".join(map(pos,flags)),x,z,newx,newz))
        yield site,script


def exercise(sp,keys,trial):
    cases=0
    for site,setup in fixtures(sp,keys):
        vm=trial()
        result=vm.globals().testOutpost19(vm.execute(setup),"capture",None)
        for label in ("normal","new_corner","blocked","one_flag","invalid_start","loss"):
            vm=trial()
            try:
                assert vm.globals().testOutpost19(vm.execute(setup),label,result)
            except Exception as exc:
                raise AssertionError(f"Outside the hive, province {site}, {label}") from exc
            cases+=1
    assert cases==96
    maps=dict(fixtures(sp,keys))
    record=None
    for site,mode,before,after in ((17,"guard","0000","1000"),(19,"mobile","1000","1100"),
                                   (17,"defence","1100","1100"),(21,"guard","1100","1101"),
                                   (20,"mobile","1101","1111"),(19,"loss","1111","1011"),
                                   (17,"defence","1011","1011")):
        vm=trial()
        record=vm.globals().testOutpostMobile19(vm.execute(maps[site]),mode,record,before,after)
        cases+=1
    return cases
