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
    cases=[(case,idx) for idx in range(32,36) for case in ("normal","filter")]
    cases.extend((case,34) for case in CASES)
    total=0
    for name,source in (("Tyranids",tyr),("DXP3",dxp3.read(shared17.REL.as_posix()))):
        rule=shared17.patch(source)
        for scenario in cases:
            vm=LuaRuntime(unpack_returned_tuples=True)
            for code in scripts:
                vm.execute(code)
            vm.execute(rule)
            try:
                vm.globals().testBases17(*scenario)
            except Exception as exc:
                raise AssertionError(f"{name} {scenario}") from exc
            total+=1
    print(f"BASE PASS - {total} cases, both Annihilate rules, four SGB layouts, in-memory profile")
    return total


def check(mods,data):
    if (data/shared17.REL).read_bytes()!=shared17.patch(shared17._source(mods)):
        raise ValueError("Annihilate override differs from the verified rule")
    return verify(data/"scenarios/sp",(data/"scar/winconditions/K5Brood.scar").read_bytes(),
                  shared17._source(mods))
