"""Offline DXP3 stronghold regression tests. Run with the builder's GAME and PYTHONPATH.

check() reads only the local archive and patches SCAR bytes in memory.
check(data) also compares the nine scripts and referenced templates in Mod/Data.
The model exercises Lua entry points with stand-ins for engine calls. It does not
play cinematics, simulate a battle, or commit a strategic result.
"""
from pathlib import Path
import os
import re
import struct

from lupa.lua51 import LuaError, LuaRuntime

import fortress16
import gfx
import strongholds16

if not __debug__:
    raise RuntimeError("Run with assertions enabled")

STOCK = ("chaos_marine_race", "dark_eldar_race", "eldar_race", "guard_race",
         "necron_race", "ork_race", "sisters_race", "space_marine_race", "tau_race")
K5 = "tyranids_race"
WOTH = "tyranids_squad_woth"
TYRANT = "tyranids_squad_hive_tyrant_hg_dxp3"
SCENES = {
    "imperial_guard": "Victory", "tau": "Closing", "eldar": "Outro", "dark_eldar": "Victory",
    "chaos_marines": "Closing", "necron": "Outro", "ork": "Closing",
    "sisters": "Outro", "space_marines": "Closing",
}
FORWARD = {0: "digest_pool", 1: "digest_pool", 2: "digest_pool", 3: "digest_pool",
           10: "gaunt_hive", 11: "warrior_hive", 13: "xeno_hive"}
EXCEPTIONS = {"tyranids_adv_magma_vent", "tyranids_capillary_tower"}
NONCOMBAT = {WOTH, "tyranids_squad_resource", "tyranids_squad_spore_cluster_orbit"}

