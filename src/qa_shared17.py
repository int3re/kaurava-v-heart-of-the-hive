"""Run in isolated Lua 5.1 VMs with local game data. Does not launch DE."""
import os
from pathlib import Path
import re
from lupa.lua51 import LuaRuntime

import shared17
from sga import SGA


def _function(source, name):
    block = re.search(r"(?ms)^function " + name + r"\(.*?^end\b", source)
    if not block:
        raise ValueError(f"{name} missing from game data")
    return block[0]


_FIXTURE = r"""
function import() end
function print() end
function Scar_AddInit() end
function Scar_AddLoad() end
function Rule_AddInterval(fn,delay)
    assert(fn==K5Brood_Tick and delay==1 and not timer)
    timer=fn
end
function SGroup_Exists(name) return name=="sg_k5_brood_assigned" and registered end
function SGroup_CreateIfNotFound(name) assert(name=="sg_k5_brood_assigned") registered=true end
function MetaMap_IsCoop() return paired end
function World_GetPlayerCount() return #players end
function World_GetPlayerAt(i) return {slot=assert(players[i+1])} end
function Player_IsAlive(p) return not p.slot.dead end
function Player_GetRaceName(p) return p.slot.race end
function Player_GetTeam(p) return p.slot.team end
function Player_GetID(p) return p.slot.id end
function Cpu_IsCpuPlayer(p) return p.slot.cpu end
R_ALLY,R_NEUTRAL,R_ENEMY=1,2,3
function Player_GetRelationship(a,b)
    if a.slot.team==b.slot.team then return R_ALLY end
    if b.slot.neutral then return R_NEUTRAL end
    return R_ENEMY
end
function Player_GetEntities(p)
    reads=reads+1
    return p.slot.entities
end
function EGroup_ForEachAllOrAny(group,all,check)
    assert(all==false)
    for i,building in ipairs(group) do if check(group,i,building) then return true end end
    return false
end
function Entity_IsBuilding(b) return b~="tyranids_squad_termagant" end
function Entity_GetBlueprintName(b) return b end
function Player_Kill(p)
    assert(not p.slot.dead)
    p.slot.dead=true
    kills=kills+1
end
function World_SetTeamWin(p,rule)
    assert(not winner and rule=="annihilate")
    winner=p.slot.team
end
function World_SetGameOver() assert(winner and not over) over=true end
local function actor(id,team,race,cpu,hq)
    return {id=id,team=team,race=race,cpu=cpu,entities={hq}}
end
local function noBase(p)
    p.entities={"tyranids_squad_termagant"}
end
local function status()
    local result=tostring(kills).."/"..tostring(winner).."/"..tostring(over).."/"..tostring(reads)
    for _,p in ipairs(players) do result=result.."/"..tostring(p.dead) end
    return result
end
function verifyShared17(case,expected)
    local h=actor(14,1,"tyranids_race",false,"tyranids_hq")
    local g=actor(83,1,"tyranids_race",false,"tyranids_hq")
    local ai=actor(42,2,"guard_race",true,"guard_hq")
    players={h,ai,g}
    paired=true
    reads,kills=0,0
    noBase(g)
    if case=="host" or case=="host_then_last" then
        g.entities={"tyranids_hq"}
        noBase(h)
    elseif case=="both_no_base" then noBase(h)
    elseif case=="neither_eligible" then
        h.entities={"guard_plasma_generator"}
        g.entities={"k5_guard_relay"}
    elseif case=="solo" then players={h,ai} paired=false noBase(h)
    elseif case=="solo_ally" then paired=false g.cpu=true
    elseif case=="unrelated" then
        table.insert(players,actor(70,1,h.race,true,nil))
        g.entities={"tyranids_hq"}
    elseif case=="other_race" then g.race="ork_race"
    elseif case=="third" then table.insert(players,actor(70,1,h.race,false,"tyranids_hq"))
    elseif case=="neutral" then g.team=3 g.neutral=true
    elseif case=="enemy" then g.team=2
    elseif case=="duplicate" then g.id=h.id
    elseif case=="outside" then function MetaMap_IsCoop() error("outside") end
    elseif case=="flag_off" then paired=false
    elseif case=="other_order" then players={ai,h,g}
    elseif case=="allied_victory" then ai.entities={"k5_guard_relay"}
    end
    if case=="no_module" then
        K5Brood=nil
        K5Brood_Players=nil
    elseif case~="idle" then
        K5Brood_Init()
    end
    if case=="missing" then K5Brood_Players=nil
    elseif case=="query_error" then function K5Brood_Players() error("unavailable") end
    elseif case=="replaced" then g.id=91
    elseif case=="disconnect" then g.cpu=true
    elseif case=="disabled" then K5Brood.active=false
    elseif case=="lost_group" then registered=false
    elseif case=="ended" then paired=false
    end
    local exclusions=_Annihilate.g_annihilate_exceptions
    table.insert(exclusions,"k5_guard_relay")
    local n=#exclusions
    CheckAnnihilate()
    assert(exclusions==_Annihilate.g_annihilate_exceptions and #exclusions==n)
    if not expected then return status() end
    if case=="both_no_base" or case=="neither_eligible" then
        assert(kills==2 and h.dead and g.dead and over and winner==2)
    elseif case=="allied_victory" then
        assert(not h.dead and not g.dead and kills==1 and ai.dead and over and winner==1)
    else
        assert(not h.dead and not g.dead and not over and not winner and kills==0)
        if case=="guest_then_last" or case=="host_then_last" then
            noBase(h)
            noBase(g)
            CheckAnnihilate()
            assert(kills==2 and h.dead and g.dead and over and winner==2)
        elseif case=="lost_after" then
            g.cpu=true
            CheckAnnihilate()
            assert(kills==1 and g.dead and not h.dead and not winner)
        elseif case=="excluded_after" then
            table.insert(exclusions,"tyranids_hq")
            CheckAnnihilate()
            assert(kills==2 and h.dead and g.dead and over and winner==2)
        end
    end
    return status()
end
"""

