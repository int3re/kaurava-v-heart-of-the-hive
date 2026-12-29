-- A fresh Lua 5.1 VM is used for each scenario. Simulate DE groups by name,
-- fog of war, production, and replacement handles after loading a battle.
local start,tick,restore
local cpu,human,players,objects,plans
local visible=true
local groups,buildings={},{}
local invalid,failed
local calls={move={},ordered=0,entrenched=0,upgraded=0}
local config={}
local crew="guard_heavy_weapons_team_squad"
local dug="guard_heavy_weapon_team_entrenched_squad_sp"
local cannon="guard_autocannon_heavy_weapons_team"
local laser="guard_lasgun_heavy_weapons_team"
local idle=11
SQUADSTATEID_Idle=idle
SCMD_Entrench=31
RT_Requisition=1
RT_Power=2
CT_SquadCap=3

function import() end
function print(s)
    if string.find(s,"K5T19 disabled",1,true) then failed=s end
end
function Scar_AddInit(f) if f==K5T19_Init then start=f end end
function Scar_AddLoad(f) if f==K5T19_Load then restore=f end end
function Rule_Exists(f) return f==tick end
function Rule_AddInterval(f,seconds)
    assert(f==K5T19_Tick and not tick and seconds==4)
    tick=f
end
function Rule_Remove(f) assert(f==tick) tick=nil end
function World_IsGameOver() return config.over==true end
function World_GetPlayerCount() return #players end
function World_GetPlayerAt(i) return assert(players[i+1]) end
function Cpu_IsCpuPlayer(p) return p.cpu end
function Cpu_IsEnabled(p) return p.cpu and not p.disabled end
function Player_GetRaceName(p) return p.race end
function Player_GetTeam(p) return p.team end
function Player_GetID(p) return p.id end
function Player_IsAllied(a,b) return config.allied or a.team==b.team end
function Player_IsAlive(p) return p.alive end
function Player_GetStartPosition(p) return p.home end
function Player_GetEntities(p) assert(p==cpu) return p.entities end
function Player_GetSquads(p) return p.squads end
function Player_GetResource(p,t) assert(p==cpu) return assert(p.funds[t]) end
function Player_GetCurrentSquadCap(p,t) assert(p==cpu and t==CT_SquadCap) return p.cap end
function Player_GetMaxSquadCap(p,t) assert(p==cpu and t==CT_SquadCap) return 20 end
function Player_CanSeeSquad(p,q,all)
    assert(p==cpu and q.owner==human and all==true)
    q.queries=(q.queries or 0)+1
    return visible and not q.hidden and not (config.faded and q.queries>1)
end
function MetaMap_IsCoop() return config.coop end
function MetaMap_GetAttackerRaceName() return config.attacker end
function MetaMap_GetPlayerRaceName() return config.player end
function MetaMap_GetDefenderRaceName() return config.enemy end
function MetaMap_GetDefendingTerritoryIndex() return config.site end
function MetaMap_IsTerritoryStronghold() return config.strong end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function World_GetNumStrategicPoints() return 12 end
function World_GetNumStrategicObjectives() return 3 end
function World_GetStrategicPoints(g)
    for i=1,12 do
        local p=objects[i]
        EGroup_Add(g,{bp="strategic_point_flag",pos=World_Pos(p[1],0,p[2])})
    end
end
function Player_GetStrategicPoints() end
function EGroup_Create(key) assert(not buildings[key]) buildings[key]={key=key} return buildings[key] end
function EGroup_Destroy(g) assert(g==buildings[g.key]) buildings[g.key]=nil end
function EGroup_Exists(key) return buildings[key]~=nil end
function EGroup_Add(g,e) table.insert(g,e) end
function EGroup_CountSpawned(g) return #g end
function EGroup_GetSpawnedEntityAt(g,i) return assert(g[i]) end
function SGroup_Create(key) assert(not groups[key]) groups[key]={key=key} return groups[key] end
function SGroup_Exists(key) return groups[key]~=nil end
function SGroup_FromName(key) return assert(groups[key]) end
function SGroup_Add(g,s) assert(s.owner==cpu) table.insert(g,s) end
function SGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return assert(g[i]) end
function Squad_GetBlueprintName(q)
    if q.owner==human and (not visible or q.hidden) then invalid="read hidden unit" end
    return q.bp
