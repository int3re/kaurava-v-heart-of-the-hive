-- Lua 5.1 fixture, offline only. Each case must use a fresh VM.
-- Load this first, then the combined K5Brood rule and call contacts17(map,case).
local sim
local function verify(ok,msg)
    if not ok then
        sim.fail=sim.fail or msg
        error(sim.fail)
    end
end
local function clean() assert(not sim.fail,sim.fail) end
function import() end
function print(msg)
    if string.find(msg,"stopped") or string.find(msg,"failed") then
        sim.fail=sim.fail or msg
    end
end
function Scar_AddInit() end
local load
function Scar_AddLoad(fn) load=fn end
function Rule_AddInterval(fn,delay)
    verify(not sim.ticks[fn] and delay==1,"unexpected timer")
    sim.ticks[fn]=true
end
function Rule_Remove(fn)
    verify(sim.ticks[fn],"duplicate timer removal")
    sim.ticks[fn]=nil
end
function MetaMap_IsCoop() return sim.paired end
function MetaMap_GetAttackerRaceName() return "tyranids_race" end
function MetaMap_GetDefenderRaceName() return "guard_race" end
function MetaMap_GetPlayerRaceName() return "tyranids_race" end
function MetaMap_GetDefendingTerritoryIndex() return sim.map end
function MetaMap_GetTerritoryOwnerRaceIndex(i)
    verify(i==34,"evacuation origin")
    return 10
end
function MetaMap_GetAttackerRaceIndex() return 10 end

-- Player handles are deliberately distinct even for repeat lookups.
function World_GetPlayerCount() return #sim.players end
function World_GetPlayerAt(i) return {p=assert(sim.players[i+1])} end
function Cpu_IsCpuPlayer(p) return p.p.cpu or false end
function Player_GetRaceName(p) return p.p.race end
function Player_GetID(p) return p.p.id end
function Player_GetStartPosition(p) return {x=p.p.x,y=20,z=p.p.z} end
function Player_IsAlive(p) return not p.p.dead end
R_ALLY,R_NEUTRAL,R_ENEMY=1,2,3
function Player_GetTeam(p) return p.p.team end
function Player_GetRelationship(a,b)
    if a.p.team==b.p.team then return R_ALLY end
    return R_ENEMY
end
function Player_IsAllied(a,b)
    if sim.guardFriend and ((a.p==sim.guard and b.p==sim.guest) or
        (b.p==sim.guard and a.p==sim.guest)) then return true end
    return a.p.team==b.p.team
end
function Player_GetSquads(p)
    local result={}
    for _,u in ipairs(sim.army) do
        if u.owner==p.p then table.insert(result,u) end
    end
    return result
end
function Squad_GetBlueprintName(u) return u.bp end
function Player_CanSeeSquad(p,u,shared)
    verify(p.p==sim.guard and shared,"spotter authority")
    return not u.hidden
end
function Squad_GetPosition(u) assert(not u.hidden) return {x=u.x,y=20,z=u.z} end
function Squad_GetPlayerOwner(u) return {p=u.owner} end
function Squad_IsAttached() return false end
function Squad_SetPlayerOwner(u,p)
    verify(u.owner==sim.host and p.p==sim.guest and u==sim.mobile,"unwanted transfer")
    sim.moves=sim.moves+1
    u.owner=p.p
end
function Squad_Create(bp,p,at,count)
    verify(p.p==sim.guard and count>0,"unexpected deployment")
    sim.created=sim.created+1
    return {owner=p.p,x=at.x,z=at.z,bp=bp}
end
function Squad_Spawn() end
function SGroup_Create(name)
    verify(not sim.sg[name],"duplicate squad group")
    sim.sg[name]={name=name}
    return sim.sg[name]
end
function SGroup_Exists(name) return sim.sg[name]~=nil end
function SGroup_FromName(name) return assert(sim.sg[name]) end
function SGroup_CreateIfNotFound(name) return sim.sg[name] or SGroup_Create(name) end
function SGroup_ContainsSquad(g,s)
    for _,sq in ipairs(g) do if sq==s then return true end end
    return false
