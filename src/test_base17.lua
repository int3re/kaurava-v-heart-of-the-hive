-- Offline only. The profile and world live inside this Lua VM.
local loadfuncs={}
function Scar_AddLoad(f) loadfuncs[f]=true end
local function reload()
    assert(loadfuncs[K5Base17_OnLoad] and loadfuncs[K5HQ17_OnLoad])
    for f in pairs(loadfuncs) do f() end
end

local site,defend,mask,stamp,world,groups,human,bot,profile,scenario
local outpost=nil
local attempts,made,writes,readsProfile,serial,forbidden,changed,clock
local T="tyranids_race"
local G="guard_race"
local kinds={"tyranids_gaunt_hive","tyranids_warrior_hive","tyranids_xeno_hive","tyranids_carnifex_hive",
    "tyranids_relic_hive","tyranids_capillary_tower"}
local earlyStory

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
    if outpost then
        if outpost.sites then
            for i,id in ipairs(outpost.sites) do
                if index==id then return string.sub(mask,i,i)=="1" and 9 or 4 end
            end
        end
        if index==site and defend then return 9 end
        return 4
    end
    assert(index>=32 and index<=35)
    if scenario=="wrong_owner" and index==site then return 4 end
    return string.sub(mask,index-31,index-31)=="1" and 9 or 4
