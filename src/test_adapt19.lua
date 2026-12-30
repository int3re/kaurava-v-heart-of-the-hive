-- Run the real grant twice for all ownership masks. No campaign or file I/O.
local hive="tyranids_race"
local opponent="guard_race"
local player={}
local known,held,mode,amount,playerRace
local function reset(scenario)
    mode=scenario
    known={}
    held={}
    amount=0
    playerRace=7
    RS_Complete=3
end
function MetaMap_IsCoop() return mode=="coop" end
function MetaMap_GetPlayerRaceName() return mode=="other" and opponent or hive end
function Player_GetRaceName(p) assert(p==player) return mode=="badslot" and opponent or hive end
function Cpu_IsCpuPlayer(p) return mode=="cpu" end
function Player_IsAlive(p) return mode~="dead" end
function MetaMap_GetPlayerRaceIndex() return playerRace end
function MetaMap_GetAttackerRaceName() return (mode=="defence" or mode=="otherwar") and opponent or hive end
function MetaMap_GetDefenderRaceName() return (mode=="defence" or mode=="both") and hive or opponent end
function MetaMap_GetTerritoryOwnerRaceIndex(i)
    if mode=="invalid" and i==1 then return -1 end
    return held[i] and playerRace or 1
end
function Player_GetResearchState(p,name)
    assert(p==player)
    if mode=="unknown" then return nil end
    if known[name] then return RS_Complete end
    return 0
end
function Player_GrantResearch(p,name)
    if known[name] then amount=1000 error("duplicate") end
    if mode=="broken" and name=="zz_k5_adapt_hatch" then error("missing") end
    amount=amount+1
    known[name]=true
end
function verifyAdapt19()
    local order={0,6,10,14,18,30,22,24,1}
    local labels={"hatch","plate","knit","survey","stride","scent","scatter","echo","heat"}
    local ran=0
    for m=0,511 do
        reset("attack")
        local wanted=0
        for i,k in ipairs(order) do
            if math.mod(math.floor(m/2^(i-1)),2)==1 then
                held[k]=true
                wanted=wanted+1
            end
        end
        assert(K5Adapt_Apply19(player)==wanted and amount==wanted)
        for i,k in ipairs(order) do
            assert(known["zz_k5_adapt_"..labels[i]]==held[k])
        end
        assert(K5Adapt_Apply19(player)==0 and amount==wanted)
        mode="defence"
        known={} amount=0
        assert(K5Adapt_Apply19(player)==wanted and amount==wanted)
        ran=ran+1
    end
    for _,scenario in ipairs({"coop","cpu","other","badslot","dead","both","otherwar","invalid","unknown","badindex","noenum","broken"}) do
        reset(scenario)
        for _,id in ipairs(order) do held[id]=true end
        if mode=="badindex" then playerRace=12 end
        if mode=="noenum" then RS_Complete=nil end
        local n=K5Adapt_Apply19(player)
        if scenario=="broken" then assert(n==8 and amount==8)
        else assert(n==0 and amount==0) end
        ran=ran+1
    end
    reset("attack")
    held[2]=true
    held[31]=true
    held[34]=true
    assert(K5Adapt_Apply19(player)==0 and amount==0)
    return ran+1
end

function verifyCommander19()
    local gear={"hivetyrant_carapace","hivetyrant_adrenal","hivetyrant_implant",
        "hivetyrant_warp_field","hivetyrant_toxic_miasma","hivetyrant_wings",
        "warrior_adrenal_glands","warrior_ext_carapace","warrior_leaping","hormagaunt_adrenal_glands"}
    local sold={[3]=true,[4]=true,[5]=true,[7]=true,[8]=true,[10]=true}
    local locked,weapons
    function Player_RestrictResearch(p,id)
        assert(p==player and not known[id])
        locked[id]=true
    end
    function Player_RestrictWeapon(p,id)
        assert(p==player)
        weapons[id]=true
    end
    for m=0,1023 do
        reset("attack")
        for i,k in ipairs(gear) do
            if math.mod(math.floor(m/2^(i-1)),2)==1 then known["tyranids_"..k.."_research"]=true end
        end
        for _,phase in ipairs({"attack","defence"}) do
            mode=phase
            locked={} weapons={}
            K5Commander_Lock19(player)
            K5Commander_Lock19(player)
            for i,k in ipairs(gear) do
                local name="tyranids_"..k.."_research"
                assert((locked[name] or false)==(sold[i]==true and not known[name]))
                locked[name]=nil
            end
            for _,k in ipairs({"barbed_strangler","bw","devourer","sct_talons","venom_canon"}) do
                local name="tyranids_"..k.."_hivetyrant"
                assert(weapons[name])
                weapons[name]=nil
            end
            assert(next(locked)==nil and next(weapons)==nil and amount==0)
        end
    end
    for _,phase in ipairs({"coop","other","cpu","badslot"}) do
        reset(phase)
        K5Commander_Lock19(player)
        assert(next(locked)==nil and next(weapons)==nil)
    end
    Player_RestrictWeapon=nil
    Player_RestrictResearch=nil
    return 1024
end
