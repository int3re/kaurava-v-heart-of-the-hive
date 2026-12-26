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
function exercise(case)
  if case=='solo' then paired=false
  elseif case=='no_query' then MetaMap_IsCoop=nil
  elseif case=='outside' then MetaMap_IsCoop=function() error('Outside campaign') end
  elseif case=='solo_cpu' then guest.cpu=true
  elseif case=='three' then cpu.cpu=false
  elseif case=='enemy' then allied=false
  elseif case=='other_race' then guest.race='guard_race'
  elseif case=='no_pcall' then pcall=nil
  elseif case=='dead' then guest.alive=false
  else assert(case=='pair') end
  init()
  init()
  if case=='dead' then if tick then tick() end end
  if case~='pair' then
    assert(not tick and not K5Brood.active and moves==0 and a.owner==host,case)
    return 0
  end
  assert(K5Brood.active and tick and K5Brood.host==host and K5Brood.guest==guest)
  tick()
  assert(moves==2 and a.owner==guest and b.owner==host and c.owner==guest)
  assert(hero.owner==host and worker.owner==host and attached.owner==host)
  tick()
  assert(moves==2)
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
  assert(not created and p==host and n==0 and where.x==10 and where.z==20)
  created=unit
  return add('test')
end
function Squad_Spawn(squad,pos)
  assert(created and not spawned and squad.owner==host and squad.bp=='tyranids_squad_test')
  assert(pos.x==10 and pos.z==20)
  spawned=created
end
function landing(from,to,case,expected)
  function MetaMap_GetAttackingTerritoryIndex() return from end
  function MetaMap_GetDefendingTerritoryIndex() return to end
  function MetaMap_IsAttackingTerritoryIndexValid() return case~='invalid' end
  function MetaMap_GetAttackerRaceName()
    if case=='outside' then error('outside') end
    if case=='defence' then return 'guard_race' end
    return 'tyranids_race'
  end
  function MetaMap_GetPlayerRaceName()
    if case=='other' then return 'tau_race' end
    return 'tyranids_race'
  end
  paired=false
  guest.cpu=true
  if case=='ai' then host.cpu=true end
  if case=='no_position' then function Player_GetStartPosition(p) return nil end end
  init()
  initLanding()
  initLanding()
  if scheduled then scheduled() scheduled() end
  assert(created==expected and spawned==expected,case)
  assert(K5Landing.sent==(expected~=nil))
  assert(not K5Brood.active and moves==0)
end
