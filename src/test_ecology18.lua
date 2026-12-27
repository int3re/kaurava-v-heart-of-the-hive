local me,foe,now,paired,finished,site,live,amount,hits,kills,log,mode
function import() end
function Scar_AddInit(f) end
function Scar_AddLoad(f) end
function World_GetGameTime() return now end
function World_GetPlayerCount() return 2 end
function World_GetPlayerAt(i) if i==0 then return me else return foe end end
function World_IsGameOver() return finished end
function World_OwnsEntity(e) return e.neutral end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function World_FXEvent(path,pos)
    local key=string.sub(path,20)
    if mode=="decal_error" or (mode=="fx_error" and key=="mend") then error("missing spray") end
    log[key]=(log[key] or 0)+1
end
function Rule_Remove(f) assert(live==f) live=nil end
function Rule_Exists(f) return live==f end
function Rule_AddInterval(f,t) assert(not live and t==2) live=f end
function MetaMap_IsCoop() return paired end
function MetaMap_GetPlayerRaceName() return me.race end
function MetaMap_GetDefendingTerritoryIndex() return site end
function Cpu_IsCpuPlayer(p) return p.ai end
function Player_GetRaceName(p) return p.race end
function Player_IsAlive(p) return p.alive end
function Player_GetID(p) return p.id end
function Player_GetEntities(p) return p.entities end
function EGroup_GetSpawnedEntityAt(g,i) return g[i] end
function EGroup_CountSpawned(g) return table.getn(g) end
function Entity_GetPlayerOwner(e) return e.owner end
function Entity_GetBlueprintName(e) return e.bp end
function Entity_GetGameID(e) return e.id end
function Entity_IsBuilding(e) return e.structure end
function Entity_GetBuildingProgress(e) return e.complete end
function Entity_IsRelocating(e) return e.moving end
function Entity_GetPosition(e) return e end
function Entity_GetHealth(e) return e.hp end
function Entity_GetHealthMax(e) return e.cap end
function Entity_GetHealthInvulnerable(e) return e.immune end
function Entity_HasSquad(e) return e.squad~=nil end
function Entity_GetSquad(e) return e.squad end
function Squad_IsUnderAttack(s) return s.hit end
function Entity_IsUnderAttack(e) return e.hit end
function Entity_SetHealth(e,f)
    assert(not e.structure and e.owner==me and e.hp>0 and f<=1 and f*e.cap>e.hp)
    e.hp=f*e.cap
    hits=hits+1
end
RT_Requisition=17
function Stats_PlayerUnitsKilled(id)
    assert(id==me.id)
    if mode=="stats_error" then error("unavailable stats") end
    return kills
end
function Player_AddResource(p,key,n)
    assert(p==me and key==RT_Requisition and n>0 and n<=8)
    amount=amount+n
end

local function add(kind,x,building)
    local id=10+table.getn(me.entities)
    local e={id=id,owner=me,bp=kind,x=x,y=10,z=0,hp=50,cap=100,squad={},
             structure=building,complete=1}
    table.insert(me.entities,e)
    return e
end
local function run(start,finish)
    for t=start,finish,2 do
        now=t
        live()
        assert(not K5Eco.paused)
    end
end
local function close(x,y) return math.abs(x-y)<0.0001 end

