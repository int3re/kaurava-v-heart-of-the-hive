-- One clean Lua 5.1 state per test. The actual siege code comes from K5Brood.scar.
local mode,init,step,added,removed=nil,nil,nil,0,0
local guard="guard_race"
local nids="tyranids_race"
local swarm,enemy,extra,players,defending,sign
local ended,letterbox,caption,target,restores,orbit=false,false,nil,nil,0,nil
local buildings,groups,locks,effects,playing={},{},{},{},{}
local messages,voices,objectives,completed,orders,kills={},{},{},{},{},{}
local faulty,serial,skipping=nil,0,false
local expected={
    guard_race={"guard_squad_kasrkin",6,"guard_squad_ogryns",4,"guard_squad_lemanruss",1},
    space_marine_race={"space_marine_squad_tactical",6,"space_marine_squad_assault",5,"space_marine_squad_dreadnought",1},
    chaos_marine_race={"chaos_marine_squad",6,"chaos_squad_raptor",5,"chaos_squad_defiler",1},
    eldar_race={"eldar_squad_dark_reapers",4,"eldar_squad_banshees",5,"eldar_squad_wraithlord_advance_sp",1},
    dark_eldar_race={"dark_eldar_squad_warrior",6,"dark_eldar_squad_scourge",4,"dark_eldar_squad_raider",1},
    ork_race={"ork_squad_shoota_boy",8,"ork_squad_nob",5,"ork_squad_killa_kan",1},
    tau_race={"tau_fire_warrior_squad",5,"tau_kroot_carnivore_squad",6,"tau_hammerhead_gunship_squad",1},
    sisters_race={"sisters_squad_battle_sister",6,"sisters_squad_celestian",5,"sisters_squad_immolator_tank",1},
    necron_race={"necron_basic_warrior_squad",6,"necron_immortal_squad",4,"necron_heavy_destroyer_squad",1}
}
local function count(t)
    local n=0
    for _ in pairs(t) do n=n+1 end
    return n
end
-- The mission protects optional calls with pcall. Do not lose failed checks inside it.
local function check(ok,why)
    if not ok then faulty=faulty or why end
end
local function flush() assert(not faulty,faulty) end
function print() end
-- The full module also registers an independent visual-only callback.
local filmInit=nil
local reserveInit=nil
function Scar_AddInit(fn)
    if K5Film_Init and fn==K5Film_Init then
        assert(not filmInit,"duplicate resin init")
        filmInit=fn
    elseif K5T19_Init and fn==K5T19_Init then
        assert(not reserveInit,"duplicate reserve callback")
        reserveInit=fn
    else
        assert(fn==K5Hive_Init and init==nil,"unexpected siege init")
        init=fn
    end
end
function Rule_AddInterval(fn,delay)
    check(not step and delay==.1 and fn==K5H_Step,"unexpected rule")
    step=fn added=added+1
end
function Rule_Remove(fn)
    check(step==fn,"removed wrong rule")
    step=nil removed=removed+1
end
function MetaMap_IsCoop() return mode=="coop" end
function MetaMap_GetAttackerRaceName() return enemy.race end
function MetaMap_GetDefenderRaceName() return mode=="owner" and guard or nids end
function MetaMap_GetPlayerRaceName()
    if mode=="observer" then return "ork_race" end
    return defending and nids or enemy.race
end
function MetaMap_GetDefendingTerritoryIndex()
    if mode=="query_error" then error("campaign not running") end
    return mode=="other" and 34 or 31
end
function World_GetPlayerCount() return #players end
function World_GetPlayerAt(i) return players[i+1] end
function Player_GetRaceName(p) return p.race end
function Player_GetStartPosition(p) return p.home end
function Cpu_IsCpuPlayer(p) return p.cpu end
function Player_IsAllied(a,b) return mode=="allied" or a.race==b.race end
function Player_IsAlive(p) return not p.dead end
function World_IsGameOver() return ended end
function World_SetTeamWin() check(false,"forced victory") end
function World_SetGameOver() check(false,"forced campaign outcome") end
function Player_Kill(p)
    local s=K5Hive
    check(p.race==nids and not p.dead and s.left==0 and s.nest and not s.nest.live
        and not s.shield and not letterbox and removed==1,"premature or wrong elimination")
    p.dead=true kills[p]=true
end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function EGroup_Create(name)
    check(not buildings[name],"repeated building")
    local g={name=name}
    buildings[name]=g
    return g
end
function Entity_CreateBuildingPositionForce(p,name,bp,pos,n)
    check(p==swarm and n==1,"wrong structure owner")
    local g=buildings[name]
    g.player=p g.pos=pos g.bp=bp g.alive=(mode~="placement_"..string.sub(name,7))
