-- Run after the complete generated fortress script and OnGameSetup.
function TestBreakout211(case,first,n,before)
    local enemy="sg_Vect_Objective"
    local status,rules,cells={},{},{}
    local cash,limit,grants,borrows=n,20,0,0
    local build=0
    local normal=case=="cpu" or case=="coop" or case=="defender" or case=="foreign"
    local locked={}
    local others={"tyranids_gaunt_hive","tyranids_xeno_hive","tyranids_warrior_hive",
                  "tyranids_capillary_tower","tyranids_digest_pool","tyranids_relic_hive",
                  "tyranids_carnifex_hive","tyranids_adv_magma_vent","tyranids_spore_chimney",
                  "tyranids_squad_ripperswarm_global","tyranids_squad_spore_cluster_orbit"}
    function Player_RestrictBuilding(p,bp) assert(p==0 and not locked[bp]) locked[bp]=true end
    function Player_UnRestrictBuilding(p,bp)
        assert(p==0 and locked[bp],bp)
        locked[bp]=nil
        unlocked[bp]=true
    end
    Player_RestrictSquad,Player_UnRestrictSquad=Player_RestrictBuilding,Player_UnRestrictBuilding
    local function verifyLocks(expect)
        for i=1,table.getn(others) do assert((locked[others[i]]==true)==expect,others[i]) end
    end
    local interval=Rule_AddInterval
    OS_Complete=2
    RT_Faith,RT_Requisition,RT_Power=4,1,2
    MAT_Player,MUT_Addition=1,2
    function Player_GetRaceName(p) assert(p==0) return case=="foreign" and "ork_race" or race end
    function MetaMap_GetAttackerRaceName() return case=="defender" and "guard_race" or race end
    function MetaMap_IsCoop() return case=="coop" end
    function Cpu_IsCpuPlayer(p) return case=="cpu" end
    function Player_GetResource(p,k)
        if k==RT_Requisition then return first==9 and 2200 or 1000 end
        assert(p==0 and k==4)
        return cash
    end
    function Player_SetResource(p,k,value)
        if k~=RT_Faith then return end
        assert(p==0 and value==20)
        cash=value
    end
    function Player_AddResource(p,k,value)
        if k~=RT_Faith then return end
        assert(p==0 and value>0 and value+cash==60)
        grants=grants+1
        cash=math.min(cash+value,limit)
    end
    function Modifier_Create(a,key,b,exclusive,amount,target)
        if key=="resource_per_tick_faith_modifier" then return key end
        assert(a==1 and b==2 and exclusive==false and target=="")
        assert(key=="faith_max_modifier" and amount==60)
        return key
    end
    function Modifier_ApplyToPlayer(m,p)
        if m=="resource_per_tick_faith_modifier" then return 801 end
        assert(m=="faith_max_modifier" and p==0)
        limit=limit+60
        borrows=borrows+1
        return 800
    end
    function Modifier_Exists(id) return id==800 and limit==80 end
    function Modifier_Remove(id) assert(id==800 and limit==80) limit=20 end
    function Rule_AddInterval(f,t)
        if f==Rule_GameOver then interval(f,t) end
        rules[f]=true
    end
    function Rule_Remove(f) rules[f]=nil end
    function Rule_AddOneShot(f,t)
        if f==Rule_EndGame_Actual_Victory then assert(t==5 and not finish) finish=f end
    end
    function Objective_Exists(id) return status[id]~=nil end
    function Objective_GetState(id) return status[id] end
    function Objective_SubAdd(o) assert(not status[o.title_id]) status[o.title_id]=1 end
    Util_ObjectiveCreate=Objective_SubAdd
    function Util_ObjectiveComplete(id) assert(status[id]==1) status[id]=2 end
    Objective_SetDefaultPrimary,World_EnablePlayerToPlayerFOW,Ping_Marker=noop,noop,noop
    function Objective_PingMarker(id,marker) return marker end
    function Objective_PingPosition(id,pos) assert(pos=="vect") return 810 end
    function Objective_PingRemove(id,ping) assert(ping) end
    function SGroup_GetPosition(g) assert(g==enemy and groups[g]) return "vect" end
    function EGroup_Count(g)
        for i=1,10 do
            if g=="eg_prisonerCage_"..i then
                if cells[i] then return 0 end
                return 1
            end
        end
        return 1
    end
    function EGroup_ContainsBlueprints(_,bps)
        assert(bps[1]=="tyranids_hq")
        return build>0
    end
    function EGroup_GetName(name) return name end
    function EGroup_CreateFromEGroup(_,_,bp) assert(bp=="tyranids_hq") end
    function Entity_GetBuildingProgress() return build end
    function Entity_CreateBuildingMarker() error("automatic HQ placement") end
    Entity_CreateBuildingPosition=Entity_CreateBuildingMarker
    Rule_SetupMusicPlaylist,Rule_Create_All_Ai_Initial_Units,Rule_UI_Game_Timer=noop,noop,noop
    Tyranids_Players_Number,g_TyranidsPlayersIDs=1,{0}
    g_TyranidsBuildersSGroupIDs,g_TyranidsBuildersIDs,g_TyranidsBuildersPOS={},{},{}
    function World_GetPlayerIndex(p) assert(p==0) return 0 end
    function Player_GetStartPosition(p) return "home" end
    function Squad_GetPosition(sq) return "home" end
    function SGroup_ForEach(g,f) for i=1,table.getn(g) do f(g,i,g[i]) end end
    function SGroup_IsEmpty(name) return SGroup_Count(name)==0 end
    Util_CreateSquadsAtPosition=Util_CreateSquadsAtMarker
    function Objective_ShowScreen() end
    g_prisonerCage_numFreed,g_ie_FirstCage_Played,g_ie_FreeMostTroops_Played=0,false,false
    g_array_prisonerCage_freed={}
    for i=1,10 do g_array_prisonerCage_freed[i]=false end
    g_PrimaryObjectives,g_playerHQ_built=0,false
    if before then
        Influence_StartingResAndBuilders()
        assert(cash==20)
        cash=n
    end
    Rule_GameStart()
    assert(rules[Rule_EstablishBaseOfOperation_Objective])
    if not before then Influence_StartingResAndBuilders() end
    local fleet="tyranids_squad_woth"
    assert(groups.sg_builder0==fleet and g_TyranidsBuildersIDs[0]==fleet)
    Rule_EstablishBaseOfOperation_Objective()
    if normal then
        assert(locked.tyranids_hq and not K5Breakout211 and grants==0)
        assert(rules[Rule_FreeBuilders_Objective] and not rules[Rule_BuildHQ_Objective])
        Rule_FreeBuilders_Objective()
        cells[1]=true
        Rule_PrisonerCage_FreeCage()
        Rule_FreeBuilders_Objective()
        assert(not rules[Rule_BuildHQ_Objective])
        cells[first==0 and 7 or first]=true
        Rule_PrisonerCage_FreeCage()
        Rule_FreeBuilders_Objective()
        assert(rules[Rule_BuildHQ_Objective])
        Rule_BuildHQ_Objective()
        assert(unlocked.tyranids_hq and cash==20 and limit==20 and grants==0)
        verifyLocks(false)
        return
    end
    local budget=math.max(60,n)
    local count=budget>n and 1 or 0
    assert(cash==budget and grants==count and borrows==1 and limit==80)
    assert(not locked.tyranids_hq and not unlocked.tyranids_hq)
    assert(rules[Rule_BuildHQ_Objective] and rules[Rule_FreeTroops_Objective])
    assert(not rules[Rule_FreeBuilders_Objective] and not rules[Rule_EndGame_Defeat_Builders])
    assert(Objective_EstablishBaseOfOperation.help_tip_id==18145809)
    assert(Objective_BuildHQ.short_desc_id==18145810)
    playing=true
    Rule_BuildHQ_Objective()
    assert(not status[Objective_BuildHQ.title_id])
    playing=false
    Rule_BuildHQ_Objective()
    Rule_FreeTroops_Objective()
    assert(status[Objective_BuildHQ.title_id] and not status[Objective_FreeBuilders.title_id])
    assert(not g_player_hq_created and not rules[Rule_KillVect_Objective])
    verifyLocks(true)
    if case=="defeat" then
        hasBuildings,hasSquads=false,false
        Rule_EndGame_Defeat()
        assert(limit==20 and defeated)
        verifyLocks(false)
        return
    end
    if first>0 then
        cells[first]=true
        Rule_PrisonerCage_FreeCage()
        for i=1,10 do cells[i]=true end
        Rule_PrisonerCage_FreeCage()
        Rule_FreeTroops_Objective()
        assert(status[Objective_FreeTroops.title_id]==2)
        assert(groups.sg_player_freePrisoner1 and g_prisonerCage_numFreed==10)
        for i=7,9 do assert(not groups["sg_player_freePrisoner"..i]) end
    end
    local ships=0
    for i=1,table.getn(army) do if army[i]==fleet then ships=ships+1 end end
    assert(ships==1 and not defeated)
    for i=1,100 do Rule_BuildHQ_Objective() end
    assert(cash==budget and grants==count and forward==0 and not g_player_hq_created)
    verifyLocks(true)
    if case=="cancel" or case=="destroy" or case=="refund" then
        cash,build=0,.2
        Rule_BuildHQ_Objective()
        assert(cash==0 and grants==count)
        cash=case=="cancel" and 45 or case=="refund" and 60 or 0
        build=0
        for i=1,10 do Rule_BuildHQ_Objective() end
        count=count+(case=="refund" and 0 or 1)
        assert(cash==60 and grants==count and forward==0)
        verifyLocks(true)
    end
    cash=cash-60
    build=.3
    for i=1,50 do Rule_BuildHQ_Objective() end
    assert(forward==0 and cash==math.max(0,n-60) and grants==count)
    verifyLocks(true)
    build=1
    Rule_BuildHQ_Objective()
    verifyLocks(false)
    Rule_BuildHQ_Objective()
    assert(limit==20 and g_player_hq_created and g_playerHQ_built and forward==1)
    assert(not rules[Rule_BuildHQ_Objective] and not rules[Rule_EndGame_Defeat_Builders])
    if case~="early" then groups[enemy]="vect" end
    Rule_EstablishBaseOfOperation_Objective()
    assert(rules[Rule_KillVect_Objective] and not finish)
    Rule_KillVect_Objective()
    if case~="early" then
        Rule_KillVect_Objective()
        assert(not finish)
        groups[enemy]=nil
    end
    Rule_KillVect_Objective()
    assert(not rules[Rule_KillVect_Objective] and finish==Rule_EndGame_Actual_Victory)
    finish()
    assert(scene=="NIS_Victory" and not ended)
    nextEvent()
    assert(not ended)
    playing=false
    nextEvent()
    assert(ended and not defeated)
    if first==0 then assert(g_prisonerCage_numFreed==0) end
end
