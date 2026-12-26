-- Run via qa_native.py in a fresh Lua VM for each experiment.
function import() end
function print() end
function Scar_AddInit(fn) if fn==K5Brood_Init then init=fn elseif fn==K5Landing_Init then initLanding=fn end end
function Rule_AddInterval(fn, delay)
  assert(delay == 1 and tick == nil)
  tick=fn
end
function Rule_Remove(fn) assert(fn==tick) tick=nil end
local paired=true
function MetaMap_IsCoop() return paired end
local host={race='tyranids_race',alive=true}
local guest={race='tyranids_race',alive=true}
local cpu={race='guard_race',alive=true,cpu=true}
local allied=true
local players={host,guest,cpu}
function World_GetPlayerCount() return #players end
function World_GetPlayerAt(i) return assert(players[i+1]) end
function Cpu_IsCpuPlayer(p) return p.cpu or false end
function Player_IsAllied(a,b) return allied and a==host and b==guest end
function Player_IsAlive(p) return p.alive end
function Player_GetRaceName(p) return p.race end
local squads={}
local function add(kind,attached)
  local s={owner=host,bp='tyranids_squad_'..kind,attached=attached}
  table.insert(squads,s)
  return s
end
local hero=add('hive_tyrant_hg_dxp3')
local a=add('termagant')
local worker=add('woth')
local b=add('genestealer')
local attached=add('warrior',true)
local c=add('carnifex')
function Player_GetSquads(p)
  assert(p==host)
  local group={}
  for _,s in ipairs(squads) do if s.owner==p then table.insert(group,s) end end
  return group
end
function SGroup_CountSpawned(g) return #g end
function SGroup_GetSpawnedSquadAt(g,i) return assert(g[i]) end
function Squad_GetBlueprintName(s) return s.bp end
function Squad_IsAttached(s) return s.attached end
function Squad_GetPlayerOwner(s) return s.owner end
local moves=0
function Squad_SetPlayerOwner(s,p)
  assert(s.owner==host and p==guest and not s.attached)
  s.owner=p
  moves=moves+1
end
-- Every lookup may yield a new wrapper for the same simulation object.
-- Keep these doubles local to the ownership fixture, leaving the other
-- mission fixtures free to install their own engine functions.
local function exerciseHandles()
  local function value(x) return x.item or x end
  local function ref(x) return {item=x} end
  local byName={}
  function World_GetPlayerAt(i) return ref(assert(players[i+1])) end
  function Player_GetID(p) return value(p).id end
  function Cpu_IsCpuPlayer(p) return value(p).cpu or false end
  function Player_IsAllied(p,q) return allied and value(p)==host and value(q)==guest end
  function Player_IsAlive(p) return value(p).alive end
  function Player_GetRaceName(p) return value(p).race end
  function Player_GetSquads(p)
    local group={}
    assert(value(p)==host)
    for _,s in ipairs(squads) do if s.owner==host then table.insert(group,s) end end
    return group
  end
  function SGroup_GetSpawnedSquadAt(g,i) return ref(assert(g[i])) end
  function Squad_GetBlueprintName(s) return value(s).bp end
  function Squad_IsAttached(s) return value(s).attached end
  function Squad_GetPlayerOwner(s) return ref(value(s).owner) end
  function Squad_SetPlayerOwner(s,p)
    local sq=value(s)
    assert(sq.owner==host and value(p)==guest and not sq.attached)
    sq.owner=guest
    moves=moves+1
  end
  function SGroup_Exists(name) return byName[name]~=nil end
  function SGroup_CreateIfNotFound(name)
    if not byName[name] then byName[name]={} end
    return ref(byName[name])
  end
  function SGroup_FromName(name) return ref(assert(byName[name])) end
  function SGroup_ContainsSquad(g,s) return value(g)[value(s)]==true end
  function SGroup_Add(g,s) value(g)[value(s)]=true end
  host.id,guest.id,cpu.id=4,91,46
  return byName
