-- Execute after qa_fortresses16._vm() and before the original roster rule.
-- Reissue fresh Lua wrappers for each squad and owner. Native group membership,
-- including hidden reinforcements, survives wrapper changes and loading.
print=noop
local issued,registry,mods={},{},{}
local interval,uid,serial=nil,0,0
local oldCreate,oldAdd,oldRemove=Util_CreateSquadsAtMarker,Rule_AddInterval,Rule_Remove
local names={"termagant","hormagaunt","genestealer","warrior","ravener","lictor",
             "gargoyle","zoanthropes","carnifex","genestealer"}
local costs={2,2,3,4,3,1,2,-2,-3,3}
local expected={"tyranids_squad_hive_tyrant_hg_dxp3"}
local shared="sg_honorGuard"
local prior="sg_k5_escort_prior"
local source="tyranids_squad_"
local function cohort(j) return separate and ("sg_Bonus"..j) or shared end
if case=="mixed" or case=="modern" then
    for _,suffix in ipairs(names) do
        table.insert(expected,(case=="modern" and "k5_" or "")..source..suffix)
    end
    table.insert(expected,"k5_tyranids_squad_genestealer")
    table.insert(expected,source.."woth")
    table.insert(expected,source.."unknown")
elseif case~="bare" then
    table.insert(expected,source.."genestealer")
end
function MetaMap_GetRaceStartingSquadsList(bp,t)
    assert(bp==race)
    roster=roster+1
    for i,b in ipairs(expected) do t[i]=b end
end
function MetaMap_GetAttackerRaceName() return case=="defender" and "guard_race" or race end
function MetaMap_IsCoop() return case=="coop" end
function Cpu_IsCpuPlayer(p) assert(p==0) return case=="cpu" end
function Player_GetRaceName(p) assert(p==0) return case=="other" and "guard_race" or race end
function Player_GetID(p) return p==0 and 41 or p.id end
function Squad_GetPlayerOwner(q) return {id=q.owner} end
function Squad_GetBlueprintName(q) return type(q)=="string" and q or q.bp end
local function unit(bp,owner)
    uid=uid+1
    return {id=uid,owner=owner or 41,bp=bp}
end
function SGroup_CreateIfNotFound(name)
    registry[name]=registry[name] or {name=name}
    return registry[name]
