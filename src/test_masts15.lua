-- Offline Lua 5.1 only. Load this fixture, optionally the installed
-- Annihilate rule, then the full packaged K5Brood.scar in a fresh VM.
-- verifyMasts() runs all cases. verifyMasts("reload_one") runs one case.
local loaded, sim
local relay="k5_guard_relay"
local stock={"guard_tactica","guard_plasma_generator","space_marine_armoury"}
local cases={
    "waiting","fallen","no_owner","other_map","other_race","allied",
    "absent","no_list","late_list","existing","missing_post",
    "west_first","south_first","both_early","prompt","gun_lost","range",
    "reload_before","reload_both","reload_one","reload_done","reload_late",
    "replace_list","loss"
}
local function copy(t)
    local out={}
    for k,v in pairs(t) do out[k]=type(v)=="table" and copy(v) or v end
    return out
end
-- Remember assertion errors even when the real code protects an API call.
local function verify(ok,msg)
    if not ok then
        sim.failure=sim.failure or msg
        error(sim.failure)
    end
end
local function clean()
    assert(not sim.failure,sim.failure)
end
function import() end
function Scar_AddInit() end
function Scar_AddLoad(fn) loaded=fn end
function print(msg)
    if string.find(msg,"stopped") or string.find(msg,"failed") or string.find(msg,"K5Masts skipped") then
        sim.failure=sim.failure or msg
    end
end
function MetaMap_GetAttackerRaceName() return "tyranids_race" end
function MetaMap_GetPlayerRaceName() return "tyranids_race" end
function MetaMap_GetDefenderRaceName() return sim.test=="other_race" and "ork_race" or "guard_race" end
function MetaMap_GetDefendingTerritoryIndex() return sim.test=="other_map" and 34 or 35 end
function MetaMap_GetAttackerRaceIndex() return 10 end
function MetaMap_GetTerritoryOwnerRaceIndex(id)
    verify(id==34,"wrong territory for evacuation")
    sim.queries=sim.queries+1
    if sim.test=="no_owner" then error("owner unavailable") end
    return sim.test=="fallen" and 10 or 3
end
function World_GetPlayerCount() return 2 end
function World_GetPlayerAt(i) return assert(sim.players[i+1]) end
function Player_GetRaceName(p) return p.race end
function Cpu_IsCpuPlayer(p) return p==sim.guard end
function Player_IsAllied(p,q) return sim.test=="allied" or p==q end
function Player_GetStartPosition(p) return {x=-96,z=-96,y=20} end
function Player_IsAlive(p) return not p.dead end
function Player_GetSquads(p) return p.units end
function Rule_AddInterval(fn,delay)
    verify(delay==1 and fn==K5Masts_Step and not sim.tick,"duplicate or unexpected rule")
    sim.tick=fn
end
function Rule_Remove(fn)
    verify(fn==sim.tick,"removed another rule")
    sim.tick=nil
end
local function newGroup(list,key)
    verify(not list[key],"duplicate group "..key)
    list[key]={name=key}
    return list[key]
end
function SGroup_Create(n) return newGroup(sim.sg,n) end
function EGroup_Create(n) return newGroup(sim.eg,n) end
function SGroup_Exists(n) return sim.sg[n]~=nil end
function EGroup_Exists(n) return sim.eg[n]~=nil end
function SGroup_FromName(n) return assert(sim.sg[n]) end
function EGroup_FromName(n) return assert(sim.eg[n]) end
function SGroup_Add(g,u) table.insert(g,u) end
function SGroup_CountSpawned(g) return #g end
function EGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return assert(g[i]) end
function Squad_GetBlueprintName(u) return u.kind end
function Player_CanSeeSquad(p,u,shared)
    verify(p==sim.guard and shared,"wrong spotter")
    return not u.hidden
end
function Squad_GetPosition(u) assert(not u.hidden) return {x=u.x,z=u.z,y=20} end
function Squad_Create(bp,p,pos,n)
    verify(p==sim.guard,"unexpected reinforcement owner")
    sim.units=sim.units+1
    return {kind=bp,x=pos.x,z=pos.z,size=n}
end
function Squad_Spawn() end
function SGroup_SetAvgHealth(n,v) SGroup_FromName(n).health=v end
function Command_SquadPos(p,g,cmd,pos)
    verify(p==sim.guard and g.name=="sg_k5_survivors" and cmd==SCMD_Move,"survivor order")
    g.destination=pos
end
local function contains(list,key)
    for _,v in ipairs(list) do if v==key then return true end end
    return false