end
function exercise(case)
  local groups=exerciseHandles()
  local key="sg_k5_brood_assigned"
  local mid=case=='drop_flag' or case=='drop_group' or case=='replacement' or case=='new_human'
  if case=='solo' then paired=false
  elseif case=='no_query' then MetaMap_IsCoop=nil
  elseif case=='outside' then MetaMap_IsCoop=function() error('Outside campaign') end
  elseif case=='solo_cpu' then guest.cpu=true
  elseif case=='three' then cpu.cpu=false
  elseif case=='enemy' then allied=false
  elseif case=='other_race' then guest.race='guard_race'
  elseif case=='no_pcall' then pcall=nil
  elseif case=='dead' then guest.alive=false
  elseif case=='duplicate_id' then guest.id=host.id
  elseif case=='collision' then groups[key]={}
  elseif case=='missing_group' then SGroup_CreateIfNotFound=function() return nil end
  elseif case=='interleaved' then players={cpu,host,guest}
  else assert(case=='pair' or mid) end
  init()
  init()
  if mid then
    assert(K5Brood.active and tick)
    if case=='drop_flag' then paired=false end
    if case=='drop_group' then groups[key]=nil end
    if case=='replacement' then guest.id=5 end
    if case=='new_human' then cpu.cpu=false end
    tick()
  end
  if case~='pair' and case~='interleaved' then
    assert(not tick and not K5Brood.active and moves==0 and a.owner==host,case)
    return 0
  end
  assert(K5Brood.active and tick and K5Brood.hostId==host.id and K5Brood.guestId==guest.id)
  assert(K5Brood.hostSlot==(case=='pair' and 0 or 1))
  assert(K5Brood.guestSlot==K5Brood.hostSlot+1)
  assert(groups[key])
  tick()
  assert(moves==2 and a.owner==guest and b.owner==host and c.owner==guest)
  assert(hero.owner==host and worker.owner==host and attached.owner==host)
  assert(groups[key][a] and groups[key][b] and groups[key][c])
  -- Repeated lookups, an externally returned squad and rebuilding the rule's
  -- table from saved scalar keys must not deal the same units twice.
  a.owner=host
  local restored={}
  for k,v in pairs(K5Brood) do
    if k~='units' then assert(type(v)=='number' or type(v)=='boolean',k) end
    restored[k]=v
  end
  K5Brood=restored
  init()
  tick()
  assert(moves==2 and a.owner==host and b.owner==host and c.owner==guest)
  local d,e=add('hormagaunt'),add('lictor')
  tick()
  assert(moves==3 and d.owner==host and e.owner==guest)
  for n=1,16 do
    local next1,next2=add('termagant'),add('warrior')
    tick()
    assert(next1.owner==host and next2.owner==guest and moves==3+n)
  end
  guest.cpu=true
  tick()
  assert(not tick and not K5Brood.active and moves==19)
  return moves
end

local scheduled,created,spawned
function Rule_AddOneShot(fn,delay)
  assert(delay==4 and not scheduled)
  scheduled=fn
end
function Player_GetStartPosition(p) assert(p==host) return {x=10,z=20} end
function Squad_Create(unit,p,where,n)
  assert(not created and p==host and n==3 and where.x==10 and where.z==20)
  created=unit
  return add('test')
end
function Squad_Spawn(squad,pos)
  assert(created and not spawned and squad.owner==host and squad.bp=='tyranids_squad_test')
  assert(pos.x==10 and pos.z==20)
  spawned=created
end
function landing(from,to,case,expected)
  local missing=case=='invalid' or case=='gate' or case=='lost_gate' or case=='at_home' or case=='elsewhere' or case=='forgot' or case=='broken_index'
  local lost=false
  function MetaMap_GetAttackingTerritoryIndex() assert(not missing) return from end
  function MetaMap_GetAttackerRaceIndex() if case=='broken_index' then return nil end return 10 end
  function MetaMap_GetTerritoryOwnerRaceIndex(index)
    if case=='invalid' then error('no owner information') end
    if index==from and case~='lost_gate' and not lost then return 10 end
    if index==to and case=='at_home' then return 10 end
    return 3
  end
  function MetaMap_GetDefendingTerritoryIndex() return to end
  function MetaMap_IsAttackingTerritoryIndexValid() return not missing end
  function MetaMap_GetAttackerRaceName()
    if case=='outside' then error('outside') end
    if case=='defence' then return 'guard_race' end
    return 'tyranids_race'
  end
  function MetaMap_GetPlayerRaceName()
    if case=='other' then return 'tau_race' end
    return 'tyranids_race'
  end
  paired=case=='cooperative'
  guest.cpu=true
  if case=='ai' then host.cpu=true end
  if case=='no_position' then function Player_GetStartPosition(p) return nil end end
  init()
  initLanding()
  initLanding()
  if case=='forgot' then lost=true end
  if scheduled then scheduled() scheduled() end
  assert(created==expected and spawned==expected,case)
  assert(K5Landing.sent==(expected~=nil))
  assert(not K5Brood.active and moves==0)
end
