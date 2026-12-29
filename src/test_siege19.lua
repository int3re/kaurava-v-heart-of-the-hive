local test,setup
local access,spent="zz_k5_titan_access","zz_k5_titan_spent"
local ttl="zz_k5_hierophant_squad"
local race="tyranids_race"
local hero={id=104}
RS_Complete=3
function import() end
function Scar_AddInit() end
function Scar_AddLoad() end
function World_GetPlayerCount() return 1 end
function World_GetPlayerAt(slot) return slot==0 and hero or {id=105} end
function Player_GetID(p) return p.id end
function Player_GetRaceName(p) return race end
function Player_IsAlive() return not test.lost end
function Cpu_IsCpuPlayer() return test.cpu==true end
function World_IsGameOver() return test.over==true end
function W40k_IsLetterboxed() return test.boxed==true end
function MetaMap_IsCoop() return test.coop==true end
function MetaMap_GetAttackerRaceName() return test.def and "guard_race" or race end
function MetaMap_GetDefenderRaceName() return test.def and race or "guard_race" end
function MetaMap_GetPlayerRaceName() return test.other and "ork_race" or race end
function MetaMap_GetDefendingTerritoryIndex() return test.keep and 31 or 32 end
function MetaMap_IsTerritoryStronghold() return test.keep==true end
function K5HQ17_Ordinary(i) return i==32 end
function MetaMap_GetPlayerRaceIndex() return 9 end
function MetaMap_GetTerritoryOwnerRaceIndex(i) return test.owner[i] end
function Stats_PlayerUnitsKilled(id) assert(id==104) return test.total end
function Player_GetSquads(p) return test.squads end
function SGroup_CountSpawned(g) return table.getn(g) end
function SGroup_GetSpawnedSquadAt(g,i) return g[i] end
function Squad_GetBlueprintName(q) return q.bp end
function Squad_GetPlayerOwner(q) return q.owner end
function Player_GetResearchState(p,k)
    assert(p==hero and (k==spent or k==access))
    if test.missing then return nil end
    return test.tech[k] or 1
end
function Player_GrantResearch(p,k)
    assert(p==hero and not test.tech[k] and (k==spent or k==access))
    if test.block then return end
    if test.error then error("simulated failure") end
    test.tech[k]=RS_Complete
    test.grants=test.grants+1
end
function W40k_ShowSystemMessage(msg)
    if test.radio then
        if test.caption then test.overlap=true end
        table.insert(test.radio,msg)
        test.caption=msg
        return
    end
    assert(not test.caption and string.match(msg,"^%$1814822[1-5]$"))
    test.caption=msg
    test.lines=test.lines+1
end

