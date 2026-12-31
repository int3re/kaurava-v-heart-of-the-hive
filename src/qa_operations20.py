"""Independent offline checks for the campaign command rules."""
from pathlib import Path
import os
import re
import struct

from lupa.lua51 import LuaRuntime

import operations20 as ops
import qa_tactics19 as prior
import tactics19

# Key by faction so a reordered legacy fixture cannot swap two armies.
# Expected contact times are independent of the runtime doctrine.
EXPECTED = {
    "guard_race": ("screen",320), "ork_race": ("rush",300),
    "chaos_marine_race": ("breach",312), "space_marine_race": ("pin",300),
    "eldar_race": ("flank",300), "necron_race": ("phalanx",340),
    "tau_race": ("range",324), "dark_eldar_race": ("raid",300),
    "sisters_race": ("purge",300),
}
CASES = ("weapon fog friendly noMoney mission crew blocked grenade tooClose coop mirror ally extra "
         "watchdog reload stop identity fault unknown near screen patrol transfer isolated lost "
         "hidden understaffed underbuilt weak busy morale standard hard cut incomplete hero retask killedScout busyScout relief").split()


def vm():
    state=LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
    state.execute("io,os,package,debug,require,python,loadfile,dofile=nil,nil,nil,nil,nil,nil,nil,nil")
    return state


def _fixture():
    common = Path(__file__).with_name("test_tactics19.lua").read_text("ascii")
    assert common.count("local function step(seconds)")==1
    return common.split("local function step(seconds)")[0]+Path(__file__).with_name("test_field20.lua").read_text("ascii")


