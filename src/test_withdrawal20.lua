-- Appended to test_base17.lua to reuse the real victory and profile callbacks.
function testWithdrawal20(case,race,hq,route)
    local src,dst=34,32
    if route then
        src,dst=route.src,route.dst
        outpost=route.map
    end
    G=race
    CT_SquadCap,CT_Support=1,2
    SCMD_Move,SQUADSTATEID_Idle=7,0
    local two=case=="motor" or case=="duplicate" or case=="vehicleOnly" or case=="supportFull"
    local motor,inf=K5Ret20_Kit(G,2),K5Ret20_Kit(G,1)
    function Entity_IsStrategicPoint(e) return true end
    function EGroup_Clear(g) for i=#g,1,-1 do table.remove(g,i) end end
    function Squad_GetActiveCommand(q) return SQUADSTATEID_Idle end
    function Player_CanSeeSquad(cpu,q) return case~="blind" end
    function Squad_WeaponCount(q,name) return q.guns and q.guns[name] or 0 end
    function SGroup_Destroy(g)
        for k,v in pairs(groups) do if v==g then groups[k]=nil return end end
        error("unknown group")
    end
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
        if k~=key or (v~="used" and (not over or winner~=1 or writes~=1) and
           not (site==dst and ledger[key] and K5Ret20_Decode(v))) then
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
    function SGroup_ContainsSquad(g,q) return g[1]==q or g[2]==q end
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
    function Squad_GetPosition(q) return q.pos or q.owner.start end
    function Squad_GetHealth(q) return q.hp end
    function Squad_GetHealthMax(q) return q.cap end
    function Squad_Count(q) return q.n end
    function Squad_GetMax(q) return 8 end
    function Squad_HasMorale(q) return true end
    function Squad_GetMorale(q) return q.morale end
    function Cpu_IsEnabled(p) return p.slot.cpu end

    local bad={empty=true,leader=true,hero=true,hit=true,broken=true,protected=true,
               attached=true,busy=true,dead=true,noRoute=true,failedWin=true,invalid=true,instant=true,captured=true,intercepted=true,blocked=true,late=true,repaired=true}
    local mode=case=="failedWin" and "write_error" or "normal"
    local unit=assert(K5Ret20_Unit(G))
    if not route or not route.value then
        start(false,src,case=="noRoute" and "1100" or "0000",mode)
        assert(K5Base17 and K5Base17.ready,"first deployment")
        local first={owner=bot,bp=unit[1],hp=213,cap=400,n=4,morale=.413}
        first.guns={}
        for _,name in ipairs(inf.guns) do first.guns[name]=1 end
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
        local cpu={slot=bot}
        local hqEntity=bot.entities[1]
        local base={hq=hqEntity,pos=bot.start,finished=3}
        local points=Player_GetStrategicPoints
        local missing=false
        local orders=0
        local target=World_Pos(bot.start.x+44,20,bot.start.z)
        function Player_GetStrategicPoints(p,g)
            if g.name~="eg_k5field20_flags" then return points(p,g) end
            assert(p.slot==bot)
            if not missing then table.insert(g,{pos=target}) end
        end
        function Command_SquadPos(p,g,cmd,pos)
            assert(p.slot==bot and cmd==SCMD_Move and pos==target)
            orders=orders+1
            if case=="blocked" then return false end
            if case~="late" then g[1].pos=pos end
        end
        local s={site=src,clock=44,human=23,cpu=88,depth=1,foe=G}
        K5Field20=s
        local alarm={count=0,reports={}}
        local function command(t)
            s.clock=t
            K5Command21_Tick(s,cpu,base,alarm)
        end
        if case=="convoy" or case=="ambush" or case=="cutTrip" or case=="lostPost" or case=="noTruck" then
            local truck={bp=K5Command21_Policy(G)[1],owner=bot,hp=350,cap=400,n=1,morale=1}
            for i=1,3 do table.insert(bot.squads,{bp=unit[1],owner=bot,hp=350,cap=400,n=4,morale=1}) end
            if case~="noTruck" then table.insert(bot.squads,truck) end
            if case=="cutTrip" then s.depth=-1 end
            command(44)
            command(300)
            if case=="cutTrip" or case=="noTruck" then assert(orders==0 and not s.convoy) return end
            assert(orders==2 and s.convoy and K5Command21_Busy(truck))
            if case=="ambush" then truck.hp=0 end
            if case=="lostPost" then missing=true end
            command(304)
            assert(not s.convoy and not K5Command21_Busy(truck))
            if case~="convoy" then assert(s.transferAt==400) end
            command(308)
            assert(orders==(case=="convoy" and 3 or 2) and s.plan.intercepted==(case~="convoy"))
            command(480)
            assert(not s.convoy)
            return
        end
        if two or case=="lostVehicle" then
            if case~="duplicate" then
                local vehicle={owner=bot,bp=motor.bp,n=1,hp=257,cap=1100,morale=.8}
                if motor.guns[1] then vehicle.guns={[motor.guns[1]]=1} end
                table.insert(bot.squads,vehicle)
            end
        end
        if case=="vehicleOnly" then table.remove(bot.squads,1) end
        if case=="legacy" then first.guns={} end
        alarm.reports.heavy={d=150^2,unit=human,pos=human.start}
        command(44)
        command(48)
        command(52)
        assert(K5Command21_Intel(s)==(case=="blind" and 0 or 3))
        assert(orders==0)
        if case~="instant" then
            hqEntity.hp=55
            command(56)
        end
        if case=="repaired" then hqEntity.hp=90 command(60) assert(not s.exit) end
        if case=="captured" then missing=true end
        if case=="intercepted" then first.hp=0 end
        if case=="hurt" then first.hp=130 end
        if case=="lostVehicle" then bot.squads[2].hp=0 end
        if case=="loss" then lose() assert(not ledger[key]) return end
        win()
        Player_GetStrategicPoints=points
        K5Field20=nil
        if bad[case] then assert(not ledger[key] or ledger[key]=="invalid") return end
        local value=assert(ledger[key],"missing transfer")
        local r=assert(K5Ret20_Decode(value))
        assert(r.src==src and r.dst==dst and r.foe==G and r.intel==(case=="blind" and 0 or 3))
        assert(table.getn(r.items)==(two and case~="vehicleOnly" and 2 or 1))
        if case~="vehicleOnly" then
            assert(r.items[1].n==4 and r.items[1].hp==(case=="hurt" and 130 or 213) and r.items[1].morale==413)
        end
        assert(not K5Ret20_Decode(value.."X") and not K5Ret20_Link(34,35))
        if case=="legacy" then
            local body="R1_34_32_4_guard_race_4_213_532_413_"..r.seq.."_"..r.seal
            ledger[key]=body..K5Base17_Tail(body)
        end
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
        if case=="supportFull" and t==CT_Support then return 10 end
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
    local arrivals={}
    function Squad_Create(bp,cpu,pos,n)
        tries=tries+1
        local vehicle=tries==2 and case~="duplicate" or case=="vehicleOnly"
        assert((ledger[key]=="used" or (tries==1 and K5Ret20_Decode(ledger[key]))) and cpu.slot==bot and pos==post)
        assert(n==(vehicle and 1 or tries==2 and 5 or 4) and bp==(vehicle and motor.bp or unit[1]))
        if case=="spawnFail" then return end
        arrival={owner=bot,bp=bp,hp=600,cap=case=="cappedHP" and 200 or vehicle and 1300 or 600,
                 n=case=="partial" and 5 or n,at=s.clock,guns={}}
        table.insert(arrivals,arrival)
        return arrival
    end
    function Squad_ForceUpgradeWeapons(q,name,n)
        assert(n>0 and q==arrival)
        if case=="gunFail" then return 0 end
        q.guns[name]=n
        return n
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
    if cached then
        local d=K5Field20_Doctrine(G)
        s.plan={counter="heavy",screen="line"}
        K5Command21_Adjust(s,d)
        if case~="legacy" and case~="blind" then assert(d.focus=="heavy" and s.intel==3) end
    end
    if case=="preloaded" then ledger[key]="used" end
    for i=44,384,4 do tick(i) end
    assert(not forbidden and not over and s.retDone)
    local ok=case=="normal" or case=="duplicate" or case=="cut" or case=="reenabled" or case=="cappedHP" or
             case=="blind" or case=="legacy" or case=="hurt" or case=="lostVehicle" or two
    if ok then
        local expected=two and case~="vehicleOnly" and case~="supportFull" and 2 or 1
        assert(tries==expected and destroyed==0 and s.returned==src,"arrival "..tries.." destroyed "..destroyed)
        assert(shown==1 and hidden==1 and (ledger[key]=="used" or case=="supportFull"))
        assert(arrivals[1].at==(case=="cut" and 168 or case=="reenabled" and 156 or 120))
        if case~="vehicleOnly" then
            assert(arrivals[1].hp<=(case=="hurt" and 130.01 or 213.01) and arrivals[1].morale==.413)
            if case~="legacy" then
                for _,weapon in ipairs(inf.guns) do assert(arrivals[1].guns[weapon]==1) end
            end
        end
        if expected==2 then assert(arrival.at==156) end
        if two and case~="supportFull" and case~="duplicate" then
            assert(arrival.bp==motor.bp and arrival.hp<=257.01 and arrival.morale==.8)
            if motor.guns[1] then assert(arrival.guns[motor.guns[1]]==1) end
        end
        if case=="duplicate" then assert(arrival.hp<=198.01 and arrival.n==5) end
        if case=="supportFull" then
            local remainder=assert(K5Ret20_Decode(ledger[key]))
            assert(table.getn(remainder.items)==1 and remainder.items[1].slot==2)
        end
        assert(not K5Ret20_Eligible(arrival,{slot=bot},arrival.bp))
        groups.sg_k5ret20_arrived=nil
        s=state()
        s.incoming,s.retUntil=cached,240
        tick(120)
        assert(tries==expected and s.retDone)
    elseif case=="spawnFail" or case=="partial" or case=="gunFail" then
        assert(tries==1 and destroyed==(case=="spawnFail" and 0 or 1) and shown==0 and ledger[key]=="used")
    else
        assert(not arrival and tries==0 and not s.returned and shown==0)
    end
end