-- Run against the assembled rule so the captions come from the mission,
-- including the case where the production marker finishes before the radio.
function verifySiegeRadio19()
    setup(7)
    test.radio={}
    K5Delta.t=10
    K5D_Cue(0)
    K5D_Radio()
    assert(test.caption=="$18145360")
    K5Siege19_Update(test.sites,10)
    assert(not test.overlap and not K5Siege19.line and K5Siege19.waiting==18148221)
    test.total=1020
    K5Siege19_Update(test.sites,12)
    assert(K5Siege19.waiting==18148222)
    test.total=1040
    K5Siege19_Update(test.sites,14)
    assert(test.grants==1 and K5Siege19.waiting==18148223)
    K5Delta.t=16
    K5D_Radio()
    assert(not test.caption)
    test.boxed=true
    K5Siege19_Update(test.sites,16)
    assert(not test.caption)
    test.boxed=false
    K5Scenes19.caption="$18148100"
    K5Siege19_Update(test.sites,18)
    assert(not test.caption and K5Siege19.waiting==18148223)
    K5Scenes19.caption=nil
    K5Siege19_Update(test.sites,20)
    assert(test.caption=="$18148223" and not K5Siege19.waiting)
    assert(not K5S19_Quiet({site=32},{queue={},done=true,t=31,free=30}))
    K5Siege19_Update(test.sites,28)
    assert(not test.caption)
    K5Masts.caption="$18145320"
    test.squads={{owner=hero,bp=ttl}}
    K5Siege19_Update(test.sites,30)
    assert(K5Siege19.done and test.grants==2 and K5Siege19.waiting==18148225)
    K5Masts.caption=nil
    K5Siege19_Update(test.sites,32)
    assert(test.caption=="$18148225" and K5Siege19.done and test.grants==2)
    K5Siege19_Update(test.sites,40)
    assert(not test.caption and #test.radio==3 and not test.overlap)
    setup(7)
    K5Port.caption="$18145314"
    K5Siege19_Update(test.sites,2)
    assert(K5Siege19.waiting==18148221)
    for now=4,22,2 do K5Siege19_Update(test.sites,now) end
    K5Port.caption=nil
    K5Siege19_Update(test.sites,24)
    assert(not test.caption and not K5Siege19.waiting)
    test.boxed=true
    test.total=1020
    K5Siege19_Update(test.sites,26)
    assert(K5Siege19.waiting==18148222)
    test.over=true
    K5Siege19_Update(test.sites,28)
    assert(not K5Siege19 and not test.caption)
    return true
end
function W40k_HideSystemMessage(label) assert(test.caption==label) test.caption=nil end

setup=function(mask)
    K5Brood={active=false}
    K5Siege19=nil
    test={tech={},owner={},grants=0,lines=0,squads={},total=1000}
    local n=0
    for j,pair in ipairs(K5Adapt_Atlas19()) do
        if math.floor(mask/(2^(j-1)))%2==1 then test.owner[pair[1]]=9 n=n+1
        else test.owner[pair[1]]=0 end
    end
    test.sites={{bp="tyranids_hq_sp_dxp3_player",id=4,slot=0,x=5,z=0,level=3},
        {bp="tyranids_relic_hive",id=1,slot=0,x=0,z=0,level=3},
        {bp="tyranids_gaunt_hive",id=2,slot=0,x=0,z=30,level=2}}
    return n
end

function verifySiege19()
    for mask=0,511 do
        local n=setup(mask)
        local tick=K5Siege19_Step
        local sites=test.sites
        test.def=mask%2==1
        tick(sites,2)
        assert(K5Siege19_Capitals()==n and test.grants==0)
        if n>=3 then assert(test.caption=="$18148221") end
        test.total=1020
        tick(sites,4)
        tick(sites,4)
        if n>=3 then assert(test.caption=="$18148222" and test.lines==2) end
        test.total=1039
        tick(sites,6)
        assert(test.grants==0)
        test.total=1040
        tick(sites,8)
        tick(sites,10)
        if n>=3 then
            assert(test.grants==1 and test.tech[access] and test.caption=="$18148223")
            -- Cancel before any deployment. Do not spend the battle marker.
            test.squads={{owner=hero,bp="tyranids_squad_trygon"},{owner={id=105},bp=ttl}}
            tick(sites,12)
            assert(test.grants==1 and not test.tech[spent])
            test.squads={{owner=hero,bp=ttl}}
            tick(sites,14)
            assert(test.tech[spent] and test.grants==2 and test.caption=="$18148225")
            tick(sites,22)
            assert(not test.caption)
            -- Even if all Lua state is discarded after the unit died, the
            -- engine's spent technology prohibits a second successful order.
            K5Siege19=nil
            test.squads={}
            tick(sites,24)
            assert(test.grants==2 and K5Siege19.done)
        else
            assert(test.grants==0 and not test.caption)
        end
    end
    local bad={"cpu","coop","over","lost","keep","other","missing","block","error","active",
        "immature","distance","foreign","loss","outage","moved","lostHQ","owner","counter","replaced","rollback"}
    for _,kind in ipairs(bad) do
        setup(7)
        local sites=test.sites
        K5Siege19_Update(sites,8)
        assert(K5Siege19.nest==1)
        test.total=1080
        local at=10
        if kind=="immature" then sites[2].level=2
        elseif kind=="distance" then sites[3].z=30.1
        elseif kind=="foreign" then sites[3].slot=1
        elseif kind=="loss" then test.owner[K5Adapt_Atlas19()[1][1]]=0
        elseif kind=="outage" then at=24
        elseif kind=="rollback" then at=4
        elseif kind=="moved" then sites[2].x=.3
        elseif kind=="lostHQ" then sites[1].bp="tyranids_gaunt_hive"
        elseif kind=="owner" then test.owner[K5Adapt_Atlas19()[8][1]]=12
        elseif kind=="counter" then test.total=0
        elseif kind=="replaced" then sites[2].id=54
        elseif kind=="active" then K5Brood.active=true
        else test[kind]=true end
        K5Siege19_Update(sites,at)
        assert(test.grants==0 and not test.tech[access],kind)
        if kind=="error" then assert(K5Siege19.done and not test.caption) end
    end
    setup(7)
    K5Siege19_Step(test.sites,2)
    test.total=1038
    K5Siege19_Step(test.sites,4)
    K5Siege19_Step({},6)
    assert(not K5Siege19.nest)
    test.total=1040
    K5Siege19_Step(test.sites,8)
    test.total=1042
    K5Siege19_Step(test.sites,10)
    assert(test.grants==0 and K5Siege19.first==1040)
    return 512+table.getn(bad)+1
end