# The same mock serves both scenario families. Keep the roster separate from
# named groups so registering an existing builder cannot silently clone it.
MOCK = r"""
io,os,package,debug,require,loadfile,dofile,python=nil,nil,nil,nil,nil,nil,nil,nil
function noop() end
function yes() return true end
function no() return false end
import,Scar_AddInit=noop,noop
EVENTS=setmetatable({}, {__index=function(_,k) return k end})
function MetaMap_GetPlayerRaceName() return race end
function MetaMap_GetPlayerNRaceName(i) assert(i==0) return race end
function World_GetRand(a,b) return a end
function Util_MakeBlueprintTable(x) return {x} end
players,army,groups,structures,markers,unlocked,complete={},{},{},{},{},{},{}
gear,roster,forward,voice=0,0,0,0
function Setup_Player(i,name,bp,side)
    assert(name and bp)
    if i==0 then assert(bp==race) end
    players[i]={name,bp,side}
    return i
end
function Misc_PlayerTeamColor(i,color) assert(color) players[i][4]=color end
function Setup_SetPlayerName(i,name) players[i][1]=name end
function MetaMap_UpdatePlayerWargear(p) assert(p==0) gear=gear+1 end
function MetaMap_GetRaceStartingSquadsList(bp,t)
    assert(bp==race)
    roster=roster+1
    if race=="tyranids_race" then
        t[1]="tyranids_squad_hive_tyrant_hg_dxp3"
        if bonus then t[2]="tyranids_squad_genestealer" end
    end
end
function MetaMap_GetAttackingRaceStartingEntitiesList(t)
    forward=forward+1
    if race=="tyranids_race" and bonus then
        local names={"digest_pool","gaunt_hive","digest_pool","warrior_hive",
                     "xeno_hive","digest_pool","digest_pool"}
        for i,k in ipairs(names) do t[i]="tyranids_"..k end
    end
end
function Player_GetSquads(p) assert(p==0) return army end
function SGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return g[i] end
function Squad_GetBlueprintName(u) return u end
function SGroup_CreateIfNotFound(name) return name end
function SGroup_Add(name,u) groups[name]=u end
function SGroup_Exists(name) return groups[name]~=nil end
function SGroup_Count(name) return groups[name] and 1 or 0 end
function SGroup_AddLeaders(name) assert(groups[name]) end
function Cmd_MoveToMarker(name,m) assert(groups[name]) markers[m]=true end
function Util_CreateSquadsAtMarker(p,name,bp,m,n)
    assert(p==0 and bp and bp~=" " and m and name and n>0)
    for i=1,n do table.insert(army,bp) end
    groups[name]=bp
    markers[m]=true
end
Util_CreateSquadsAtMarkerEx=Util_CreateSquadsAtMarker
function Marker_FromName(n,t) assert(t=="basic_marker") return n end
function Marker_GetPosition(x) return x end
function Entity_CreateBuildingMarker(pl,group,bp,m,n)
    assert(pl==0 and bp and bp~=" " and not structures[m])
    markers[m]=true
    structures[m]=bp
    if not string.match(m,"^MM_Reinforcement") then hq=bp end
end
Entity_CreateBuildingPositionForce=Entity_CreateBuildingMarker
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function Entity_CreateBuildingPosition(pl,group,bp,pt,n)
    assert(pl==0 and group=="eg_Player_HQ" and bp=="tyranids_hq" and n==1)
    assert(not hq)
    hq=bp
    if pt.x==-70 and pt.z==-102 and pt.y==25 then structures.ork_landing=bp
    elseif pt.x==114 and pt.z==-112 and pt.y==4 then structures.space_marines_landing=bp
    else error("unknown landing") end
end
function Entity_Create(bp,p,m) assert(p==0) return {bp=bp,m=m} end
function Entity_Spawn(e) Entity_CreateBuildingMarker(0,"",e.bp,e.m,1) end
function EGroup_CreateIfNotFound(g) return g end
function EGroup_SetConstructionComplete(g) complete[g]=true end
function EGroup_Count(g)
    local ix=string.match(g,"eg_prisonerCage_(%d+)")
    if ix then
        markers["mkr_prisonerCage_"..ix]=true
        return tonumber(ix)>release and 1 or 0
    end
    if g=="eg_Player_HQ" then return 0 end
    if g=="eg_player_mainBase_HQ1" then return structures.mkr_player_mainBase_HQ1 and 1 or 0 end
    return 1
end
function EGroup_CountSpawned(g) return 1 end
function EGroup_FromName(g) return g end
function EGroup_GetSpawnedEntityAt(g,i) return 123 end
function EGroup_GetPosition(g) return g end
function Player_GetEntities(p) assert(p==0) return "entities" end
function Player_UnRestrictBuilding(p,bp) assert(p==0 and bp and bp~=0) unlocked[bp]=true end
function Util_GetEntitiesByBP(_,_,bp) assert(bp==hq) rebuilt=true end
function Util_CreateSquadsAtPositionEx(p) assert(p==g_Player2) end
function EGroup_CreateFromEGroup(_,_,bp) assert(bp=="tyranids_gaunt_hive") end
function Cmd_CastAbilitySGroupE(_,ability,g)
    assert(ability=="marines_sabotage" and g=="eg_PlayerBarracks")
    sabotaged=true
end
function Player_HasBuildingsExcept(p,t) assert(p==0 and t==t_building_exceptions) return hasBuildings end
function Player_HasSquadsExcept(p,t) assert(p==0 and t==t_unit_exceptions) return hasSquads end
function World_SetTeamWin(p) assert(p==g_Player2) defeated=true end
function World_SetGameOver() ended=true end
function Event_IsAnyRunning() return playing==true end
function Util_StartNIS(f) assert(f) scene=f playing=true end
function Util_StartIntel(f) assert(f) voice=voice+1 end
function Rule_AddInterval(f) nextEvent=f end
EGroup_Add,EGroup_Clear,EGroup_Create,EGroup_Exists=noop,noop,noop,yes
EGroup_IsRelocating,EGroup_SetHealthInvulnerable,EGroup_Shroud=no,noop,noop
Player_GetAllEntitiesNearMarker,Player_AddResource,Player_SetResource=noop,noop,noop
Rule_RemoveAll,Rule_AddIntervalEx,Rule_AddIntervalDelay,Rule_AddOneShot=noop,noop,noop,noop
Rule_Remove,Fade_Start,WXP_OpeningNISPreset,FOW_RevealMarker=noop,noop,noop,noop
"""


