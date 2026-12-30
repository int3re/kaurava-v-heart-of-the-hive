-- Fake SCAR API for the host process. All engine handles are transient.
function import() end
function Scar_AddInit(fn) end
SCMD_Move=20
SCMD_AttackMove=30
SCMD_Stop=40
local world={}
function Camera_GetInputEnabled() return world.input~=false end
function CPath_IsPlaying() return world.track or false end
function Event_IsRunning(fn) return fn==world.activeEvent end
local function actor(name)
    return {name="tyranids_squad_"..name,owner=71}
end
function Test20_Setup(site)
    local army={actor("hive_tyrant"),actor("builder")}
    if site==34 then
        army[1]=actor("hive_tyrant_hg_dxp3")
        army[1].hp=5000
        army[1].maximum=5000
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
function SGroup_Destroy(g)
    if world.failDestroy then world.failDestroy=false error("test release interruption") end
    world.groups[g.key]=nil
end
function Test27_DelayRelease()
    world.failDestroy=true
    return true
end
function Test27_Releasing()
    local s=K5Control20
    return s.active and s.releasing and K5Control20_Player(s)==nil and
           not K5Control20_Submit(s.battle,2,2,0,0)
end
function SGroup_Add(g,sq) table.insert(g,sq.actor) end
function SGroup_ContainsSquad(g,sq)
    if world.calls then world.calls=world.calls+1 end
    for _,a in ipairs(g) do if a==sq.actor then return true end end
    return false
end
function SGroup_Count(g) return table.getn(g) end
function SGroup_CountSpawned(g) return table.getn(g) end
function SGroup_GetSpawnedSquadAt(g,i) return {actor=assert(g[i])} end
-- Separate wrappers for the same actor must yield one local game id.
function Squad_GetGameID(sq)
    local q=sq.actor
    if not q.key then
        world.nextKey=(world.nextKey or 100000)+1
        q.key=world.nextKey
    end
    return q.key
end
function Squad_GetBlueprintName(sq) return sq.actor.name end
function Misc_IsSquadSelected(sq) return sq.actor.chosen==true end
function Test34_Choose(a,b)
    for i,unit in ipairs(world.army) do unit.chosen=i==a or i==b end
    return true
end
function Test39_Wave()
    assert(K5Control20.last==7)
    for i=8,256 do table.insert(world.army,actor("termagant")) end
    return true
end
function Test39_Verify(stop)
    local seen={}
    for i=2,table.getn(world.log) do
        local row=world.log[i]
        assert(row.cmd==SCMD_AttackMove)
        seen[row.actor]=(seen[row.actor] or 0)+1
    end
    for id=1,256 do
        local squad=world.groups[K5Control20.groups[id]][1]
        local count=math.mod(id,2)==1 and stop or 0
        if stop==2 and id==3 then count=1 end
        assert((seen[squad] or 0)==count)
    end
    return true
end

function Test39_Swarm()
    assert(Test20_Setup(34))
    local army={}
    world.army=army
    for i=1,256 do
        local q=actor("hormagaunt")
        q.chosen=true
        table.insert(army,q)
    end
    assert(K5Control20_Bind(4,34,39,128,128))
    local function read(fn,first,last)
        world.calls=0
        local values=fn(39)
        assert(table.getn(values)==last-first+1 and world.calls==table.getn(values))
        for i,v in ipairs(values) do assert(v==i+first-1) end
    end
    read(K5Control20_Roster,1,256)
    for i=1,128 do army[i],army[257-i]=army[257-i],army[i] end
    read(K5Control20_Roster,1,256)
    read(K5Control34_Selected,1,256)
    local original=Squad_GetGameID
    Squad_GetGameID=nil
    assert(table.getn(K5Control20_Roster(39))==256 and table.getn(K5Control34_Selected(39))==256)
    Squad_GetGameID=original
    local old=army[1].key
    for _,bad in ipairs({army[2].key,0/0,-1,"256",0.5}) do
        army[1].key=bad
        assert(not K5Control20_Roster(39) and not K5Control34_Selected(39))
    end
    army[1].key=old
    local current=army[1]
    army[1]=actor("hormagaunt")
    army[1].chosen,army[1].key=true,old
    -- Same engine id, different object, original group still alive.
    assert(not K5Control20_Roster(39) and not K5Control34_Selected(39))
    assert(K5Control20.last==256)
    army[1]=current
    -- Replace a dead squad with a new one reusing its engine id. A command
    -- addressed to the retired grant must not redirect to the replacement.
    local replaced=army[256].key
    table.remove(world.groups[K5Control20.groups[1]])
    army[256]=actor("hormagaunt")
    army[256].chosen,army[256].key=true,replaced
    assert(not K5Control34_Selected(39))
    read(K5Control20_Roster,2,257)
    read(K5Control34_Selected,2,257)
    assert(not K5Control20_Submit(39,1,2,0,0))
    assert(K5Control20_Submit(39,257,2,0,0) and world.log[1].actor==army[256])
    assert(K5Control20_Release(39) and Test27_Release())
    return true
