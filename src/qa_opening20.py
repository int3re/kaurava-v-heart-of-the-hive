"""Compare Dussala's real opening rules in Lua 5.1. No game or file writes."""
from math import hypot

import fortress16
import gfx
from opening20 import SITE, patch
from qa_fortresses16 import STOCK, _vm
from reserves15 import _markers

TYR = "tyranids_race"

# Run the mission's real game start, production scheduler, strength selector,
# post production, opening and idle movement rules. Isolate other objectives.
FIXTURE = """
function MetaMap_IsCoop() return mode=="coop" end
function MetaMap_GetAttackerRaceName() return mode=="defend" and "guard_race" or race end
function Player_GetRaceName(p) return players[p][2] end
function Cpu_IsCpuPlayer(p) return p~=0 or mode=="cpu" end
function MetaMap_GetDefendingTerritoryIndex() return 1 end
function MetaMap_GetTerritoryMilitaryStrength(i) assert(i==1) return strength end
if mode=="missing" then MetaMap_IsCoop=nil end
Rule_Stronghold_Difficulty_Strength_Stuff()
Rule_SetupMusicPlaylist,Rule_Create_All_Player_Initial_Buildings=noop,noop
Rule_Create_All_Player_Initial_Units=noop
Rule_UI_Game_Timer,UI_ShowCountDXP,Rule_Add=noop,noop,noop
Rule_Upgrade_Grenade_Launchers_And_Plasma=noop
Rule_Produce_Basilisk,Rule_Produce_Enginseer=noop,noop
Rule_Produce_Kasrkin_Full,Rule_Produce_Marauder=noop,noop
Rule_RandomMovement_Support_Builder=noop
K5Vox195_Queue=function() vox=vox+1 end
vox,full,walkers,assault,patrol,back,replace,standing=0,0,0,0,0,0,0,0
base="mkr_player_mainBase_HQ"
post="mkr_initialLP_troops"
gun="mkr_bigGun_underAttack"
team="sg_centerSouthBase_defender4"
tower="eg_convoyBase_listeningPost7"
live=mode~="destroyed"
STANCE_StandGround=17
function EGroup_Count(n) if n==tower and not live then return 0 end return 1 end
function SGroup_CountSpawned(n) return SGroup_Count(n) end
function SGroup_GetSpawnedSquadAt(n,i) assert(i==1) return groups[n] end
function Squad_IsUnderAttack(q) assert(q=="guard_squad_guardsmen") return mode=="busy" end
function SGroup_Create(n) assert(not groups[n]) end
function Cmd_SetStance(n,s) assert(n==team and s==17) standing=standing+1 end
function Cmd_MoveToMarker(n,m)
    assert(n==team and m==post and groups[n] and standing==1)
    if mode=="refuse" then return false end
    patrol=patrol+1
end
function Util_AttackMoveMarkerRandomRadius(n,m)
    if n==team then assert(m==gun) back=back+1 end
end
function Cmd_AttackMovePos(n,m)
    assert(m==base and string.find(n,"^sg_initialAttack"))
    if groups[n] then assault=assault+1 end
end
function Util_CreateSquadsAtMarkerEx(p,n,bp,m,k,size)
    assert(p==g_Player2 and k==1 and not groups[n])
    if m==post then
        if bp=="guard_squad_sentinel" then walkers=walkers+1
        elseif size==13 then full=full+1
        else assert(size==5) replace=replace+1 end
    elseif n==team then assert(m==gun and bp=="guard_squad_guardsmen" and size==13) end
    groups[n]=bp
end
Util_CreateSquadsAtMarker=Util_CreateSquadsAtMarkerEx
function Rule_AddInterval(f,seconds)
    if f==Rule_Production_Initial_ListeningPost then assert(seconds==45) respawn=f end
    if f==Rule_RandomMovement_Base then assert(seconds==10) roam=f end
end
function Rule_AddOneShot(f,t)
    if f==Rule_Create_And_Sync_Attacks then assert(t==0) sync=f end
    if f==Initial_IE_Event then assert(t==5) opening=f end
end
Util_ObjectiveCreate,Objective_SetDefaultPrimary,Objective_ShowScreen=noop,noop,noop
Objective_Exists=no
Rule_GameStart()
assert(groups[team]=="guard_squad_guardsmen")
if mode=="dead" then groups[team]=nil end
sync()
Rule_StopBaneBladeProduction_Objective()
opening()
assert(voice==1 and vox==1)
if mode=="repeat" then opening() end
if mode=="fall" or mode=="loss" then assert(patrol==1 and not respawn) end
roam()
if mode=="fall" then live=false roam() end
if mode=="loss" then groups[team]=nil roam() end
-- Model losing the post squad between two successive production checks.
if respawn then
    respawn()
    groups.sg_initialLP_troops1=nil
    respawn()
end
"""


def simulate(script, strength, race=TYR, mode="normal"):
    vm = _vm(script, race)
    vm.globals().mode, vm.globals().strength = mode, strength
    vm.execute(FIXTURE)
    return vm.eval("full, walkers, assault, replace, patrol, back")


def check(data=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for QA")
    original = fortress16._patch("imperial_guard", gfx.a.read(SITE), patrol=False)
    trial = patch(original)
    assert trial == fortress16._patch("imperial_guard", gfx.a.read(SITE))
    if data is not None:
        assert trial == (data/SITE).read_bytes()
    lines = iter(trial.splitlines(keepends=True))
    assert all(line in lines for line in original.splitlines(keepends=True))
    for bad in (trial, gfx.a.read(SITE), original.replace(b"g_timer_initialLP", b"timer_changed"),
                original.replace(b"mkr_initialLP_troops", b"other_post")):
        try:
            patch(bad)
        except ValueError:
            continue
        raise AssertionError("Unexpected layout accepted")
    markers, _ = _markers(gfx.a.read(SITE.replace(".scar", ".sgb")))
    x, _, z = markers["mkr_initialLP_troops"][1]
    hx, _, hz = markers["mkr_player_mainBase_HQ"][1]
    gx, _, gz = markers["mkr_bigGun_underAttack"][1]
    assert hypot(x-hx, z-hz) > 140 and 100 < hypot(x-gx, z-gz) < 140

    for strength in range(10, 18):
        tier = 1 + (strength >= 13) + (strength >= 16)
        expected = (2*tier, tier-1, 3*tier-1, 2, 0, 1)
        assert simulate(original, strength) == expected
        assert simulate(trial, strength) == (0, 0, 0, 0, 1, 0)
        print(f"Guard {strength}: HQ orders {expected[2]} -> 0, existing post patrol 1")
    for mode in ("coop", "cpu", "defend", "missing"):
        assert simulate(trial, 17, mode=mode) == simulate(original, 17, mode=mode) == (6, 2, 8, 2, 0, 1)
    for race in STOCK:
        assert simulate(trial, 13, race) == simulate(original, 13, race)
    for mode in ("destroyed", "busy", "refuse", "dead"):
        assert simulate(trial, 17, mode=mode) == (0, 0, 0, 0, 0, int(mode!="dead"))
    assert simulate(trial, 17, mode="fall") == (0, 0, 0, 0, 1, 1)
    for mode in ("loss", "repeat"):
        assert simulate(trial, 17, mode=mode) == (0, 0, 0, 0, 1, 0)
    print("POST20 PASS | 8 strengths, 9 stock races, 4 exclusions, 7 patrol cases, 4 bad layouts")


if __name__ == "__main__":
    check()