end
function EGroup_CountSpawned(g) return g.alive and 1 or 0 end
function EGroup_SetHealthInvulnerable(name,on)
    check(name=="eg_k5_nest","shield on wrong structure")
    buildings[name].shield=on
end
function Squad_Create(bp,owner,pos,n)
    if mode=="missing_squad" and bp=="k5_guard_squad_ogryns" then error("missing bp") end
    if mode=="nil_squad" and bp=="k5_guard_squad_kasrkin" then return nil end
    return {player=owner,bp=bp,pos=pos,n=n}
end
function Squad_Spawn(q,pos) q.alive=true end
function SGroup_Create(name)
    check(not groups[name],"duplicate squad group")
    local g={name=name}
    groups[name]=g
    return g
end
function SGroup_Add(g,q) g.unit=q g.player=q.player end
function SGroup_CountSpawned(g) return g.unit.alive and 1 or 0 end
function SGroup_GetPosition(g) return g.unit.pos end
local function lock(p,g)
    check(p.cpu and p==g.player and not locks[g],"invalid CPU lock")
    locks[g]=p
end
local function unlock(p,g)
    check(locks[g]==p,"unmatched CPU unlock")
    locks[g]=nil
end
Cpu_LockEGroup=lock Cpu_LockSGroup=lock Cpu_UnlockEGroup=unlock Cpu_UnlockSGroup=unlock
STANCE_StandGround=10
function Cmd_SetStance(name,stance)
    check(locks[groups[name]]==swarm and stance==STANCE_StandGround,"wrong guard stance")
end
function Cmd_AttackMovePos(name,pos)
    if mode=="orders_error" then error("unit command unavailable") end
    check(locks[groups[name]]==enemy,"AI order to human")
    orders[name]=pos
    groups[name].unit.pos=pos
end
function Cmd_AttackEGroup(name,dest)
    check(locks[groups[name]]==enemy and buildings[dest].alive,"attack on dead target")
    orders[name]=dest
end
function World_FXEventLooping(event,p)
    check(event=="data:Art/Events/k5/nerve" or event=="data:Art/Events/k5/brood" or event=="data:Art/Events/k5/fruit" or event=="data:Art/Events/k5/bile" or event=="data:Art/Events/k5/cinder","wrong effect")
    serial=serial+1 effects[serial]=p return serial
end
function World_FXEventDestroy(id)
    check(effects[id]~=nil,"duplicate FX release") effects[id]=nil
end
function FOW_RevealArea() end
function Ping_Position() end
function Objective_PingPosition() end
OS_Complete=1
function Objective_Add(o,show)
    if mode=="objective_error" then error("objective UI unavailable") end
    check(show and not objectives[o.title_id],"repeated objective") objectives[o.title_id]=true
end
function Objective_SubAdd(o,id)
    check(objectives[id] and not objectives[o.title_id],"invalid subobjective") objectives[o.title_id]=true
end
function Objective_SetState(id,state)
    if mode=="objective_error" then error("objective UI unavailable") end
    check(objectives[id] and not completed[id] and state==OS_Complete,"invalid objective completion")
    completed[id]=true
end
function W40k_ShowSystemMessage(msg)
    check(not caption,"overlapping captions")
    caption=msg messages[msg]=(messages[msg] or 0)+1
end
function W40k_HideSystemMessage(msg)
    check(caption==msg,"wrong caption hidden") caption=nil
end
function Sound_Play(name)
    if mode=="audio_error" then error("muted") end
    check(not next(playing),"overlapping voices")
    local id=string.match(name,"^speech/nis/k5_hive_(%a+)$")
    check(id~=nil,"unknown audio path")
    serial=serial+1 playing[serial]=id voices[id]=(voices[id] or 0)+1 return serial
end
function Sound_Stop(id)
    check(playing[id]~=nil,"duplicate voice stop") playing[id]=nil
end
function W40k_IsLetterboxed() return letterbox end
function W40k_Letterbox(on) letterbox=on end
function Camera_DefaultView() restores=restores+1 end
function Camera_SetTarget(pos) target=pos end
function Camera_SetOrbit(a)
    if mode=="camera_error" then error("camera unavailable") end
    check(a>=0 and a<=2*math.pi,"bad orbit")
    orbit=a
end
function Camera_SetDistance(d) check(d>0,"invalid lens") end
function Camera_SetDeclination(a) check(a>0 and a<math.pi/2,"invalid declination") end
function Misc_DetectKeyboardInput() return skipping end
local function advance(t)
    while K5Hive.tick<t do
        assert(step,"rule ended early at tick "..K5Hive.tick)
        step() flush()
    end