end
function Entity_CreateBuildingPositionForce(p,n,bp,pos)
    verify(p==sim.guard and bp==relay,"wrong relay owner or blueprint")
    verify(contains(_Annihilate.g_annihilate_exceptions,relay),"mandatory relay at spawn")
    if sim.test=="missing_post" and n=="eg_k5_relay2" then return nil end
    local g=EGroup_FromName(n)
    g[1]={bp=bp,x=pos.x,z=pos.z}
    sim.relays=sim.relays+1
    return g[1]
end
function Cpu_LockSGroup(p,g) verify(p==sim.guard,"lock owner") g.locked=true end
function Cpu_UnlockSGroup(p,g) verify(p==sim.guard,"unlock owner") g.locked=false end
Cpu_LockEGroup=Cpu_LockSGroup
Cpu_UnlockEGroup=Cpu_UnlockSGroup
function Ping_Position() end
function FOW_RevealArea() end
OS_Complete,SCMD_Move,STANCE_StandGround,STANCE_CeaseFire=1,2,3,4
function Cmd_SetStance(name,stance) SGroup_FromName(name).stance=stance end
function Cmd_AttackGroundPos(name,pos)
    verify(name=="sg_k5_battery" and SGroup_FromName(name).stance==STANCE_StandGround,"gun order")
    verify(K5Masts.live>0 and K5Masts.gunLive,"firing without a network")
    table.insert(sim.shots,K5Masts.t)
end
function Cmd_StopSquads(name)
    verify(name=="sg_k5_battery","wrong stop order")
    table.insert(sim.stops,K5Masts.t)
end
function Objective_Add(o,required)
    verify(o.title_id==18145330 and required==false and not sim.objective,"main objective is not optional")
    sim.objective=o.title_id
end
function Objective_SubAdd(o,id)
    local n=o.title_id
    verify(id==sim.objective and (n==18145333 or n==18145334) and not sim.sub[n],"duplicate subobjective")
    sim.sub[n]=true
end
function Objective_SetState(id,state)
    verify(state==OS_Complete and (sim.sub[id] or id==sim.objective) and not sim.complete[id],"invalid objective completion")
    if id==sim.objective then verify(sim.complete[18145333] and sim.complete[18145334],"premature completion") end
    sim.complete[id]=true
end
function W40k_ShowSystemMessage(msg)
    verify(not sim.caption,"overlapping radio")
    local id=tonumber(string.sub(msg,2))-18145320
    verify(id~=16 or K5Masts.live>0,"obsolete relay objective")
    verify(id~=5 or K5Masts.live==1,"obsolete single relay report")
    verify(id~=3 or (K5Masts.gunLive and K5Masts.live==2),"obsolete barrage report")
    if id==7 then verify(K5Masts.gunLive,"dead gun ordered to stop") end
    sim.caption=msg
    sim.shown[id]=true
end
function W40k_HideSystemMessage(msg)
    verify(sim.caption==msg,"wrong caption cleared")
    sim.caption=nil
end
function Sound_Play(name)
    local id=tonumber(string.sub(sim.caption,2))-18145320
    verify(name=="speech/nis/k5_masts_"..K5MastsClips[id+1] and not sim.clips[id],"wrong or repeated audio")
    sim.clips[id]=true
    sim.sounds=sim.sounds+1
    return sim.sounds
end

-- Player_HasBuildingsExcept is a native call. Exercise the actual rule
-- when supplied, with a deterministic set of buildings in this VM only.
function Player_HasBuildingsExcept(p,skip)
    verify(skip==_Annihilate.g_annihilate_exceptions,"different exception list")
    for bp,alive in pairs(p.buildings) do
        if alive and not contains(skip,bp) then return true end
    end
    if p==sim.guard then
        for _,g in pairs(sim.eg) do
            if g[1] and not contains(skip,g[1].bp) then return true end
        end
    end
    return false
end
function Player_Kill(p)
    verify(sim.inRule and not p.dead,"mission tried to determine the winner")
    p.dead=true
end
function Util_CheckOneTeamLeft(name) verify(sim.inRule and name=="annihilate","mission ended the battle") end
local function checkRule()
    sim.inRule=true
    if CheckAnnihilate then
        CheckAnnihilate()
    else
        for _,p in ipairs(sim.players) do
            if Player_IsAlive(p) and not Player_HasBuildingsExcept(p,_Annihilate.g_annihilate_exceptions) then
                Player_Kill(p)
            end
        end
    end
    sim.inRule=false
    clean()
end
local function newList(original)
    local list=copy(original)
    table.insert(list,"custom_optional_structure")
    if sim.test=="existing" then table.insert(list,2,relay) end
    _Annihilate={g_annihilate_exceptions=list,other="preserved"}
    sim.list=list
    sim.expected=copy(list)
