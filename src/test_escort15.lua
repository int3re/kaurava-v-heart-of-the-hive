-- Model the initial campaign wave. Do not require game content or saved profiles.
function Scar_AddInit(f) end
function Scar_AddLoad(f) end
function import(f) end
local function runEscort(test)
    local wave,registry,changes={},{},{}
    local first,interval=nil,nil
    local id,time=0,0
    local player={id=12,race="tyranids_race"}
    local costs={termagant=2,hormagaunt=2,genestealer=3,warrior=4,ravener=3,lictor=1,
                 gargoyle=2,zoanthropes=-2,carnifex=-3}
    local function squad(s) table.insert(wave,{s=s,id=12}) end
    K5Escort={scheduled=false,checked=false,entries={}}
    MAT_Player,MUT_Addition=0,11
    function World_GetGameTime() return time end
    function MetaMap_IsCoop() return test=="coop" end
    function MetaMap_GetAttackerRaceName() return test=="defender" and "guard_race" or player.race end
    function MetaMap_GetPlayerRaceName() return test=="opponent" and "guard_race" or player.race end
    function World_GetPlayerCount() return 1 end
    function World_GetPlayerAt(i) assert(i==0); return player end
    function Cpu_IsCpuPlayer(p) return test=="cpu" end
    function Player_GetRaceName(p) return test=="other" and "orks_race" or p.race end
    function Player_GetSquads(p) return wave end
    function Player_GetID(p) return p.id end
    function Squad_GetPlayerOwner(q) return {id=q.id} end
    function Squad_GetBlueprintName(q) return q.s end
    function SGroup_Exists(k) return registry[k]~=nil end
    function SGroup_CreateIfNotFound(k) registry[k]=registry[k] or {} end
    function SGroup_FromName(k) return registry[k] end
    function SGroup_Add(g,q) if test~="reject" then table.insert(g,q) end end
    function SGroup_ContainsSquad(g,q) return g[1]==q end
    function SGroup_Count(s) return #s end
    function SGroup_CountSpawned(s) return #s end
    function SGroup_GetSpawnedSquadAt(s,j) return s[j] end
    function Rule_AddOneShot(f,t) assert(first==nil and t==1);first=f end
    function Rule_AddInterval(f,t) assert(interval==nil and t==1);interval=f end
    function Rule_Remove(f) assert(interval==f);interval=nil end
    function Modifier_Create(a,k,u,e,n,b)
        assert(a==MAT_Player and u==MUT_Addition and e==false and b=="" and n>0)
        return {key=k,amount=n}
    end
    function Modifier_ApplyToPlayer(m,p)
        assert(p==player)
        if test=="fail" and not string.find(m.key,"^max_") then return nil end
        id=id+1
        changes[id]=m
        return id
    end
    function Modifier_Remove(j) assert(changes[j]);changes[j]=nil end
    function Modifier_Exists(j) return changes[j]~=nil end
    local function expect(infantry,support)
        local sum={}
        for _,entry in pairs(changes) do
            local k=entry.key
            sum[k]=(sum[k] or 0)+entry.amount
        end
        for _,pref in ipairs({"","max_"}) do
            assert((sum[pref.."squad_cap_player_modifier"] or 0)==infantry,test)
            assert((sum[pref.."support_cap_player_modifier"] or 0)==support,test)
        end
    end
    if test=="late" then time=100 end
    if test=="occupied" then registry.sg_k5_escort_1={} end
    if test=="all" or test=="modern" then
        for name,n in pairs(costs) do
            assert(K5Escort_Cost("tyranids_squad_"..name)==n)
            squad((test=="modern" and "k5_" or "").."tyranids_squad_"..name)
        end
    elseif test=="morholt" then
        for _,name in ipairs({"genestealer","ravener","warrior","termagant"}) do
            squad("tyranids_squad_"..name)
        end
    elseif test~="bare" then
        squad("tyranids_squad_warrior")
        if test=="foreign" then wave[1].id=92 end
    end
    squad("tyranids_squad_hive_tyrant_hg_dxp3")
    squad("tyranids_squad_woth")
    squad("k5_tyranids_squad_gargoyle")
    K5Escort_Init()
    K5Escort_Init()
    if first then
        time=test=="delayed" and 8 or 1
        first()
        squad("tyranids_squad_lictor")
        first()
    end
    if test=="all" then
        expect(17,5)
        assert(#K5Escort.entries==9)
    elseif test=="morholt" then
        expect(12,0)
        -- Losing a squad only cancels its own adjustment.
        registry.sg_k5_escort_2={}
        interval()
        interval()
        expect(9,0)
        registry.sg_k5_escort_4=nil
        interval()
        expect(7,0)
    else
        expect(0,0)
        assert(not interval and #K5Escort.entries==0)
    end
    if interval then
        registry={}
        interval()
        assert(not interval and next(changes)==nil)
    end
    return true
end
function verifyEscort()
    local n=0
    for _,test in ipairs({"morholt","all","modern","bare","late","delayed","coop","opponent",
                           "defender","other","cpu","foreign","reject","occupied","fail"}) do
        assert(runEscort(test),test)
        n=n+1
    end
    return n
end
