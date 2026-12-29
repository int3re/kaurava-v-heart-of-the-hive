-- Exercise the mission code, including its own radio queues. Only the game
-- and the global battle harness are doubled here.
local site,owned,mode,dead,slot,wind,arm,step
local callbacks,loaders,rules={},{},{}
local displayed,spoken,fault,tick,delay,ordered=nil,nil,nil,0,nil,0
local swarm={race="tyranids_race",x=96,z=96,cpu=false}
local guard={race="guard_race",x=-96,z=-96,cpu=true}
sceneSamples={}
sceneCues={}
K5Brood={active=false}
function import() end
function print(text)
    if string.find(text,"K5Scenes19 skipped") then fault=text end
end
function Scar_AddInit(fn) callbacks[fn]=true end
function Scar_AddLoad(fn) loaders[fn]=true end
function Rule_Exists(fn) return rules[fn]~=nil end
function Rule_Remove(fn) rules[fn]=nil end
function Rule_AddInterval(fn,dt)
    if rules[fn] or (fn==K5S19_Tick and dt~=.5) then fault="bad timer" end
    rules[fn]=dt
end
function World_GetPlayerAt(i) if i==slot then return swarm end return guard end
function World_GetPlayerCount() return 2 end
function Cpu_IsCpuPlayer(p) return p.cpu end
function Player_IsAlive(p) return dead~=p end
function Player_IsAllied(a,b) return mode=="allied" end
function Player_GetRaceName(p) return p.race end
function Player_GetStartPosition(p) return {x=p.x,y=20,z=p.z} end
function MetaMap_IsCoop() return mode=="coop" end
function MetaMap_GetAttackerRaceName() return mode=="defend" and guard.race or swarm.race end
function MetaMap_GetPlayerRaceName() return mode=="observer" and guard.race or swarm.race end
function MetaMap_GetDefenderRaceName() return mode=="other" and "ork_race" or guard.race end
function MetaMap_GetPlayerRaceIndex() return 9 end
function MetaMap_GetAttackerRaceIndex() return mode=="wrong_attacker" and 3 or 9 end
function MetaMap_GetDefenderRaceIndex() return 1 end
function MetaMap_GetDefendingTerritoryIndex() return site end
function MetaMap_IsTerritoryStronghold(i) return i==31 or mode=="stronghold" end
function MetaMap_GetTerritoryOwnerRaceIndex(i)
    if i==31 and mode=="lost_hive" then return 1 end
    if i==31 or owned==i or (mode=="already_owned" and i==site) then return 9 end
    if mode=="bad_owner" then return end
    return 1
end
function K5HQ17_Ordinary(i) return i>=32 and i<=35 end
function World_IsGameOver() return mode=="game_over" end
function W40k_IsLetterboxed() return mode=="boxed" and tick<=7 end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function World_FXEvent(name,pos)
    if mode=="broken_fx" then error("no graphics") end
    if not string.find(name,"^data:Art/Events/k5/scene19_") then fault="unexpected FX" end
    table.insert(sceneSamples,{name=string.match(name,"scene19_(%w+)$"),x=pos.x,y=pos.y,z=pos.z,t=tick})
end
function W40k_ShowSystemMessage(id)
    if displayed then fault="overlapping message" end
    displayed=id
    if string.find(id,"^%$181481") then
        if W40k_IsLetterboxed() then fault="interrupting cutscene" end
        if spoken and tick-spoken<12 then fault="early message" end
        delay=tick
        table.insert(sceneCues,id)
    end
end
function W40k_HideSystemMessage(id)
    if displayed~=id then fault="foreign message" end
    displayed=nil
end
function Sound_Play(name)
    if not name or string.find(name,"scene19") then fault="unsupplied audio" end
    spoken=tick
end
function Player_GetSquads(p)
    if p==swarm then return {{x=0,z=site==33 and wind*96 or 0}} end
    return {}
end
function SGroup_CountSpawned(g) return table.getn(g) end
function EGroup_CountSpawned(g) return g.size end
function SGroup_GetSpawnedSquadAt(g,i) return g[i] end
function Squad_GetBlueprintName(g) return "tyranids_squad_hormagaunt" end
function Squad_GetPosition(g) return g end
function Squad_Create(bp,pl,pos,n) ordered=ordered+1 end
function Cmd_EmptyTransport() ordered=ordered+1 end
function Ping_Position() end
function Objective_SetState() end

local function prepare()
    if site==32 or site==33 then
        K5D_Start()
        local r=K5Delta
        r.t=32
        if site==32 then
            r.hold=19
        else
            r.used[K5D_Nursery(-wind)]=true
            r.sign=wind
            r.switch=100
        end
    elseif site==34 then
        K5Port_Start()
        local r=K5Port
        r.phase=4 r.clock=42
        r.evac={stage="aboard",party={sg={}},car={name="column",sg={}}}
    else
        K5Masts_Start()
        local r=K5Masts
        r.t=42 r.live=2
        local d=mode=="offset1" and 2 or mode=="offset2" and -2 or 0
        r.posts={{n=1,x=-78+d,z=-6+d,live=true,eg={size=1}},
                 {n=2,x=-6+d,z=-52+d,live=true,eg={size=1}}}
        if mode=="network" then r.noNetwork=true r.live=0 end
    end
    K5S19_Init()
    K5S19_Init()
    assert(rules[K5S19_Tick]==.5)
