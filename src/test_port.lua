-- Exercise the campaign block inside the assembled win condition.
local tick,army,enemy,locked,attacks,moves,signals
local home={x=-96,z=-96}
local function pos() return {x=home.x,z=home.z} end
local function run(n)
    for i=1,n do
        if not tick then return end
        tick()
    end
end
function testPort(mode)
    army={race="tyranids_race",units={{bp="tyranids_squad_woth",x=0,z=0},{bp="tyranids_squad_hive_tyrant_hg_dxp3",x=90,z=90}}}
    enemy={race="guard_race",cpu=true}
    locked,attacks,moves,signals=0,0,0,{}
    SCMD_Move=1
    function MetaMap_GetAttackerRaceName() return army.race end
    function MetaMap_GetDefenderRaceName() return mode=="orks" and "ork_race" or enemy.race end
    function MetaMap_GetPlayerRaceName() return mode=="reverse" and enemy.race or army.race end
    function MetaMap_GetDefendingTerritoryIndex() return mode=="wastes" and 35 or 34 end
    function World_GetPlayerCount() return 2 end
    function World_GetPlayerAt(i) return i==0 and army or enemy end
    function Player_IsAllied() return mode=="allied" end
    function Player_IsAlive(p) return not p.dead end
    function Cpu_IsCpuPlayer(p) return p.cpu end
    function Player_GetRaceName(p) return p.race end
    function Player_GetStartPosition(p) return pos() end
    function Player_GetSquads(p) return p.units end
    function Squad_Create(bp,p,at,size)
        assert(p==enemy)
        return {bp=bp,x=at.x,z=at.z,size=size}
    end
    function Squad_Spawn(sq,at) sq.spawned=true end
    function Player_CanSeeSquad(p,u,shared)
        assert(p==enemy and shared)
        if u.broken then error("lost observer") end
        return not u.hidden
    end
    function Squad_GetPosition(sq) assert(not sq.hidden) return sq end
    function SGroup_Create(k) return {key=k} end
    function SGroup_Add(g,sq) assert(sq.spawned) g[1]=sq end
    function SGroup_GetPosition(g) return g[1] end
    function Cpu_LockSGroup(p,g) locked=locked+1 end
    function Cpu_UnlockSGroup(p,g) locked=locked-1 end
    local seated=false
    local voices={}
    local sight=0
    function Sound_Play(path)
        table.insert(voices,path)
        if mode=="audio" then error("audio disabled") end
        return 1
    end
    function FOW_RevealArea(x,z,r,d) assert(r<=24 and d<=40) sight=sight+1 end
    function SGroup_SetAvgHealth(g,amt) assert(g=="sg_k5_medical" and amt==.55) end
    function Cmd_EnterTransport(g,c)
        assert(g=="sg_k5_medical" and c=="sg_k5_column")
        if mode~="blocked" then seated=true end
    end
    function Cmd_EmptyTransport(g,pos) assert(seated) seated=false end
    function SGroup_CountDeSpawned(g) return seated and 1 or 0 end
    function SGroup_DeSpawn(g) assert(g=="sg_k5_medical") K5Port.evac.party.sg[1]=nil end
    function EGroup_Create() return {} end
    function Player_GetEntities() return {} end
    function EGroup_CountSpawned(g) return 0 end
    function W40k_ShowSystemMessage(id) table.insert(signals,id) end
    function W40k_HideSystemMessage(id) end
    function Ping_Position(at) end
    function Cmd_AttackMovePos(k,at) attacks=attacks+1 end
    function Command_SquadPos(p,g,c,d)
        assert(c==SCMD_Move and p==enemy and #g==1 and d.x< -70)
        if g.key~="sg_k5_medical" and d.z < -50 then moves=moves+1 end
        g[1].x=d.x
        g[1].z=d.z
    end
    function Rule_AddInterval(fn,delay) assert(not tick and delay==1) tick=fn end
    function Rule_Remove(fn) assert(tick==fn) tick=nil end
    K5Port_Init()
    K5Port_Init()
    if mode=="reverse" or mode=="wastes" or mode=="orks" or mode=="allied" then assert(not tick) return end
    local s=K5Port
    run(50)
    assert(#s.groups==2 and attacks==2 and locked==3 and s.phase==1)
    if mode=="defeat" then army.dead=true run(1) assert(not tick and locked==0) return end
    army.units[2].x=0
    army.units[2].z=0
    army.units[2].hidden=true
    run(2)
    army.units[2].broken=true
    run(1)
    assert(#s.groups==2 and s.phase==1 and not s.finished)
    army.units[2].hidden,army.units[2].broken=nil,nil
    run(1)
    assert(#s.groups==3 and s.groups[3].sg[1].size==5)
    run(11)
    assert(#s.groups==3)
    run(1)
    assert(#s.groups==4 and s.groups[4].sg[1].bp=="guard_squad_chimera")
    assert(sight==1 and s.evac)
    if mode=="wiped" then
        for _,g in ipairs(s.groups) do g.sg[1]=nil end
        run(2)
        assert(not tick and moves==0 and locked==0)
        return
    end
    run(3)
    if mode=="lost" then s.column.sg[1]=nil end
    if mode=="loss" then s.groups[1].sg[1]=nil end
    run(49)
    assert(s.phase==5 and attacks==3 and s.evac.done)
    if mode=="blocked" then assert(s.evac.stage=="cut off")
    elseif mode=="lost" then assert(s.evac.stage=="destroyed")
    else
        assert(s.evac.stage=="through" and moves==(mode=="loss" and 3 or 4))
        assert(#signals==6 and #voices==6)
        assert(voices[5]=="speech/nis/k5_port_away")
    end
    run(75)
    assert(not tick and locked==0 and s.finished and not s.caption)
end
