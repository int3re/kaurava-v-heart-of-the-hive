-- Exercise the shipped functions directly in Lua 5.1. No game files are modified.
function Scar_AddInit(fn) end
function print() end
local own,guard={},{}
function MetaMap_IsCoop() return coop end
function MetaMap_GetAttackerRaceName() return "tyranids_race" end
function MetaMap_GetPlayerRaceName() return "tyranids_race" end
function MetaMap_GetDefenderRaceName() return defender end
function MetaMap_GetDefendingTerritoryIndex() return ter end
function World_GetPlayerCount() return 2 end
function World_GetPlayerAt(i) if i==0 then return own else return guard end end
function Player_GetRaceName(p) if p==own then return "tyranids_race" else return "guard_race" end end
function Player_GetStartPosition(p) return {x=-96,z=-96,y=20} end
function Cpu_IsCpuPlayer(p) return p==guard end
function Player_IsAllied(a,b) return false end
function Player_IsAlive(a) return not ended end
function Rule_AddInterval(fn,delay) assert(not tick and delay==1) tick=fn end
function Rule_Remove(fn) assert(tick==fn) tick=nil end
local counts,objectives={},{}
function Objective_Add(t,e) assert(e==false) end
function Objective_SubAdd(t,id) assert(id==K5Delta.objective) end
OS_Complete=1
function Objective_SetState(id,state) assert(state==1 and not objectives[id]) objectives[id]=true end
local shown=nil
function W40k_ShowSystemMessage(msg)
    assert(not shown,"overlapping caption")
    shown=msg
end
function W40k_HideSystemMessage(msg)
    assert(shown==msg)
    shown=nil
end
function Ping_Position() end
function Player_GetSquads(p) return p end
function SGroup_CountSpawned(g) return table.getn(g) end
function SGroup_GetSpawnedSquadAt(group,i) return group[i] end
function Squad_GetBlueprintName(u) return u.kind end
function Squad_GetPosition(u) return u end
function Squad_Create(bp,pl,pos,n) counts[bp]=(counts[bp] or 0)+1 return {kind=bp,x=pos.x,z=pos.z} end
function Squad_Spawn(s,pos) end
function SGroup_Create(name) return {} end
function SGroup_Add(g,sq) table.insert(g,sq) end
function Cmd_AttackMovePos(name,dest) end
function verifyDelta(test)
    local s=K5Delta
    assert(s.pool==32 and s.fields==33)
    defender="guard_race" ter=s.pool
    if test=="fields" or test=="reverse" then ter=s.fields end
    if test=="other" then ter=34 end
    if test=="coop" then coop=true end
    if test=="owner" then defender="tau_race" end
    K5D_Init()
    K5D_Init()
    if test=="other" or test=="coop" or test=="owner" then assert(not tick) return end
    local function step(n)
        for i=1,n do
            assert(tick)
            tick()
            if s.prompt then
                assert(K5D_Current(s.prompt))
                assert(shown=="$"..(18145360+s.prompt))
            end
        end
    end
    own[1]={kind="tyranids_squad_woth",x=0,z=0}
    step(8)
    assert(s.hold==0 and not s.complete)
    if test=="ended" then ended=true step(1) assert(not tick) return end
    own[1].kind="tyranids_squad_hive_tyrant_hg_dxp3"
    if test=="pool" then
        step(9)
        assert(s.hold==9 and counts.guard_squad_guardsmen==1)
        guard[1]={x=2,z=4,kind="guard_squad_guardsmen"}
        step(5)
        assert(s.hold==9 and s.breakCalled)
        guard[1]=nil
        step(1)
        assert(s.hold==10 and objectives[18145383])
        own[1].x=56
        step(7)
        assert(s.hold==10 and not s.complete)
        own[1].x=0
        step(10)
        assert(s.complete and counts.k5_tyranids_squad_hormagaunt==2 and not s.prompt)
        K5D_Cue(14) -- stale status behind the recorded radio
        K5D_Cue(12)
    else
        local sign=1
        if test=="reverse" then
            own[1].z=-96
            step(40)
            assert(s.sign==1 and not s.used.far)
            sign=-1
        end
        own[1].z=sign*96
        step(1)
        assert(s.used[K5D_Nursery(sign)] and counts.k5_tyranids_squad_gargoyle==1)
        step(10)
        assert(s.sign==-sign and not s.complete)
        own[1].z=-sign*96
        step(1)
        assert(s.complete and counts.k5_tyranids_squad_gargoyle==2)
    end
    for i=1,90 do if tick then tick() end end
    assert(not tick and s.done and objectives[s.objective] and objectives[s.objective+3] and objectives[s.objective+4])
end
