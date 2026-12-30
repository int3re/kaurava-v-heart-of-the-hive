-- Simulation for links, scars left by a previous garrison and convoy outcomes.
local events,spawns,moves,shots,now,paired,where,defender,city
function import() end
function Scar_AddInit() end
function Scar_AddLoad() end
function MetaMap_IsCoop() return paired end
function MetaMap_GetAttackerRaceIndex() return 7 end
function MetaMap_GetPlayerRaceName() return "tyranids_race" end
function MetaMap_GetDefendingTerritoryIndex() return where end
function MetaMap_GetDefenderRaceName() return defender end
function MetaMap_GetTerritoryOwnerRaceIndex(n) assert(n==34) return city end
function World_GetGameTime() return now end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function World_FXEvent(path,pos) table.insert(events,{path=path,pos=pos}) end
function FOW_RevealArea(x,z,r,t) shots=shots+1 end
function Player_GetStartPosition() return World_Pos(-96,22,-96) end
function SGroup_SetAvgHealth(name,n) spawns[name].hp=n end
function Command_SquadPos(p,g,cmd,pos) moves=moves+1 end
function Cpu_LockSGroup() end
function Cmd_SetStance() end
function Ping_Position() end
local function reset()
    events,spawns,moves,shots,now,paired,where,defender,city={},{},0,0,20,false,35,"tyranids_race",7
    K5Brood={active=false}
    K5FilmNoFX=false
    K5Front19={}
    K5Masts={queue={},territory=35,city=34,posts={},t=4,guard=1}
    K5Masts_Optional=function() return true end
    K5Masts_Post=function(x,z,n) K5Masts.posts[n]={live=true} end
    K5Masts_Objective=function() end
    K5Masts_Troops=function(bp,name,x,z,size)
        assert(not spawns[name])
        local g={bp=bp,x=x,z=z,size=size}
        spawns[name]=g
        return g
    end
end
local function building(id,x,z,level)
    local bp=id==1 and "tyranids_hq_sp_dxp3_player" or "tyranids_gaunt_hive"
    return {id=id,x=x,y=21,z=z,level=level,slot=0,bp=bp}
end
function verifyFront19()
    reset()
    local a,b=building(1,0,0,2),building(2,30,0,2)
    local spans=K5Front_Update19({a,b},now)
    local root=type(K5Front_Root192)=="function"
    assert(table.getn(events)==(root and 3 or 1) and table.getn(spans)==1 and spans[1].x==15)
    assert(K5Eco_Level(World_Pos(15,21,0),{a,b})==0)
    assert(K5Eco_Level(World_Pos(15,21,0),spans)==1)
    assert(K5Film_BaseCapture19(35)==2 and K5Film_BaseCapture19(34)==0)
    now=22 K5Front_Update19({a,b},now) assert(table.getn(events)==(root and 6 or 1))
    now=28 K5Front_Update19({a,b},now) assert(table.getn(events)==(root and 9 or 2))
    now=34 assert(K5Film_BaseCapture19(35)==0)
    a.level=4 b.level=4
    assert(K5Front_Links19({a,b},false)[1].level==2)
    b.slot=1 assert(table.getn(K5Front_Links19({a,b},false))==0)
    b.slot=0 b.x=31 assert(table.getn(K5Front_Links19({a,b},false))==0)
    b.x=10 assert(table.getn(K5Front_Links19({a,b},false))==0)
    b.x=25 b.level=1 assert(table.getn(K5Front_Links19({a,b},false))==0)
    local many={}
    for i=1,64 do table.insert(many,building(i,i*20,0,6)) end
    assert(table.getn(K5Front_Links19(many,false))==8)
    for i=0,6 do
        reset()
        K5Film_BaseRestore19(35,i)
        assert(K5Front19.old==i)
        K5Front_Update19({a},now)
        local bonus=0
        if i>=4 then bonus=1 end
        assert(table.getn(events)==i+bonus)
        assert(K5Film_BaseCapture19(35)==4)
        now=now+8
        K5Front_Update19({building(2,0,0,1)},now)
        assert(table.getn(events)==i+bonus)
    end
    -- The starting HQ can have a larger id than a free garrison or an
    -- auxiliary hive. Prior infestation belongs to the confirmed HQ only.
    reset()
    local original=building(35,-90,-90,1)
    original.bp="tyranids_hq"
    local replacement=building(1,63,75,1)
    K5Film_BaseRestore19(35,3,original.id)
    assert(K5Film_BaseCapture19(35)==3,"lost the previous result before the first sample")
    K5Front_Update19({replacement,original},now)
    assert(#events==3 and events[1].pos.x==-78 and events[1].pos.z==-85,"incorrect HQ")
    now=now+8
    K5Front_Update19({replacement},now)
    assert(#events==3,"scars transferred to a second HQ")
    reset()
    K5Film_BaseRestore19(35,3,false)
    K5Front_Update19({replacement},now)
    assert(#events==0,"ambiguous HQ")
    reset()
    K5Film_BaseRestore19(35,3)
    K5Front_Update19({original},now)
    assert(#events==3)
    now=now+8
    K5Front_Update19({replacement},now)
    assert(#events==3,"unbound legacy scars")
    reset()
    for _,v in ipairs({-1,7,1.3,"6",false}) do K5Film_BaseRestore19(35,v) assert(K5Front19.old==nil) end
    K5Film_BaseRestore19(34,5) assert(K5Front19.old==nil)
    paired=true K5Film_BaseRestore19(35,5) assert(K5Front19.old==nil)
    assert(K5Front_Update19({a},now)==nil)
    paired=false defender="guard_race"
    K5Film_BaseRestore19(35,5) assert(K5Front19.old==nil)
    where=31 K5Film_BaseRestore19(31,2) assert(K5Front19.old==nil)
    assert(K5Front_Update19({a},now)==nil)
    reset()
    local stages={"through","destroyed","cut off","loading"}
    for i,stage in ipairs(stages) do
        K5Port={scheduled=true,evac={done=i<4,stage=stage}}
        assert(K5Front_CityOutcome19()==(i<4 and i or 0))
        K5Port.duo=true assert(K5Front_CityOutcome19()==0)
    end
    for _,v in ipairs({0,1,2,3,7,"error","coop","waiting"}) do
        reset()
        K5Base17_CityOutcome19=function()
            if v=="error" then error("profile") end
            return v=="coop" and 1 or v
        end
        if v=="coop" then K5Masts.duo=true end
        if v=="waiting" then city=1 end
        K5Masts_Setup()
        local actual=(v==1 or v==2 or v==3) and v or 0
        assert(K5Masts.convoy==actual)
        local first=actual>0 and 16+actual or (city==1 and 1 or 0)
        assert(K5Masts.queue[1]==first)
        assert(spawns.sg_k5_battery and spawns.sg_k5_trench1 and spawns.sg_k5_trench2)
        assert((spawns.sg_k5_survivors~=nil)==(city==7 and actual<2))
        K5Front_RearGuard19()
        assert(shots==(actual==1 and 1 or 0))
        if actual==1 then
            local car=spawns.sg_k5_returning_chimera
            assert(car.bp=="guard_squad_chimera" and car.hp==.6 and moves==2)
        else assert(not spawns.sg_k5_returning_chimera) end
    end
    return true
end