end
function SGroup_Add(g,s) table.insert(g,s) end
function SGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return assert(g[i]) end
function SGroup_GetPosition(g) return assert(g[1]) end
function SGroup_SetAvgHealth() end
function SGroup_CountDeSpawned() return sim.seated and 1 or 0 end
function SGroup_DeSpawn(k) sim.sg[k][1]=nil end
function EGroup_Create(k) sim.eg[k]={name=k} return sim.eg[k] end
function EGroup_Exists(k) return sim.eg[k]~=nil end
function EGroup_FromName(k) return assert(sim.eg[k]) end
function EGroup_CountSpawned(g) return #g end
function Entity_CreateBuildingPositionForce(p,name,bp,at)
    verify(p.p==sim.guard and bp=="k5_guard_relay","relay ownership")
    local g=EGroup_FromName(name)
    verify(#g==0,"duplicate relay")
    g[1]={x=at.x,z=at.z}
end
function Cpu_LockSGroup(p,g)
    verify(p.p==sim.guard and not g.locked,"duplicate lock")
    g.locked=true
end
function Cpu_UnlockSGroup(p,g)
    verify(p.p==sim.guard,"non-Guard unlock")
    g.locked=nil
end
Cpu_LockEGroup=Cpu_LockSGroup
Cpu_UnlockEGroup=Cpu_UnlockSGroup
OS_Complete,SCMD_Move,STANCE_StandGround,STANCE_CeaseFire=1,2,3,4
function Cmd_AttackMovePos(name,at)
    verify(sim.sg[name][1].owner==sim.guard,"non-Guard command")
end
function Command_SquadPos(p,g,c,d)
    verify(p.p==sim.guard and g[1].owner==sim.guard and c==SCMD_Move,"wrong move")
    g[1].x=d.x
    g[1].z=d.z
end
function Cmd_EnterTransport(a,b)
    verify(a=="sg_k5_medical" and b=="sg_k5_column" and not sim.seated,"evacuation")
    sim.seated=true
end
function Cmd_EmptyTransport(a,d)
    verify(sim.seated and a=="sg_k5_column","missing evacuees")
    sim.seated=false
end
function Cmd_SetStance(name,stance) SGroup_FromName(name).stance=stance end
function Cmd_StopSquads(k)
    verify(k=="sg_k5_battery","unexpected cease fire")
    sim.stops=sim.stops+1
end
function Cmd_AttackGroundPos(name,pos)
    verify(name=="sg_k5_battery" and K5Masts.live>0,"invalid barrage")
    table.insert(sim.shots,{x=pos.x,z=pos.z,t=K5Masts.t})
end
function Objective_Add(o,required)
    verify(not required and not sim.obj and o.title_id==18145330,"duplicate objective")
    sim.obj=o.title_id
end
function Objective_SubAdd(o,id)
    verify(id==sim.obj and not sim.sub[o.title_id],"duplicate sub-objective")
    sim.sub[o.title_id]=true
end
function Objective_SetState(id,state)
    verify(state==OS_Complete and not sim.completed[id],"duplicate completion")
    sim.completed[id]=true
end
function FOW_RevealArea() end
function Ping_Position() end
function W40k_ShowSystemMessage(msg)
    verify(not sim.caption,"overlapping caption")
    sim.caption=msg
end
function W40k_HideSystemMessage(msg)
    verify(sim.caption==msg,"wrong caption")
    sim.caption=nil
end
function Sound_Play(name)
    verify(not sim.audio[name],"duplicate audio")
    sim.audio[name]=true
    return 1
end
local function advance(t)
    while sim.t<t do
        sim.t=sim.t+1
        local first,last=K5Brood_Tick,sim.step
        if sim.reverse then first,last=last,first end
        if sim.ticks[first] then first() end
        if sim.ticks[last] then last() end
        clean()
    end
end
local function stopped()
    clean()
    assert(not sim.ticks[sim.step] and not sim.caption)
    for _,g in pairs(sim.sg) do assert(not g.locked,g.name) end
end
local function deploy(owner,bp,x,z)
    local u={owner=owner,bp="tyranids_squad_"..bp,x=x,z=z}
    table.insert(sim.army,u)
    return u
end
local function prepare(map,case)
    local h={id=51,race="tyranids_race",team=1,x=96,z=96}
    local g={id=37,race="tyranids_race",team=1,x=-96,z=96}
    local ai={id=28,race="guard_race",team=2,cpu=true,x=-96,z=-96}
    sim={map=map,host=h,guest=g,guard=ai,players={h,ai,g},t=0,paired=true,
         sg={},eg={},army={},ticks={},moves=0,created=0,shots={},stops=0,
         sub={},completed={},audio={},step=map==34 and K5Port_Step or K5Masts_Step}
    _Annihilate={g_annihilate_exceptions={"guard_tactica"}}
    deploy(h,"woth",0,0)
    deploy(g,"woth",-58,-24)
    deploy(g,"woth",-96,-96)
    sim.mobile=deploy(h,"termagant",91,91)
    sim.static=deploy(h,"warrior",96,91)
    if case=="bad_race" then g.race="ork_race"
    elseif case=="enemy" then g.team=3
    elseif case=="extra" then table.insert(sim.players,{id=60,race=h.race,team=1})
    elseif case=="no_meta" then sim.paired=false
    elseif case=="guard_friend" then sim.guardFriend=true
    elseif case=="dupe" then g.id=h.id
    elseif case=="reverse" then sim.reverse=true sim.players={ai,h,g}
    elseif case=="solo" then
        sim.players={ai,h}
        sim.paired=false
        function K5Brood_Players() verify(false,"pair lookup in solo") end
    end
    if not sim.reverse and case~="late" then K5Brood_Init() end
    for i=1,2 do K5Port_Init() K5Masts_Init() end
    if case=="late" then advance(3) end
    K5Brood_Init()
    if case=="missing" or case=="broken" then
        -- Exercise the objective fallback alone, even if the transfer rule
        -- now uses its own public lookup internally.
        sim.ticks[K5Brood_Tick]=nil
        K5Brood_Players=nil
        if case=="broken" then function K5Brood_Players() error("unknown") end end
    end
    advance(15)
end
local function move(u,x,z) u.x=x u.z=z end
function contacts17(map,case)
    assert(map==34 or map==35)
    prepare(map,case)
    if case=="enemy" or case=="no_meta" or case=="dupe" or case=="bad_race" or
       case=="missing" or case=="broken" or case=="extra" or case=="guard_friend" then
        stopped()
        assert(sim.created==0 and not sim.obj and not next(sim.eg))
        return
    end
    local s=map==34 and K5Port or K5Masts
    assert(sim.ticks[sim.step] and sim.created== (map==34 and 3 or 4))
    if case=="solo" then
        assert(not s.duo and not K5Brood.active and sim.moves==0)
    else
        assert(s.duo and K5Brood.active and sim.moves==1)
        assert(sim.mobile.owner==sim.guest and sim.static.owner==sim.host)
    end
    if case=="load" then
        s.swarm,s.guard=nil,nil
        assert(load)()
        clean()
        assert(s.duo and s.swarm.p==sim.host and s.guard.p==sim.guard)
    end
    local contact=case=="host" and sim.static or sim.mobile
    if map==34 then
        assert(s.phase==1 and #s.groups==2)
        if case=="gate" then move(contact,-80,-60) else move(contact,0,0) end
        if case=="both" then move(sim.static,-80,-60) end
        if case=="host" or case=="gate" then
            contact.hidden=true
            advance(15)
            assert(s.phase==1)
            contact.hidden=nil
        end
        advance(16)
        assert(s.phase==2 and #s.groups==3 and s.contact==16)
        advance(32)
        assert(s.phase==3 and s.evac.stage=="aboard" and #s.groups==4 and sim.created==5)
    else
        assert(s.fallen and s.live==2 and not s.last and not s.close)
        assert(sim.obj and sim.sub[18145333] and sim.sub[18145334])
        move(contact,-58,1)
        advance(16)
        assert(s.close and not s.last)
        move(contact,-96,-96)
        advance(17)
        assert(s.last and #sim.shots==0)
        move(contact,-58,-19)
        if case=="both" then move(sim.static,-58,1)
        elseif case=="tie" or case=="tie_inv" then
            local x=case=="tie" and -66 or -50
            move(sim.mobile,x,-17)
            move(sim.static,-116-x,-17)
        end
        advance(32)
        assert(#sim.shots==1 and sim.shots[1].t==32)
        local tie=case=="tie" or case=="tie_inv"
        assert(sim.shots[1].x==(tie and -66 or -58) and sim.shots[1].z==(tie and -17 or -19))
    end
    if case=="drop" or case=="replacement" or case=="dead" or case=="host_dead" or case=="turncoat" or case=="inactive" then
        if case=="drop" then sim.guest.cpu=true end
        if case=="replacement" then sim.guest.id=777 end
        if case=="dead" then sim.guest.dead=true end
        if case=="host_dead" then sim.host.dead=true end
        if case=="turncoat" then sim.guardFriend=true end
        if case=="inactive" then sim.paired=false end
        sim.reverse=true
        advance(75)
        stopped()
        if map==35 then assert(sim.stops==1 and #sim.shots==1) end
        return
    end
    if map==34 then
        advance(75)
        assert(s.phase==5 and s.evac.stage=="through" and not sim.seated)
        assert(sim.audio["speech/nis/k5_port_away"] and sim.created==5)
        advance(140)
        stopped()
    else
        s.posts[1].eg[1]=nil
        move(sim.mobile,90,90)
        move(sim.static,90,90)
        move(contact,0,-29)
        advance(51)
        assert(s.live==1 and #sim.shots==2 and sim.shots[2].x==0)
        assert(sim.completed[18145333] and not sim.completed[18145330])
        s.posts[2].eg[1]=nil
        advance(110)
        assert(s.live==0 and #sim.shots==2 and sim.completed[18145334] and sim.completed[18145330])
        assert(sim.audio["speech/nis/k5_masts_dark"])
    end
    assert(sim.moves==(case=="solo" and 0 or 1))
    clean()
end