def verify(scar=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for tactical QA")
    fixture=_fixture()
    if scar is None:
        scar = tactics19.template([""]*32+list(tactics19.MAPS))+"\n"+"\n".join(
            Path(__file__).with_name(n).read_text("ascii") for n in ops.FILES)
        scar += "\nfunction K5Field20_Graph() return {[34]={0},[0]={34}},{guard_race=0,ork_race=0," + \
                ",".join(r[0]+"=0" for r in prior.FOES[2:]) + "} end"
    cases=[(c,34,"guard_race","guard_hq","screen") for c in CASES]
    for race,hq,*_ in prior.FOES:
        style,_=EXPECTED[race]
        cases.extend((c,34,race,hq,style) for c in ("wave","patrol","lost","near"))
    if "function K5HQ17_Ordinary" in scar:
        cases.extend(("wave",i,"guard_race","guard_hq","screen") for i in sorted(prior.ORDINARY))
    for case in cases:
        state=vm()
        state.execute(fixture)
        state.execute(scar)
        try:
            assert state.globals().testField20(*case)
        except Exception as e:
            raise AssertionError((case,str(e))) from e
    print(f"FIELD20 PASS | {len(cases)} cases, 9 doctrines, patrols, budget checks, LoS, fallback, reload")
    return len(cases)


def _openings(scar):
    # Exercise every profile independently of the guard-only coverage above.
    # All troops start in good shape. The test target remains in sight.
    fixture=_fixture()
    def run(site,race,hq,style,level,case,earliest,cut):
        state=vm()
        state.execute(fixture)
        state.execute(scar)
        g=state.globals()
        try:
            assert g.testField20(case,site,race,hq,style,cut)
            s=g.K5Field20
            assert s.level==level and not s.held and not s.done
            assert (s.depth<0)==cut and s.launched==earliest+48*cut
        except Exception as e:
            raise AssertionError((site,race,level,cut,str(e))) from e

    total = 0
    for race,hq,*_ in prior.FOES:
        style,earliest=EXPECTED[race]
        for site in sorted(prior.ORDINARY):
            for level,case in enumerate(("standard","hard","wave"),1):
                for cut in (False,True):
                    run(site,race,hq,style,level,case,earliest,cut)
                    total+=1
    assert total==1080
    print("OPENINGS20 PASS | 540 connected and 540 isolated, 9 doctrines x 20 sites x 3 profiles")


def _paths(state):
    g=state.globals()
    roads,caps=g.K5Field20_Graph()
    rows={i:list(roads[i].values()) for i in range(36)}
    assert len(list(caps.items()))==10 and sum(map(len,rows.values()))==130
    # Compare every source and home with no cuts and each single province cut.
    count=0
    for blocked in range(-1,36):
        held=state.table_from({i:i!=blocked for i in range(36)})
        for _,goal in caps.items():
            distance={} if goal==blocked else {goal:0}
            for n in range(36):
                edge={j for i,v in distance.items() if v==n for j in rows[i] if j!=blocked and j not in distance}
                if not edge:
                    break
                distance.update({j:n+1 for j in edge})
            for i in range(36):
                assert g.K5Field20_Route(i,goal,roads,held)==distance.get(i,-1)
                count+=1
    assert count==13320
    own=state.table_from({i:True for i in (0,2,3,4,32,33,34,35)})
    for site in (32,33,34,35):
        assert g.K5Field20_Route(site,0,roads,own)=={32:3,33:3,34:2,35:4}[site]
    own[34]=False
    assert all(g.K5Field20_Route(i,0,roads,own)==-1 for i in (32,33,35))
    for i in (23,11,26):
        own[i]=True
    assert g.K5Field20_Route(32,0,roads,own)==6
    print("SUPPLY20 PASS | 36 territories, 65 links, 13320 routes, cut and alternate warp route")


def check(data,scar):
    import battle_gear12 as gear
    import gfx
    import qa_native as q
    db=gfx.a
    sp=data/"scenarios/sp"
    keys=q.seq(q.lua(sp/"kaurava.map").Territories)
    text=ops.script(sp,keys)
    assert scar.count(text)==1
    assert not re.search(r"\b(?:Squad_(?:Create|Spawn|Force\w+)|Player_(?:Set|Add|Grant)\w+|FOW_\w+|Cpu_(?:Lock|DoString|Set)\w+|World_Set\w+)\s*\(",text)
    symbols=(Path(os.environ["GAME"])/"Tools/ScarDoc/function_list.htm").read_text("utf16")
    for name in set(re.findall(r"\b([A-Z]\w+_\w+)\(", text)):
        assert name.startswith("K5") or f'name="{name}"' in symbols, name
    state=vm()
    state.execute(text)
    _paths(state)
    roster={Path(k).stem:k.split("/")[3] for k in db.files if k.startswith("attrib/sbps/races/") and k.endswith(".rgd")}
    assert set(EXPECTED)=={foe[0] for foe in prior.FOES}
    for race,hq,unit,*_ in prior.FOES:
        style,_=EXPECTED[race]
        doc=state.globals().K5Field20_Doctrine(race)
        assert doc.style==style and len(list(doc.roles.keys()))>=4
        for bp in doc.roles.keys():
            assert roster[bp]==roster[unit], (bp,race)
    for name,price in (("plasma_gun",35),("grenade_launcher",20)):
        path=f"weapon/guard_{name}_guardsmen"
        assert path.replace("/","\\").encode() in db.read("attrib/ebps/races/guard/troops/guard_infantry_guardsmen.rgd")
        r=gear._table(gear._read(db.read("attrib/"+path+".rgd")))
        cost=gear._table(gear._table(r[0xE7056DB7][1])[0xE7056DB7][1])
        assert [struct.unpack("<f",cost[i][1])[0] for i in (0xE330DA1C,0x150FB7E0)]==[price,15]
    gun=gear._table(gear._read(db.read("attrib/weapon/guard_earthshaker_cannon_basilisk.rgd")))
    assert struct.unpack("<f",gun[0xBC7BF425][1])[0]==120
    for i in range(3):
        file=f"ai/metamap/settings{i}.ai"
        raw=db.read(file)
        now=(data/file).read_bytes()
        assert raw.split(b"AutoResolve =")[1].split(b"DifficultySettings =")[0]==now.split(b"AutoResolve =")[1].split(b"DifficultySettings =")[0]
        for j,phase in enumerate(q.seq(q.settings(now).Phases)):
            assert phase.WeightReconnectIsolatedTerritory==1
            assert phase.WeightBuildStrongholdPerimeter==(.75,.5,.25)[j]
            assert phase.WeightObtainWarpGate==(.25,.65,.75)[j]
            assert phase.TerritoryMilitaryStrengthMultipleIncreasePerTurnProbability==0
            assert phase.TargetChangeProbability==(.25,.25,.15)[j]
    verify(scar)
    _openings(scar)
