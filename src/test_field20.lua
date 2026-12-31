-- Loaded in the same lexical scope as the ordinary reserve fixture.
CT_Attacking,AD_Hard,AD_Advanced,SCMD_Move,SQUADSTATEID_Move=500,2,3,14,15
local restored,blocked,moves,shots,stops,gear=0,0,{},0,0,{}
local owned,neutral,watch={},{}
local level=3
function Cpu_GetDifficulty(p) assert(p==cpu) return level end
function Cpu_EnableComponent(p,on,k)
    assert(p==cpu and k==CT_Attacking)
    if on then restored=restored+1 else blocked=blocked+1 end
end
function Rule_AddOneShot(f,sec)
    assert(f==K5Field20_Resume and sec>0 and sec<=420)
    watch=f
end
function Rule_Exists(f) return f==tick or f==watch end
function EGroup_Clear(g) for i=#g,1,-1 do table.remove(g,i) end end
function SGroup_Destroy(g) assert(groups[g.key]==g) groups[g.key]=nil end
function SGroup_ContainsSquad(g,q) for _,v in ipairs(g) do if v==q then return true end end return false end
function Squad_GetHealthMax() return 100 end
function Squad_IsMoraleBroken(q) return q.broken or false end
function Player_CanSeePosition(p,spot) assert(p==cpu) return not config.fog end
function Entity_IsStrategicPoint(e) return e.bp=="strategic_point_flag" end
function MetaMap_GetDefenderRaceIndex() return 6 end
function MetaMap_GetTerritoryOwnerRaceIndex(i)
    if config.fault then error("missing strategic data") end
    if config.isolated and i~=config.site then return 0 end
    return config.cut==i and 0 or 6
end
local worldPoints=World_GetStrategicPoints
function World_GetStrategicPoints(g)
    if g.key~="eg_k5field20_flags" then return worldPoints(g) end
    for _,p in ipairs(neutral) do EGroup_Add(g,{bp="strategic_point_flag",pos=p}) end
end
function Player_GetStrategicPoints(p,g)
    if g.key=="eg_k5field20_flags" and p==cpu then
        for _,pt in ipairs(owned) do EGroup_Add(g,{bp="strategic_point_flag",pos=pt}) end
    end
