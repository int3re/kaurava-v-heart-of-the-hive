"""Verify the assembled K5 rule against real SGB markers in Lua 5.1, with no profile I/O."""
from pathlib import Path
import os
import re
from lupa.lua51 import LuaRuntime

import base17
import shared17
import qa_shared17 as common
from sga import SGA


CASES = (
    "rotated", "prebuilt", "occupied", "duplicate", "blocked", "place_error", "late",
    "early", "old_save", "reload", "two_ai", "cpu", "mixed", "coop", "fortress",
    "no_map", "no_profile", "no_create", "no_set", "read_error", "write_error", "api_error",
    "wrong_map", "bad_count", "one_flag", "corner", "capital", "wrong_owner", "mask",
    "stale_race", "bad_text", "truncated", "too_long", "wrong_type", "out_of_bounds",
    "duplicate_plot", "other_site", "other_ordinary", "nest", "recapture", "fresh",
    "changed", "board_changed", "loss", "attack_loss", "surrender", "interrupted",
    "no_result", "demolish", "four", "cap",
)

EXTRA = (
    "legacy", "invalid_b2", "codec", "higher_max", "already_hurt", "multiple", "busy",
    "stock_tech", "partial_tech", "addon_error", "grant_error", "no_tech_api", "no_hp_api",
    "missing_wing", "limit_late", "prebuilt", "occupied", "blocked", "short_write",
    "film_error", "film_wrong",
)


def flags(sp, keys):
    import invasion9
    from world3d import walk, vals
    result=[]
    for name, (_, points) in zip(base17.NAMES, base17.layouts(sp, keys), strict=True):
        raw = (sp / ("4p_k5_"+name+".sgb")).read_bytes()
        rows = list(walk(raw))
        bps = invasion9.unpackbp(next(data for t,_,_,data,_ in rows if t=="DATAEBPT"))
        markers={}
        for tag,_,_,data,_ in rows:
            if tag!="DATAENTI":
                continue
            bp=bps[vals(data,4,"I")[0]].replace("\\","/").rsplit("/",1)[1]
            x,_,z=vals(data,44,"3f")
            markers.setdefault(bp,[]).append((x,z))
        real=markers["strategic_point_flag.rgd"]
        assert sorted(real)==sorted(points[:12]),name
        assert sorted(markers["starting_position.rgd"])==sorted(invasion9.starts),name
        assert sorted(markers["strategic_objective_struct.rgd"]+markers["relic_struct.rgd"])==sorted(points[12:]),name
        result.append("{"+",".join("{%d,%d}"%p for p in real)+"}")
    return "QA_FLAGS={"+",".join(result)+"}"


def verify(sp,brood,tyr):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root=Path(os.environ["GAME"])
    dxp3=SGA(root/"DXP3/DXP3Data.sga")
    w40k=SGA(root/"W40k/W40kData.sga")
    player=w40k.read("scar/player.scar").decode("latin1").replace("\r","")
    util=dxp3.read("scar/scarutil.scar").decode("latin1").replace("\r","")
    keys=re.findall(r'"([^"]+)"', re.search(r'(?s)Territories\s*=\s*\{(.*?)--\[\[',
                    (sp/"kaurava.map").read_text("latin1"))[1])
    script=base17.script(sp,keys)
    assert script in brood.decode("ascii").replace("\r","")
    assert not re.search(r"\b(?:io|os|load|loadstring|dofile|Entity_CreateBuildingPositionForce|Player_Kill|World_SetGameOver)\b",script)
    scripts=[common._FIXTURE, flags(sp,keys), common._function(player,"Player_IsAllied"),
             common._function(player,"Player_HasBuildingsExcept"),
             common._function(util,"Util_CheckOneTeamLeft"),
             Path(__file__).with_name("test_base17.lua").read_bytes(), brood]
    cases=[("testBases17",case,idx) for idx in range(32,36) for case in ("normal","filter")]
    cases.extend(("testBases17",case,34) for case in CASES)
    cases.extend(("testBases19","upgrade",i) for i in range(32,36))
    cases.extend(("testBases19",case,34) for case in EXTRA)
    total=0
    for name,source in (("Tyranids",tyr),("DXP3",dxp3.read(shared17.REL.as_posix()))):
        rule=shared17.patch(source)
        def trial():
            vm=LuaRuntime(unpack_returned_tuples=True, register_eval=False, register_builtins=False)
            vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
            for code in scripts:
                vm.execute(code)
            vm.execute(rule)
            return vm
        for scenario in cases:
            vm=trial()
            try:
                vm.globals()[scenario[0]](*scenario[1:])
            except Exception as exc:
                raise AssertionError(f"{name} {scenario}") from exc
            total+=1
        for order in ("normal", "reverse_slots", "wrong_guard"):
            for mode in ("through", "destroyed", "blocked", "early"):
                try:
                    value=trial().globals().testBase19Front(mode,order,None)
                    trial().globals().testBase19Front(mode,order,value)
                except Exception as exc:
                    raise AssertionError(f"{name} {order} {mode}") from exc
                total+=1
        import qa_outposts19
        total+=qa_outposts19.exercise(sp,keys,trial)
    print(f"BASE PASS - {total} cases, both Annihilate rules, twenty SGB layouts, in-memory profile")
    return total


def check(mods,data):
    if (data/shared17.REL).read_bytes()!=shared17.patch(shared17._source(mods)):
        raise ValueError("Annihilate override differs from the verified rule")
    brood=(data/"scar/winconditions/K5Brood.scar").read_bytes()
    vm=LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
    vm.execute(common._FIXTURE)
    vm.execute(brood)
    sim=vm.globals()
    structures=data/"attrib/ebps/races/tyranids/structures"
    types=list(sim.K5Base17_Types().values())
    assert len(set(types))==len(types)==6
    for bp in types:
        assert (structures/(bp+".rgd")).is_file(),bp
    allrefs=b"".join(p.read_bytes() for p in structures.glob("*.rgd"))
    tech=["tyranids_"+name for name in sim.K5Base17_Research().values()]
    gear={"tyranids_"+name+"_research" for name in sim.K5Gear.research.values()}
    assert len(set(tech))==len(tech)==25 and not gear.intersection(tech)
    assert "tyranids_zz_skirmish_plating_research" not in tech
    for section,names in (("research",tech),("addons",("tyranids_hq_addon_1","tyranids_hq_addon_2"))):
        for bp in names:
            assert (data/"attrib"/section/(bp+".rgd")).is_file(),bp
            assert (section+"\\"+bp+".lua").encode("ascii") in allrefs,bp
    return verify(data/"scenarios/sp",brood,shared17._source(mods))
