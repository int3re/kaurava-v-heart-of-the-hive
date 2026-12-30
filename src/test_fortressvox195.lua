-- No real event, sound or file access.
local race='tyranids_race'
local player,attacker,cpu,coop=race,race,false,false
local timer,shown,sound,playing,now=nil,nil,nil,false,0
local captions,roars,bad=0,0,0
g_Player1=1
function MetaMap_GetAttackerRaceName() return attacker end
function MetaMap_GetPlayerRaceName() return player end
function MetaMap_IsCoop() return coop end
function Cpu_IsCpuPlayer(p) return cpu end
function Player_GetRaceName(p) return player end
function Event_IsAnyRunning() return playing end
function World_GetGameTime() return now end
function Rule_AddInterval(f,dt)
    if timer or f~=K5Vox195_Tick or dt~=0.25 then bad=bad+1 end
    timer=f
end
function Rule_Remove(f)
    if timer~=f then bad=bad+1 end
    timer=nil
end
function W40k_ShowSystemMessage(msg)
    if playing or shown or (K5Hint16_Id or 0)>0 then bad=bad+1 end
    shown=msg
    captions=captions+1
end
function W40k_HideSystemMessage(msg)
    if shown~=msg then bad=bad+1 end
    shown=nil
end
function Sound_Play(name)
    if playing or sound or not string.find(name,'^speech/races/tyranids/hivetyrant/') then bad=bad+1 end
    roars=roars+1
    sound=roars
    return sound
end
function Sound_Stop(id)
    if id~=sound then bad=bad+1 end
    sound=nil
end
local function tick(seconds)
    for i=1,seconds*4 do
        now=now+0.25
        if timer then timer() end
    end
end
local function queue(i)
    assert(pcall(K5Vox195_Queue,16305000+i,'charge/charge 1'))
end
local function quiet()
    assert(not timer and not sound and not shown and bad==0)
end
local function start(i)
    playing=true
    queue(i)
    tick(3)
    assert(timer and not shown and not sound)
    playing=false
    tick(1)
    assert(not shown and not sound)
end
-- Stock player, defense, AI, unsupported lobby.
player='orks_race' queue(0) quiet()
player=race attacker='orks_race' queue(0) quiet()
attacker=race cpu=true queue(0) quiet()
cpu=false coop=true queue(0) quiet()
coop=false
-- Never speak over the defender, even in a long conversation.
start(0)
tick(0.25)
assert(shown=='$16305000' and captions==1 and roars==1)
tick(3) quiet()
queue(1) quiet()
tick(16)
queue(0) quiet()
queue(1) quiet()
-- A newer Intel or higher-priority hint immediately interrupts the reply.
start(2) tick(0.25) assert(shown and sound)
playing=true tick(0.25) quiet()
tick(16)
start(3) K5Hint16_Id=18145801 tick(2) assert(not shown and not sound)
K5Hint16_Id=0 tick(0.25) assert(shown and sound)
K5Vox195_Interrupt() quiet()
tick(16)
-- Dropped trigger, stale scene and failed event query leave no orphan rule.
queue(4) tick(2) quiet()
playing=true queue(5) tick(60) quiet()
queue(6)
local probe=Event_IsAnyRunning
Event_IsAnyRunning=nil tick(0.25) quiet()
Event_IsAnyRunning=probe
-- Reload does not reuse an old audio handle or replay a scene.
start(7) tick(0.25) assert(shown and sound)
sound=nil K5Vox195_Stop(true) quiet()
tick(16) queue(7) quiet()
-- A separate Intel in the quiet gap cancels the queued response.
start(8) playing=true tick(0.25) quiet()
-- Silent mode still gives subtitles.
Sound_Play=nil
start(9) tick(0.25) assert(shown and not sound)
K5Vox195_Stop() quiet()
assert(captions==5 and roars==4)
