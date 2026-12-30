local times,live,log,world,done,selected,mode,loads,inits
local fault
function print(message) fault=message end
local function unit(i,x,z)
    return {id=i,x=x,y=10,z=z,kind="tyranids_gaunt_hive",hp=10,
            progress=1,owner=world[1],building=true}
end
function import() end
function Scar_AddInit(f) inits=inits or {} table.insert(inits,f) end
function Scar_AddLoad(f) loads=loads or {} table.insert(loads,f) end
function World_GetGameTime() return times end
function World_IsGameOver() return done end
function MetaMap_GetPlayerRaceName()
    if mode=="skirmish" then error("outside campaign") end
    return selected
end
function World_GetPlayerCount() return table.getn(world) end
function World_GetPlayerAt(i) return world[i+1] end
function Player_IsAlive(p) return p.alive end
function Player_GetRaceName(p) return p.race end
function Player_GetID(p) return p.id end
function Cpu_IsCpuPlayer(p) return p.cpu end
function Player_GetEntities(p) return p.entities end
function EGroup_CountSpawned(g) return table.getn(g) end
function EGroup_GetSpawnedEntityAt(g,i) return g[i] end
function Entity_IsBuilding(e) return e.building end
function Entity_GetBlueprintName(e) return e.kind end
function Entity_GetHealth(e) return e.hp end
function Entity_GetBuildingProgress(e) return e.progress end
function Entity_IsRelocating(e) return e.moving end
function World_OwnsEntity(e) return e.neutral end
function Entity_GetPlayerOwner(e) return e.owner end
function Entity_GetGameID(e) return e.id end
function Entity_GetPosition(e) return e end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function Rule_Exists(f) return live==f end
function Rule_AddInterval(f,i)
    assert(not live and f==K5Film_Tick and i==2)
    live=f
end
function Rule_Remove(f) assert(live==f) live=nil end
function World_FXEvent(path,pos)
    if mode=="error" then error("unavailable effect") end
    local _,_,variant,stage=string.find(path,"^data:Art/Events/k5/resin_([01])_([1-6])$")
    assert(stage and variant and pos.y==10)
    table.insert(log,{x=pos.x,level=tonumber(stage),variant=tonumber(variant)})
end
local function tick(now,count)
    log={}
    times=now
    live()
    assert(table.getn(log)==count)
    return log
end
function verifyResin(test)
    mode=test
    world={{id=10,alive=true,race="tyranids_race",cpu=false,entities={}},
           {id=30,alive=true,race="guard_race",cpu=true,entities={}}}
    local p=world[1]
    local list=p.entities
    local a=unit(11,0,0)
    list[1]=a
    selected=p.race
    times,live,done=0,nil,false
    if mode=="other" then selected="ork_race" end
    if mode=="no_fx" then World_FXEvent=nil end
    K5Film_Init()
    if mode=="other" or mode=="skirmish" then return not live end
    K5Film_Init()
    assert(live)
    if mode=="no_fx" then tick(0,0) return live and K5FilmNoFX end
    if mode=="error" then tick(0,0) return live and K5FilmNoFX and fault and string.find(fault,"unavailable effect")~=nil end
    if mode=="end" then done=true tick(0,0) return not live end
    if mode=="alone" then
        tick(0,1) tick(2,0) tick(6,0)
        return tick(8,1)[1].level==1
    elseif mode=="stagger" then
        -- A newly finished hive must not restart its neighbour's fade ramp.
        assert(tick(0,1)[1].x==0)
        list[2]=unit(12,18,0)
        assert(tick(4,1)[1].x==18)
        for i=1,6 do
            local x=tick(i*8,1)[1]
            local y=tick(i*8+4,1)[1]
            assert(x.x==0 and y.x==18 and x.level==2 and y.level==2)
        end
        a.hp=0 tick(56,0)
        return tick(60,1)[1].level==1
    elseif mode=="reorder" then
        -- The engine may enumerate structures in a different order after a
        -- load. Keep the same root drawing at each building as it matures.
        local b=unit(12,18,0)
        list[2]=b
        local first=tick(0,2)
        assert(first[1].variant~=first[2].variant)
        p.entities={b,a}
        K5Film_Init()
        tick(6,0)
        local next=tick(8,2)
        return next[1].variant==first[2].variant and next[2].variant==first[1].variant
            and next[1].level==2 and next[2].level==2
    elseif mode=="levels" or mode=="loss" then
        for i=2,7 do list[i]=unit(i,i,0) end
        for i=1,6 do assert(tick((i-1)*8,7)[1].level==i) end
        assert(tick(48,7)[1].level==6)
        if mode=="loss" then
            p.entities={a}
            for i=1,5 do assert(tick(48+8*i,1)[1].level==6-i) end
            a.hp=0 tick(96,0)
            for _,_ in pairs(K5FilmStages) do return false end
        end
    elseif mode=="range" then
        list[2]=unit(12,30,0)
        list[3]=unit(13,-30.01,0)
        tick(0,3)
        local result=tick(8,3)
        return result[1].level==2 and result[2].level==2 and result[3].level==1
    elseif mode=="loaded" then
        tick(0,1) live=nil
        for _,f in ipairs(loads) do if f==K5Film_Init then f() end end
        tick(2,0) tick(8,1)
        return tick(0,1)[1].level==1
    elseif mode=="building" then
        a.progress=.999 tick(0,0)
        a.progress=1 tick(2,1)
        a.moving=true tick(10,0)
        a.moving=false a.x=89
        return tick(12,1)[1].x==89
    elseif mode=="owners" then
        a.neutral=true tick(0,0) a.neutral=false
        a.owner=world[2] tick(8,0) a.owner=p
        p.cpu=true tick(16,0) p.cpu=false
        p.alive=false tick(24,0) p.alive=true
        a.building=false tick(32,0) a.building=true
        a.kind="k5_queen_nest" tick(40,0)
        a.kind="tyranids_hq_sp_dxp3_player" tick(48,1)
    elseif mode=="cap" then
        for i=2,128 do list[i]=unit(100+i,i,0) end
        local scans=0
        local count=K5Film_Count194 or K5Film_Level
        local function measured(site,sites)
            scans=scans+1
            return count(site,sites)
        end
        if K5Film_Count194 then K5Film_Count194=measured else K5Film_Level=measured end
        tick(0,64) tick(2,0) tick(8,64)
        for i=2,7 do
            list[1],list[64]=list[64],list[1]
            local rows=tick(8*i,64)
            for _,r in ipairs(rows) do assert(r.level==math.min(i+1,6)) end
        end
        densityStats=scans.." density scans for 64 buildings across 8 pulses"
        assert(scans==(K5Film_Count194 and 64 or 512))
        -- Membership changes at the cap: replacing the first 63 neighbours
        -- with distant buildings must update the surviving site's target.
        for i=2,64 do list[i].x=1000+i end
        tick(58,63)
        assert(tick(64,1)[1].level==5)
        list[1],list[65]=list[65],list[1]
        assert(tick(66,64)[1].level==1)
    elseif mode=="paired" then
        local g=world[2]
        g.cpu=false g.race=p.race
        local b=unit(11,1,1)
        b.owner=g g.entities={b}
        tick(0,2)
        local result=tick(8,2)
        return result[1].level==1 and result[2].level==1
    else return false end
    return live~=nil
end