def _vm(raw, race, before=False, bonus=True):
    vm = LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
    vm.execute(MOCK)
    g = vm.globals()
    g.race, g.bonus = race, bonus
    vm.execute(raw)
    g.OnGameSetup()
    if before:
        g.army[1], g.army[2] = "tyranids_squad_resource", WOTH
    return vm


def _initial(vm, legacy):
    g = vm.globals()
    if legacy:
        g.Rule_CreatePlayerBases()
        g.IntelligentlyMoveAttacks()
    else:
        (g.Rule_Create_All_Player_Initial_Units or g.Rule_Create_All_Player_InitialUnits)()
        if g.Rule_Create_All_Player_Initial_Buildings:
            g.Rule_Create_All_Player_Initial_Buildings()
    assert g.gear == g.roster == 1


def _snapshot(raw, race, legacy):
    vm = _vm(raw, race)
    g = vm.globals()
    # The unplayable Dark Eldar mirror match has six blank prisoners in DXP3.
    # Compare its setup but never try to spawn a placeholder squad.
    if not (race == "dark_eldar_race" and g.g_prisoner_blueprint_2 == " "):
        _initial(vm, legacy)
    fields = ("factionname", "colorscheme", "g_factionName", "g_colorScheme", "g_Builder_blueprint",
              "g_HQ_blueprint", "g_AirUnit_blueprint", "g_intelEvent_raceId", "g_bonus_generator",
              "g_bonus_turret", "g_bonus_barracks", "g_bonus_barracks2", "g_bonus_research")
    values = {k: g[k] for k in fields}
    values.update((k, v) for k, v in g.items() if k.startswith(("g_starting_blueprint_", "g_prisoner_blueprint_")))
    for name in ("groups", "structures", "army", "t_building_exceptions", "t_unit_exceptions"):
        values[name] = dict(g[name].items())
    values["players"] = {i: dict(player.items()) for i, player in g.players.items()}
    return values


def _nis(key, nis, vm):
    # Chaos has an obsolete ending inside a nested block comment.
    if key == "chaos_marines":
        closing = nis.index("EVENTS.NIS_Closing = function()")
        nis = nis[:nis.index("--[[local humanplayer", closing)]
    text = re.sub(r"--\[\[.*?\]\]", "", nis, flags=re.S)
    text = re.sub(r"--[^\n]*", "", text)
    slots = set(re.findall(r"\bg_Nis_Blueprint\d*\b", text))
    roles = {name: vm.globals()[name] for name in slots}
    assert roles and all(bp and bp.startswith("tyranids_") for bp in roles.values()), key
    for i, bp in roles.items():
        scenery = key in ("dark_eldar", "sisters") and i == "g_Nis_Blueprint4"
        if scenery:
            assert bp == "tyranids_digest_pool", (key, i)
        else:
            assert bp.startswith("tyranids_squad_k5nis_"), (key, i)
    assert re.search(r"EVENTS\.NIS_" + SCENES[key] + r"\s*=\s*function", text)
    selectors = re.findall(r'^[ \t]*if\s+humanplayer\s*==\s*"chaos_marine_race".*?^[ \t]*end[ \t]*$', text, re.S | re.M)
    count = 0
    for selector in selectors:
        if "g_Nis_Blueprint" in selector:
            vm.execute("local humanplayer=MetaMap_GetPlayerRaceName()\n" + selector)
            assert all(vm.globals()[name] == bp for name, bp in roles.items()), key
            count += 1
    assert count, key
    return count