end
function Squad_IsAttached(sq) return sq.actor.attached or false end
function Squad_GetHealth(sq) return sq.actor.hp or 1000 end
function Squad_GetHealthMax(sq) return sq.actor.maximum or 1000 end
function Squad_GetPosition(sq) return {x=sq.actor.x or 0,y=0,z=sq.actor.z or 0} end
-- Numeric fixtures originate from private campaign files on the test host.
-- This game double knows nothing about difficulty or wargear arithmetic.
function Test24_Empty()
    Test20_Setup(35)
    local hero=world.army[1]
    hero.name="tyranids_squad_hive_tyrant_hg_dxp3"
    hero.hp,hero.maximum=4600,6500
    return true
end
function Test24_Setup()
    Test20_Setup(34)
    local names={}
    for name in pairs(K5Control20_Types) do table.insert(names,name) end
    table.sort(names)
    world.army={actor("hive_tyrant_hg_dxp3")}
    for _,name in ipairs(names) do
        table.insert(world.army,{name=name,owner=71})
    end
    return table.getn(world.army)==32
end
function Test24_Unit(id,milli)
    local unit=assert(world.army[id+1])
    unit.maximum=milli/1000
    unit.hp=unit.maximum
    return true
end
function Test24_Wound()
    for i,unit in ipairs(world.army) do
        unit.hp=unit.maximum-(i-1)-0.25
    end
    return true
end

-- Force transient engine faults and make sure no partial frame escapes.
function Test24_Fault(n)
    local hero,first=world.army[1],world.army[2]
    hero.hp,hero.maximum,hero.owner=1.5,5000,71
    first.hp,first.maximum,first.owner=0.25,504,71
    if n==1 then hero.hp=0/0
    elseif n==2 then hero.maximum=1/0
    elseif n==3 then first.hp=1/0
    elseif n==4 then first.maximum=0
    elseif n==5 then first.maximum="504"
    elseif n==6 then hero.hp=0
    elseif n==7 then hero.owner=69
    elseif n==8 then table.insert(world.army,actor("hive_tyrant_hg_dxp3"))
    elseif n==9 then table.remove(world.army)
    elseif n==10 then hero.name="tyranids_squad_hive_tyrant"
    elseif n==11 then hero.name="tyranids_squad_hive_tyrant_hg_dxp3"
    elseif n==12 then first.hp=0
    elseif n==13 then hero.owner=nil
    elseif n~=0 then error("unknown fault") end
    return true
end
function Test20_Shuffle()
    local a=world.army
    a[3],a[4],a[5],a[6]=a[6],a[5],a[3],a[4]
    return true
end
function Test20_Count(total)
    assert(table.getn(world.log)==total)
    for _,order in ipairs(world.log) do
        assert(order.actor.name=="tyranids_squad_warrior" or order.actor.name=="tyranids_squad_genestealer")
    end
    return true
end
-- Single source of health is the host. Simulate a wound, a change in maximum
-- during disconnect, and loss of the commander after the capture.
function Test24_Stage(stage)
    local recruit=world.recruit
    local hero=world.army[2]
    assert(hero.name=="tyranids_squad_hive_tyrant_hg_dxp3")
    if stage==1 then
        recruit.hp,recruit.maximum=1260,1260
    elseif stage==2 then
        recruit.hp,recruit.x,recruit.z=541.25,63,-47
        hero.hp=4000.75
    elseif stage==3 then
        recruit.hp,recruit.maximum=1801.25,2520
        hero.hp,hero.maximum=5200.25,6500
    elseif stage==4 then
        recruit.hp,recruit.maximum=1300,1260
        hero.hp=0
    else error("unknown stage") end
    return true
end
function Squad_GetWorldOwner(sq) return sq.actor.owner==nil end
function Squad_GetPlayerOwner(sq) return {id=assert(sq.actor.owner)} end

local function record(p,g,cmd,pos)
    assert(table.getn(g)==1 and p.id==71 and g[1].owner==71)
    table.insert(world.log,{cmd=cmd,pos=pos,actor=g[1]})
end
function Command_Squad(p,g,cmd) assert(cmd==SCMD_Stop) record(p,g,cmd) end
function Command_SquadPos(p,g,cmd,pos)
    assert(cmd==SCMD_Move or cmd==SCMD_AttackMove)
    if world.width then
        assert(math.abs(pos.x)<=world.width-2 and math.abs(pos.z)<=world.depth-2 and pos.y==5)
    else
        assert(math.abs(pos.x)<=126 and math.abs(pos.z)<=(world.square and 126 or 94) and pos.y==5)
    end
    record(p,g,cmd,pos)
end

function Test20_Square()
    world.square=true
    return true
