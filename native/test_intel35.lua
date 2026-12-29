-- Offline only. Test35_Intel() is self-contained. Begin/Hide/End can also
-- add three visible contacts to a previously bound test_world20.lua battle.
local function substitute35(changes)
    local prior={}
    for name,value in pairs(changes) do
        prior[name]=_G[name]
        _G[name]=value
    end
    return function()
        for name,value in pairs(changes) do _G[name]=prior[name] end
    end
end

local function target35(x,z,kind,owner)
    local e={intel35=true,x=x,z=z,owner=owner or 67,hp=100,building=kind==2}
    if kind==1 then e.squad={intel35=true,owner=e.owner,hp=100} end
    return e
end

local function scene35(dx)
    local g={target35(dx,0,1),target35(0,0,2),target35(-dx,0,1)}
    return {groups={[71]={target35(0,0,1,71),target35(1,0,2,71)},[67]=g,[69]={},[70]={}},
            armies={[71]={},[67]={},[69]={},[70]={}},epoch=0,centres=0,
            queries=0,reads=0,violations=0,types=0,positions=0}
end

local function display35(w)
    local function expect(ok)
        if not ok then
            w.violations=w.violations+1
            error("unauthorised engine observation")
        end
    end
    local function seen(e)
        if not e.observer then
            expect(e.sighted==true and not e.hidden and not e.cloaked)
            w.reads=w.reads+1
        end
    end
    for _,e in ipairs(w.groups[71]) do e.observer=true end
    local api={}
    local function wrap(name,fn)
        local old=_G[name]
        api[name]=function(a,b)
            if a.intel35 then return fn(a,b) end
            return old(a,b)
        end
    end
    function api.Player_GetEntities(p)
        w.queries=w.queries+1
        expect(w.groups[p.id]~=nil)
        return w.groups[p.id]
    end
    -- Leave the host army of test_world20.lua intact during a client test.
    -- Enemy squads and the standalone fixture use separate engine groups.
    local originalArmy=Player_GetSquads
    function api.Player_GetSquads(p)
        if p.id==71 and not w.standalone then return originalArmy(p) end
        local army=w.armies[p.id]
        expect(army~=nil)
        army.intel35=true
        return army
    end
    wrap("SGroup_CountSpawned",function(g) return g.invalid or table.getn(g) end)
    wrap("SGroup_GetSpawnedSquadAt",function(g,i)
        expect(i>=1 and i<=table.getn(g))
        return g[i]
    end)
    function api.EGroup_CountSpawned(g) return g.invalid or table.getn(g) end
    function api.EGroup_GetSpawnedEntityAt(g,i)
        expect(i>=1 and i<=table.getn(g))
        return g[i]
    end
    local previous=Player_CanSeeEntity
    function api.Player_CanSeeEntity(p,e)
        if not e.intel35 then return previous(p,e) end
        expect(p.id==71 and not e.observer)
        w.gate=e
        e.sighted=false
        if w.throw then error("lost visibility") end
        if e.unknown then return 1 end
        return not (e.hidden or w.hidden)
    end
    function api.Entity_CanSeeEntity(observer,e)
        expect(w.gate==e and observer.observer and observer.hp>0 and not e.hidden and not w.hidden)
        if observer.blind or e.cloaked or (e.viewer and e.viewer~=observer) then return false end
        if e.unreliable then return 1 end
        e.sighted=true
        return true
    end
    local function fighter(q)
        if not q.intel35 then return false end
        expect(q.owner==71 and q.hp>0)
        return not q.blind
    end
    function api.Squad_CanSeeEntity(q,e)
        expect(w.gate==e and not e.hidden and not w.hidden and not e.observer)
        if not fighter(q) or e.cloaked or e.viewer~=q then return false end
        if e.unreliable then return 1 end
        e.sighted=true
        return true
    end
    function api.Player_CanSeeSquad(p,q,all)
        expect(p.id==71 and q.intel35 and all==true)
        if q.hidden or q.partial or w.hidden then return false end
        if q.unknown then return 1 end
        q.inView=w.epoch
        return true
    end
    function api.Squad_CanSeeSquad(ours,q)
        expect(q.intel35 and not q.hidden and not q.partial and not w.hidden and q.inView==w.epoch)
        if not fighter(ours) or q.viewer~=ours or q.cloaked then return false end
        if q.unreliable then return 1 end
        q.inReach=w.epoch
        return true
    end
    function api.Player_CanSeePosition(p,pos)
        expect(p.id==71)
        return not pos.shrouded
    end
    wrap("Entity_GetWorldOwner",function(e) seen(e) return e.owner==nil end)
    wrap("Entity_GetPlayerOwner",function(e)
        seen(e) expect(e.owner~=nil) return {id=e.owner}
    end)
    wrap("Entity_GetHealth",function(e) seen(e) return e.hp end)
    wrap("Entity_IsStrategicPoint",function(e) seen(e) return e.flag==true end)
    wrap("Entity_HasSquad",function(e) seen(e) return e.squad~=nil end)
    wrap("Entity_GetSquad",function(e) seen(e) expect(e.squad~=nil) return e.squad end)
    wrap("Squad_IsInfiltrated",function(q) return q.infiltrated or false end)
    wrap("Squad_GetWorldOwner",function(q) return q.owner==nil end)
    wrap("Squad_GetPlayerOwner",function(q) expect(q.owner~=nil) return {id=q.owner} end)
    wrap("Squad_GetHealth",function(q) return q.hp end)
    wrap("Squad_GetGameID",function(q)
        if not q.gid then
            w.generated=(w.generated or 1000)+1
            q.gid=w.generated
        end
        return q.gid
    end)
    wrap("Squad_GetPosition",function(q)
        expect(q.inView==w.epoch and q.inReach==w.epoch and not q.partial and not q.hidden and
               not q.infiltrated and not q.cloaked and q.hp>0 and q.owner==q.side and q.owner~=71)
        w.centres=w.centres+1
        return {x=q.x,z=q.z,shrouded=q.shrouded}
    end)
    wrap("Entity_IsBuilding",function(e)
        seen(e)
        expect(not e.squad or not e.squad.infiltrated)
        w.types=w.types+1
        return e.building
    end)
    wrap("Entity_GetPosition",function(e)
        seen(e)
        expect(not e.observer and not e.flag and e.hp>0 and (e.squad or e.building))
        expect(not e.squad or not e.squad.infiltrated)
        w.positions=w.positions+1
        return {x=e.x,z=e.z,shrouded=e.shrouded}
    end)
    return substitute35(api)