end
function SGroup_Exists(name) return registry[name]~=nil end
function SGroup_FromName(name) return assert(registry[name]) end
function SGroup_Clear(g) assert(g.name==prior) for i=#g,1,-1 do g[i]=nil end end
function SGroup_Destroy(g) assert(g.name==prior and #g==0) registry[g.name]=nil end
function SGroup_ContainsSquad(g,q)
    for _,u in ipairs(g) do if u.id==q.id then return true end end
    return false
end
function SGroup_Add(g,q)
    if type(q)=="string" then groups[g.name]=q return end
    if case=="reject" and string.match(g.name,"^sg_k5_escort_%d+$") then return end
    if not SGroup_ContainsSquad(g,q) then table.insert(g,q) end
end
function SGroup_AddGroup(g,h) for _,v in ipairs(h) do SGroup_Add(g,v) end end
function SGroup_Count(g) return #g end
function SGroup_CountSpawned(g)
    local n=0
    for _,u in ipairs(g) do if type(u)=="string" or not u.hidden then n=n+1 end end
    return n
end
function SGroup_GetSpawnedSquadAt(g,i)
    if g==army then return g[i] end
    for _,u in ipairs(g) do
        if not u.hidden then
            i=i-1
            if i==0 then return {id=u.id,bp=u.bp,owner=u.owner} end
        end
    end
    error("unspawned squad")
end
local occupied=unit(source.."genestealer")
if case=="mixed" then
    -- A garrison squad with the same BP already exists, even at the marker.
    SGroup_Add(SGroup_CreateIfNotFound(cohort(2)),occupied)
    SGroup_Add(SGroup_CreateIfNotFound("sg_garrison"),occupied)
    table.insert(army,occupied.bp)
elseif case=="collision" then
    SGroup_Add(SGroup_CreateIfNotFound(prior),occupied)
end
function Util_CreateSquadsAtMarker(p,name,bp,m,n)
    oldCreate(p,name,bp,m,n)
    if name~=shared and not string.match(name,"^sg_Bonus%d+$") then return end
    local j=#issued+1
    assert(cohort(j)==name and expected[j]==bp and n==1)
    local q=unit(case=="changed" and source.."warrior" or bp,case=="foreign" and 42 or 41)
    issued[j]=q
    local g=SGroup_CreateIfNotFound(name)
    -- Newest first: taking the last member, or the first matching BP, is unsafe.
    if case~="missing" then table.insert(g,j%2+1<=#g and j%2+1 or 1,q) end
    if case=="ambiguous" then SGroup_Add(g,unit(bp)) end
end
function Rule_AddInterval(f,t)
    if f~=K5Escort_Expire then return oldAdd(f,t) end
    if case=="timer" then error("schedule unavailable") end
    assert(t==1 and interval==nil)
    interval=f
end
function Rule_Remove(f)
    if f~=K5Escort_Expire then return oldRemove(f) end
    assert(f==interval)
    interval=nil
end
MAT_Player,MUT_Addition=8,11
function Modifier_Create(a,key,u,e,n,b)
    assert(a==MAT_Player and u==MUT_Addition and e==false and b=="" and n>0)
    return {key=key,n=n}
end
function Modifier_ApplyToPlayer(m,p)
    assert(p==0)
    if case=="rollback" and not string.find(m.key,"^max_") then error("cannot grant") end
    serial=serial+1
    mods[serial]=m
    return serial
end
function Modifier_Exists(id) return mods[id]~=nil end
function Modifier_Remove(id) assert(mods[id]) mods[id]=nil end
local function expect(squad,support)
    local totals={}
    for _,m in pairs(mods) do totals[m.key]=(totals[m.key] or 0)+m.n end
    for _,prefix in ipairs({"","max_"}) do
        assert((totals[prefix.."squad_cap_player_modifier"] or 0)==squad,case)
        assert((totals[prefix.."support_cap_player_modifier"] or 0)==support,case)
    end
end
local function death(q)
    for _,g in pairs(registry) do
        for i=#g,1,-1 do if g[i].id==q.id then table.remove(g,i) end end
    end
end
function verifyEscortAttack()
    assert(#issued==#expected and roster==1)
    local scratch=registry[prior]
    if case=="collision" then assert(#scratch==1 and scratch[1]==occupied)
    else assert(not scratch) end
    if case~="mixed" then
        if interval then interval() end
        assert(not interval and #K5Escort.entries==0 and next(mods)==nil)
        if case=="rollback" then assert(serial==1) else assert(serial==0) end
        return
    end
    assert(interval==K5Escort_Expire and #K5Escort.entries==10 and serial==20)
    expect(20,5)
    -- No re-enrolment on a save/load callback, or a duplicate roster callback.
    OnGameRestore()
    assert(not K5Escort_Roster(0,expected))
    for j,cost in ipairs(costs) do
        local row=K5Escort.entries[j]
        local group=registry[row.group]
        assert(#group==1 and group[1].id==issued[j+1].id and row.active)
        assert(SGroup_ContainsSquad(registry[cohort(j+1)],issued[j+1]))
        assert(row.cap~=row.limit and mods[row.cap].n==math.abs(cost))
        assert(mods[row.limit].key=="max_"..mods[row.cap].key)
    end
    -- Trained troops never enter the lifetime clock. Hidden squads still count.
    local purchased=unit(source.."genestealer")
    SGroup_Add(SGroup_CreateIfNotFound("sg_produced"),purchased)
    local hidden=registry[K5Escort.entries[3].group][1]
    hidden.hidden=true
    death(occupied)
    interval()
    expect(20,5)
    hidden.hidden=false
    death(issued[4])
    interval()
    interval()
    expect(17,5)
    death(issued[10])
    interval()
    expect(17,2)
    death(purchased)
    for _,q in ipairs(issued) do death(q) end
    interval()
    assert(not interval and not next(mods) and serial==20)
end