PAIR = ("host", "guest", "other_order", "allied_victory", "both_no_base", "neither_eligible",
        "guest_then_last", "host_then_last", "lost_after", "excluded_after")
OTHERS = ("solo", "solo_ally", "unrelated", "other_race", "third", "neutral", "enemy", "duplicate",
          "outside", "flag_off", "no_module", "idle", "missing", "query_error", "replaced",
          "disconnect", "disabled", "lost_group", "ended")


def _trial(scripts, rule, case, paired):
    vm = LuaRuntime(unpack_returned_tuples=True)
    vm.execute(_FIXTURE)
    for text in scripts:
        vm.execute(text)
    vm.execute(rule)
    return vm.globals().verifyShared17(case, paired)


def verify(brood, tyranids):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    game = Path(os.environ["GAME"])
    dxp3 = SGA(game / "DXP3/DXP3Data.sga")
    w40k = SGA(game / "W40k/W40kData.sga")
    player = w40k.read("scar/player.scar").decode("latin1").replace("\r","")
    util = dxp3.read("scar/scarutil.scar").decode("latin1").replace("\r","")
    scripts = [_function(player,"Player_IsAllied"), _function(player,"Player_HasBuildingsExcept"),
               _function(util,"Util_CheckOneTeamLeft"), brood]
    count = 0
    for name, raw in [("DXP3", dxp3.read(shared17.REL.as_posix())), ("Tyranids", tyranids)]:
        mod = shared17.patch(raw)
        for case in PAIR + OTHERS:
            try:
                result = _trial(scripts, mod, case, case in PAIR)
                if case in OTHERS:
                    assert result == _trial(scripts, raw, case, False)
                elif case in ("host", "guest"):
                    assert result != _trial(scripts, raw, case, False)
            except Exception as exc:
                raise AssertionError(f"{name} {case}") from exc
            count += 1
        for bad in (raw+b" ", mod):
            try:
                shared17.patch(bad)
            except ValueError:
                continue
            raise AssertionError("Unexpected or already changed source accepted")
    print(f"SHARED BASE PASS - {count} cases. Each source: {len(PAIR)} paired, {len(OTHERS)} untouched states")
    return count


def check(mods, data):
    shared17.check(mods,data)
    code = (Path(data) / "scar/winconditions/K5Brood.scar").read_bytes()
    return verify(code,shared17._source(mods))