def _model_cages(vm, text):
    g = vm.globals()
    init = re.search(r"g_array_prisonerCage_prisoner\s*=\s*\{\s*g_prisoner_blueprint_1.*?\}", text, re.S)
    vm.execute(init[0])
    vm.execute("""
        g_prisonerCage_numFreed,g_ie_FirstCage_Played,g_ie_FreeMostTroops_Played=0,false,false
        g_array_prisonerCage_freed={}
        for i=1,10 do g_array_prisonerCage_freed[i]=false end
        Objective_BuildHQ={title_id=1}
        Objective_EstablishBaseOfOperation={title_id=2}
        g_PrimaryObjectives,g_player_hq_created,g_playerHQ_built=0,false,false
        assigned,construction=false,0
        function Objective_Exists(id) return id==2 or assigned end
        function Objective_SubAdd() assigned=true end
        function EGroup_ContainsBlueprints(_,bps) return construction>0 and bps[1]=="tyranids_hq" end
        function EGroup_GetName(name) return name end
        function EGroup_CreateFromEGroup(_,_,bp) assert(bp=="tyranids_hq") end
        function Entity_GetBuildingProgress() return construction end
        Objective_GetState,Objective_SetDefaultPrimary=no,noop
        Util_ObjectiveComplete,World_EnablePlayerToPlayerFOW=noop,noop
    """)
    for step in (1, 5, 7, 10, 10):
        g.release = step
        g.Rule_PrisonerCage_FreeCage()
        assert g.g_prisonerCage_numFreed == step
        if step == 7:
            g.Rule_BuildHQ_Objective()
    assert g.g_ie_FirstCage_Played and g.g_ie_FreeMostTroops_Played
    assert not g.hq and g.unlocked.tyranids_hq
    assert all(g.groups["sg_player_freePrisoner" + str(i)] == WOTH for i in (7, 8, 9))
    g.Rule_EndGame_Defeat_Builders()
    assert not g.defeated
    # Player-built HQ. Neither a foundation nor a repeated objective update
    # should grant an extra forward base.
    for fraction, count in ((0.5, 0), (1, 1), (1, 1)):
        g.construction = fraction
        g.Rule_BuildHQ_Objective()
        assert g.forward == count
    assert g.g_playerHQ_built and g.g_player_hq_created


def _delayed(key, vm, text):
    g = vm.globals()
    assert not g.hq and not g.forward
    if key == "tau":
        g.Rule_BuildMoonBase()
        assert not g.hq
        g.Rule_Build_Player_HQ()
        g.Rule_Build_Player_HQ()
        assert g.g_attempt_build_hq == 1
    elif key == "eldar":
        vm.execute("Rule_Create_Defending_Troops_WaveOne=noop EGroup_IsRelocating=yes")
        g.Rule_SpringTrap_PartTwo()
        assert not g.hq
        vm.execute("EGroup_IsRelocating=no")
        g.Rule_SpringTrap_PartTwo()
    else:
        _model_cages(vm, text)
    assert g.unlocked.tyranids_hq
    g.Rule_Complete_Player_Buildings()
    for i in range(1, 8):
        assert bool(g.complete["eg_Bonus" + str(i)]) == bool(g.bonus)


def _outcome(key, vm, legacy):
    g = vm.globals()
    lose = g.Lose if legacy else g.Rule_EndGame_Defeat
    g.hasBuildings, g.hasSquads = True, False
    lose()
    assert not g.defeated
    g.hasBuildings, g.hasSquads = False, True
    lose()
    assert bool(g.defeated) == (key in ("imperial_guard", "eldar"))
    g.defeated, g.hasSquads = False, False
    lose()
    assert g.defeated
    # Invoke the existing ending directly. Check that the engine is only
    # asked to end the battle after its movie finishes or is skipped.
    g.defeated, g.g_Debug, g.nextEvent = False, False, None
    if legacy:
        g.CompleteScenario()
    elif key in ("imperial_guard", "dark_eldar"):
        g.Rule_EndGame_Actual_Victory()
    else:
        g.Rule_EndGame_Victory()
    assert g.scene == "NIS_" + SCENES[key]
    g.nextEvent()
    assert not g.ended
    g.playing = False
    g.nextEvent()
    assert g.ended and not g.defeated


