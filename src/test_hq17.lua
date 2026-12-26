-- Offline only. Load after qa_shared17._FIXTURE, before the assembled SCAR.
local callbacks={}
function Scar_AddLoad(fn) callbacks[fn]=true end
local function reload()
    assert(callbacks[K5HQ17_OnLoad],"HQ restore callback not registered")
    for callback in pairs(callbacks) do callback() end
end

local site,stronghold,playerRace,attacker,defender
function MetaMap_GetDefendingTerritoryIndex() return site end
function MetaMap_IsTerritoryStronghold(id) assert(id==site) return stronghold end
function MetaMap_GetPlayerRaceName() return playerRace end
function MetaMap_GetAttackerRaceName() return attacker end
function MetaMap_GetDefenderRaceName() return defender end
function EGroup_CountSpawned(group) return #group end
function EGroup_GetSpawnedEntityAt(group,i) return assert(group[i]) end
function EGroup_CountDeSpawned(group) return group.hidden and 1 or 0 end
function EGroup_GetDeSpawnedEntityAt(group,i) assert(i==1) return assert(group.hidden) end
function Entity_GetHealth(e) return e.hp end
function Entity_GetBuildingProgress(e) return e.progress end
function Entity_IsRelocating(e) return e.moving end
function Entity_GetBlueprintName(e) return e.name end
function Entity_IsBuilding(e) return e.building end

local function building(name,progress,hp)
    return {name=name,progress=progress or 1,hp=hp or 200,building=true}
end
local function actor(id,team,race,cpu,hq,other)
    return {id=id,team=team,race=race,cpu=cpu,
            entities={building(hq),building(other)}}
end
local function active(n)
    for i=1,n or 1 do
        CheckAnnihilate()
        assert(not winner and not over and kills==0,"premature result")
    end
end
local function result(team,dead)
    CheckAnnihilate()
    assert(over and winner==team and kills==dead,
           "expected "..team.."/"..dead..", got "..tostring(winner).."/"..tostring(kills))
end
local function secondary(p)
    p.entities={building("guard_infantry"),building("k5_guard_relay"),building("guard_plasma_generator")}
end
function testHQ17(case,territory,enemy,bp)
    site=territory
    stronghold=case=="stronghold"
    playerRace="tyranids_race"
    attacker,defender=playerRace,enemy
    local h=actor(20,1,playerRace,false,"tyranids_hq","tyranids_gaunt_hive")
    local ai=actor(40,2,enemy,true,bp,"guard_infantry")
    local g=actor(31,1,playerRace,false,"tyranids_hq","tyranids_xeno_hive")
    players={h,ai}
    paired=false
    reads,kills=0,0
    table.insert(_Annihilate.g_annihilate_exceptions,"k5_guard_relay")
    if case=="reverse" or case=="defence" then
        attacker,defender=defender,attacker
        players={ai,h}
    elseif case=="other_player" then playerRace=enemy
    elseif case=="unknown" then function MetaMap_GetPlayerRaceName() error("outside") end
    elseif case=="no_api" then MetaMap_GetPlayerRaceName=nil
    elseif case=="pair_host" or case=="pair_guest" or case=="pair_victory" or case=="neutral" or case=="pair_loss" then
        paired=true
        players={h,ai,g}
        if case=="pair_host" or case=="pair_victory" then g.entities={} end
        if case=="pair_guest" then h.entities={} end
        if case=="neutral" then g.team=3 g.neutral=true end
    elseif case=="wrong_teams" then ai.team=1
    elseif case=="extra_foe" then table.insert(players,actor(60,3,"tau_race",true,"tau_hq","tau_barracks"))
    elseif case=="two_ai" then table.insert(players,actor(60,2,enemy,true,bp,"guard_infantry"))
    elseif case=="late_ai" then ai.entities={}
    elseif case=="late_slot" then players={h}
    elseif case=="late_player" then h.entities={}
    elseif case=="construction" then ai.entities[1].progress=.6
    elseif case=="dead_start" then ai.entities[1].hp=0
    elseif case=="secondary_only" or case=="barracks_start" then secondary(ai)
    elseif case=="variant" then ai.entities[1].name=bp.."_sp_dxp3_player"
    elseif case=="variant_ai" then ai.entities[1].name=bp.."_sp_dxp3" end
    K5Brood_Init()
    if case=="excluded" or case=="unknown" or case=="no_api" or case=="stronghold" or
       case=="other_player" or case=="extra_foe" or case=="neutral" then
        active()
        secondary(ai)
        active(3)
        assert(K5HQ17==nil)
        return
    elseif case=="wrong_teams" then
        assert(K5HQ17_Status()==nil)
        return
    elseif case=="late_ai" or case=="late_slot" or case=="late_player" then
        active(24)
        players={h,ai}
        ai.entities={building(bp),building("guard_infantry")}
        h.entities={building("tyranids_hq"),building("tyranids_gaunt_hive")}
    elseif case=="construction" or case=="dead_start" then
        active(2)
        assert(not K5HQ17.enemySeen)
        secondary(ai)
        active(4)
        ai.entities[1]=building(bp)
    elseif case=="secondary_only" then
        active(3)
        ai.entities={}
        result(1,1)
        return
    elseif case=="barracks_start" then
        active(3)
        ai.entities[1]=building(bp)
    end
    active(2)
    assert(K5HQ17 and K5HQ17.homeSeen and K5HQ17.enemySeen)
    for key,v in pairs(K5HQ17) do
        assert(type(key)=="string" and (type(v)=="boolean" or type(v)=="number" or type(v)=="string"))
    end
    if case=="lose" or case=="defence" or case=="late_player" then
        h.entities={building("tyranids_gaunt_hive"),building("tyranids_xeno_hive")}
        result(2,1)
        return
    elseif case=="pair_host" or case=="pair_guest" or case=="pair_loss" then
        assert(K5Brood.active)
        if case=="pair_loss" then h.entities={} active(4) end
        h.entities={building("tyranids_gaunt_hive")}
        g.entities={building("tyranids_xeno_hive")}
        result(2,2)
        return
    elseif case=="two_ai" then
        secondary(ai)
        active(3)
        secondary(players[3])
        result(1,2)
        return
    elseif case=="two_hq" then
        ai.entities[3]=building(bp,1,1)
        ai.entities[1]=building("guard_infantry")
        active(3)
        ai.entities[3]=nil
    elseif case=="unfinished_spare" then
        ai.entities={building(bp,.999),building("guard_infantry")}
    elseif case=="damaged" then
        ai.entities[1].hp=1
        active(3)
        ai.entities[1].hp=0
    elseif case=="relocating" then
        ai.entities[1].moving=true
        ai.entities[1].progress=0
        active(3)
        ai.entities.hidden=ai.entities[1]
        ai.entities[1]=building("guard_infantry")
        active(3)
        ai.entities.hidden=nil
    elseif case=="reload" or case=="pending" or case=="old_save" then
        if case=="old_save" then K5HQ17=nil end
        reload()
        local before=ai.entities
        ai.entities={}
        active(2)
        if case=="pending" then
            secondary(ai)
            result(1,1)
            return
        end
        ai.entities=before
        active(3)
        secondary(ai)
    elseif case=="reload_slot" then
        reload()
        players={h}
        active(2)
        players={h,ai}
        active()
        secondary(ai)
    elseif case=="tie" then
        secondary(ai)
        h.entities={building("tyranids_xeno_hive")}
        active(2)
        ai.entities={}
    else
        secondary(ai)
    end
    result(1,1)
    assert(ai.dead and not h.dead and not g.dead)
end
