-- Exercise the installed solo front with a simulated two-second game clock.
local events,paired,where
function import() end
function Scar_AddInit() end
function Scar_AddLoad() end
function MetaMap_IsCoop() return paired end
function MetaMap_GetPlayerRaceName() return "tyranids_race" end
function MetaMap_GetDefendingTerritoryIndex() return where end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
local function emit(path,pos)
    assert(path=="data:Art/Events/k5/root192_0" or path=="data:Art/Events/k5/root192_1")
    pos.path=path
    table.insert(events,pos)
end
local function reset()
    events,paired,where={},false,35
    World_FXEvent=emit
    K5Brood={active=false}
    K5FilmNoFX=false
    K5Front19={}
end
local function building(i,x,z)
    return {id=i,slot=0,x=x,y=21,z=z,level=2,bp="tyranids_gaunt_hive"}
end
local function stateCount()
    local n=0
    for key,s in pairs(K5Front19.roots) do
        assert(type(key)=="string")
        for _,value in pairs(s) do assert(type(value)=="number") end
        n=n+1
    end
    return n
end
local function geometry(d)
    reset()
    local a,b=building(1,0,0),building(2,d*.6,d*.8)
    b.y=27
    local n=math.max(4,math.ceil(d/2)-3)
    for i=0,3 do
        local first=i%2==0 and {a,b} or {b,a}
        local spans=K5Front_Update19(first,i*2)
        assert(#spans==1 and spans[1].level==1 and spans[1].x==b.x/2)
        assert(stateCount()==1 and #events==math.floor(n*(i+1)/4))
        K5Front_Update19({a,b},i*2)
        assert(#events==math.floor(n*(i+1)/4),"duplicate tick")
    end
    local last=0
    for i,p in ipairs(events) do
        local along=.6*p.x+.8*p.z
        local side=.8*p.x-.6*p.z
        assert(along>last and math.abs(side)<1.25)
        assert(math.abs(p.y-21-6*along/d)<.001)
        if i>1 then
            local q=events[i-1]
            assert(q.path~=p.path and (p.x-q.x)^2+(p.z-q.z)^2<2.2^2,"gap")
        else assert(along<5) end
        last=along
    end
    assert(last>d-5)
    K5Front_Update19({b,a},8)
    assert(#events==n+math.floor(n/4) and events[n+1].x==events[1].x)
end
function verifyRoots192()
    for d=12,30 do geometry(d) end
    reset()
    local a,b=building(1,0,0),building(2,30,0)
    for i,stamp in ipairs({0.,1.99,4.01,5.98,7.99}) do
        K5Front_Update19({a,b},stamp)
        assert(#events==i*3,"rounded tick")
    end
    assert(events[1].x==events[13].x)
    reset()
    K5Front_Update19({a,b},0)
    K5Front_Update19({a},2)
    assert(#events==3 and stateCount()==0)
    K5Front_Update19({a,b},4)
    assert(#events==6 and events[4].x==events[1].x)
    b.z=1 b.x=29
    K5Front_Update19({a,b},6)
    assert(events[7].x<5,"relocated")
    K5Front_Update19({a,b},2)
    assert(events[10].x==events[7].x,"time rewind")
    K5Front_Update19({a,b},20)
    assert(events[13].x==events[7].x,"interruption")
    reset()
    paired=true assert(K5Front_Update19({a,b},0)==nil)
    paired=false where=31 assert(K5Front_Update19({a,b},2)==nil)
    where=35 b.slot=1 assert(K5Front_Update19({a,b},4)==nil)
    b.slot=0 b.level=1 assert(#K5Front_Update19({a,b},6)==0)
    b.level=4 a.level=4
    K5FilmNoFX=true assert(K5Front_Update19({a,b},8)[1].level==2)
    K5FilmNoFX=false World_FXEvent=nil assert(K5Front_Update19({a,b},10)[1].level==2)
    World_FXEvent=function() error("FX disabled") end
    assert(K5Front_Update19({a,b},12)[1].level==2 and #events==0 and stateCount()==0)
    reset()
    local many={}
    for i=1,64 do table.insert(many,building(i,i*30,0)) end
    for i=1,40 do
        assert(#K5Front_Update19(many,2*i)==8)
        assert(#events==24*i and stateCount()==8)
    end
    return true
end