def _attack(key, raw, nis, legacy, before, bonus):
    vm = _vm(raw, K5, before, bonus)
    g = vm.globals()
    assert (g.players[0][1], g.players[0][2], g.players[0][4]) == ("$18145001", K5, "Moloch")
    selectors = _nis(key, nis, vm)
    _initial(vm, legacy)
    assert set(g.t_building_exceptions.values()) == EXCEPTIONS
    assert set(g.t_unit_exceptions.values()) == NONCOMBAT
    if legacy:
        assert g.structures[key+"_landing" if key in ("ork","space_marines") else "mkr_Player_HQ"] == "tyranids_hq"
        assert g.rebuilt and g.groups.sg_Player_Builder == WOTH
        if key == "space_marines":
            vm.execute("PopCheck=yes")
            g.SkullProbes()
            assert g.sabotaged
    else:
        assert g.g_intelEvent_raceId == 10
        if key != "imperial_guard":
            _delayed(key, vm, raw.decode("latin1"))
        if key != "dark_eldar":
            marker = "mkr_player_mainBase_HQ1" if key == "tau" else "mkr_player_mainBase_HQ"
            assert g.structures[marker] == "tyranids_hq"
            assert g.groups.sg_player_mainBase_builder == WOTH
        scripted = [bp for bp in g.army.values() if bp.startswith("k5_aux_")]
        assert len(scripted) == {"imperial_guard": 0, "tau": 2, "eldar": 2, "dark_eldar": 8}[key]
    assert g.forward == 1 and g.voice == 0
    assert g.hq == (None if key == "dark_eldar" else "tyranids_hq")
    army = list(g.army.values())
    assert army.count(WOTH) == army.count(TYRANT) == 1
    assert army.count("tyranids_squad_genestealer") == int(bonus)
    forward = {"MM_Reinforcement" + str(i): "tyranids_" + name for i, name in FORWARD.items()}
    actual = {name: bp for name, bp in g.structures.items() if name.startswith("MM_Reinforcement")}
    assert actual == (forward if bonus else {})
    _outcome(key, vm, legacy)
    return selectors, set(g.markers.keys())


def _dialogue(raw, text):
    calls = re.findall(r"Util_StartIntel\(\w+\[g_intelEvent_raceId\]\)", raw.decode("latin1"))
    guards = re.findall(r'if g_raceName ~= "tyranids_race" then\s+(Util_StartIntel\(\w+\[g_intelEvent_raceId\]\))\s+end', text)
    assert calls == guards
    for race in ("tau_race", K5):
        vm = _vm(text, race)
        for restored in (False, True):
            if restored:
                vm.globals().OnGameRestore()
            vm.globals().voice = 0
            for call in calls:
                block = r'if g_raceName ~= "tyranids_race" then\s+' + re.escape(call) + r'\s+end'
                vm.execute(re.search(block, text)[0])
            assert vm.globals().voice == (len(calls) if race != K5 else 0)
    return len(calls)


def _controls(key, raw, nis, legacy):
    # Prove three independent assertions can catch broken generated data in
    # each mission. Never write these intentionally broken copies to disk.
    for name in (b"tyranids_hq", b"tyranids_squad_woth", b"tyranids_gaunt_hive"):
        broken = raw.replace(b'"' + name + b'"', b'"missing"')
        assert broken != raw
        try:
            _attack(key, broken, nis, legacy, False, True)
        except (AssertionError, LuaError):
            continue
        raise AssertionError((key, name, "negative control went unnoticed"))


def _breakout_fixture(fleet):
    # Exercise the actual race initializer together with the mission.
    init = re.search(rb"(?ms)^function Influence_StartingResAndBuilders\(\).*?^end\b", fleet)[0]
    return init + b"\n" + Path(__file__).with_name("test_breakout211.lua").read_bytes()


