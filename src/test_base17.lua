-- Offline only. The profile and world live inside this Lua VM.
local loadfuncs={}
function Scar_AddLoad(f) loadfuncs[f]=true end
local function reload()
    assert(loadfuncs[K5Base17_OnLoad] and loadfuncs[K5HQ17_OnLoad])
    for f in pairs(loadfuncs) do f() end
end

local site,defend,mask,stamp,world,groups,human,bot,profile,scenario
local attempts,made,writes,readsProfile,serial,forbidden,changed,clock
local T="tyranids_race"
local G="guard_race"
local kinds={"tyranids_gaunt_hive","tyranids_warrior_hive","tyranids_xeno_hive","tyranids_carnifex_hive"}

function World_GetGameTime() return clock end
function World_IsGameOver() return over==true end
function MetaMap_GetDefendingTerritoryIndex() return site end
function MetaMap_IsTerritoryStronghold(id) assert(id==site) return scenario=="fortress" end
function MetaMap_GetPlayerRaceName() return T end
function MetaMap_GetAttackerRaceName() if defend then return G else return T end end
function MetaMap_GetDefenderRaceName() if defend then return T else return G end end
function MetaMap_GetPlayerRaceIndex() return 9 end
function MetaMap_GetAttackerRaceIndex() if defend then return 4 else return 9 end end
function MetaMap_GetDefenderRaceIndex() if defend then return 9 else return 4 end end
function MetaMap_GetTerritoryOwnerRaceIndex(index)
    if index==31 then return scenario=="capital" and 4 or 9 end
    assert(index>=32 and index<=35)
    if scenario=="wrong_owner" and index==site then return 4 end
    return string.sub(mask,index-31,index-31)=="1" and 9 or 4
end
function World_GetNumStrategicPoints() return scenario=="bad_count" and 15 or 12 end
function World_GetNumStrategicObjectives() return 3 end
function Player_GetStartPosition(p) return p.slot.start end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function World_OwnsEntity(e) return e.owner==nil end
function PlayerProfile_GetVar(k)
    if k~="K5Base17_V1" then forbidden=true error("foreign key") end
    readsProfile=readsProfile+1
    if scenario=="read_error" then error("profile unavailable") end
    return profile
end
function PlayerProfile_SetVar(k,v)
    if not over or not winner or k~="K5Base17_V1" then forbidden=true error("write before result") end
    if scenario=="write_error" then error("readonly") end
    writes=writes+1
    profile=v
end
function Entity_GetPlayerOwner(e) return {slot=assert(e.owner)} end
function Entity_GetGameID(e) return e.uid end
function Entity_GetPosition(e) return assert(e.pos) end
function Entity_IsBuilding(e) return e.building end
function Entity_GetBlueprintName(e) return e.name end
function Entity_GetHealth(e) return e.hp end
function Entity_IsRelocating(e) return e.moving==true end
function Entity_GetBuildingProgress(e) return e.progress end
function EGroup_CountSpawned(g) return #g end
function EGroup_GetSpawnedEntityAt(g,i) return assert(g[i]) end
function EGroup_Exists(n) return groups[n]~=nil end
function EGroup_Create(n)
    assert(not groups[n])
    groups[n]={name=n}
    return groups[n]
end
function EGroup_Destroy(g) assert(groups[g.name]==g) groups[g.name]=nil end
function World_GetStrategicPoints(g)
    if scenario=="api_error" then error("no points API") end
    for i=1,10 do table.insert(g,world[i]) end
end
function Player_GetStrategicPoints(p,g)
    if p.slot==human then table.insert(g,world[11]) end
    if p.slot==bot then table.insert(g,world[12]) end
end
local function build(p,bp,x,z)
    serial=serial+1
    local e={uid=serial,name=bp,pos=World_Pos(x,20,z),building=true,progress=1,hp=100,owner=p}
    table.insert(p.entities,e)
    return e
end
function Entity_CreateBuildingPositionForce()
    forbidden=true
    error("force forbidden")
end
function Entity_CreateBuildingPosition(p,key,bp,pos,progress)
    attempts=attempts+1
    if not defend or p.slot~=human or progress~=1 or not groups[key] or
       (bp~=kinds[1] and bp~=kinds[2] and bp~=kinds[3] and bp~=kinds[4]) then
        forbidden=true
        error("illegal spawn")
    end
    if scenario=="blocked" then return false end
    if scenario=="place_error" then error("blocked") end
    local e=build(human,bp,pos.x,pos.z)
    table.insert(groups[key],e)
    table.insert(made,e)
    return true
end
local function side(id,team,race,x,z,bp)
    local p={id=id,team=team,race=race,cpu=team==2,start=World_Pos(x,20,z),entities={}}
    build(p,bp,x,z)
    return p
end
local function step()
    CheckAnnihilate()
    clock=clock+2
    assert(not forbidden)