end

local overlay,restore35
function Test35_Begin()
    if overlay or not K5Control20.active or K5Control20.owner~=71 then return false end
    overlay=scene35(K5Control20.axisX/127)
    restore35=display35(overlay)
    return true
end
function Test35_Hide(value)
    if not overlay then return false end
    overlay.hidden=value==1
    return true
end
function Test35_End()
    if not overlay then return false end
    local ok=overlay.violations==0
    restore35()
    overlay,restore35=nil,nil
    return ok
end

-- Dead City, 0.19. Player_GetEntities(host) contained only the HQ.
-- The warriors saw eight of nine and later twelve of fourteen contacts.
-- All coordinates below are synthetic. Counts mirror the in-game probe.
local function warriors35(w,equal)
    local function squad(id,side,x)
        return {intel35=true,gid=id,owner=side,side=side,hp=100,x=x,z=0}
    end
    local hq=target35(0,0,2,71)
    hq.observer,hq.blind=true,true
    local warriors=squad(10,71,-20)
    local patrol=squad(20,67,24)
    local convoy=squad(21,67,30)
    local distant=squad(22,67,40)
    w.groups[71]={hq}
    w.armies[71]={warriors}
    w.armies[67]={patrol,convoy,distant}
    patrol.viewer=warriors
    local function line(n)
        local expected={}
        for i=1,n do
            table.insert(expected,127+i)
            table.insert(expected,127)
            table.insert(expected,1)
        end
        return expected
    end
    local function approach(n,unseen)
        local troops={}
        for i=1,n+unseen do
            local e=target35(i,0,i<=n and 1 or 2)
            if i<=n then
                e.squad=i<=8 and patrol or convoy
                e.viewer=warriors
            end
            table.insert(troops,e)
        end
        w.groups[67]=troops
        equal(line(n))
    end
    approach(8,1)
    -- DE may supply different handles for the same live squad. A stable
    -- local game ID should suppress a second mark at its centre.
    local otherHandle=squad(patrol.gid,67,patrol.x)
    otherHandle.viewer=warriors
    w.armies[67][1]=otherHandle
    equal(line(8))
    w.armies[67][1]=patrol
    local gameID=Squad_GetGameID
    Squad_GetGameID=nil
    equal(line(8))
    Squad_GetGameID=gameID
    w.armies[67]={patrol,convoy}
    convoy.viewer=warriors
    approach(12,2)

    -- One trooper is visible. Neither a hidden member nor the centre of
    -- its partially visible squad may be read. The HQ still sees nothing.
    local front,back=target35(1,0,1),target35(-24,0,1)
    front.squad,back.squad=patrol,patrol
    front.viewer,back.viewer=warriors,warriors
    back.hidden,patrol.partial=true,true
    w.groups[67]={front,back}
    w.armies[67]={patrol}
    local centres=w.centres
    equal(line(1))
    front.hidden=true equal({}) front.hidden=false
    front.cloaked=true equal({}) front.cloaked=false
    front.unreliable=true equal({}) front.unreliable=false
    front.shrouded=true equal({}) front.shrouded=false
    patrol.infiltrated=true equal({}) patrol.infiltrated=false
    local direct=Squad_CanSeeEntity
    Squad_CanSeeEntity=nil equal({}) Squad_CanSeeEntity=direct
    assert(w.centres==centres)

    -- A squad can see a building even when the HQ cannot.
    local tower=target35(1,0,2)
    tower.viewer=warriors
    w.groups[67]={front,tower,back}
    equal({128,127,2})
    tower.hidden=true equal(line(1))
    w.groups[67]={}
    equal({})
    assert(w.centres==centres)

    -- Fallback applies only with a fresh ALL-squad sighting, direct sight
    -- from a live owned squad, a live enemy and a visible centre cell.
    patrol.partial=false
    local one={151,127,1}
    equal(one)
    assert(w.centres==centres+1)
    patrol.shrouded=true equal({}) patrol.shrouded=false
    patrol.x=128 equal({}) patrol.x=24
    local blocked=w.centres
    patrol.viewer=nil equal({}) patrol.viewer=warriors
    for _,key in ipairs({"Player_GetSquads","Player_CanSeeSquad","Squad_CanSeeSquad",
                         "Player_CanSeePosition","Squad_IsInfiltrated"}) do
        local saved=_G[key]
        _G[key]=nil equal({}) _G[key]=saved
    end
    for _,key in ipairs({"hidden","partial","cloaked","infiltrated","unknown","unreliable"}) do
        patrol[key]=true equal({}) patrol[key]=nil
    end
    for _,q in ipairs({patrol,warriors}) do
        q.hp=0 equal({}) q.hp=100
        q.owner=nil equal({}) q.owner=68 equal({}) q.owner=69 equal({}) q.owner=q.side
    end
    w.hidden=true equal({}) w.hidden=false
    w.input=false equal({}) w.input=true
    w.path=true equal({}) w.path=false
    w.armies[71]={} equal({})
    assert(w.centres==blocked)
    -- Only the second observer has direct sight. Owner changes and death
    -- immediately retire its view. Duplicate cells prefer buildings.
    w.armies[71]={squad(11,71,-21),warriors}
    equal(one)
    local other=squad(30,69,32)
    other.viewer=warriors
    w.armies[69]={other}
    equal({151,127,1,159,127,1})
    w.reverseAlly=true equal(one) w.reverseAlly=false
    w.dead=true equal(one) w.dead=false
    other.x=24 equal(one)
    tower.x,tower.hidden=24,false
    w.groups[67]={tower}
    equal({151,127,2})
    w.hidden=true equal({})
