-- Appended to test_base17.lua to reuse the real victory and profile callbacks.
function testWithdrawal20(case,race,hq,route)
    local src,dst=34,32
    if route then
        src,dst=route.src,route.dst
        outpost=route.map
    end
    G=race
    local oldSide=side
    side=function(id,team,kind,x,z,bp)
        return oldSide(id,team,kind,x,z,team==2 and hq or bp)
    end
    writes,readsProfile,profile=0,0,""
    local oldOwner=MetaMap_GetTerritoryOwnerRaceIndex
    function MetaMap_GetTerritoryOwnerRaceIndex(i)
        if route then
            if i==31 or (route.value and i==src) then return 9 end
            return (i==dst or i==src) and 4 or 5
        end
        if i<31 then return 4 end
        return oldOwner(i)
    end
    function MetaMap_GetTerritoryMilitaryStrength(i) return i==32 and 1 or 4 end
    local oldGet,oldSet=PlayerProfile_GetVar,PlayerProfile_SetVar
    local ledger,arrival={},nil
    local key="K5Reserve20_"..dst
    if route and route.value then
        ledger[key]=route.value
        if route.bank==(outpost and outpost.key or "K5Base17_V1") then profile=route.profile end
    end
    function PlayerProfile_GetVar(k)
        if string.find(k,"K5Reserve20_",1,true)==1 then return ledger[k] or "" end
        if route and route.value and k==route.bank then return route.profile end
        return oldGet(k)
    end
    function PlayerProfile_SetVar(k,v)
        if string.find(k,"K5Reserve20_",1,true)~=1 then return oldSet(k,v) end
        if k~=key or (v~="used" and (not over or winner~=1 or writes~=1)) then
            forbidden=true
            error("invalid authorization")
        end
        if case~="writeFail" or v~="used" then ledger[k]=v end
    end

    local original=SGroup_Exists
    function SGroup_Exists(k) return groups[k]~=nil or original(k) end
    function SGroup_FromName(k) return assert(groups[k]) end
    function SGroup_Create(k) assert(not groups[k]) groups[k]={} return groups[k] end
    function SGroup_Add(g,q) table.insert(g,q) end
    function SGroup_ContainsSquad(g,q) return g[1]==q end
    function SGroup_CountSpawned(g) return #g end
    function SGroup_GetSpawnedSquadAt(g,i) return assert(g[i]) end
    function Player_GetSquads(p) return p.slot.squads or {} end
    function Squad_GetPlayerOwner(q) return {slot=q.owner} end
    function Squad_GetBlueprintName(q) return q.bp end
    function Squad_IsAttached(q) return case=="attached" end
    function Squad_IsUnderAttack(q) return case=="hit" end
    function Squad_IsUpgrading(q) return case=="busy" end
    function Squad_IsReinforcing(q) return false end
    function Squad_IsReinforcingLeader(q) return false end
    function Squad_HasLeader(q) return case=="leader" end
    function Squad_GetHealthInvulnerable(q) return false end
    function Squad_IsMoraleBroken(q) return case=="broken" end
    function Squad_GetPosition(q) return q.owner.start end
    function Squad_GetHealth(q) return q.hp end
    function Squad_GetHealthMax(q) return q.cap end
    function Squad_Count(q) return q.n end
    function Squad_GetMax(q) return 8 end
    function Squad_HasMorale(q) return true end
    function Squad_GetMorale(q) return q.morale end
    function Cpu_IsEnabled(p) return p.slot.cpu end

    local bad={empty=true,leader=true,hero=true,hit=true,broken=true,protected=true,
               attached=true,busy=true,dead=true,noRoute=true,failedWin=true,invalid=true}
    local mode=case=="failedWin" and "write_error" or "normal"
    local unit=assert(K5Ret20_Unit(G))
    if not route or not route.value then
        start(false,src,case=="noRoute" and "1100" or "0000",mode)
        assert(K5Base17 and K5Base17.ready,"first deployment")
        local first={owner=bot,bp=unit[1],hp=213,cap=400,n=4,morale=.413}
        bot.squads={first}
        if case=="duplicate" then
            table.insert(bot.squads,1,{owner=bot,bp=unit[1],hp=97,cap=300,n=3,morale=.5})
            table.insert(bot.squads,{owner=bot,bp=unit[1],hp=198,cap=500,n=5,morale=.5})
        end
        if case=="protected" then groups.sg_k5_relief={first} end
        if case=="empty" then bot.squads={} end
        if case=="dead" then first.hp=0 end
        if case=="hero" then first.bp="guard_squad_command_squad" end
        if case=="invalid" then ledger[key]="invalid" end
        if case=="loss" then lose() assert(not ledger[key]) return end
        win()
        if bad[case] then assert(not ledger[key] or ledger[key]=="invalid") return end
        local value=assert(ledger[key],"missing transfer")
        local r=assert(K5Ret20_Decode(value))
        assert(r.src==src and r.dst==dst and r.n==4 and r.hp==213 and r.morale==413 and r.foe==G)
        assert(not K5Ret20_Decode(value.."X") and not K5Ret20_Link(34,35))
        if route then return {value=value,bank=K5Base17_Key(K5Base17.bank),profile=profile} end
        if case=="corrupt" then ledger[key]=value.."X" end
    end

    start(false,dst,"0010","normal")
    assert(K5Base17 and K5Base17.ready,"second deployment")
    if case=="changedOwner" then mask="0000" end
    if case=="wrongRace" then G="ork_race" end
    if case=="coop" then paired=true end
    if case=="stale" then profile="" end
    local function state()
        return {site=dst,foe=G,cpu=88,human=23,scoutAt=500,transferAt=500,depth=case=="cut" and -1 or 1}
    end
    local s=state()
    K5Tactics19=s
    local alert={count=case=="danger" and 1 or 0,reports={}}
    if case=="near" then alert.reports.synapse={d=64^2} end
    local function tick(time)
        s.clock=time
        if route then
            K5Field20=s
            K5Field20_Run(s,{slot=bot},{pos=bot.start},alert)
            assert(not s.retFault)
        else
            K5Ret20_Update(s,{slot=bot},{pos=bot.start},alert)
        end
    end
    function Player_GetCurrentSquadCap(p,t)
        if case=="cap" or (case=="reenabled" and s.clock<145) then return 10 end
        return 2
    end
    function Player_GetMaxSquadCap(p,t) return 10 end
    function Player_CanSeePosition(p,pos) assert(p.slot==human) return case=="visible" end
    function Entity_IsStrategicPoint(e) return true end
    function EGroup_Clear(g) for i=#g,1,-1 do table.remove(g,i) end end
    local post=World_Pos(bot.start.x+22,20,bot.start.z)
    function Player_GetStrategicPoints(p,g)
        assert(p.slot==bot)
        if case~="noPost" then table.insert(g,{pos=post}) end
        table.insert(g,{pos=World_Pos(bot.start.x+105,20,bot.start.z)})
    end
    local tries,destroyed,shown,hidden=0,0,0,0
    function Squad_Create(bp,cpu,pos,n)
        tries=tries+1
        assert(ledger[key]=="used" and bp==unit[1] and n==4 and cpu.slot==bot and pos==post)
        if case=="spawnFail" then return end
        arrival={owner=bot,bp=bp,hp=600,cap=case=="cappedHP" and 200 or 600,
                 n=case=="partial" and 5 or n,at=s.clock}
        return arrival
    end
    function Squad_Spawn(q,pos) assert(q==arrival and pos==post) end
    function Squad_Destroy(q) assert(q==arrival) destroyed=destroyed+1 end
    function Squad_SetHealth(q,v) assert(q==arrival) q.hp=v*q.cap end
    function Squad_SetMorale(q,v) assert(q==arrival) q.morale=v end
    local label="$18149000"
    if src>=32 then label="$"..(18149001+src-32) end
    function W40k_ShowSystemMessage(msg) if msg==label then shown=shown+1 end end
    function W40k_HideSystemMessage(msg) if msg==label then hidden=hidden+1 end end
    tick(40)
    local cached=s.incoming
    if case=="preloaded" then ledger[key]="used" end
    for i=44,384,4 do tick(i) end
    assert(not forbidden and not over and s.retDone)
    if case=="normal" or case=="duplicate" or case=="cut" or case=="reenabled" or case=="cappedHP" then
        assert(tries==1 and destroyed==0 and s.returned==src,"arrival "..tries)
        assert(shown==1 and hidden==1 and ledger[key]=="used")
        assert(arrival.at==(case=="cut" and 168 or case=="reenabled" and 156 or 120))
        assert(arrival.hp<=213.01 and arrival.hp/arrival.cap<=.533 and arrival.morale==.413)
        assert(not K5Ret20_Eligible(arrival,{slot=bot},unit[1]))
        -- Replay a save from before the arrival, without the temporary group.
        groups.sg_k5ret20_arrived=nil
        s=state()
        s.incoming,s.retUntil=cached,240
        tick(120)
        assert(tries==1 and s.retDone)
    elseif case=="spawnFail" or case=="partial" then
        assert(tries==1 and destroyed==(case=="partial" and 1 or 0) and shown==0 and ledger[key]=="used")
    else
        assert(not arrival and tries==0 and not s.returned and shown==0)
    end
end