end
function World_GetNumStrategicPoints() return scenario=="bad_count" and 15 or (outpost and #outpost.flags or 12) end
function World_GetNumStrategicObjectives() return outpost and outpost.objectives or 3 end
function Player_GetStartPosition(p)
    local pos=p.slot.start
    return World_Pos(pos.x,pos.y,pos.z)
end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function World_OwnsEntity(e) return e.owner==nil end
function PlayerProfile_GetVar(k)
    if k~=(outpost and outpost.key or "K5Base17_V1") then forbidden=true error("foreign key") end
    readsProfile=readsProfile+1
    if scenario=="read_error" then error("profile unavailable") end
    return profile
end
function PlayerProfile_SetVar(k,v)
    if not over or not winner or k~=(outpost and outpost.key or "K5Base17_V1") then forbidden=true error("write before result") end
    if scenario=="write_error" then error("readonly") end
    writes=writes+1
    profile=v
    if scenario=="short_write" then profile=string.sub(v,1,65) end
end
function Entity_GetPlayerOwner(e) return {slot=assert(e.owner)} end
function Entity_GetGameID(e) return e.uid end
function Entity_GetPosition(e) return assert(e.pos) end
function Entity_IsBuilding(e) return e.building end
function Entity_GetBlueprintName(e) return e.name end
function Entity_GetHealth(e) return e.hp end
function Entity_GetHealthMax(e) return e.cap or 100 end
function Entity_SetHealth(e,value)
    if not defend or e.owner~=human or value<=0 or value>=1 or e.worn then
        forbidden=true error("invalid condition change")
    end
    e.hp=value*Entity_GetHealthMax(e)
    e.worn=true
end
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
    for i=13,#world do table.insert(g,world[i]) end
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
       (bp~=kinds[1] and bp~=kinds[2] and bp~=kinds[3] and bp~=kinds[4] and bp~=kinds[5] and bp~=kinds[6]) then
        forbidden=true
        error("illegal spawn")
    end
    if scenario=="blocked" then return false end
    if scenario=="place_error" then error("blocked") end
    local e=build(human,bp,pos.x,pos.z)
    if scenario=="higher_max" then e.hp,e.cap=250,250 end
    if scenario=="already_hurt" then e.hp=19 end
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
    if scenario=="wrong_guard" then x,z=-96,-96 end
    if scenario=="corner" then x,z=50,50 end
    local enemyX,enemyZ=-x,-z
    if outpost then
        x,z=outpost.home[1],outpost.home[2]
        enemyX,enemyZ=outpost.foe[1],outpost.foe[2]
        if defend and scenario=="new_corner" then x,z,enemyX,enemyZ=enemyX,enemyZ,x,z end
        if scenario=="invalid_start" then x=x+6 end
    end
    human=side(23,1,T,x,z,"tyranids_hq")
    bot=side(88,2,G,enemyX,enemyZ,"guard_hq")
    if G=="necron_race" then bot.entities[1].name="monolith" end
    players={human,bot}
    if defend or scenario=="reverse_slots" then players={bot,human} end
    local n=index-31
    if scenario=="wrong_map" then n=(n%4)+1 end
    local markers=outpost and outpost.flags or QA_FLAGS[n] or QA_FLAGS[1]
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
    if scenario=="busy" then human.entities[1].busy=true end
    if scenario=="multiple" then build(human,"tyranids_hq",-98,-102) end
    if scenario=="stock_tech" then human.entities[1].tier=2 end
    if scenario=="missing_wing" then build(bot,"guard_turret",-76,-96) end
    if index==35 then earlyStory=K5Base17_CityOutcome19() end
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
        assert(made[1].pos.x==-76.25 and made[1].name==kinds[4] and made[1].hp==5)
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
        assert(writes==1 and string.len(K5Base17_Decode(profile).plots[index-31])==70)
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
    elseif case=="stale_race" then
        local stale=K5Base17_Decode(profile)
        stale.race=2
        profile=assert(K5Base17_Encode(stale))
    elseif case=="bad_text" then profile="B1_1_9_0010___os.exit()__Z"
    elseif case=="truncated" then profile=string.sub(profile,1,-2)
    elseif case=="too_long" then profile=string.rep("1",255)
    elseif case=="wrong_type" then profile="B1_1_9_0010___9240160__Z"
    elseif case=="out_of_bounds" then profile="B1_1_9_0010___1999999__Z"
    elseif case=="duplicate_plot" then profile="B1_1_9_0010___12401601240160__Z"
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
        profile=assert(K5Base17_Encode(K5Base17_Decode(profile)))
        assert(profile~=old)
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


-- 0.19 defence state. No access to game profiles, file APIs or a running game.
function testBases19(case,index)
    writes,readsProfile,profile=0,0,""
    local m=bitmask(index)
    if case=="legacy" then
        profile="B1_927_9_0010___1240160__Z"
        start(true,index,m,"normal")
        assertRestored(1)
        assert(profile=="B1_927_9_0010___1240160__Z" and made[1].hp==100)
        win()
        local after=assert(K5Base17_Decode(profile))
        assert(string.sub(profile,1,3)=="B2_" and after.seq==928 and after.plots[3]=="1240160")
        return
    elseif case=="invalid_b2" then
        conquest(34,"0000",2)
        for k=1,string.len(profile) do
            local c=string.sub(profile,k,k)=="0" and "1" or "0"
            assert(not K5Base17_Decode(string.sub(profile,1,k-1)..c..string.sub(profile,k+1)))
            if k<string.len(profile) then assert(not K5Base17_Decode(string.sub(profile,1,k))) end
        end
        local function reject(body) assert(not K5Base17_Decode(body..K5Base17_Tail(body))) end
        reject("B2_0000_9_00100___0000000__")
        reject("B2_0001_9_00100___0000000zz000_")
        reject("B2_0001_9_00100___000000000zzz_")
        reject("B2_0001_9_00100___z000000_")
        reject("B2_0001_9_00100___0000z00_")
        reject("B2_0001_9_00100___000000_")
        reject("B2_0001_9_10003_0000000___")
        reject("B2_0001_9_00100___00000000000000000_")
        return
    elseif case=="codec" then
        local max=0
        for race=0,10 do
            for n=1,100 do
                local data={seq=9999998,race=race,mask="1111",city=math.mod(n,4),plots={},details={}}
                for slot=1,4 do
                    local d=K5Base17_Blank()
                    d.tier=math.mod(n+slot,3)
                    d.hq=n
                    d.level=math.mod(n+slot,7)
                    d.tech=string.rep("1",math.mod(n,26))..string.rep("0",25-math.mod(n,26))
                    data.plots[slot]=""
                    for i=1,10 do
                        data.plots[slot]=data.plots[slot]..string.format("%d%03d%03d",
                            1+math.mod(i+slot,6),i==1 and 64 or 200+i,i==10 and 410 or 85+i)
                        d.hp[i]=n
                    end
                    data.details[slot]=d
                end
                local value=assert(K5Base17_Encode(data))
                max=math.max(max,string.len(value))
                local r=assert(K5Base17_Decode(value))
                assert(r.race==race and r.seq==9999999 and r.mask=="1111" and r.city==data.city)
                for i=1,4 do
                    local d=r.details[i]
                    assert(r.plots[i]==data.plots[i] and d.hq==n and d.tech==data.details[i].tech)
                    assert(d.tier==data.details[i].tier and d.level==data.details[i].level)
                    for j=1,10 do assert(d.hp[j]==n) end
                end
                assert(not K5Base17_Encode(r))
            end
        end
        assert(max==254)
        return
    end

    local addons,grants,states={}, {}, {}
    local names=K5Base17_Research()
    assert(#names==25)
    STATEID_Idle,RS_Locked,RS_Available,RS_Researching,RS_Complete=1,2,3,4,5
    function Entity_ContainsAddOn(e,key)
        assert(key=="tyranids_hq_addon_1" or key=="tyranids_hq_addon_2")
        return (e.tier or 0)>=tonumber(string.sub(key,-1))
    end
    function Entity_ForceAddOn(e,key)
        if not defend or e.owner~=human or e~=human.entities[1] or e.busy or
           key~="tyranids_hq_addon_"..((e.tier or 0)+1) then forbidden=true error("unearned addon") end
        if case=="addon_error" then error("no addons") end
        table.insert(addons,key)
        e.tier=(e.tier or 0)+1
    end
    function Entity_GetActiveCommand(e) return e.busy and 7 or STATEID_Idle end
    function Player_GetResearchState(p,name)
        if p.slot~=human or not states[name] then forbidden=true error("unrelated technology") end
        return states[name]
    end
    function Player_GrantResearch(p,name)
        if not defend or p.slot~=human or states[name]~=RS_Available or grants[name] then
            forbidden=true error("unavailable technology")
        end
        grants[name]=true
        if case=="grant_error" then error("unsupported") end
        states[name]=RS_Complete
    end
    local function tech(i) return "tyranids_"..names[i] end
    for i=1,#names do states[tech(i)]=RS_Complete end
    if case=="partial_tech" then states[tech(2)]=RS_Researching states[tech(3)]=RS_Locked end
    start(false,index,"0000","normal")
    local hq=human.entities[1]
    hq.hp,hq.cap,hq.tier=7350,10000,2
    for i,pos in ipairs({{76,96},{96,76},{76,76},{76,56},{96,56},{56,76}}) do
        if case~="missing_wing" or i~=2 then
            local e=build(human,kinds[i],pos[1],pos[2])
            e.hp,e.cap=101*i,1000
        end
    end
    if case=="limit_late" then
        build(human,kinds[5],56,56)
        build(human,kinds[6],46,76)
    end
    if case=="film_error" then function K5Film_BaseCapture19() error("unknown stage") end
    elseif case=="film_wrong" then function K5Film_BaseCapture19() return 7 end
    else
        K5Front_Update19({{id=1,x=96,y=20,z=96,bp="tyranids_hq",slot=0,level=5}},World_GetGameTime())
    end
    win()
    assert(writes==1)
    local data=assert(K5Base17_Decode(profile))
    local d=data.details[index-31]
    assert(d.hq==74 and d.tier==2)
    assert(d.level==((case=="film_error" or case=="film_wrong") and 0 or 5))
    assert(string.len(data.plots[index-31])==(case=="missing_wing" and 35 or 42))
    for i=1,#names do states[tech(i)]=RS_Available end
    if case=="partial_tech" then
        states[tech(1)]=RS_Complete
        states[tech(4)]=RS_Locked
        states[tech(5)]=RS_Researching
    end
    if case=="no_tech_api" then Player_GrantResearch=nil end
    if case=="no_hp_api" then Entity_SetHealth=nil end
    if case=="film_error" then function K5Film_BaseRestore19() error("unavailable") end end
    start(true,index,m,case)
    if case=="busy" or case=="multiple" or case=="missing_wing" or case=="addon_error" then
        assert(#addons==0)
        assertRestored(case=="missing_wing" and 2 or 4)
        return
    elseif case=="short_write" then
        local before=profile
        -- Simulated limit must fit the old record and truncate its replacement.
        assert(string.len(before)<=65)
        build(human,kinds[1],-116,-96)
        win()
        assert(writes==3 and before==profile)
        return
    elseif case=="prebuilt" or case=="occupied" or case=="blocked" then
        local survivors=#made
        assert(survivors<6)
        win()
        assert(string.len(K5Base17_Decode(profile).plots[index-31])==42)
        start(true,index,m,"normal")
        assertRestored(6)
        return
    end
    assertRestored(6)
    assert(#addons==(case=="stock_tech" and 0 or 2))
    if case~="film_error" then
        assert(K5Front19.old==d.level and K5Front19.hqID==human.entities[1].uid)
    end
    assert(human.entities[1].hp==(case=="no_hp_api" and 100 or 74))
    for _,e in ipairs(made) do
        for i,k in ipairs(kinds) do
            if e.name==k then
                local expected=math.floor(10.1*i+.5)
                if case=="no_hp_api" then expected=100
                elseif case=="higher_max" then expected=expected*2.5
                elseif case=="already_hurt" then expected=19 end
                assert(math.abs(e.hp-expected)<.01)
            end
        end
    end
    if case=="partial_tech" then
        for i=1,5 do assert(not grants[tech(i)]) end
        states[tech(4)]=RS_Available
    end
    reload()
    for i=1,12 do step() end
    assertRestored(6)
    for i=1,#names do
        local expected=case~="no_tech_api" and (case~="partial_tech" or i==4 or i>5)
        assert((grants[tech(i)]==true)==expected,tech(i))
    end
    assert(not forbidden and not groups.eg_k5base17_plot1)
    if case=="grant_error" or case=="no_tech_api" then
        win()
        assert(K5Base17_Decode(profile).details[index-31].tech==string.rep("1",25))
    end
end


-- Full Port -> confirmed result -> new VM -> Masts flow. Only the short
-- profile value crosses the VM boundary. Reverse player order separately
-- from map orientation: the city set pieces require the south-west HQ.
function testBase19Front(mode,order,raw)
    local city=not raw
    profile,writes,readsProfile=raw or "",0,0
    local expected=({through=1,destroyed=2,blocked=3,early=0})[mode]
    start(false,city and 34 or 35,city and "0000" or "0010",order)
    local tick,seated,caption=nil,false,nil
    human.units={{bp="tyranids_squad_hive_tyrant_hg_dxp3",x=0,z=0}}
    SCMD_Move,STANCE_StandGround,STANCE_CeaseFire=3,4,5
    function Rule_AddInterval(fn,delay)
        assert(not tick and delay==1 and fn==(city and K5Port_Step or K5Masts_Step))
        tick=fn
    end
    function Rule_Remove(fn) assert(fn==tick) tick=nil end
    function Player_GetSquads(p) return p.slot.units or {} end
    function Squad_Create(bp,p,at,size)
        assert(p.slot==bot)
        return {bp=bp,x=at.x,z=at.z,size=size}
    end
    function Squad_Spawn(sq,at) sq.spawned=true end
    function Player_CanSeeSquad() return true end
    function Squad_GetPosition(sq) return sq end
    function Squad_GetBlueprintName(sq) return sq.bp end
    SGroup_Create=EGroup_Create
    SGroup_Exists=EGroup_Exists
    function SGroup_FromName(n) return assert(groups[n]) end
    EGroup_FromName=SGroup_FromName
    function SGroup_Add(g,sq) assert(sq.spawned) g[1]=sq end
    function SGroup_GetPosition(g) return g[1] end
    function SGroup_CountSpawned(g) return #g end
    function SGroup_GetSpawnedSquadAt(g,i) return g[i] end
    function SGroup_SetAvgHealth(key,amt) groups[key].health=amt end
    function SGroup_CountDeSpawned() return seated and 1 or 0 end
    function SGroup_DeSpawn(key) groups[key][1]=nil end
    function Cmd_EnterTransport() seated=mode~="blocked" end
    function Cmd_EmptyTransport() assert(seated) seated=false end
    function Cmd_AttackMovePos() end
    function Command_SquadPos(p,g,c,d)
        assert(c==SCMD_Move and p.slot==bot and #g==1)
        g[1].x,g[1].z=d.x,d.z
    end
    function W40k_ShowSystemMessage(id) caption=id end
    function W40k_HideSystemMessage() caption=nil end
    function Cpu_LockSGroup() end
    function Cpu_UnlockSGroup() end
    function Cpu_LockEGroup() end
    function Cmd_SetStance() end
    function Ping_Position() end
    function Objective_Add() end
    function Objective_SubAdd() end
    function Entity_CreateBuildingPositionForce(p,n,bp,pos)
        if city or p.slot~=bot or bp~="k5_guard_relay" then forbidden=true error("unexpected relay") end
        groups[n][1]=build(bot,bp,pos.x,pos.z)
        return true
    end
    K5Port_Init()
    K5Masts_Init()
    if order=="wrong_guard" then
        assert(not tick and writes==0)
        return ""
    end
    assert(tick)
    if city then
        for t=1,(mode=="early" and 8 or 120) do
            if tick then tick() end
            if t==28 and mode=="destroyed" then K5Port.column.sg[1]=nil end
        end
        assert(K5Port.scheduled and K5Front_CityOutcome19()==expected)
        assert(writes==0)
        win()
        assert(writes==1 and K5Base17_Decode(profile).city==expected)
        return profile
    end
    assert(earlyStory==expected)
    for t=1,4 do tick() end
    local mast=K5Masts
    assert(not mast.done and mast.fallen and mast.convoy==expected and mast.live==2)
    assert(caption=="$"..(expected==0 and 18145320 or 18145336+expected))
    assert((groups.sg_k5_survivors~=nil)==(expected<2))
    local car=groups.sg_k5_returning_chimera
    assert((car~=nil)==(expected==1))
    if car then
        assert(car.health==.60 and car[1].bp=="guard_squad_chimera" and car[1].x==-49 and car[1].z==-57)
    end
    reload()
    tick()
    assert(groups.sg_k5_returning_chimera==car and not mast.done and writes==0)
    step() step() -- Let both HQ polls settle after a combat save is loaded.
    win()
    local after=assert(K5Base17_Decode(profile))
    assert(after.mask=="0011" and after.city==expected and writes==1)
    start(true,34,"0011","normal")
    win()
    assert(K5Base17_Decode(profile).city==expected)
    start(true,34,"0011","normal")
    lose()
    assert(K5Base17_Decode(profile).city==0 and K5Base17_Decode(profile).mask=="0001")
    return profile
end


-- Two independent VMs exchange only the compact profile string. All fixture
-- coordinates are independently read from the local .sgb entity records.
function testOutpostMobile19(map,case,saved,before,after)
    map.sites={17,19,20,21}
    outpost=map
    G="necron_race"
    if case=="guard" then G="guard_race" end
    writes,readsProfile,profile=0,0,saved or ""
    local defending=case=="defence" or case=="loss"
    start(defending,map.site,before,"normal")
    assert(K5Base17 and K5Base17.ready and K5Base17.bank==3)
    assertRestored(defending and 1 or 0)
    if not defending then build(human,kinds[1],map.x,map.z).hp=69 end
    if G=="necron_race" then
        bot.entities[1].moving=true
        step()
        build(bot,"necron_generator",map.foe[1]+4,map.foe[2])
        table.remove(bot.entities,1)
        step()
        assert(not winner and not over and writes==0)
    end
    if case=="loss" then lose() else win() end
    local plan=assert(K5Base17_Decode(profile))
    assert(writes==1 and plan.mask==after)
    for i=1,4 do
        assert((#plan.plots[i]>0)==(string.sub(after,i,i)=="1"))
    end
    return profile
end

function testOutpost19(map,case,saved)
    outpost=map
    writes,readsProfile,profile=0,0,saved or ""
    local i=map.site
    local expected=string.rep("0",map.slot-1).."1"..string.rep("0",4-map.slot)
    if not saved then
        start(false,i,"0000","normal")
        assert(K5Base17 and K5Base17.ready and K5Base17.bank==map.bank,"opening")
        assertRestored(0)
        build(human,kinds[1],map.x,map.z).hp=69
        build(human,kinds[2],map.flags[1][1],map.flags[1][2])
        win()
        local plan=assert(K5Base17_Decode(profile))
        assert(writes==1 and plan.mask==expected and plan.city==0)
        assert(#plan.plots[map.slot]==7 and plan.details[map.slot].hp[1]==69,"plot capture")
        return profile
    end
    start(true,i,expected,case)
    if case=="one_flag" or case=="invalid_start" then
        assertRestored(0)
        assert(readsProfile==0 and attempts==0)
        win()
        assert(writes==0)
    elseif case=="blocked" then
        assertRestored(0)
        assert(attempts==1)
        win()
        assert(writes==1 and #K5Base17_Decode(profile).plots[map.slot]==7)
    else
        assertRestored(1)
        local e=made[1]
        local x,z=map.x,map.z
        if case=="new_corner" then x,z=map.newX,map.newZ end
        assert(e.name==kinds[1] and math.abs(e.hp-69)<.001 and math.abs(e.pos.x-x)<.13 and math.abs(e.pos.z-z)<.13)
        if case=="loss" then
            lose()
            local plan=assert(K5Base17_Decode(profile))
            assert(writes==1 and plan.mask=="0000" and plan.plots[map.slot]=="")
        else
            reload()
            step() step() -- Two scheduled HQ checks deliberately wait for the save.
            assertRestored(1)
            win()
            assert(writes==1)
        end
    end
    return true
end