end
local function checkList(registered)
    local list=sim.list
    verify(list==_Annihilate.g_annihilate_exceptions and _Annihilate.other=="preserved","replaced stock table")
    local expected=copy(sim.expected)
    if registered and not contains(expected,relay) then table.insert(expected,relay) end
    verify(#list==#expected,"extra or missing exceptions")
    for i,bp in ipairs(expected) do verify(list[i]==bp,"changed an existing exception") end
end
local function step(to)
    while K5Masts.t<to do
        assert(sim.tick,"rule stopped early")()
        clean()
    end
end
local function destroy(i)
    local post=K5Masts.posts[i]
    assert(post.live and post.eg[1])
    post.eg[1]=nil
    sim.relays=sim.relays-1
end
local function reload(test,original)
    local s=K5Masts
    local before={t=s.t,live=s.live,queue=table.concat(s.queue,","),nextSalvo=s.nextSalvo,
                  units=sim.units,clips=sim.sounds,caption=s.caption,queries=sim.queries}
    -- Simulate restored world handles, with only slot numbers, names and
    -- mission clocks still available to the rule before its load callback.
    sim.sg,sim.eg=copy(sim.sg),copy(sim.eg)
    sim.players=copy(sim.players)
    sim.guard,sim.swarm=sim.players[1],sim.players[2]
    s.guard,s.swarm,s.gun=nil,nil,nil
    for _,post in ipairs(s.posts) do post.team=nil post.eg=nil end
    if test=="reload_late" then _Annihilate=nil else newList(original) end
    assert(loaded,"missing Scar_AddLoad callback")()
    clean()
    assert(s.guard==sim.guard and s.swarm==sim.swarm and s.gun==sim.sg.sg_k5_battery)
    for i,post in ipairs(s.posts) do
        assert(post.eg==sim.eg[post.name] and post.team==sim.sg["sg_k5_trench"..i])
    end
    assert(before.t==s.t and before.live==s.live and before.nextSalvo==s.nextSalvo)
    assert(before.queue==table.concat(s.queue,",") and before.units==sim.units)
    assert(before.queries==sim.queries and before.clips==sim.sounds)
    if test=="reload_one" or test=="reload_done" then
        assert(before.caption=="$18145323" and not s.caption and not sim.caption)
    else assert(before.caption==sim.caption) end
    if test=="reload_late" then
        newList(original)
        step(s.t+1)
    else
        loaded()
        clean()
        assert(before.clips==sim.sounds and before.units==sim.units)
    end
    checkList((s.live or 0)>0)
end
local function run(test,original)
    local guard={race="guard_race",units={},buildings={guard_hq=true,guard_infantry=true,
                 guard_tactica=true,guard_plasma_generator=true,custom_optional_structure=true}}
    local swarm={race="tyranids_race",units={{kind="tyranids_squad_hive_tyrant_hg_dxp3",x=-40,z=-27}},
                 buildings={tyranids_hq=true}}
    sim={test=test,guard=guard,swarm=swarm,players={guard,swarm},sg={},eg={},shots={},stops={},
         sub={},complete={},shown={},clips={},units=0,relays=0,sounds=0,queries=0}
    local s=K5Masts
    assert(s.territory==35 and s.city==34 and s.t==0)
    newList(original)
    if test=="absent" or test=="late_list" then _Annihilate=nil end
    if test=="no_list" then _Annihilate.g_annihilate_exceptions=nil end
    K5Masts_Init()
    K5Masts_Init()
    clean()
    if test=="other_map" or test=="other_race" or test=="allied" then
        assert(not sim.tick and not s.registered and sim.queries==0)
        checkList(false)
        return
    end
    assert(s.registered and sim.tick==K5Masts_Step)
    step(3)
    assert(not next(sim.eg) and sim.units==0 and sim.queries==0)
    if test=="reload_before" then reload(test,original) end
    if test=="late_list" then newList(original) end
    step(4)
    local fallen=test=="fallen"
    assert(s.fallen==fallen and sim.queries==1 and sim.clips[fallen and 0 or 1])
    if test=="absent" or test=="no_list" then
        step(55)
        assert(s.noNetwork and s.live==0 and not sim.objective and not s.gun and not next(sim.eg))
        assert(not _Annihilate or not _Annihilate.g_annihilate_exceptions)
        return
    end
    checkList(true)
    if test=="missing_post" then
        step(55)
        assert(s.noNetwork and s.live==1 and not sim.objective and not s.gun and #sim.shots==0)
    else
        assert(s.live==2 and sim.relays==2 and sim.objective and sim.sub[18145333] and sim.sub[18145334])
        assert(s.gunLive and s.gun.stance==STANCE_CeaseFire)
        local evac=sim.sg.sg_k5_survivors
        if fallen then
            assert(evac and evac.health==.55 and evac[1].size==3)
            assert(evac.destination.x==-61 and evac.destination.z==-53)
        else assert(not evac) end
    end
    if test=="west_first" or test=="south_first" then
        local first=test=="west_first" and 1 or 2
        step(32)
        assert(sim.shots[1]==32 and s.nextSalvo==51 and s.stopAt==41 and sim.clips[3])
        step(48)
        assert(sim.stops[1]==41)
        destroy(first)
        step(49)
        assert(s.live==1 and s.nextSalvo==59 and sim.clips[5] and not s.posts[first].team.locked)
        assert(sim.complete[18145332+first] and not sim.complete[18145330])
        step(59)
        assert(#sim.shots==2 and sim.shots[2]==59 and s.nextSalvo==95)
        destroy(3-first)
        step(60)
        assert(s.live==0 and sim.stops[2]==60 and not s.stopAt and s.gun.stance==STANCE_CeaseFire)
        step(110)
        assert(#sim.shots==2 and sim.complete[18145330] and sim.clips[6] and sim.clips[7])
    elseif test=="both_early" or test=="prompt" then
        if test=="prompt" then step(16) assert(sim.caption=="$18145336") end
        destroy(1) destroy(2)
        step(s.t+1)
        assert(sim.caption~="$18145336")
        step(48)
        assert(sim.complete[18145330] and not sim.shown[5] and sim.clips[6] and #sim.shots==0)
        if test=="both_early" then assert(not sim.shown[16]) end
    elseif test=="gun_lost" then
        s.gun[1]=nil
        step(38)
        assert(not s.gunLive and sim.clips[8] and #sim.shots==0 and not sim.clips[3])
        destroy(1) destroy(2)
        step(62)
        assert(sim.complete[18145330] and not sim.clips[7])
    elseif test=="range" then
        local u=sim.swarm.units[1]
        u.kind="tyranids_squad_woth"
        step(33)
        u.kind="tyranids_squad_genestealer"
        u.x,u.z=-58,1
        u.hidden=true
        step(36)
        assert(#sim.shots==0 and not s.close)
        u.hidden=nil
        u.x,u.z=75,75
        step(38)
        u.x,u.z=-58,-66
        step(44)
        assert(#sim.shots==0)
        u.x,u.z=-58,1
        step(51)
        u.x,u.z=-96,-96
        step(69)
        assert(sim.shots[1]==45 and sim.clips[4] and sim.clips[9])
    elseif test=="replace_list" then
        step(34)
        newList(original)
        step(36)
        checkList(true)
    elseif test=="reload_both" or test=="reload_one" or test=="reload_done" or test=="reload_late" then
        step(32)
        if test=="reload_one" or test=="reload_done" then destroy(1) end
        if test=="reload_done" then destroy(2) end
        step(34)
        reload(test,original)
        step(76)
        if test=="reload_done" then
            assert(s.live==0 and #sim.shots==1 and sim.complete[18145330])
            checkList(false)
        else
            assert(sim.shots[2]==51 and not sim.complete[18145330])
            if test=="reload_one" then
                assert(s.live==1 and sim.clips[5] and sim.complete[18145333] and #sim.shots==2)
            else assert(s.live==2 and sim.shots[3]==70 and #sim.shots==3) end
        end
    elseif test~="missing_post" then
        step(38)
        assert(sim.clips[2] and sim.shown[16] and sim.clips[3])
    end
    if test~="reload_done" then checkList(true) end
    assert(s.live==sim.relays and not sim.guard.dead and not sim.swarm.dead)
    -- Neither destroying the masts nor destroying only the Guard HQ
    -- may force a win. The stock rule alone decides when buildings run out.
    checkRule()
    assert(not sim.guard.dead and not sim.swarm.dead)
    sim.guard.buildings.guard_hq=false
    checkRule()
    assert(not sim.guard.dead and not sim.swarm.dead)
    if test=="loss" then sim.swarm.buildings.tyranids_hq=false
    else sim.guard.buildings.guard_infantry=false end
    checkRule()
    assert((not not sim.swarm.dead)==(test=="loss") and (not not sim.guard.dead)==(test~="loss"))
    step(s.t+1)
    assert(s.done and not sim.tick and not sim.caption)
    for _,g in pairs(sim.sg) do assert(not g.locked) end
    for _,post in ipairs(s.posts) do if post.live then assert(not post.eg.locked) end end
end
function verifyMasts(only)
    local initial=K5Masts
    local prior=_Annihilate
    local original=prior and prior.g_annihilate_exceptions or stock
    local count=0
    for _,name in ipairs(cases) do
        if not only or only==name then
            K5Masts=copy(initial)
            local ok,err=pcall(run,name,original)
            K5Masts=initial
            _Annihilate=prior
            assert(ok,name..": "..tostring(err))
            count=count+1
        end
    end
    assert(count>0,"unknown relay case")
    return count
end