end

local function pulse()
    if rules[K5S19_Tick] then K5S19_Tick() end
    for key,value in pairs(K5Scenes19) do
        assert(string.match(key,"^%a%w*$") and (type(value)=="boolean" or type(value)=="number" or type(value)=="string"))
    end
    assert(not fault,fault)
end

local function complete()
    if site==32 or site==33 then
        K5D_Update()
        assert(K5Delta.complete and ordered==(site==32 and 2 or 1))
    elseif site==34 then
        local r=K5Port
        K5Evac_End(r.evac,({"through","destroyed","cut off"})[arm])
        assert(K5Front_CityOutcome19()==arm)
        if mode=="release" then K5Port_Release() end
    else
        local r=K5Masts
        if arm~=0 then
            r.posts[3-arm].eg.size=0
            K5Masts_Fire({})
            assert(r.live==1)
            pulse()
            assert(table.getn(sceneSamples)==0 and K5Scenes19.last==arm)
        end
        r.posts[1].eg.size=0
        r.posts[2].eg.size=0
        K5Masts_Fire({})
        K5Masts_Radio()
        assert(r.live==0)
    end
    step=ordered
end

local function advance()
    if site==32 or site==33 then
        if not K5Delta.done then K5D_Update() end
    elseif site==34 then
        local r=K5Port
        if r.finished then return end
        r.clock=r.clock+1
        if r.caption and r.clock>=r.hideAt then K5Port_Clear() end
        if r.lastCall and r.clock>=r.lastCall then
            r.phase=5 r.lastCall=nil
            K5Port_Signal("$18145314",-80,-60)
        end
    else
        local r=K5Masts
        r.t=r.t+1
        if mode=="late_call" and delay and tick-delay==2 then K5Masts_Cue(9) end
        K5Masts_Radio()
    end
end

local function reload()
    local saved={}
    for k,v in pairs(K5Scenes19) do saved[k]=v end
    K5Scenes19=saved
    rules[K5S19_Tick]=nil
    K5S19_Load()
    K5S19_Load()
end

function testScenes19(test,id,other,branch,idx,expected)
    mode,site,owned,arm,slot=test,id,other,branch,idx
    wind=branch
    assert(callbacks[K5S19_Init] and loaders[K5S19_Load])
    if expected<0 then
        if mode=="old_save" then K5S19_Load()
        else
            if mode=="paired" then K5Brood.active=true end
            if mode=="missing" then MetaMap_GetDefendingTerritoryIndex=nil end
            K5S19_Init()
        end
        assert(not rules[K5S19_Tick])
        return true
    end
    if mode=="disabled" then K5FilmNoFX=true end
    if mode=="no_fx" then World_FXEvent=nil end
    if mode=="invalid_start" then guard.x=96 end
    prepare()
    pulse()
    assert(not K5Scenes19.line and not displayed and table.getn(sceneSamples)==0)
    if mode=="before" then reload() end
    if expected==100 then
        if mode=="dead" then dead=guard end
        if mode=="mismatch" then site=34 reload() end
        if mode=="guard_changed" then guard.race="ork_race" end
        if mode=="coop_late" then mode="coop" end
        if mode=="no_evac" then K5Port.evac=nil K5Port_Release() end
        if mode=="not_complete" then K5Delta.done=true end
        if mode=="masts_stopped" then K5Masts.done=true end
        pulse()
        assert(K5Scenes19.done and not rules[K5S19_Tick])
        assert(table.getn(sceneSamples)==0 and table.getn(sceneCues)==0)
        return true
    end
    complete()
    for i=1,130 do
        tick=i
        if math.mod(i,2)==0 then advance() end
        if i==3 and mode=="mid" then reload() end
        if mode=="caption" and delay and tick==delay+1 then reload() end
        if mode=="stuck" and i==2 then K5Delta.queue={4} K5Delta.done=true end
        pulse()
        assert(ordered==step)
    end
    assert(K5Scenes19.done and not rules[K5S19_Tick] and not fault,fault)
    reload()
    K5S19_Init()
    assert(not rules[K5S19_Tick] and K5Scenes19.line==expected)
    if mode=="stuck" then
        assert(table.getn(sceneCues)==0)
    else
        assert(not displayed and table.getn(sceneCues)==1 and sceneCues[1]=="$"..(18148100+expected))
    end
    local expectedCount=site==32 and 11 or site==33 and 9 or site==34 and ({7,5,4})[arm] or arm==0 and 12 or 6
    if mode=="disabled" or mode=="no_fx" or mode=="broken_fx" or mode=="boxed" then expectedCount=0 end
    assert(table.getn(sceneSamples)==expectedCount,table.getn(sceneSamples))
    for _,sample in ipairs(sceneSamples) do
        assert(sample.t<=7)
        if site==33 then assert(sample.z*wind>80) end
        if site==35 and arm==1 then assert(sample.x < -50) end
        if site==35 and arm==2 then assert(sample.z < -30) end
    end
    return true
end