end

local function exercise35(w)
    local function sample()
        w.epoch=w.epoch+1
        w.gate=nil
        local value=K5Intel35_Sample(9)
        assert(type(value)=="table" and w.violations==0)
        local count=0
        for key,v in pairs(value) do
            assert(type(v)=="number" and type(key)=="number" and key>=1 and key<=table.getn(value))
            count=count+1
        end
        assert(count==table.getn(value))
        return value
    end
    local function equal(a)
        local b=sample()
        assert(table.getn(a)==table.getn(b),"intel35 sample "..w.epoch.." expected "..
               (table.getn(a)/3).." contacts, got "..(table.getn(b)/3))
        for i=1,table.getn(a) do
            assert(a[i]==b[i],"intel35 sample "..w.epoch.." bad field "..i)
        end
    end
    local three={126,127,1,127,127,2,128,127,1}
    assert(K5Intel35_Sample(9)==nil)
    assert(K5Control20_Bind(4,34,9,129,96))
    assert(K5Intel35_Sample(8)==nil)
    local s=K5Control20
    s.releasing=true assert(K5Intel35_Sample(9)==nil) s.releasing=nil
    s.owner=72 assert(K5Intel35_Sample(9)==nil) s.owner=71
    s.axisX=0 assert(K5Intel35_Sample(9)==nil) s.axisX=127
    w.site=35 assert(K5Intel35_Sample(9)==nil) w.site=34
    w.lost=true assert(K5Intel35_Sample(9)==nil) w.lost=false
    w.over=true assert(K5Intel35_Sample(9)==nil) w.over=false
    w.input=false equal({}) w.input=true
    w.path=true equal({}) w.path=false
    s.siege=true w.running=true equal({}) w.running=false s.siege=false
    for _,key in ipairs({"Player_CanSeeEntity","Entity_CanSeeEntity","Player_CanSeePosition",
                        "Player_GetEntities","Player_IsAllied","Squad_IsInfiltrated"}) do
        local saved=_G[key]
        _G[key]=nil equal({}) _G[key]=saved
    end
    assert(w.queries==0 and w.positions==0)
    equal(three)
    local protect=pcall
    pcall=nil
    local ok,unprotected=protect(K5Intel35_Sample,9)
    pcall=protect
    assert(ok and table.getn(unprotected)==9 and unprotected[6]==2)
    w.throw=true equal({}) w.throw=false
    w.hidden=true equal({}) w.hidden=false
    assert(w.positions==6)
    equal(three)
    local g=w.groups[67]
    local far=target35(72,20,1)
    far.hidden=true
    far.squad=g[1].squad
    table.insert(g,far)
    local masked=target35(-53,38,2)
    masked.cloaked=true
    table.insert(g,masked)
    local obscure=target35(20,-20,1)
    obscure.squad.infiltrated=true
    table.insert(g,obscure)
    local uncertain=target35(-71,1,1)
    uncertain.unknown=true
    table.insert(g,uncertain)
    local ghost=target35(17,5,1)
    ghost.unreliable=true
    table.insert(g,ghost)
    local types,positions=w.types,w.positions
    equal(three)
    assert(w.types==types+3 and w.positions==positions+3)
    far.hidden=false
    far.viewer=w.groups[71][2]
    assert(table.getn(sample())==12)
    far.viewer.hp=0 equal(three) far.viewer.hp=100
    far.shrouded=true equal(three)
    far.shrouded=false far.hidden=true
    local function add()
        local e=target35(9,8,1)
        table.insert(g,e)
        return e
    end
    add().hp=0
    add().owner=nil
    add().owner=68
    add().squad.owner=69
    add().squad.owner=nil
    add().flag=true
    add().squad=nil
    add().building=true
    add().building=nil
    add().x=128
    add().z=-95
    add().x=0/0
    add().z=1/0
    add().x="0"
    equal(three)
    g.invalid=4097 equal({}) g.invalid=nil
    w.groups[69]={target35(1,0,2,69)}
    equal({126,127,1,127,127,2,128,127,2})
    w.reverseAlly=true equal(three) w.reverseAlly=false
    w.dead=true equal(three) w.dead=false
    w.groups[69]={}
    w.groups[67]={target35(127,94,1),target35(-127,-94,2),target35(0,0,1)}
    equal({0,0,2,127,127,1,254,254,1})
    s.axisZ=127
    equal({0,33,2,127,127,1,254,221,1})
    local many={}
    for i=127,-127,-1 do table.insert(many,target35(i,0,1)) end
    table.insert(many,target35(-127,0,2))
    w.groups[67]=many
    local out=sample()
    assert(table.getn(out)==384 and out[3]==2)
    for i=0,127 do
        assert(out[3*i+1]==i and out[3*i+2]==127 and (i==0 or out[3*i+3]==1))
    end
    local reversed={}
    for i=table.getn(many),1,-1 do table.insert(reversed,many[i]) end
    w.groups[67]=reversed
    equal(out)
    w.groups[67]={}
    equal({})
    -- Stale player-wide vision can coexist with a failed direct-sight test.
    -- Work is bounded and a partially read frame must never be published.
    for i=1,35 do
        local e=target35(0,0,1,71)
        e.observer=true
        table.insert(w.groups[71],e)
    end
    local denied=target35(10,10,1)
    denied.cloaked=true
    w.groups[67]={target35(0,0,1)}
    for i=1,1024 do table.insert(w.groups[67],denied) end
    equal({})
    assert(s.last==0 and next(s.groups)==nil and w.violations==0)
    assert(K5Control20_Release(9) and K5Control20_Bind(4,34,9,128,128,1))
    warriors35(w,equal)
    assert(K5Control20.last==0 and next(K5Control20.groups)==nil and w.violations==0)
    assert(K5Control20_Release(9))
    return true