function verifyEco(case)
    me={id=1004,race="tyranids_race",alive=true,entities={}}
    foe={id=1002,race="tyranids_race",alive=true,entities={},ai=true}
    mode,site,now,finished,paired,amount,hits,kills,log=case,-1,0,false,false,0,0,93,{}
    for i=0,120 do if K5HQ17_Ordinary(i) then site=i break end end
    assert(site>=0)
    local base=add("tyranids_hq",0,true)
    local a=add("tyranids_hive_tyrant_hg_dxp3",6,false)
    if case=="no_fx" then World_FXEvent=nil end
    K5Film_Init()
    if case=="decal_error" or case=="no_fx" then
        run(0,8) return hits==3 and K5FilmNoFX and not log.mend
    elseif case=="alone" or case=="fx_error" then
        run(0,2) assert(a.hp==50)
        run(4,4) return close(a.hp,50.5) and hits==1 and (case=="fx_error" or log.mend==1)
    elseif case=="combat" then
        run(0,2) a.hit=true run(4,4) a.hit=false
        run(6,8) a.squad.hit=true run(10,10) a.squad.hit=false
        run(12,14) a.hp=35 run(16,18) assert(hits==0)
        run(20,20) return close(a.hp,35.5)
    elseif case=="range" then
        a.z=.01 run(0,4) a.z=0 run(6,8)
        a.x=-7 run(10,10) a.x=1 run(12,14)
        assert(hits==0) run(16,16) return hits==1
    elseif case=="max" then
        a.hp=99.99 run(0,12) return hits==1 and a.hp==100
    elseif case=="commander" then
        a.hp=1000 a.cap=6250 run(0,4) return close(a.hp,1003)
    elseif case=="invalid" then
        a.hp=0
        add("tyranids_warrior",3,false).neutral=true
        add("tyranids_hormagaunt",3,false).owner=foe
        add("tyranids_hormagaunt",3,false).squad=nil
        add("tyranids_warrior",3,false).immune=true
        add("tyranids_spore_cluster",3,false)
        add("guard_guardsman",3,false)
        add("k5_queen_nest",3,true)
        run(0,12) return hits==0 and base.hp==50
    elseif case=="remove" then
        run(0,2) base.complete=.99 run(4,4) base.complete=1
        run(6,8) base.moving=true run(10,10) base.moving=false
        run(12,14) base.hp=0 run(16,22)
        return hits==0 and not next(K5Eco.rest)
    elseif case=="saved" then
        run(0,2) K5Film_Init() run(4,6) assert(hits==0)
        run(8,8) run(8,8) return hits==1
    elseif case=="end" then
        run(0,2) finished=true run(4,4) return hits==0 and not live and not next(K5Eco.rest)
    elseif case=="many" then
        for i=1,20 do add("tyranids_warrior",3,false) end
        run(0,4) return hits==21 and log.mend==3
    end
    local pool=add("tyranids_digest_pool",8,true)
    local node=add("tyranids_gaunt_hive",14,true)
    if case=="paired" then paired=true
    elseif case=="second" then foe.ai=false
    elseif case=="stronghold" then site=-1
    elseif case=="ai" then me.ai=true
    elseif case=="other" then me.race="ork_race"
    elseif case=="out" then me.alive=false
    elseif case=="partner" then K5Brood.active=true
    elseif case=="thin" then node.x=39
    elseif case=="far" then node.x=38
    elseif case=="stats_error" or case=="nostats" then
        if case=="nostats" then Stats_PlayerUnitsKilled=nil end
        run(0,18) kills=125 run(20,26) return hits>0 and amount==0
    elseif case=="lost_input" then
        run(0,18) kills=140 run(25,33)
        return hits>0 and amount==0
    elseif case=="density" then
        for i=1,7 do add("tyranids_gaunt_hive",i*2,true) end
        run(0,40) local before=a.hp
        run(42,42) return close(a.hp-before,1.75) and log.bloom==18
    elseif case=="kill" or case=="reset" or case=="loss" or case=="reload" or case=="caps" then
        if case=="caps" then add("tyranids_digest_pool",-4,true) end
        run(0,14) kills=120 run(16,16) assert(amount==0)
        kills=125 run(18,20)
        if case=="kill" then
            run(22,24) assert(amount==5 and log.digest==1)
            run(26,34) return amount==5
        elseif case=="reset" then kills=3
        elseif case=="loss" then node.hp=0
        elseif case=="reload" then K5Film_Init()
        else
            kills=275 run(22,32) return amount==8 and log.digest==1
        end
        run(22,36) return amount==0
    end
    run(0,18) kills=130 run(20,26)
    if case=="thin" or case=="far" then
        return hits>0 and ((case=="thin" and amount==0) or (case=="far" and amount==8))
    end
    return amount==0 and hits==0
end
