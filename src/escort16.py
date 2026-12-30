"""Legacy Honour Guard cap relief in the nine scripted DXP3 attacks.

Patch the two stock roster loops *after* applying the race-specific edits.
Do not enumerate the player's army or rename the campaign's awarded units.
"""
from pathlib import Path
import re


# Only the synchronous group difference belongs to a grant. For example, four
# missions add all awards to the same group, in an unspecified iteration order.
# Keep player and scratch group handles local to the loop. The common expiry
# rule persists only group names and the two modifier IDs per living squad.
_HOOK = """function K5Escort_Roster(p,awards)
    if K5Escort.checked or type(MetaMap_IsCoop)~="function" then return end
    local race='tyranids_race'
    if MetaMap_GetPlayerRaceName()~=race or MetaMap_IsCoop()~=false or
       MetaMap_GetAttackerRaceName()~=race or Cpu_IsCpuPlayer(p)~=false or
       Player_GetRaceName(p)~=race then return end
    if type(K5Adapt_Apply19)=="function" then pcall(K5Adapt_Apply19,p) end
    -- Suppress a second sweep even if a custom win condition loaded K5Brood.
    K5Escort.checked=true
    K5Escort.scheduled=true
    for _,bp in ipairs(awards) do
        if K5Escort_Cost(bp) then
            local key="sg_k5_escort_prior"
            if SGroup_Exists(key) then return end
            local prior=SGroup_CreateIfNotFound(key)
            if prior then return {player=p,prior=prior} end
            return
        end
    end
end

function K5Escort_Before(plan,name,bp)
    local cost=K5Escort_Cost(bp)
    if not cost then return end
    SGroup_Clear(plan.prior)
    if SGroup_Exists(name) then
        local group=SGroup_FromName(name)
        SGroup_AddGroup(plan.prior,group)
        if SGroup_Count(plan.prior)~=SGroup_Count(group) then return end
    end
    return {plan=plan,name=name,bp=bp,cost=cost}
end

function K5Escort_Given(ticket)
    if ticket.used or not SGroup_Exists(ticket.name) then return end
    ticket.used=true
    local plan=ticket.plan
    local group=SGroup_FromName(ticket.name)
    if SGroup_Count(group)~=SGroup_Count(plan.prior)+1 then return end
    local sq=nil
    for i=1,SGroup_CountSpawned(group) do
        local member=SGroup_GetSpawnedSquadAt(group,i)
        if not SGroup_ContainsSquad(plan.prior,member) then
            if sq then return end
            sq=member
        end
    end
    if not sq or Squad_GetBlueprintName(sq)~=ticket.bp or
       Player_GetID(Squad_GetPlayerOwner(sq))~=Player_GetID(plan.player) then return end
    -- Arm cleanup first. If scheduling fails no cap is granted.
    if not plan.timer then
        Rule_AddInterval(K5Escort_Expire,1)
        plan.timer=true
    end
    K5Escort_Add(plan.player,sq,ticket.cost)
end

function K5Escort_Finish(plan)
    SGroup_Clear(plan.prior)
    SGroup_Destroy(plan.prior)
end

function K5Escort_Try(f,a,b,c)
    if type(pcall)~="function" then return end
    local ok,result=pcall(f,a,b,c)
    if ok then return result end
    print("K5Escort stronghold skipped "..tostring(result))
end

"""


def _helpers():
    # Keep K5Escort_Cost, _Apply, _Drop, _Expire and _Add in sync with skirmishes.
    # Their delayed army-wide inspection and Scar_AddInit do not belong here.
    src = Path(__file__).with_name("K5Escort.scar").read_text("ascii")
    common = src[src.index("K5Escort = "):src.index("function K5Escort_Inspect()")]
    if (re.findall(r"^function K5Escort_(\w+)\(", common, re.M) !=
            ["Cost", "Apply", "Drop", "Expire", "Add"] or
            "Scar_AddInit" in common or "Player_GetSquads" in common):
        raise ValueError("Check the K5Escort common helpers before patching strongholds")
    import adapt19
    return adapt19.script(adapt19.stock_order()) + "\n" + common + _HOOK


def patch(raw, key):
    """Preserve stock lines, including their original encodings and line endings."""
    if raw.count(b"MetaMap_GetRaceStartingSquadsList(") != 1 or b"K5Escort" in raw:
        raise ValueError(f"{key}: expected one unpatched Honour Guard loop")
    text = raw.decode("latin1")
    if "t_honorGuardUnits[j]" in text:
        fn = r"Rule_Create_All_Player_Initial_?Units"
        player, roster, group, marker = "g_raceName", "t_honorGuardUnits", '"sg_honorGuard"', "mkr_honorGuard_Location"
    else:
        fn = r"Rule_CreatePlayerBases"
        player, roster, group, marker = "MetaMap_GetPlayerNRaceName(0)", "t_blueprintbonus", '"sg_Bonus"..j', "mkr_Player_Builder"
    call = f'Util_CreateSquadsAtMarker(g_Player1, {group}, {roster}[j], "{marker}", 1)'
    skip = r"(?:[ \t]*(?:--[^\n]*)?\n|[ \t]*\r\n)*"
    pattern = (r"^([ \t]*)" + re.escape(f"MetaMap_GetRaceStartingSquadsList({player}, {roster})") +
               r"[ \t]*(\r?\n)" + skip + r"(?P<loop>\1for j = 1, +table\.getn\(" + roster +
               r"\) do\2)" + skip + r"(?P<spawn>(?P<indent>[ \t]*)" + re.escape(call) +
               r"\2)" + skip + r"\1end\2")
    m = re.search(pattern, text, re.M)
    if not m or text.count(call) != 1:
        raise ValueError(f"{key}: unexpected starting squad creation")
    anchor = text.rfind("\nfunction ", 0, m.start()) + 1
    if not re.match(r"function " + fn + r"\(\)", text[anchor:]):
        raise ValueError(f"{key}: unexpected roster owner")
    outer, nl, inner = m[1], m[2], m["indent"]
    edits = (
        (anchor, _helpers().replace("\n", nl)),
        (m.start("loop"), f"{outer}local k5Plan=K5Escort_Try(K5Escort_Roster,g_Player1,{roster}){nl}"),
        (m.start("spawn"), f"{inner}local k5Grant=k5Plan and K5Escort_Try(K5Escort_Before,k5Plan,{group},{roster}[j]){nl}"),
        (m.end("spawn"), f"{inner}if k5Grant then K5Escort_Try(K5Escort_Given,k5Grant) end{nl}"),
        (m.end(), f"{outer}if k5Plan then K5Escort_Try(K5Escort_Finish,k5Plan) end{nl}"),
    )
    for offset, insertion in reversed(edits):
        text = text[:offset] + insertion + text[offset:]
    hook = "MetaMap_UpdatePlayerWargear(g_Player1)"
    if text.count(hook) != 1:
        raise ValueError(f"{key}: expected one campaign wargear grant")
    text = text.replace(hook, hook + nl + "if type(pcall)=='function' then pcall(K5Commander_Lock19,g_Player1) end")
    import energy195, fortressvox195, runtime19
    text = energy195.patch(text, key)
    text = fortressvox195.patch(text, key)
    import economy20
    return economy20.fortress(runtime19.attach(text).encode("latin1"), key)