def _breakout(raw, data=None):
    """Run the actual objective chain, including the early Vect death path."""
    import battle_gear12 as gear
    if data is not None:
        p = data / "attrib/ebps/races/tyranids/structures/tyranids_hq.rgd"
        fields = gear._table(gear._read(p.read_bytes()))
        for key in (0xE3506FDF, 0x8A6E8012, 0xE7056DB7):
            fields = gear._table(fields[key][1])
        for key, amount in ((0x95C6E512, 60), (0x150FB7E0, 0), (0xE330DA1C, 0)):
            assert struct.unpack_from("<f", fields[key][1])[0] == amount
    assert "attrib/modifiers/faith_max_modifier.rgd" in gfx.a.files
    binary = gfx.a.read("scenarios/sp/stronghold_dark_eldar.sgb")
    for cage in (7, 8, 9):
        assert f"mkr_prisonerCage_{cage}".encode() + struct.pack("<I", 12) + b"basic_marker" in binary
    init = re.search(rb"g_array_prisonerCage_prisoner\s*=\s*\{\s*g_prisoner_blueprint_1.*?\}", raw, re.S)
    if data is not None:
        fleet = (data / 'scar/Tyranids.scar').read_bytes()
    else:
        import fleet16
        base = Path(os.environ.get("K5_MODS_ROOT") or os.environ["K5_DEP"])
        fleet = fleet16._reserve((base/'Tyranids/Tyranids/Data/scar/Tyranids.scar').read_bytes())
    code = _breakout_fixture(fleet)
    count = 0
    for case in ("manual", "early", "destroy", "refund", "cancel", "defeat",
                 "cpu", "coop", "foreign", "defender"):
        for first in (0, 7, 8, 9):
            for amount in (0, 20, 72) if case in ("manual", "early") else (20,):
                for before in (False, True):
                    vm = _vm(raw, K5, before, False)
                    vm.execute(init[0])
                    vm.execute(code, name="@test_breakout211.lua")
                    try:
                        vm.globals().TestBreakout211(case, first, amount, before)
                    except LuaError as err:
                        raise AssertionError((case, first, amount, before, str(err))) from err
                    count += 1
    print("BREAKOUT 211 PASS -", count, "Dark Eldar cage, HQ, Vect and isolation cases")


def check(data=None):
    if data is not None:
        data = Path(data)
    assert set(fortress16._VOICES).isdisjoint(strongholds16.SCENES)
    assert set(SCENES) == set(fortress16._VOICES) | set(strongholds16.SCENES)
    selectors = markers = dialogues = 0
    templates = set()
    for key in SCENES:
        legacy = key in strongholds16.SCENES
        path = Path("scenarios/sp") / f"stronghold_{key}.scar"
        original = gfx.a.read(path.as_posix())
        patched = strongholds16._patched(original, key) if legacy else fortress16._patch(key, original)
        if data is not None:
            assert (data / path).read_bytes() == patched, key
        if key == "dark_eldar":
            _breakout(patched, data)
        # Both patchers must keep every original line in its original order.
        lines = iter(patched.splitlines(keepends=True))
        assert all(line in lines for line in original.splitlines(keepends=True)), key
        delta = set(patched.splitlines()) - set(original.splitlines())
        templates.update(x.decode() for line in delta for x in re.findall(rb'"((?:k5_(?:aux_)?)?tyranids_(?!race")\w+)"', line))
        for race in STOCK:
            assert _snapshot(original, race, legacy) == _snapshot(patched, race, legacy), (key, race)
        nis = gfx.a.read(path.with_suffix(".nis").as_posix()).decode("latin1").replace("\r", "")
        labels = set()
        for before in (False, True):
            for bonus in (False, True):
                n, used = _attack(key, patched, nis, legacy, before, bonus)
                labels.update(used)
                if not before and not bonus:
                    selectors += n
        _controls(key, patched, nis, legacy)
        map_path = path.with_suffix(".sgb")
        if data is not None and (data / map_path).exists():
            binary = (data / map_path).read_bytes()
        else:
            binary = gfx.a.read(map_path.as_posix())
        for label in labels:
            assert struct.pack("<I", len(label)) + label.encode() in binary, (key, label)
        markers += len(labels)
        if not legacy:
            dialogues += _dialogue(original, patched.decode("latin1"))
    assert dialogues == 15
    if data is not None:
        strongholds16._check_data(data)
        for name in templates:
            folder = "sbps/races/tyranids" if "_squad_" in name else "ebps/races/tyranids/structures"
            assert (data / "attrib" / folder / (name + ".rgd")).is_file(), name
    print(f"FORTRESSES PASS - {len(SCENES)} scenarios, {len(SCENES)*len(STOCK)} stock setups, "
          f"{len(SCENES)*4} K5 starts, {selectors} scene selectors, {markers} markers, "
          f"{dialogues} dialogue guards, {len(templates)} template names, {len(SCENES)*3} negative controls")


if __name__ == "__main__":
    check()