end

function Test35_Intel()
    if overlay then return false end
    local w=scene35(1)
    w.site=34
    w.groups[70],w.armies[70],w.standalone=nil,nil,true
    local function forbidden()
        w.violations=w.violations+1
        error("unexpected data access or simulation change")
    end
    local restore=substitute35({
        K5Control20={active=false},K5Brood={active=false},
        MetaMap_IsCoop=function() return false end,
        MetaMap_GetPlayerRaceName=function() return "tyranids_race" end,
        MetaMap_GetDefendingTerritoryIndex=function()
            if w.lost then error("battle closed") end
            return w.site
        end,
        World_IsGameOver=function() return w.over==true end,
        World_GetPlayerCount=function() return 5 end,
        World_GetPlayerAt=function(i) return {id=67+i} end,
        Cpu_IsCpuPlayer=function(p) return p.id~=71 end,
        Player_IsAlive=function(p) return p.id~=70 and not (w.dead and p.id==69) end,
        Player_IsAllied=function(p,q) return p.id==68 or q.id==68 or (w.reverseAlly and p.id==69) or false end,
        Player_GetRaceName=function(p) return "tyranids_race" end,
        Player_GetID=function(p) return p.id end,
        Camera_GetInputEnabled=function() return w.input~=false end,
        CPath_IsPlaying=function() return w.path==true end,
        EVENTS={NIS_Intro=function() end},
        Event_IsRunning=function() return w.running==true end,
        Squad_GetPosition=forbidden,Entity_GetBlueprintName=forbidden,Squad_GetBlueprintName=forbidden,
        Entity_Create=forbidden,Entity_Destroy=forbidden,Command_Squad=forbidden,Command_SquadPos=forbidden,
        SGroup_Destroy=forbidden,SGroup_Clear=forbidden,SGroup_CreateIfNotFound=forbidden,
        EGroup_Destroy=forbidden,EGroup_Clear=forbidden,EGroup_CreateIfNotFound=forbidden
    })
    local undo=display35(w)
    local ok,result=pcall(exercise35,w)
    undo()
    restore()
    if not ok then error(result) end
    return result
end
