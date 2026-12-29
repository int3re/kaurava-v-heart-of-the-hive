-- Each case has a new Lua VM. Mirror the save game's named groups, restore
-- scalar SCAR state, and issue fresh handles for the same player after load.
local start,tick,problem,onload
local human,enemy,players
local groups,tech,paid={},{},{}
local site,strong,coop,over,task
local attacker,defender="tyranids_race","guard_race"
local active="zz_k5_mother_access"
local first="zz_k5_mother_first"
local last="zz_k5_mother_empty"
local count,born=0,0
local cap,current=14,10
local mother
RS_Complete=42
CT_SquadCap=9
SQUADSTATEID_Idle=2

function import() end
function print(s)
    if type(s)=="string" and string.find(s,"K5Mother19 disabled",1,true) then problem=s end
end
function Scar_AddInit(fn) if fn==K5M19_Init then start=fn end end
function Scar_AddLoad(fn) if fn==K5M19_Load then onload=fn end end
function Rule_Exists(fn) return fn==tick end
function Rule_AddInterval(fn,secs) assert(not tick and secs==3 and fn==K5M19_Tick) tick=fn end
function Rule_Remove(fn) assert(fn==tick) tick=nil end
function MetaMap_IsCoop() return coop end
function MetaMap_GetAttackerRaceName() return attacker end
function MetaMap_GetDefenderRaceName() return defender end
function MetaMap_GetPlayerRaceName() return human.race end
function MetaMap_GetDefendingTerritoryIndex() return site end
function MetaMap_IsTerritoryStronghold() return strong end
function World_GetPlayerCount() return #players end
function World_GetPlayerAt(i) return assert(players[i+1]) end
function World_IsGameOver() return over end
function Cpu_IsCpuPlayer(p) return p.cpu end
function Player_GetRaceName(p) return p.race end
function Player_GetID(p) return p.id end
function Player_IsAlive(p) return p.alive end
function Player_GetResearchState(p,k)
    assert(p==human and (k==active or k==first or k==last))
    if task=="not_research" and k==first then return nil end
    return tech[k] or 2
end
function Player_GrantResearch(p,k)
    assert(p==human and not tech[k] and (k==active or k==first or k==last))
    assert(not paid[k])
    if (task=="grant_denied" and k==active) or (task=="charge_denied" and k==first) then return end
    tech[k]=RS_Complete
    paid[k]=true