end
local function start(isDefence,index,holdings,name)
    site,defend,mask,scenario=index,isDefence,holdings,name
    reads,kills,winner,over,paired=0,0,nil,nil,false
    serial,attempts,made,clock,forbidden=0,0,{},0.25,false
    groups,world={},{}
    K5HQ17=nil
    K5Base17=nil
    K5Brood={active=false,started=false}
    local x,z=96,96
    if defend then x,z=-96,-96 end
    if scenario=="rotated" then x,z=96,-96 end
    if scenario=="corner" then x,z=50,50 end
    human=side(23,1,T,x,z,"tyranids_hq")
    bot=side(88,2,G,-x,-z,"guard_hq")
    players={human,bot}
    if defend then players={bot,human} end
    local n=index-31
    if scenario=="wrong_map" then n=(n%4)+1 end
    local markers=QA_FLAGS[n] or QA_FLAGS[1]
    for i,q in ipairs(markers) do
        world[i]={pos=World_Pos(q[1],20,q[2]),name="strategic_point_flag"}
    end
    if scenario=="one_flag" then world[1].pos.x=world[1].pos.x+4 end
    if scenario=="prebuilt" then build(human,kinds[1],x+30,z+7) end
    if scenario=="occupied" then build(bot,"guard_turret",-76,-96) end
    if scenario=="garrison" then build(human,kinds[2],76,76) end
    if scenario=="duplicate" then groups.eg_k5base17_plot1={} end
    if scenario=="coop" then
        paired=true
        local guest=side(42,1,T,96,-96,"tyranids_hq")
        table.insert(players,guest)
    end
    if scenario=="cpu" then human.cpu=true end
    if scenario=="mixed" then table.insert(players,side(67,2,"ork_race",96,-96,"ork_hq")) end
    if scenario=="two_ai" then table.insert(players,side(69,2,G,-x,z,"guard_hq")) end
    if scenario=="old_save" then reload() end
    if scenario=="late" then clock=25 end
    if scenario=="early" then bot.entities[1].progress=.3 end
    if scenario=="no_profile" then PlayerProfile_GetVar=nil end
    if scenario=="no_create" then Entity_CreateBuildingPosition=nil end
    if scenario=="no_set" then PlayerProfile_SetVar=nil end
    if scenario=="no_map" then MetaMap_GetDefendingTerritoryIndex=nil end
    K5Brood_Init()
    step()
    assert(not winner and not over and attempts==0)
    step()
    assert(not winner and not over and not groups.eg_k5base17_flags)
    step()
end
local function win()
    bot.entities={}
    step()
    assert(winner==1 and over)
end
local function lose()
    human.entities={}
    step()
    assert(winner==2 and over)
