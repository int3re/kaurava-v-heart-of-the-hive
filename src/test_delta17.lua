-- Lua 5.1. Load before the complete K5Brood.scar in a fresh VM per case.
-- Only DE API calls are doubles. The ownership, mission and reload rules run together.
local tyr,ig="tyranids_race","guard_race"
local h={race=tyr,id=4,alive=true}
local g={race=tyr,id=91,alive=true}
local cpu={race=ig,id=46,alive=true,cpu=true}
local players={h,cpu,g}
local coop,defender,allied,target=true,ig,true,32
local badAlly
local active,groups,army,done,events={},{},{},{},{}
local message,fail,objectives,subs=nil,nil,0,0
local function handle(p) return {value=p} end
local function get(p) return p.value or p end
local function mark(flag)
    if not flag then fail="unexpected callback" end
end
local function add(p,bp,x,z)
    local unit={owner=p,bp=bp,x=x,z=z}
    table.insert(army,unit)
    return unit
end
function import() end
function print(s)
    if string.find(s,"K5Delta stopped") or string.find(s,"K5Delta skipped") or
       string.find(s,"failed") then fail=s end
end
function Scar_AddInit() end
function Scar_AddLoad() end
function MetaMap_IsCoop() return coop end
function MetaMap_GetAttackerRaceName() return tyr end
function MetaMap_GetPlayerRaceName() return tyr end
function MetaMap_GetDefenderRaceName() return defender end
function MetaMap_GetDefendingTerritoryIndex() return target end
function World_GetPlayerCount() return #players end
function World_GetPlayerAt(i) return handle(assert(players[i+1])) end
function Player_GetID(p) return get(p).id end
function Player_GetRaceName(p) return get(p).race end
function Cpu_IsCpuPlayer(p) return get(p).cpu or false end
function Player_IsAllied(p,q)
    p,q=get(p),get(q)
    if p==cpu or q==cpu then return p==badAlly or q==badAlly end
    return allied
end
function Player_IsAlive(p) return get(p).alive end
function Player_GetStartPosition(p)
    local v=get(p)==cpu and -96 or 96
    return {x=v,y=20,z=v}
end
function Player_GetSquads(p)
    local group={}
    for _,u in ipairs(army) do
        if u.owner==get(p) then table.insert(group,u) end
    end
    return group
end
function SGroup_CountSpawned(group) return #get(group) end
function SGroup_GetSpawnedSquadAt(group,i) return handle(assert(get(group)[i])) end
function Squad_GetBlueprintName(u) return get(u).bp end
function Squad_IsAttached() return false end
function Squad_GetPlayerOwner(u) return handle(get(u).owner) end
function Squad_SetPlayerOwner(u,p)
    assert(get(u).owner==h and get(p)==g)
    get(u).owner=g
end
function Squad_GetPosition(u) return get(u) end
function Squad_Create(bp,p,pos,n)
    mark((get(p)==cpu and bp=="guard_squad_guardsmen" and n==4)
        or (get(p)==h and ((bp=="k5_tyranids_squad_hormagaunt" and n==4)
        or (bp=="k5_tyranids_squad_gargoyle" and n==3))))
    return handle(add(get(p),bp,pos.x,pos.z))
end
function Squad_Spawn(u) get(u).spawned=true end
function SGroup_Exists(key) return groups[key]~=nil end
function SGroup_CreateIfNotFound(key)
    groups[key]=groups[key] or {}
    return handle(groups[key])
end
function SGroup_Create(key)
    mark(not groups[key])
    return SGroup_CreateIfNotFound(key)
end
function SGroup_FromName(key) return handle(assert(groups[key])) end
function SGroup_ContainsSquad(group,u)
    for _,s in ipairs(get(group)) do if s==get(u) then return true end end
    return false
end
function SGroup_Add(group,u) table.insert(get(group),get(u)) end
function Cmd_AttackMovePos(key,pos) mark(groups[key] and pos.x and pos.z) end
function Rule_AddInterval(fn,delay)
    assert(not active[fn] and delay==1)
    active[fn]=true
end
function Rule_Remove(fn) assert(active[fn]) active[fn]=nil end
function Objective_Add(t,e) mark(e==false) objectives=objectives+1 end
function Objective_SubAdd(t,id) mark(id==K5Delta.objective) subs=subs+1 end
OS_Complete=1
function Objective_SetState(id,state)
    mark(state==1 and not done[id])
    done[id]=true
end
function W40k_ShowSystemMessage(msg) mark(not message) message=msg end
function W40k_HideSystemMessage(msg) mark(message==msg) message=nil end
function Ping_Position() end
function Sound_Play(key) mark(not events[key]) events[key]=true end
local function step(n)
    for i=1,n do
        if active[K5Brood_Tick] then K5Brood_Tick() end
        if active[K5D_Step] then K5D_Step() end
        assert(not fail,fail)
    end
end
local function restore(s)
    s.swarm,s.guard=nil,nil
    assert(s.guest==nil)
    K5R_OnLoad()
    assert(get(s.swarm)==h and get(s.guard)==cpu and not fail,fail)