end
function Squad_GetPosition(q)
    if q.owner==human and (not visible or q.hidden) then invalid="read hidden position" end
    return q.pos
end
function Squad_GetHealth(q) return q.hp end
function Squad_GetActiveCommand(q) return q.state end
function Squad_GetPlayerOwner(q) return q.owner end
function Squad_IsAttached(q) return q.attached or false end
function Squad_IsUnderAttack(q) return q.hit or false end
function Squad_IsReinforcing(q) return q.training or false end
function Squad_IsUpgrading(q) return q.upgrading or false end
function Squad_WeaponCount(q,bp) return q.weapon==bp and 1 or 0 end
function Squad_CanUpgradeWeapon(q,bp)
    assert(q.owner==cpu and q.bp==dug)
    return (bp==cannon and config.autocannon) or (bp==laser and config.laser)
end
function Squad_UpgradeWeapon(q,bp)
    assert(Squad_CanUpgradeWeapon(q,bp))
    calls.upgraded=calls.upgraded+1
    if config.refuseWeapon then return false end
    q.weapon=bp
    return true
end
function Entity_IsBuilding(e) return e.building end
function Entity_GetHealth(e) return e.hp end
function Entity_GetPosition(e) return e.pos end
function Entity_GetBuildingProgress(e) return e.progress end
function Entity_GetBlueprintName(e) return e.bp end
function Entity_HasProductionQueue(e) return e.queue~=nil end
function Entity_GetProductionQueueSize(e) return #e.queue end
function Entity_GetProductionQueueItemName(e,i) return assert(e.queue[i+1]) end
function Entity_ContainsAddOn(e,bp) return e.tech==bp end
function Command_EntityBuild(p,g,bp)
    assert(p==cpu and bp==crew and #g==1 and g[1].bp=="guard_infantry" and #g[1].queue==0)
    calls.ordered=calls.ordered+1
    if config.broken then error("simulated command error") end
    if not config.refuse then table.insert(g[1].queue,bp) end
end
function Cmd_AttackMovePos(key,pos)
    local group=assert(groups[key])
    local q=assert(group[1])
    assert(#group==1 and q.owner==cpu and q.state==idle)
    table.insert(calls.move,{q=q,pos=pos,key=key})
end
function Command_Squad(p,g,cmd)
    assert(p==cpu and cmd==SCMD_Entrench and #g==1 and g[1].bp==crew)
    calls.entrenched=calls.entrenched+1
    g[1].bp=dug
end

local function squad(p,bp,x,z)
    local q={bp=bp,owner=p,pos=World_Pos(x,1,z),state=idle,hp=100}
    table.insert(p.squads,q)
    return q
end

local function building(p,bp,x,z)
    local e={bp=bp,pos=World_Pos(x,1,z),hp=100,progress=1,building=true}
    table.insert(p.entities,e)
    return e
end

local function step(seconds)
    for i=4,seconds,4 do
        if not tick then break end
        tick()
    end
    assert(not invalid,invalid)
    if not config.broken then assert(not failed,failed) end
    if K5Tactics19 then
        for key,value in pairs(K5Tactics19) do
            assert(string.match(key,"^[a-zA-Z]+$"))
            assert(type(value)=="boolean" or type(value)=="number" or type(value)=="string")
        end
    end
end

local function begin()
    assert(start==K5T19_Init)
    start()
    start()
end

local function quiet()
    assert(calls.ordered==0 and calls.upgraded==0 and calls.entrenched==0 and #calls.move==0)
end

function testTactics19(case,site,ordinary,race,hq,heavy,line,priority)
    config={attacker="tyranids_race",player="tyranids_race",site=site,enemy=race,
            strong=false,coop=false,autocannon=true,laser=true}
    K5Brood={active=false}
    if not K5HQ17_Ordinary then
        function K5HQ17_Ordinary(index) return index==site and ordinary end
    end
    if not K5Base17_Maps then
        function K5Base17_Maps() return {{site=site,points={}}} end
        function K5Base17_Map() return case~="foreign_layout" end
    end
    for _,m in ipairs(K5Base17_Maps()) do
        if m.site==site then
            objects={}
            for i=1,12 do objects[i]=m.points[i] end
            if case=="foreign_layout" then objects[1]={0,1000} end
        end
    end
    cpu={id=11,race=race,home=World_Pos(-96,1,-96),team=2,cpu=true,alive=true,cap=12,
         entities={},squads={},funds={445,200}}
    human={id=13,race="tyranids_race",home=World_Pos(96,1,96),team=1,cpu=false,alive=true,squads={}}
    players={human,cpu}
    local base=building(cpu,hq,-96,-96)
    base.tech="addon_guard_hq_1"
    local barracks=building(cpu,"guard_infantry",-102,-78)
    barracks.queue={}
    local beast=squad(human,"tyranids_squad_carnifex",-96,-36)
    local function backup()
        return squad(cpu,heavy,-94,-80),squad(cpu,line,-95,-83)
    end
    if case=="finished" or case=="exit" then
        backup()
        config.over=case=="finished"
        begin()
        step(36)
        config.over=true -- The result can precede player/army teardown.
        step(48)
        quiet()
        assert(not tick)
        return true
    end
    if case=="resume" or case=="resume_exit" or case=="resume_moved" then
        backup()
        begin()
        step(40)
        local state=K5Tactics19
        assert(state.calls==1 and state.ordered and calls.ordered==1 and #calls.move==2)
        tick=nil -- state and named groups survived, timer did not
        if case=="resume_exit" then config.over=true end
        if case=="resume_moved" then config.site=35 end
        assert(restore,"missing tactical load callback")
        restore()
        restore()
        assert((tick~=nil)==(case=="resume"))
        step(80)
        assert(K5Tactics19==state and calls.ordered==1 and #calls.move==2)
        if case=="resume" then
            visible=false
            step(4)
            visible=true
            step(4)
            assert(state.calls==2 and #calls.move==4 and calls.ordered==1)
            config.over=true
            step(4)
            config.over=false
            restore()
            assert(state.done and not tick)
        end
        return true
    end
    if case=="all_maps" then
        local first=backup()
        begin()
        step(36)
        quiet()
        step(4)
        if ordinary then
            assert(calls.ordered==1 and #calls.move==2 and calls.move[1].q==first)
        else quiet() end
        return true
    end
    if case=="profile" then
        -- No new blueprint lookup in older builds. Both new species count
        -- as heavy contacts only while in sight, just like a Carnifex.
        local original=beast.bp
        for _,bp in ipairs({"zz_k5_tervigon_squad","zz_k5_hierophant_squad"}) do
            beast.bp=bp
            assert(K5T19_Contacts(human,cpu,cpu.home).heavy.unit==beast)
            beast.hidden=true
            assert(K5T19_Contacts(human,cpu,cpu.home).warning==nil)
            beast.hidden=false
        end
        beast.bp=original
        local a,b=backup()
        local brood=squad(human,"k5_aux_tyranids_squad_hormagaunt",-75,-61)
        local link=squad(human,"k5_tyranids_squad_warrior",-61,-75)
        begin()
        step(400)
        assert(calls.ordered==(race=="guard_race" and 1 or 0) and #calls.move==2)
        assert(calls.move[1].q==a and calls.move[1].pos==beast.pos)
        assert(calls.move[2].q==b and calls.move[2].pos==({heavy=beast,synapse=link,brood=brood})[priority].pos)
        return true
    end
    if case=="horde" then
        beast.bp="tyranids_squad_termagant"
        local aa=squad(cpu,line,-94,-80)
        local bb=squad(cpu,line,-90,-80)
        squad(human,"tyranids_squad_hormagaunt_max",-84,-46)
        begin()
        step(56)
        quiet()
        squad(human,"k5_tyranids_squad_genestealer",-97,-41)
        step(4)
        assert(#calls.move==2 and calls.move[1].q~=calls.move[2].q and calls.ordered==0)
        return true
    end
    if case=="bounded" then
        backup()
        begin()
        for i=1,6 do
            visible=true
            step(120)
            visible=false
            step(8)
        end
        assert(#calls.move==6 and calls.ordered==1 and K5Tactics19.calls==3)
        return true
    end
    if case=="idle_only" then
        squad(cpu,heavy,-94,-80).state=1
        squad(cpu,line,-96,-90).attached=true
        squad(cpu,heavy,-96,-75).hit=true
        squad(cpu,line,-90,-75).training=true
        squad(cpu,line,-92,-73).upgrading=true
        squad(cpu,line,-95,-73).hp=0
        squad(cpu,line,15,12)
        squad(cpu,"guard_squad_guardsmen",-91,-80)
        squad(cpu,"guard_squad_basilisk",-94,-85)
        squad(cpu,"guard_squad_chimera",-96,-86)
        begin()
        step(44)
        assert(#calls.move==0 and calls.ordered==1)
        return true
    end
    if case=="missing" then Player_CanSeeSquad=nil
    elseif case=="paused" then cpu.disabled=true
    elseif case=="ally" then config.allied=true
    elseif case=="coop" then config.coop=true
    elseif case=="paired" then K5Brood.active=true
    elseif case=="wrong_owner" then config.player="space_marine_race"
    elseif case=="defence" then config.attacker="guard_race"
    elseif case=="two_people" then table.insert(players,{id=22,cpu=false,race="tyranids_race",alive=true})
    elseif case=="extra_foe" then table.insert(players,{id=13,cpu=true,race="eldar_race",alive=true,team=2})
    elseif case=="third_team" then table.insert(players,{id=23,cpu=true,race=race,alive=true,team=3,home=cpu.home})
    elseif case=="guest" then cpu.cpu=false
    elseif case=="wrong_race" then cpu.race="ork_race"
    elseif case=="unknown" then cpu.race="stranger_race" config.enemy=cpu.race
    elseif case=="dead" then cpu.alive=false
    elseif case=="hq_lost" then base.hp=0
    elseif case=="hq_unfinished" then base.progress=.7
    elseif case=="reversed" then cpu.home=World_Pos(96,1,96)
    elseif case=="stronghold" then config.strong=true
    elseif case=="same_id" then human.id=cpu.id
    elseif case=="same_team" then human.team=cpu.team
    elseif case=="unknown_coop" then config.coop=nil
    elseif case=="other_site" then config.site=31 ordinary=false
    elseif case=="hidden" then beast.hidden=true
    elseif case=="stale" then config.faded=true barracks.progress=.5
    elseif case=="wiped" then beast.hp=0
    elseif case=="distant" then beast.pos=human.home
    elseif case=="hero" then beast.bp="tyranids_squad_hive_tyrant_hg_dxp3"
    elseif case=="film" then beast.bp="tyranids_squad_k5nis_carnifex"
    elseif case=="orbital" then beast.bp="tyranids_squad_woth"
    elseif case=="late_join" or case=="swapped" then
        backup()
        visible=false
        begin()
        step(40)
        if case=="late_join" then config.coop=true else cpu.id=44 end
        visible=true
        step(48)
        quiet()
        return true
    elseif case=="short_req" then cpu.funds[1]=299
    elseif case=="short_power" then cpu.funds[2]=79
    elseif case=="cap" then cpu.cap=19
    elseif case=="hq_tech" then base.tech=nil
    elseif case=="busy" then barracks.queue={"guard_squad_guardsmen"}
    elseif case=="pending" then
        local other=building(cpu,"guard_infantry",-103,-63)
        other.queue={"guard_squad_guardsmen",crew}
    elseif case=="unfinished" then barracks.progress=.2
    elseif case=="no_queue" then barracks.queue=nil
    elseif case=="collision" then EGroup_Create("eg_k5t19_barracks")
    elseif case=="not_here" then squad(cpu,crew,42,42)
    elseif case=="refuse" or case=="broken" then
        config.refuse=case=="refuse"
        config.broken=case=="broken"
        begin()
        step(360)
        assert(calls.ordered==1 and #calls.move==0)
        if config.broken then assert(failed and not tick) end
        return true
    elseif case=="new_team" or case=="lost" or case=="move_interrupted" or case=="loaded"
        or case=="transfer" or case=="east" or case=="lost_sight" then
        if case=="east" then beast.pos=World_Pos(-31,1,-95) end
        begin()
        step(40)
        assert(calls.ordered==1 and #calls.move==0)
        if case=="lost_sight" then visible=false end
        step(40)
        barracks.queue={}
        local q=squad(cpu,crew,-101,-85)
        step(4)
        assert(#calls.move==1 and calls.move[1].q==q)
        local point=calls.move[1].pos
        local plots=K5T19_Plots(site)
        assert(point.x==plots[case=="east" and 2 or 1].x)
        q.pos=point
        if case=="lost" then
            groups.sg_k5t19_crew[1]=nil
            cpu.squads={}
        elseif case=="move_interrupted" then q.state=2
        elseif case=="transfer" then q.owner=human
        elseif case=="loaded" then
            local fresh={}
            for k,v in pairs(q) do fresh[k]=v end
            q=fresh
            cpu.squads={q}
            groups.sg_k5t19_crew={q,key="sg_k5t19_crew"}
            start()
        end
        step(360)
        local successful=case~="lost" and case~="move_interrupted" and case~="transfer"
        assert(calls.ordered==1 and #calls.move==1 and calls.entrenched==(successful and 1 or 0))
        assert(calls.upgraded==calls.entrenched)
        if successful then assert(q.weapon==cannon) end
        return true
    elseif case=="jammed" or case=="blocked" or case=="expired" then
        building(cpu,"guard_hq",-93,-60)
        if case=="blocked" then building(cpu,"guard_infantry",-61,-84) end
        if case=="expired" then
            barracks.queue={"guard_squad_guardsmen"}
            begin()
            step(40)
            visible=false
            step(112)
        end
        squad(cpu,crew,-93,-86)
        begin()
        step(72)
        if case=="jammed" then
            assert(#calls.move==1 and calls.move[1].pos.x==K5T19_Plots(site)[2].x)
        else quiet() end
        return true
    elseif case=="autocannon" or case=="laser" or case=="no_weapon" or case=="old_weapon"
        or case=="reject_weapon" or case=="poor" then
        local q=squad(cpu,dug,-88,-64)
        config.autocannon=case~="laser" and case~="no_weapon"
        config.laser=case~="no_weapon"
        if case=="old_weapon" then q.weapon=laser end
        if case=="reject_weapon" then config.refuseWeapon=true end
        if case=="poor" then cpu.funds={80,50} end
        begin()
        step(440)
        assert(calls.ordered==0 and #calls.move==0 and calls.entrenched==0)
        if case=="autocannon" then assert(q.weapon==cannon and calls.upgraded==1)
        elseif case=="laser" then assert(q.weapon==laser and calls.upgraded==1)
        elseif case=="reject_weapon" then assert(not q.weapon and calls.upgraded==1)
        else assert(calls.upgraded==0) end
        return true
    elseif string.sub(case,1,3)=="bp_" then
        beast.bp=string.sub(case,4)
        begin()
        step(40)
        assert(calls.ordered==1)
        return true
    elseif case~="foreign_layout" then error("unknown case "..case) end
    if case=="hidden" or case=="stale" or case=="hq_lost" or case=="foreign_layout" or case=="stronghold"
       or case=="coop" or case=="ally" or case=="paired" or case=="extra_foe" then backup() end
    begin()
    step(340)
    quiet()
    return true
end