end
local function assertRestored(count)
    assert(#made==count,"spawn count "..#made.." expected "..count)
    for _,e in ipairs(made) do assert(e.owner==human and e.name~="tyranids_hq") end
end
local function conquest(index,holdings,kind)
    local old=writes
    start(false,index,holdings,"normal")
    assertRestored(0)
    assert(K5Base17 and K5Base17.ready,"did not start")
    build(human,kinds[kind],76,96)
    win()
    assert(writes==old+1,"not committed")
    local data=assert(K5Base17_Decode(profile))
    assert(data.plots[index-31]==kind.."240160")
end
local function bitmask(index)
    return string.rep("0",index-32).."1"..string.rep("0",35-index)
end

function testBases17(case,index)
    writes,readsProfile,profile=0,0,""
    local m=bitmask(index)
    if case=="filter" then
        start(false,index,"0000","garrison")
        for _,bp in ipairs({"tyranids_hq","tyranids_relic_hive","tyranids_digest_pool",
           "tyranids_spore_chimney","tyranids_adv_magma_vent","tyranids_capillary_tower",
           "k5_guard_relay","k5_queen_nest","k5_synapse_node","tyranids_squad_hive_tyrant"}) do
            build(human,bp,74,74)
        end
        build(human,kinds[1],77,70).owner=bot
        build(human,kinds[2],77,65).owner=nil
        build(human,kinds[3],78,68).building=false
        build(human,kinds[4],89,70).progress=.99
        build(human,kinds[1],94,70).hp=0
        build(human,kinds[2],78,90).moving=true
        build(human,kinds[4],95,98) -- HQ footprint
        build(human,kinds[3],-76,-96) -- enemy side
        build(human,kinds[3],126,91) -- map edge
        build(human,kinds[3],world[1].pos.x,world[1].pos.z) -- capture point
        build(human,kinds[4],76.25,96).hp=5
        win()
        assert(writes==1)
        local data=assert(K5Base17_Decode(profile))
        assert(data.plots[index-31]=="4239160",data.plots[index-31])
        start(true,index,m,"normal")
        assertRestored(1)
        assert(made[1].pos.x==-76.25 and made[1].name==kinds[4])
        return
    elseif case=="write_error" then
        start(false,index,"0000",case)
        build(human,kinds[1],76,96)
        win()
        assert(writes==0 and profile=="")
        return
    elseif case=="attack_loss" then
        start(false,index,"0000",case)
        build(human,kinds[1],76,96)
        lose()
        assert(writes==0 and profile=="")
        return
    elseif case=="four" then
        local mask0="0000"
        for i=1,4 do
            conquest(31+i,mask0,i)
            mask0=string.rep("1",i)..string.rep("0",4-i)
            assert(K5Base17_Decode(profile).mask==mask0)
        end
        for i=1,4 do
            start(true,31+i,"1111","normal")
            assertRestored(1)
            assert(made[1].name==kinds[i])
            win()
        end
        assert(writes==8)
        return
    elseif case=="cap" then
        start(false,index,"0000",case)
        for i=1,15 do build(human,kinds[1],76-i,96) end
        win()
        assert(writes==1 and string.len(K5Base17_Decode(profile).plots[index-31])==56)
        local full=string.rep("1",4)
        local part=K5Base17_Decode(profile).plots[index-31]
        local long=K5Base17_Encode({seq=9999998,race=10,mask=full,plots={part,part,part,part}})
        assert(string.len(long)<=254 and K5Base17_Decode(long).seq==9999999)
        return
    end
    conquest(index,"0000",1)
    local old=profile
    if case=="recapture" then
        start(false,index,"0000",case)
        assertRestored(0)
        win()
        assert(writes==2 and K5Base17_Decode(profile).plots[index-31]=="")
        start(true,index,m,"normal")
        assertRestored(0)
        return
    elseif case=="fresh" then
        conquest(32,"0000",2)
        assert(K5Base17_Decode(profile).mask=="1000")
        assert(K5Base17_Decode(profile).plots[index-31]=="")
        return
    elseif case=="mask" then m="1111"
    elseif case=="stale_race" then profile=string.gsub(profile,"_9_","_2_")
    elseif case=="bad_text" then profile="B1_1_9_0010___os.exit()__Z"
    elseif case=="truncated" then profile=string.sub(profile,1,-2)
    elseif case=="too_long" then profile=string.rep("1",255)
    elseif case=="wrong_type" then profile=string.gsub(profile,"1240160","9240160")
    elseif case=="out_of_bounds" then profile=string.gsub(profile,"1240160","1999999")
    elseif case=="duplicate_plot" then profile=string.gsub(profile,"1240160","12401601240160")
    elseif case=="other_site" then index=33 m=bitmask(index)
    elseif case=="other_ordinary" then index=5
    elseif case=="nest" then index=31
    end
    readsProfile=0
    start(true,index,m,case)
    if case=="normal" or case=="rotated" or case=="reload" or case=="two_ai" then
        assertRestored(1)
        assert(made[1].name==kinds[1] and made[1].pos.z==-96)
        assert(made[1].pos.x==(case=="rotated" and 76 or -76))
        if case=="reload" then reload() end
        for i=1,20 do step() end
        assertRestored(1)
        if case=="two_ai" then
            players[3].entities={}
            step()
            assert(not over and writes==1)
        end
        assert(writes==1)
        win()
        local after=assert(K5Base17_Decode(profile))
        assert(writes==2 and after.seq==2 and after.plots[index-31]=="1240160")
    elseif case=="demolish" then
        assertRestored(1)
        made[1].hp=0
        win()
        assert(writes==2 and K5Base17_Decode(profile).plots[index-31]=="")
        start(true,index,m,"normal")
        assertRestored(0)
    elseif case=="loss" then
        assertRestored(1)
        lose()
        local after=assert(K5Base17_Decode(profile))
        assert(writes==2 and after.mask=="0000" and after.plots[index-31]=="")
        start(false,index,"0000","normal")
        assertRestored(0)
    elseif case=="surrender" then
        assertRestored(1)
        human.dead=true
        step()
        assert(over and winner==2 and writes==1 and profile==old)
    elseif case=="interrupted" then
        assertRestored(1)
        winner=1
        over=true
        bot.entities={}
        function Util_CheckOneTeamLeft() return true end
        step()
        assert(writes==1 and profile==old)
    elseif case=="changed" then
        assertRestored(1)
        profile=string.gsub(profile,"B1_1_","B1_2_")
        local newer=profile
        reload()
        step() step()
        win()
        assert(writes==1 and profile==newer)
    elseif case=="no_result" then
        Util_CheckOneTeamLeft=function() return false end
        bot.entities={}
        step()
        assert(not over and writes==1 and profile==old)
    elseif case=="board_changed" then
        mask="1111"
        win()
        assert(writes==1 and profile==old)
    elseif case=="early" then
        for i=1,12 do step() end
        assertRestored(0)
        bot.entities[1].progress=1
        step()
        win()
        assert(writes==1 and profile==old)
    elseif case=="blocked" or case=="place_error" then
        assertRestored(0)
        assert(attempts==1)
        for i=1,10 do step() end
        assert(attempts==1 and writes==1)
    else
        assertRestored(0)
        assert(attempts==0 and writes==1)
        if case=="coop" or case=="cpu" or case=="wrong_map" or case=="fortress" or
           case=="bad_count" or case=="no_map" or case=="capital" or case=="one_flag" or
           case=="other_ordinary" or case=="nest" or case=="wrong_owner" then
            assert(readsProfile==0)
        end
    end
    assert(not forbidden)
end