end
function verifyDelta17(case)
    local s=K5Delta
    assert(s.pool==32 and s.fields==33 and type(K5Brood_Players)=="function")
    if case=="fields" or case=="reverse" or case=="together" or case=="guest_only" or case=="offset" then target=33 end
    local block=true
    if case=="missing" then K5Brood_Players=nil
    elseif case=="no_host" then K5Brood_Players=function() return nil,handle(g) end
    elseif case=="no_guest" then K5Brood_Players=function() return handle(h),nil end
    elseif case=="unpaired" then g.cpu=true
    elseif case=="unconfirmed" then groups.sg_k5_brood_assigned={}
    elseif case=="third" then players[4]={race=tyr,id=80,alive=true}
    elseif case=="allied" then badAlly=g
    elseif case=="host_ally" then badAlly=h
    elseif case=="defender" then defender="tau_race"
    elseif case=="wrong" then target=34
    elseif case=="disagree" then allied=false
    elseif case=="ambiguous" then coop=false
    else block=false end
    if case=="solo" then coop=false g.cpu=true end
    if case=="offset" then players={cpu,h,g} end
    local a=add(h,"tyranids_squad_termagant",70,70)
    local b=add(h,"tyranids_squad_warrior",70,70)
    local worker=add(g,"tyranids_squad_woth",0,0)
    K5Brood_Init()
    if case=="solo" then K5Brood_Players=function() error("unexpected co-op lookup") end end
    K5D_Init()
    K5D_Init()
    assert(not fail,fail)
    if block then
        assert(not active[K5D_Step] and not s.started and not s.swarm and objectives==0,case)
        return true
    end
    if case=="solo" then
        assert(active[K5D_Step] and not active[K5Brood_Tick] and not s.paired)
        add(g,"tyranids_squad_hormagaunt",0,0)
        step(6)
        assert(s.hold==0 and not s.complete)
        a.x,a.z=0,0
        step(10)
        restore(s)
        step(10)
        assert(s.complete and s.hold==20 and done[18145380])
        assert(groups.sg_k5_west_pipe[1].owner==h and groups.sg_k5_east_pipe[1].owner==h)
        return true
    end
    assert(active[K5D_Step] and s.started and s.paired)
    assert(s.swarmSlot==(case=="offset" and 1 or 0) and s.guardSlot==(case=="offset" and 0 or 1))
    assert(get(s.swarm)==h and get(s.guard)==cpu and s.guest==nil)
    if target==33 then worker.z=96 end
    step(6)
    assert(a.owner==g and b.owner==h and s.hold==0 and not s.used.near)
    assert(objectives==1 and subs==2 and message)
    if case=="pool" then
        a.x,a.z=16,0
        step(7)
        assert(s.hold==7 and groups.sg_k5_pumps)
        b.x,b.z=0,0
        step(3)
        assert(s.hold==10 and done[18145383])
        local enemy=add(cpu,"guard_squad_guardsmen",0,14)
        step(4)
        assert(s.paused and s.hold==10)
        enemy.z=15
        a.x=17
        step(5)
        assert(s.hold==15)
        restore(s)
        b.x=19
        step(2)
        assert(s.hold==15 and s.paused)
        a.x=0
        step(5)
        assert(s.hold==20 and s.complete)
    elseif target==33 then
        local sign=case=="reverse" and -1 or 1
        a.x,a.z=0,sign*96
        if case=="reverse" then
            step(42)
            assert(s.sign==1 and not s.used.far)
        end
        if case=="together" then b.x,b.z=0,sign*96 end
        step(1)
        assert(s.used[K5D_Nursery(sign)] and not s.complete)
        restore(s)
        step(4)
        assert(s.sign==sign and not s.complete)
        local last=case=="guest_only" and a or b
        last.x,last.z=0,-96*sign
        step(1)
        assert(not s.complete)
        step(1)
        assert(s.complete and s.used.far and s.used.near)
    else
        a.x,a.z=0,0
        step(19)
        assert(s.hold==19)
        if case=="drop" then g.alive=false
        elseif case=="identity" then g.id=902
        elseif case=="switch" then coop=false
        elseif case=="deactivate" then K5Brood.active=false
        elseif case=="disconnect" then K5Brood_Players=nil
        elseif case=="truce" then badAlly=g
        elseif case=="host_truce" then badAlly=h
        elseif case=="orphan" then K5Brood_Players=function() return nil,handle(g) end
        elseif case=="absent" then K5Brood_Players=function() return handle(h),nil end
        elseif case=="guard_dead" then cpu.alive=false
        else error(case) end
        -- Test before the ownership timer has noticed the interruption.
        K5D_Step()
        assert(s.done and not s.complete and s.hold==19 and not active[K5D_Step] and not message)
        assert(not groups.sg_k5_west_pipe and not groups.sg_k5_east_pipe and not fail,fail)
        return true
    end
    step(90)
    local first=assert(groups[target==32 and "sg_k5_west_pipe" or "sg_k5_glass_1"])
    local second=assert(groups[target==32 and "sg_k5_east_pipe" or "sg_k5_glass_2"])
    assert(#first==1 and #second==1 and first[1].owner~=second[1].owner)
    assert(first[1].spawned and second[1].spawned)
    assert(s.done and not message and not active[K5D_Step] and active[K5Brood_Tick])
    assert(done[s.objective] and done[s.objective+3] and done[s.objective+4])
    assert(objectives==1 and subs==2 and #army==(target==32 and 7 or 5))
    return true
end