end
local function cleanup(n)
    local s=K5Hive
    assert(s.done and not step and added==1 and removed==1,"rule lifecycle")
    assert(not s.shield and not s.film and not letterbox and not caption and not s.page,"stale HUD or shield")
    assert(not buildings.eg_k5_nest or not buildings.eg_k5_nest.shield,"nest still invulnerable")
    assert(not next(effects) and not next(locks),"leaked effect or CPU lock")
    assert(not next(playing),"narration still playing after stop")
    assert(count(kills)==n and (n==0 or kills[swarm]),"unexpected eliminations")
    K5H_Stop() K5H_Step() init() flush()
    assert(added==1 and removed==1 and count(kills)==n,"repeated completion")
    return true
end
local excluded={coop=true,other=true,owner=true,observer=true,allied=true,no_api=true,
    no_pcall=true,query_error=true,unknown=true,off_axis=true,no_swarm=true,no_attacker=true}

function verifyHive(case)
    local s=K5Hive
    assert(filmInit==K5Film_Init,"unregistered resin callback")
    assert(reserveInit==K5T19_Init,"unregistered reserve callback")
    if reserveInit then reserveInit() assert(not K5Tactics19,"reserves entered a siege") end
    assert(s.territory==31 and init==K5Hive_Init and count(K5HiveAssault)==9)
    local side,race=string.match(case,"^(%a+):(.+)$")
    mode=side or case
    race=race or guard
    defending=mode=="scuttle" or mode=="defend" or mode=="held" or mode=="orders_error"
    sign=(defending or mode=="reverse") and -1 or 1
    swarm={race=nids,cpu=not defending,home=World_Pos(96*sign,20,96*sign)}
    enemy={race=race,cpu=defending,home=World_Pos(-96*sign,20,-96*sign)}
    players={enemy,swarm}
    if mode=="unknown" then enemy.race="unlisted_race" end
    if mode=="off_axis" then swarm.home.z=-swarm.home.z end
    if mode=="no_swarm" then players={enemy} end
    if mode=="no_attacker" then players={swarm} end
    if mode=="extra_base" then
        extra={race=nids,cpu=true,home=World_Pos(-96,20,96)}
        table.insert(players,extra)
    end
    if mode=="no_api" then MetaMap_GetDefendingTerritoryIndex=nil end
    if mode=="no_pcall" then pcall=nil end
    if mode=="no_fx" then World_FXEventLooping=nil end
    if mode=="silent" then Sound_Play=nil Sound_Stop=nil end
    init() init() flush()
    if excluded[mode] then
        assert(not step and added==0 and not s.started and not next(buildings))
        return true
    end
    assert(added==1 and s.swarm==swarm and s.attacker==enemy and s.sign==sign and s.defend==defending)
    advance(15) assert(not next(buildings) and not next(groups))
    if mode=="ended" then ended=true advance(16) return cleanup(0) end
    advance(16)
    if mode:match("^placement_") or mode=="camera_error" then return cleanup(0) end
    local a,b,n=buildings.eg_k5_east,buildings.eg_k5_west,buildings.eg_k5_nest
    assert(count(buildings)==3 and a.bp=="k5_synapse_node" and b.bp==a.bp and n.bp=="k5_queen_nest")
    assert(a.pos.x==56*sign and a.pos.z==-8*sign and b.pos.x==-8*sign and b.pos.z==56*sign)
    assert(n.pos.x==56*sign and n.pos.z==56*sign and n.pos.y==22 and n.shield)
    assert(letterbox and s.film=="entry" and target.x==44*sign and caption=="$18145420")
    assert(math.abs(orbit-(sign==1 and .73 or .73+math.pi))<.0001)
    assert(count(effects)==(mode=="no_fx" and 0 or 35) and count(locks)==(defending and 0 or 3))
    if mode=="ended_intro" then ended=true advance(17) return cleanup(0) end
    skipping=mode=="skip"
    if not skipping then
        local original=s.sound
        advance(39) assert(caption=="$18145420")
        advance(40) assert(caption=="$18145426" and s.sound==original)
        advance(69) assert(caption=="$18145421" and not next(groups))
        local second=s.sound
        advance(83) assert(caption=="$18145427" and s.sound==second)
    end
    advance(skipping and 22 or 122)
    assert(s.playing and not letterbox and restores==1 and target==(defending and swarm.home or enemy.home))
    if skipping then assert(not voices.pulse and not next(playing) and not messages["$18145426"] and not s.page) end
    if mode=="missing_squad" or mode=="nil_squad" then
        assert(#s.column==2 and s.column[2].g.unit.bp=="k5_guard_squad_lemanruss")
        ended=true advance(123) return cleanup(0)
    end
    assert(#s.column==3 and count(locks)==3)
    for i,q in ipairs(s.column) do
        local u=q.g.unit
        assert(q.owner==enemy and u.bp=="k5_"..expected[race][2*i-1] and u.n==expected[race][2*i])
        assert(u.pos.x==sign*(-73+(i-2)*9) and u.pos.z==sign*(-73-(i-2)*9))
    end
    if mode~="objective_error" then
        assert(objectives[defending and 18145410 or 18145400])
        if not defending then assert(objectives[18145403] and objectives[18145404]) end
    end
    if mode=="swarm_dead" or mode=="attacker_dead" then
        if mode=="swarm_dead" then swarm.dead=true else enemy.dead=true end
        advance(123) return cleanup(0)
    end
    if mode=="scuttle" then
        n.alive=false
        advance(130)
        assert(n.alive and n.shield and s.left==2 and not next(kills))
    end
    advance(220)
    if mode=="orders_error" then return cleanup(0) end
    if mode=="held" then
        for _,q in ipairs(s.column) do q.g.unit.alive=false end
        advance(450)
        assert(s.held and voices.hold==1 and messages["$18145431"]==1 and messages["$18145419"]==1 and not s.done and not next(kills))
        ended=true advance(451) return cleanup(0)
    end
    if defending then
        for i,q in ipairs(s.column) do assert(orders[q.name]==(i==2 and b.pos or a.pos)) end
        advance(320)
        for i,q in ipairs(s.column) do assert(orders[q.name]==(i==2 and b.name or a.name)) end
    else
        advance(320) assert(not next(orders),"human units were commandeered")
    end
    if mode=="reverse" or defending then a,b=b,a end
    a.alive=false
    if mode=="both" then b.alive=false end
    advance(325)
    if mode~="both" then
        assert(s.left==1 and n.shield and #s.broods==1 and s.broods[1].g.unit.bp=="k5_tyranids_squad_ravener")
        assert(count(effects)==(mode=="no_fx" and 0 or 8+#K5_GetVents()[sign][sign==1 and 2 or 1]+#K5_GetVents()[sign][3]) and caption=="$18145422")
        if mode=="ended_first" then ended=true advance(326) return cleanup(0) end
        if defending then
            for _,q in ipairs(s.column) do assert(orders[q.name]==b.pos or orders[q.name]==b.name) end
        end
        advance(330) assert(s.left==1 and #s.broods==1)
        b.alive=false advance(335)
    end
    assert(s.left==0 and n.shield and s.film=="wake" and not next(kills))
    assert(count(effects)==(mode=="no_fx" and 0 or 4+#K5_GetVents()[sign][3]))
    assert(#s.broods==(mode=="both" and 2 or 3))
    assert(s.broods[#s.broods-1].g.unit.bp=="k5_tyranids_squad_carnifex")
    assert(s.broods[#s.broods].g.unit.bp=="k5_tyranids_squad_hive_guard")
    if mode=="ended_wake" then ended=true advance(336) return cleanup(0) end
    advance(410) assert(not n.shield and not letterbox)
    assert(messages[defending and "$18145415" or "$18145416"]==1)
    if defending then
        for _,q in ipairs(s.column) do assert(orders[q.name]==n.pos or orders[q.name]==n.name) end
    elseif mode~="objective_error" then
        assert(completed[18145400] and completed[18145403] and completed[18145404] and objectives[18145405])
    end
    advance(710) assert(count(locks)==3 and not next(kills))
    for _,q in ipairs(s.broods) do assert(not locks[q.g],"temporary guard lock persisted") end
    n.alive=false advance(715)
    assert(s.film=="fall" and letterbox and not next(effects) and not next(kills))
    if not defending and mode~="objective_error" then assert(completed[18145405]) end
    if mode=="ended_fall" then ended=true advance(716) return cleanup(0) end
    if not skipping then
        local last=s.sound
        advance(737) assert(caption=="$18145430" and s.sound==last)
    end
    advance(skipping and 721 or 768)
    assert(restores==3 and not enemy.dead)
    if mode~="audio_error" and mode~="silent" then
        assert(voices.echo==1 and voices.wake==1 and voices.fall==1)
        assert(voices.last==(mode~="both" and 1 or nil))
    end
    return cleanup(extra and 2 or 1)
end
