-- Save-game regressions. Run in a fresh VM with the full packaged rule.
local loaded
local players={{race="tyranids_race"},{race="guard_race"},{race="tyranids_race"}}
local sg={sg_k5_column={},sg_k5_patients={},sg_k5_trench1={},sg_k5_battery={},sg_k5_siege1={},sg_k5_siege2={}}
local eg={eg_k5_ambulance={},eg_k5_relay1={},eg_k5_nest={},eg_k5_east={},eg_k5_west={}}
local caption,fail,protected
function import() end
function Scar_AddInit() end
function Scar_AddLoad(f) loaded=f end
function print(s) if string.find(s,"failed") then fail=s end end
function World_GetPlayerCount() return 3 end
function World_GetPlayerAt(i) return assert(players[i+1]) end
function Player_GetRaceName(p) return p.race end
function Player_IsAllied(p,q) return p.race==q.race end
function Player_GetStartPosition(p) return p end
function World_Pos(x,y,z) return {x=x,y=y,z=z} end
function SGroup_FromName(n) return assert(sg[n]) end
function SGroup_Exists(n) return sg[n]~=nil end
function EGroup_FromName(n) return assert(eg[n]) end
function EGroup_Exists(n) return eg[n]~=nil end
function W40k_HideSystemMessage() caption=nil end
function W40k_ShowSystemMessage(msg) caption=msg end
function EGroup_SetHealthInvulnerable(name,on) protected=on and eg[name] end
function primeRestore(case)
    local s
    if case=="capital" or case=="defence" then
        s=K5Hive
        s.started=true
        s.swarmSlot=2
        s.attackerSlot=1
        s.defend=case=="defence"
        s.race="guard_race"
        s.baseSlots={0,2}
        s.tick=421
        s.shield=true
        s.nest={name="eg_k5_nest",x=56,z=56}
        s.nodes={{name="eg_k5_west",x=-8,z=56,live=true},{name="eg_k5_east",x=56,z=-8,live=false}}
        s.broods={{name="sg_k5_siege1"}}
        s.column={{name="sg_k5_siege2"}}
        s.sound=38
        K5PulseGroups={{2,3},{},{6}}
        K5PulseSign=-1
    elseif case=="pool" or case=="spores" then
        s=K5Delta
        s.started=true
        s.guardSlot=1
        s.swarmSlot=0
        s.hold=15
        s.t=57
        s.basin=case=="pool"
        if not s.basin then s.used.far=true end
        K5TerrainHandles={9,10}
    elseif case=="city" then
        s=K5Port
        s.scheduled=true
        s.guardSlot=1
        s.swarmSlot=0
        s.clock=61
        s.column={name="sg_k5_column"}
        s.groups={{name="sg_k5_column"}}
        s.evac={stage="aboard",party={name="sg_k5_patients"},car={name="sg_k5_column"}}
    elseif case=="relays" then
        s=K5Masts
        s.registered=true
        s.guardSlot=1
        s.swarmSlot=0
        s.t=113
        s.posts={{name="eg_k5_relay1"}}
    elseif case=="gear" then
        K5Gear.scheduled=true
        K5Gear.slot=0
    elseif case=="bad" then
        K5Delta.started=true
        K5Delta.guardSlot=7
        K5Delta.swarmSlot=0
    elseif case~="idle" then error(case) end
    if s then s.caption="$18145312" end
    loaded=nil
end
function verifyRestore(case)
    assert(loaded and K5Voices==nil and K5Vents==nil)
    loaded()
    if case=="bad" then assert(fail and not caption) return true end
    assert(not fail,fail)
    if case=="idle" then assert(not caption and not K5Delta.started) return true end
    if case=="gear" then assert(not caption and K5Gear.player==players[1]) return true end
    assert(caption=="$18145312")
    if case=="capital" or case=="defence" then
        local s=K5Hive
        assert(s.tick==421 and s.attacker==players[2] and s.swarm==players[3] and #s.bases==2 and s.bases[1]==players[1])
        assert(s.home==players[s.defend and 3 or 2] and not s.sound)
        assert(s.broods[1].owner==s.swarm and s.broods[1].g==sg.sg_k5_siege1)
        assert(s.column[1].owner==s.attacker and s.column[1].g==sg.sg_k5_siege2)
        assert(protected==eg.eg_k5_nest and s.nodes[2].eg==eg.eg_k5_east and s.nodes[2].pos.z==-8)
        assert(not s.nodes[2].live and s.nest.pos.y==22 and K5PulseGroups[3][1]==6 and K5PulseSign==-1)
    elseif case=="city" then
        local s=K5Port
        assert(s.evac.car==s.groups[1] and s.column==s.evac.car and s.column.sg==sg.sg_k5_column)
        assert(s.evac.carrier==eg.eg_k5_ambulance and s.evac.party.sg==sg.sg_k5_patients and s.clock==61)
    elseif case=="relays" then
        local s=K5Masts
        assert(s.posts[1].eg==eg.eg_k5_relay1 and s.posts[1].team==sg.sg_k5_trench1 and s.gun==sg.sg_k5_battery)
    else
        local s=K5Delta
        assert(s.hold==15 and s.swarm==players[1] and s.guard==players[2] and s.t==57 and K5TerrainHandles[1]==9)
        assert((s.used.far==true)==(case=="spores"))
    end
    return true
end
