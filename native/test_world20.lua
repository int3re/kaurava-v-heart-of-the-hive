-- Fake SCAR API for the host process. All engine handles are transient.
function import() end
function Scar_AddInit(fn) end
SCMD_Move=20
SCMD_AttackMove=30
SCMD_Stop=40
local world={}
local function actor(name)
    return {name="tyranids_squad_"..name,owner=71}
end
function Test20_Setup(site)
    local army={actor("hive_tyrant"),actor("builder")}
    if site==34 then
        table.insert(army,actor("warrior"))
        table.insert(army,actor("termagant"))
        table.insert(army,actor("genestealer"))
        table.insert(army,actor("zoanthropes"))
    end
    world={site=site,army=army,groups={},log={},flags={},egroups={}}
    Test23_Scene(world,actor)
    return true
end
function MetaMap_IsCoop() return world.coop or false end
function MetaMap_GetPlayerRaceName() return "tyranids_race" end
function MetaMap_GetDefendingTerritoryIndex() return world.site end
function World_GetPlayerCount() return 5 end
function World_GetPlayerAt(i) return {id=67+i} end
function Cpu_IsCpuPlayer(p) return p.id~=71 and not (p.id==68 and world.human) end
function Player_IsAlive(p) return not world.dead end
function Player_GetRaceName(p) return p.id==71 and "tyranids_race" or "guard_race" end
function Player_GetID(p) return p.id end
function Player_GetSquads(p) assert(p.id==71) return world.army end
function Player_GetStartPosition(p) return {x=42,y=5,z=37} end
function SGroup_Exists(key) return world.groups[key]~=nil end
function SGroup_FromName(key) return assert(world.groups[key]) end
function SGroup_CreateIfNotFound(key) world.groups[key]=world.groups[key] or {key=key} end
function SGroup_Destroy(g) world.groups[g.key]=nil end
function SGroup_Add(g,sq) table.insert(g,sq.actor) end
function SGroup_ContainsSquad(g,sq)
    for _,a in ipairs(g) do if a==sq.actor then return true end end
    return false
end
function SGroup_Count(g) return #g end
function SGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return {actor=assert(g[i])} end
function Squad_GetBlueprintName(sq) return sq.actor.name end
function Squad_IsAttached(sq) return sq.actor.attached or false end
function Squad_GetHealth(sq) return sq.actor.hp or 1000 end
function Squad_GetHealthMax(sq) return 1000 end
function Squad_GetPosition(sq) return {x=sq.actor.x or 0,y=0,z=sq.actor.z or 0} end
function Test20_Shuffle()
    local a=world.army
    a[3],a[4],a[5],a[6]=a[6],a[5],a[3],a[4]
    return true
end
function Test20_Count(total)
    assert(#world.log==total)
    for _,order in ipairs(world.log) do
        assert(order.actor.name=="tyranids_squad_warrior" or order.actor.name=="tyranids_squad_genestealer")
    end
    return true
end
function Test20_Hit()
    world.recruit.hp=541.25
    world.recruit.x=63
    world.recruit.z=-47
    return true
end
function Squad_GetWorldOwner(sq) return sq.actor.owner==nil end
function Squad_GetPlayerOwner(sq) return {id=assert(sq.actor.owner)} end

local function record(p,g,cmd,pos)
    assert(#g==1 and p.id==71 and g[1].owner==71)
    table.insert(world.log,{cmd=cmd,pos=pos,actor=g[1]})
end
function Command_Squad(p,g,cmd) assert(cmd==SCMD_Stop) record(p,g,cmd) end
function Command_SquadPos(p,g,cmd,pos)
    assert(cmd==SCMD_Move or cmd==SCMD_AttackMove)
    assert(math.abs(pos.x)<=126 and math.abs(pos.z)<=(world.square and 126 or 94) and pos.y==5)
    record(p,g,cmd,pos)
end

function Test20_Square()
    world.square=true
    return true
end
function Test20_GridResult()
    assert(#world.log==2 and world.log[1].cmd==SCMD_AttackMove and world.log[2].cmd==SCMD_Stop)
    return true
end
function Test20_Reinforce()
    local a=world.army
    if world.site==34 then
        local dead=table.remove(a)
        for _,g in pairs(world.groups) do if g[1]==dead then table.remove(g) end end
        a[3],a[4]=a[4],a[3]
    end
    local recruited=actor("warrior")
    recruited.name="k5_"..recruited.name
    table.insert(a,1,recruited)
    world.recruit=recruited
    return true
end
function Test20_Block(value) world.recruit.attached=value==1 return true end
function Test20_Check(site,rounds)
    local log=world.log
    local function verify(i,name,cmd,x,z)
        local entry=assert(log[i])
        assert(entry.actor.name==name and entry.cmd==cmd)
        if x then
            assert(math.abs(entry.pos.x-(x-127)*126/127)<0.0001)
            assert(math.abs(entry.pos.z-(z-127)*94/127)<0.0001)
        else assert(not entry.pos) end
    end
    assert(site==world.site and not next(world.groups) and not next(world.egroups))
    if site==34 then
        assert(#log==rounds+3)
        verify(1,"tyranids_squad_termagant",SCMD_Move,2,9)
        verify(2,"k5_tyranids_squad_warrior",SCMD_AttackMove,123,77)
        for i=0,rounds-1 do verify(i+3,"tyranids_squad_warrior",SCMD_Move,i%255,12) end
        verify(rounds+3,"k5_tyranids_squad_warrior",SCMD_Stop)
    else
        assert(#log==1)
        verify(1,"k5_tyranids_squad_warrior",SCMD_Move,0,254)
    end
    return true
end

function Test20_Reject()
    Test20_Setup(34)
    local function bind() return K5Control20_Bind(4,34,1,128,96) end
    local function attempt() return K5Control20_Submit(1,1,0,50,100) end
    assert(not attempt())
    world.coop=true assert(not bind()) world.coop=false
    world.human=true assert(not bind()) world.human=false
    assert(not K5Control20_Bind(4,35,1,128,96))
    assert(bind() and not bind())
    assert(#K5Control20_Roster(1)==4)
    assert(not K5Control20_Submit(2,1,0,50,100))
    assert(not K5Control20_Submit(1,1,0,-1,100))
    assert(not K5Control20_Submit(1,1,0,255,100))
    assert(not K5Control20_Submit(1,1,0,0.2,100))
    assert(not K5Control20_Submit(1,1,2,1,0))
    assert(not K5Control20_Submit(1,1,5,0,0))
    local first=world.army[3]
    first.owner=70 assert(not attempt() and #K5Control20_Sample(1)==18) first.owner=71
    first.attached=true assert(not attempt()) first.attached=false
    world.dead=true assert(not attempt()) world.dead=false
    world.site=35 assert(not attempt()) world.site=34
    assert(not K5Control20_Release(2))
    assert(K5Control20_Release(1) and not attempt() and #world.log==0)
    return true
end
