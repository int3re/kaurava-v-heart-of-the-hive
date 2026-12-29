-- Offline engine double. Only a later engine observation can change ownership.
local scene
local make
SCMD_Capture=50
local kinds={"strategic_point_flag","strategic_objective_struct","relic_struct"}
local function marker(kind,x,z,owner)
    return {kind=kinds[kind],x=x,z=z,owner=owner}
end
function Test23_Scene(w,actor)
    scene=w
    make=actor
    scene.captures={}
    scene.flags={marker(1,0,0),marker(3,63,47,69),marker(2,12,-47,71),marker(1,20,30,68),
                 marker(1,15,14,69),marker(3,-100,20),marker(2,52,55),marker(2,52,55)}
    scene.flags[5].locked=true
    scene.flags[6].hidden=true
    return true
end
function EGroup_Exists(k) return scene.egroups[k]~=nil end
function EGroup_FromName(k) return assert(scene.egroups[k]) end
function EGroup_CreateIfNotFound(k)
    if not scene.egroups[k] then scene.egroups[k]={key=k} end
    return scene.egroups[k]
end
function EGroup_Destroy(g) scene.egroups[g.key]=nil end
function EGroup_Clear(g) for i=table.getn(g),1,-1 do table.remove(g,i) end end
function EGroup_CountSpawned(g) return table.getn(g) end
function EGroup_GetSpawnedEntityAt(g,i) return assert(g[i]) end
function EGroup_ContainsEntity(g,e)
    for _,v in ipairs(g) do if v==e then return true end end
    return false
end
function EGroup_Add(g,e) if not EGroup_ContainsEntity(g,e) then table.insert(g,e) end end
local function gather(g,owner)
    for _,e in ipairs(scene.flags) do
        if e.owner==owner then EGroup_Add(g,e) end
    end
end
function World_GetStrategicPoints(g) gather(g,nil) end
function Player_GetStrategicPoints(p,g) gather(g,p.id) end
function Player_CanSeeEntity(p,e) assert(p.id==71) return not e.hidden end
function Entity_IsStrategicPoint(e) assert(not e.hidden) return not e.invalid end
function Entity_GetWorldOwner(e) assert(not e.hidden) return e.owner==nil end
function Entity_GetPlayerOwner(e) assert(not e.hidden) return {id=assert(e.owner)} end
function Player_IsAllied(p,q) return p.id==q.id or p.id==68 or q.id==68 end
function Entity_GetPosition(e) assert(not e.hidden) return {x=e.x,z=e.z} end
function Entity_GetBlueprintName(e) assert(not e.hidden) return e.kind end
function Entity_StrategicPointHasStructure(e) assert(not e.hidden) return e.locked or false end
function Command_SquadEntity(p,g,cmd,target)
    local flag=assert(target[1])
    assert(cmd==SCMD_Capture and table.getn(target)==1 and table.getn(g)==1 and p.id==71 and g[1].owner==71)
    assert(not flag.hidden and not flag.locked and not flag.invalid and flag.owner~=71 and flag.owner~=68)
    if scene.refuse then return false end
    if scene.exception then error("engine rejected capture") end
    table.insert(scene.captures,{actor=g[1],point=flag})
end
function Test23_Hide(value) scene.flags[1].hidden=value==1 return true end
function Test23_Captured()
    assert(table.getn(scene.captures)==1 and scene.captures[1].point==scene.flags[1])
    assert(scene.captures[1].actor.name=="tyranids_squad_genestealer")
    assert(scene.flags[1].owner==nil)
    scene.flags[1].owner=71
    return true
end
function Test23_Layout(site)
    Test20_Setup(site)
    scene.army={make("genestealer"),make("warrior"),make("carnifex"),make("spinegaunt"),
                make("lictor"),make("hive_guard"),make("ripperswarm")}
    local hero=make("hive_tyrant_hg_dxp3")
    hero.hp,hero.maximum=4275,5000
    table.insert(scene.army,hero)
    scene.flags={}
    return true
end
-- Illustrative values exercise the health renderer. They never change the mod.
function Test25_Place(id,encoded)
    local unit=assert(scene.army[id])
    local hp={{3470,4640},{3040,3780},{7220,10000},{300,650},{820,2100},{2900,3100},{380,500}}
    unit.x,unit.z=math.mod(encoded,255)-127,math.floor(encoded/255)-127
    unit.hp,unit.maximum=hp[id][1],hp[id][2]
    return true
end
function Test23_Marker(encoded,kind)
    local x,z=math.mod(encoded,255)-127,math.floor(encoded/255)-127
    table.insert(scene.flags,marker(kind,x,z))
    return true