end
function Test20_GridResult()
    assert(table.getn(world.log)==2 and world.log[1].cmd==SCMD_AttackMove and world.log[2].cmd==SCMD_Stop)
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
        assert(table.getn(log)==rounds+6)
        verify(1,"tyranids_squad_termagant",SCMD_Move,2,9)
        verify(2,"k5_tyranids_squad_warrior",SCMD_AttackMove,123,77)
        for i=0,rounds-1 do verify(i+3,"tyranids_squad_warrior",SCMD_Move,math.mod(i,255),12) end
        verify(rounds+3,"k5_tyranids_squad_warrior",SCMD_Stop)
        verify(rounds+4,"tyranids_squad_warrior",SCMD_AttackMove,190,70)
        verify(rounds+5,"tyranids_squad_genestealer",SCMD_AttackMove,190,70)
        verify(rounds+6,"k5_tyranids_squad_warrior",SCMD_AttackMove,190,70)
    else
        assert(table.getn(log)==1)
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
    assert(table.getn(K5Control20_Roster(1))==4)
    assert(not K5Control20_Submit(2,1,0,50,100))
    assert(not K5Control20_Submit(1,1,0,-1,100))
    assert(not K5Control20_Submit(1,1,0,255,100))
    assert(not K5Control20_Submit(1,1,0,0.2,100))
    assert(not K5Control20_Submit(1,1,2,1,0))
    assert(not K5Control20_Submit(1,1,5,0,0))
    local first=world.army[3]
    first.owner=70 assert(not attempt() and table.getn(K5Control20_Sample(1))==20) first.owner=71
    first.attached=true assert(not attempt()) first.attached=false
    world.dead=true assert(not attempt()) world.dead=false
    world.site=35 assert(not attempt()) world.site=34
    assert(not K5Control20_Release(2))
    assert(K5Control20_Release(1) and not attempt() and table.getn(world.log)==0)
    return true
end

-- Full campaign fixture. Playable units are separate from intro actors.
function Test26_Setup(site,siege)
    Test23_Layout(site)
    if siege==1 then K5Brood=nil end
    EVENTS={}
    for _,k in ipairs({"NIS_Intro","NIS_Opening","NIS_Victory","NIS_Closing","NIS_Outro","Intel"}) do
        EVENTS[k]=function() return k end
    end
    table.insert(world.army,actor("k5nis_termagant"))
    return true
end
function Test26_Shape(x,z)
    world.width=x
    world.depth=z
    return true
end
function Test26_Area(mode)
    local k={"NIS_Intro","NIS_Opening","NIS_Victory","NIS_Closing","NIS_Outro","Intel"}
    world.input=(mode~=1)
    world.track=(mode==2)
    world.activeEvent=EVENTS[k[mode-2]]
    return true
end
function Test26_Point(kind,x,z)
    local names={"strategic_point_flag","strategic_objective_struct","relic_struct"}
    table.insert(world.flags,{kind=assert(names[kind]),x=x,z=z})
    return true
end
function Test26_Soldier(id,x,z)
    assert(Test25_Place(id,0))
    local actor=world.army[id]
    actor.x=x
    actor.z=z
    return true
end
function Test26_BadPosition(case)
    local target=case<=3 and world.army[1] or world.flags[1]
    if case<=3 and not world.okX then world.okX=target.x end
    if case>3 and not world.okZ then world.okZ=target.z end
    local broken={0/0,1/0,-1/0}
    if case<=3 then
        target.x=broken[case]
    else
        world.army[1].x=world.okX
        target.z=broken[case-3] or world.okZ
    end
    return true
end
function Test26_Capture(index)
    local receipt=world.captures[index]
    local flag=world.flags[index]
    assert(table.getn(world.captures)==index and receipt.actor==world.army[1])
    assert(flag==receipt.point and flag.owner==nil)
    flag.owner=71
    return true
end
function Test26_Move(_,x,z)
    local entry=assert(world.log[table.getn(world.log)])
    assert(entry.actor==world.army[1] and entry.cmd==SCMD_AttackMove)
    assert(math.abs(x-entry.pos.x)<0.0001 and math.abs(z-entry.pos.z)<0.0001)
    return true
end
function Test27_OneStop()
    return table.getn(world.log)==1 and world.log[1].cmd==SCMD_Stop and world.log[1].actor==world.army[1]
end
function Test27_InBattle(moves,captures)
    assert(table.getn(world.log)==moves and table.getn(world.captures)==captures)
    return true
end
function Test27_Release()
    return not K5Control20.active and not next(world.groups) and not next(world.egroups)
end
function Test27_Replace()
    local dead=table.remove(world.army,1)
    for _,g in pairs(world.groups) do if g[1]==dead then table.remove(g) end end
    table.insert(world.army,actor("warrior"))
    return true
end
function Test26_Finished(n,moves)
    assert(table.getn(world.captures)==n and table.getn(world.log)==moves)
    assert(not next(world.groups) and not next(world.egroups))
    for _,e in ipairs(world.flags) do assert(e.owner==71) end
    return true
end