end
function Player_GetSquads(p) assert(p==human) return human.army end
function Player_GetMaxSquadCap(p,c) assert(p==human and c==CT_SquadCap) return cap end
function Player_GetCurrentSquadCap(p,c) assert(p==human and c==CT_SquadCap) return current end
function SGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return assert(g[i]) end
function SGroup_Exists(key) return groups[key]~=nil end
function SGroup_Create(key) assert(not groups[key]) groups[key]={} return groups[key] end
function SGroup_FromName(key) return assert(groups[key]) end
function SGroup_ContainsSquad(g,q) return g[1]==q end
function SGroup_Clear(g) for k in pairs(g) do g[k]=nil end end
function SGroup_Add(g,q) assert(#g==0) table.insert(g,q) end
function Squad_GetBlueprintName(q) return q.bp end
function Squad_GetHealth(q) return q.hp end
function Squad_GetPlayerOwner(q) return q.owner end
function Squad_GetActiveCommand(q) return q.command end
function Squad_IsUnderAttack(q) return q.hit end
function Squad_GetPosition(q) return q.pos end
function Squad_Create(bp,p,pos,n)
    assert(bp=="tyranids_squad_termagant" and p==human and pos==mother.pos and n==6)
    assert(mother.hp>0 and mother.owner==human and mother.command==SQUADSTATEID_Idle and not mother.hit)
    assert(current+2<=cap and count<=1)
    assert(tech[active] and tech[count==0 and first or last])
    count=count+1
    if task=="no_create" then return nil end
    return {owner=p,bp=bp,hp=600}
end
function Squad_Spawn(q,pos)
    assert(q.owner==human and pos==mother.pos)
    born=born+1
    current=current+2
    table.insert(human.army,q)
    if task=="post_spawn_error" then error("engine") end
end

local function wait(n)
    for i=1,n do
        if not tick then break end
        tick()
    end
    assert(not problem or task=="post_spawn_error",problem)
end

local function hire()
    mother={bp="zz_k5_tervigon_squad",hp=2400,owner=human,command=SQUADSTATEID_Idle,
            pos={x=18,y=0,z=21},hit=false}
    human.army[1]=mother
end

local function reload(restore)
    local p=human
    human={id=p.id,race=p.race,cpu=p.cpu,alive=p.alive,army=p.army}
    players[1]=human
    for _,q in pairs(human.army) do q.owner=human end
    if not restore then
        tick=nil
        K5Mother19=nil
    elseif K5Mother19 then
        local state={}
        for k,v in pairs(K5Mother19) do
            assert(type(v)=="number" or type(v)=="boolean","no saved handles")
            state[k]=v
        end
        K5Mother19=state
    end
    start()
end

function testMother19(case,territory,enabled)
    human={id=7,race="tyranids_race",cpu=false,alive=true,army={}}
    enemy={id=19,race="guard_race",cpu=true,alive=true,army={}}
    players={human,enemy}
    task,site,strong,coop,over=case,territory,false,false,false
    K5Brood={active=false}
    if not K5HQ17_Ordinary then
        function K5HQ17_Ordinary(id) return enabled and id==territory end
    end
    assert(start and not K5Mother19)
    if case=="coop" then coop=true
    elseif case=="unknown_coop" then coop=nil
    elseif case=="active" then K5Brood.active=true
    elseif case=="ally" then players[2].cpu=false
    elseif case=="defence" then attacker,defender=defender,attacker
    elseif case=="mirror" then defender=attacker
    elseif case=="wrong_battle" then attacker="ork_race"
    elseif case=="no_attacker" then attacker=nil
    elseif case=="stronghold" then strong=true
    elseif case=="wrong_race" then human.race="ork_race"
    elseif case=="cpu" then human.cpu=true
    elseif case=="lost" then human.alive=false
    elseif case=="missing" then Player_GrantResearch=nil
    elseif case=="no_cap" then CT_SquadCap=nil
    elseif case=="no_spawn" then Squad_Spawn=nil
    elseif case=="already_empty" then tech[active]=RS_Complete tech[first]=RS_Complete tech[last]=RS_Complete
    end
    start()
    start()
    if case=="map" then
        wait(20)
        assert((tech[active]~=nil)==enabled and (tick~=nil)==enabled and count==0)
        return true
    elseif case=="coop" or case=="unknown_coop" or case=="active" or case=="ally" or
           case=="mirror" or case=="wrong_battle" or case=="no_attacker" or case=="stronghold" or
           case=="wrong_race" or case=="cpu" or case=="lost" or case=="missing" or
           case=="no_cap" or case=="no_spawn" or case=="grant_denied" or
           case=="not_research" or case=="already_empty" then
        wait(1000)
        assert(not paid[active] and not tick and born==0)
        return true
    end
    wait(50)
    assert(tech[active] and not tech[first] and born==0)
    hire()
    wait(25)
    assert(born==0 and K5Mother19.elapsed==72)
    if case=="capfull" then
        current=13
        wait(100)
        assert(born==0 and not paid[first])
        current=10
    elseif case=="battle" then
        mother.command=4
        wait(60)
        mother.command=SQUADSTATEID_Idle
        mother.hit=true
        wait(60)
        assert(born==0 and not paid[first])
        mother.hit=false
    elseif case=="replaced" then
        hire()
        wait(25)
        assert(born==0 and K5Mother19.elapsed==72)
    elseif case=="id_change" then human.id=21
    elseif case=="site_change" then site=35
    elseif case=="dead" then mother.hp=0
    elseif case=="stolen" then mother.owner=enemy
    elseif case=="other" then mother.bp="tyranids_squad_carnifex_skiller"
    elseif case=="duplicate" then table.insert(human.army,mother)
    elseif case=="no_pos" then mother.pos=nil
    elseif case=="defeated" then human.alive=false
    elseif case=="now_coop" then coop=true
    elseif case=="finished" then over=true
    elseif case=="reload" then reload(true)
    elseif case=="interval" or case=="interval_exit" or case=="interval_moved" or case=="interval_owner" then
        tick=nil
        reload(true)
        if case=="interval_exit" then over=true end
        if case=="interval_moved" then site=35 end
        if case=="interval_owner" then human.id=21 end
        assert(onload,"missing brood mother load callback")
        onload()
        onload()
        assert(K5Mother19.elapsed==72 and born==0)
        if case~="interval" then assert(not tick) return true end
        assert(tick==K5M19_Tick)
    end
    if case=="id_change" or case=="site_change" or case=="dead" or case=="stolen" or
       case=="other" or case=="duplicate" or case=="no_pos" or case=="defeated" or
       case=="now_coop" or case=="finished" or case=="charge_denied" then
        wait(999)
        assert(not paid[first] and born==0 and count==0)
        return true
    end
    wait(1)
    if case=="no_create" or case=="post_spawn_error" then
        wait(999)
        assert(tech[first] and count==1 and not tick)
        assert(born==(case=="no_create" and 0 or 1))
        return true
    end
    assert(count==1 and born==1 and tech[first] and not tech[last])
    if case=="reload" then reload(true)
    elseif case=="interval" then
        tick=nil
        reload(true)
        onload()
        onload()
        assert(tick==K5M19_Tick and K5Mother19.elapsed==0 and K5Mother19.used)
    elseif case=="lost_script" then reload(false)
    elseif case=="lost_marker" then
        tech[first]=nil
        wait(200)
        assert(not tick and born==1)
        return true
    elseif case=="rebuy" then
        mother.hp=0
        wait(100)
        hire()
        wait(1)
    end
    wait(24)
    assert(born==1)
    wait(1)
    assert(count==2 and born==2 and current==14 and tech[last] and not tick)
    reload(true)
    if case=="interval" then onload() assert(not tick) end
    wait(300)
    hire()
    current=0
    reload(false)
    wait(300)
    assert(count==2 and born==2 and not tick)
    return true
end