end
function Test23_Confirm(encoded,kind)
    local seen=assert(scene.captures[table.getn(scene.captures)])
    local flag=seen.point
    assert(flag.kind==kinds[kind] and flag.x==math.mod(encoded,255)-127 and flag.z==math.floor(encoded/255)-127)
    assert(seen.actor==scene.army[1] and flag.owner==nil)
    flag.owner=71
    return true
end
function Test23_Occupy(value)
    local flag=scene.flags[1]
    if value==1 then flag.owner=69 else flag.owner=nil end
    return true
end
function Test23_Neutralized()
    assert(table.getn(scene.captures)==1 and scene.captures[1].actor==scene.army[5] and
        scene.captures[1].point==scene.flags[1] and scene.flags[1].owner==69)
    return Test23_Occupy(0)
end
function Test23_LayoutDone()
    assert(table.getn(scene.captures)==18 and table.getn(scene.flags)==17 and not next(scene.egroups) and not next(scene.groups))
    for _,e in ipairs(scene.flags) do assert(e.owner==71) end
    return true
end
function Test23_Engine(value)
    scene.refuse=value==1
    scene.exception=value==2
    return true
end

function Test23_Kind(kind,allowed)
    return K5Points23_CanCapture(kind)==(allowed==1) and K5Points23_CanNeutralize(kind)==(allowed==2)
end
function Test23_Reject()
    Test20_Setup(34)
    assert(K5Control20_Bind(4,34,7,128,96))
    assert(table.getn(K5Control20_Roster(7))==4 and K5Points23_Sample(6)==nil)
    local taken=scene.flags[1]
    local first=scene.army[3]
    local function take(id,x,z)
        return K5Control20_Submit(7,id or 1,3,x or 127,z or 127)
    end
    local collision="eg_k5_points23_7"
    local foreign=EGroup_CreateIfNotFound(collision)
    assert(K5Points23_Sample(7)==nil and not take() and EGroup_FromName(collision)==foreign)
    EGroup_Destroy(foreign)
    local pts=K5Points23_Sample(7)
    assert(table.getn(pts)==25 and not take(1,128,127))
    for _,i in ipairs({3,4,5,6,7,8}) do
        local e=scene.flags[i]
        assert(not take(1,K5Control20_Cell(e.x,126),K5Control20_Cell(e.z,94)))
    end
    assert(not take(4))
    taken.hidden=true assert(not take()) taken.hidden=false
    taken.locked=true assert(not take()) taken.locked=false
    taken.invalid=true assert(not take()) taken.invalid=false
    taken.kind="not_a_flag" assert(not take()) taken.kind=kinds[1]
    taken.owner=71 assert(not take()) taken.owner=68 assert(not take()) taken.owner=nil
    first.attached=true assert(not take() and table.getn(K5Control20_Roster(7))==4) first.attached=false
    first.hp=0 assert(not take()) first.hp=1000
    local saved=SCMD_Capture
    SCMD_Capture=nil assert(not take()) SCMD_Capture=saved
    first.owner=nil assert(not take() and table.getn(K5Control20_Roster(7))==3)
    first.owner=71
    local roster=K5Control20_Roster(7)
    assert(roster[1]==2 and roster[4]==5 and not take() and table.getn(scene.captures)==0)
    assert(take(5,191,191) and scene.captures[1].point==scene.flags[2])
    assert(K5Control20_Release(7) and not next(scene.egroups) and not take(5))
    Test20_Setup(35)
    local count=0
    local eligible=0
    for name,kind in pairs(K5Control20_Types) do
        local a=make("ignored")
        a.name=name
        table.insert(scene.army,a)
        count=count+1
        if K5Points23_CanCapture(kind) then eligible=eligible+1 end
    end
    for _,name in ipairs({"k5nis_warrior","hive_tyrant_hg_dxp3","woth","resource","ripperswarm_global",
                          "broodlord","spore_cluster","unlisted","spore_cluster_orbit"}) do
        table.insert(scene.army,make(name))
    end
    assert(count==31 and eligible==15 and K5Control20_Bind(4,35,7,128,96))
    assert(table.getn(K5Control20_Roster(7))==count)
    local units=K5Control20_Sample(7)
    assert(table.getn(units)==2+count*6 and units[1]==1000 and units[2]==1000)
    for i=1,count do
        assert(units[i*6-2]==K5Control20_Types[scene.army[i+2].name])
        assert(take(i)==K5Points23_CanCapture(units[i*6-2]))
    end
    assert(table.getn(scene.captures)==eligible)
    for i=1,count do
        assert(not K5Control20_Submit(7,i,4,127,127))
        assert(K5Control20_Submit(7,i,4,191,191)==K5Points23_CanNeutralize(units[i*6-2]))
    end
    assert(table.getn(scene.captures)==eligible+3)
    assert(K5Control20_Release(7) and not next(scene.egroups) and not next(scene.groups))
    return true
end