end
function Command_SquadPos(p,g,c,pos)
    assert(p==cpu and c==SCMD_Move and #g==1 and g[1].owner==cpu)
    table.insert(moves,{unit=g[1],pos=pos})
end
function Cmd_AttackGroundPos(key,pos)
    local q=groups[key][1]
    assert(q.owner==cpu and q.bp=="guard_squad_basilisk" and not config.fog)
    shots=shots+1
end
function Cmd_StopSquads(key) assert(groups[key]) stops=stops+1 end
function Squad_CanUpgradeWeapon(q,w) return not config.locked and q.owner==cpu end
function Squad_UpgradeWeapon(q,w)
    assert(Squad_CanUpgradeWeapon(q,w))
    table.insert(gear,w)
    q.weapon=w
    return true
end
local function runTo(sec)
    while tick and K5Tactics19.clock<sec do
        tick()
        assert(not invalid,invalid)
        assert(not failed,failed)
        if K5Field20 then
            -- Saved operational state may include scalar-only records. No handles.
            for key,v in pairs(K5Field20) do
                if type(v)=="table" then
                    assert(key=="plan" or key=="observed" or key=="convoy" or key=="exit",key)
                    for _,val in pairs(v) do
                        assert(type(val)=="number" or type(val)=="string" or type(val)=="boolean",key)
                    end
                else
                    assert(type(v)~="userdata" and type(v)~="function",key)
                end
            end
        end
    end
end

function testField20(case,site,race,hq,shape,disconnected,commandMode)
    local function pos(x,z) return World_Pos(x-96,1,(z or 0)-96) end
    config={attacker="tyranids_race",player="tyranids_race",site=site,enemy=race,strong=false,coop=false}
    config.isolated=disconnected
    if commandMode then
        K5Base17={ready=true,defend=false,foes=1,foe=race,site=site,humanID=13,defence=6}
        function Entity_GetHealthMax() return 100 end
        function MetaMap_GetTerritoryMilitaryStrength(id) return 7 end
        function PlayerProfile_GetVar() return "" end
    end
    K5Brood={active=false}
    if not K5HQ17_Ordinary then function K5HQ17_Ordinary(i) return i==site end end
    if not K5Base17_Maps then
        function K5Base17_Maps() return {{site=site,points={}}} end
        function K5Base17_Map() return true end
    end
    for _,m in ipairs(K5Base17_Maps()) do if m.site==site then objects=m.points end end
    cpu={id=11,race=race,home=pos(0),team=2,cpu=true,alive=true,cap=12,
         entities={},squads={},funds={445,200}}
    human={id=13,race="tyranids_race",home=pos(192),team=1,cpu=false,alive=true,squads={}}
    players={human,cpu}
    local base=building(cpu,hq,-96,-96)
    base.tech="addon_guard_hq_1"
    if case~="underbuilt" then building(cpu,"guard_infantry",-102,-78).queue={} end
    if case=="incomplete" then cpu.entities[2].progress=.9 end
    if case=="coop" then config.coop=true end
    if case=="mirror" then config.attacker=race end
    if case=="ally" then config.allied=true end
    if case=="standard" then level=1 end
    if case=="hard" then level=2 end
    if case=="cut" or case=="isolated" then config.cut=0 end
    if case=="unknown" then config.fault=true end
    if case=="extra" then table.insert(players,{id=99,home=cpu.home,race=race,cpu=true,alive=true,team=2}) end
    local doctrine=K5Field20_Doctrine(race)
    assert(doctrine.style==shape)
    local roles={}
    for name,role in pairs(doctrine.roles) do roles[role]=name end
    local function add(name,x)
        return squad(cpu,name,-96+x,-96)
    end
    local target=squad(human,"tyranids_squad_warrior",6,-96)
    local troops={}
    if case=="weapon" or case=="fog" or case=="friendly" or case=="noMoney" or
       case=="mission" or case=="crew" or case=="blocked" or case=="grenade" or case=="tooClose" then
        local infantry=add("guard_squad_guardsmen",10)
        local gun=add("guard_squad_basilisk",3)
        if case=="mission" then
            SGroup_Add(SGroup_Create("sg_k5_battery"),gun)
            SGroup_Add(SGroup_Create("sg_k5_trench1"),infantry)
        end
        if case=="grenade" then target.bp="tyranids_squad_termagant" end
        if case=="crew" then target.bp="tyranids_squad_carnifex" end
        if case=="noMoney" then cpu.funds={109,42} end
        if case=="blocked" then config.locked=true end
        if case=="fog" then config.fog=true end
        if case=="friendly" then add("guard_squad_enginseer",98) end
        if case=="tooClose" then gun.pos=pos(90) end
        for i=1,2 do squad(human,"tyranids_squad_genestealer",7+i,-96) end
        start()
        runTo(60)
        local safe=case~="mission" and case~="friendly" and case~="fog" and case~="tooClose"
        assert(shots==(safe and 1 or 0))
        if case=="noMoney" or case=="blocked" or case=="mission" then assert(#gear==0)
        else assert(#gear==1 and gear[1]==(case=="grenade" and "guard_grenade_launcher_guardsmen" or "guard_plasma_gun_guardsmen")) end
        if case=="crew" then assert(calls.ordered==1) end
        visible=false
        runTo(188)
        assert(stops==shots and shots==(safe and 1 or 0) and not SGroup_Exists("sg_k5field20_gun"))
        return true
    end
    for i=1,6 do
        local role=({"fast","line","heavy","line","fast","line"})[i]
        troops[i]=add(assert(roles[role]),i*2)
    end
    if case=="understaffed" then for i=4,6 do troops[i].training=true end end
    if case=="weak" then for i=1,6 do troops[i].hp=35 end end
    if case=="busy" then for i=1,6 do troops[i].hit=true end end
    if case=="morale" then for i=1,6 do troops[i].broken=true end end
    neutral={pos(43),pos(82,25)}
    local patrol=case=="patrol" or case=="killedScout" or case=="busyScout"
    if case=="hero" then target.bp="tyranids_squad_hive_tyrant_hg_dxp3" end
    if patrol or case=="transfer" or case=="isolated" or case=="hidden" or case=="relief" then
        target.hidden=true
        if not patrol then owned={pos(62)} end
    end
    if case=="screen" then target.pos=pos(54) neutral={pos(24)} end
    if case=="near" then target.pos=pos(22) end
    start()
    runTo(48)
    if case=="coop" or case=="ally" or case=="mirror" or case=="extra" then
        assert(blocked==0 and not K5Field20) return true
    end
    local s=assert(K5Field20)
    assert(not s.done and s.held and blocked==1 and watch)
    if case=="reload" then
        watch=nil tick=nil
        restore() restore()
        assert(watch and tick and blocked==1)
    elseif case=="watchdog" then
        watch() watch()
        assert(restored==1 and not s.held)
    elseif case=="stop" then
        config.over=true
        runTo(56)
        assert(restored==1 and not tick)
    elseif case=="identity" then
        human.id=21
        runTo(56)
        assert(restored==1 and not tick)
    elseif case=="fault" then
        Squad_IsMoraleBroken=function() error("simulated failure") end
        runTo(56)
        assert(restored==1 and s.done)
    elseif case=="unknown" then assert(s.depth==-1)
    elseif case=="near" or case=="screen" then
        assert(#calls.move==1 and not s.launched)
        if case=="screen" then assert(calls.move[1].pos==neutral[1]) end
    elseif patrol then
        assert(#moves==1 and moves[1].pos==neutral[1])
        if case=="killedScout" then moves[1].unit.hp=0 end
        if case=="busyScout" then moves[1].unit.state=SQUADSTATEID_Move end
        runTo(152)
        if case=="busyScout" then assert(#moves==1) return true end
        assert(#moves>=2 and moves[2].pos==neutral[2])
        if case=="killedScout" then assert(moves[1].unit~=moves[2].unit) end
    elseif case=="transfer" or case=="isolated" or case=="relief" then
        runTo(72)
        if case=="isolated" then assert(s.depth==-1 and not s.rx) return true end
        local g=assert(groups.sg_k5field20_detail)
        assert(s.rx==owned[1].x)
        if case=="relief" then
            g[1].hp=0
            runTo(104)
            assert(not s.rx and not groups.sg_k5field20_detail)
            runTo(152)
            assert(s.rx and groups.sg_k5field20_detail[1]~=g[1])
            return true
        end
        g[1].pos=owned[1]
        owned={}
        runTo(104)
        assert(not s.rx and moves[#moves].pos==base.pos and not groups.sg_k5field20_detail)
    else
        runTo(296)
        assert(#calls.move==0)
        if case=="lost" then target.hidden=true end
        if case=="retask" then
            local threat=squad(human,"tyranids_squad_hive_tyrant_hg_dxp3",-74,-96)
            runTo(332)
            assert(#calls.move==1 and calls.move[1].pos==threat.pos and not s.launched and s.muster==0)
            return true
        end
        runTo(commandMode and 416 or 396)
        assert(not s.done)
        if case=="lost" or case=="hidden" or case=="underbuilt" or case=="understaffed" or case=="incomplete"
           or case=="weak" or case=="busy" or case=="morale" then
            assert(#calls.move==0 and (not target.hidden or not s.seen))
            assert(not s.launched and s.muster==0)
        else
            local limit=(case=="cut" or disconnected) and 1 or math.min(3,level+1)
            assert(s.launched>=300+doctrine.delay and #calls.move>=1 and #calls.move<=limit)
            local cost,used=0,{}
            for _,m in ipairs(calls.move) do
                local role=doctrine.roles[m.q.bp]
                assert(not used[m.q] and m.q.owner==cpu)
                assert(m.pos==target.pos or m.pos==neutral[2])
                used[m.q]=true
                cost=cost+(role=="heavy" and 3 or (role=="line" and 2 or 1))
            end
            assert(cost<=5)
            if case=="cut" then assert(s.launched>=368 and #calls.move==1) end
        end
        runTo(428)
        assert(restored==1 and not s.held)
    end
    return true
end
