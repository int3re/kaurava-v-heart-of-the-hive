"""Redirect one of Dussala's defenders to the forward post for solo Swarm."""

SITE = "scenarios/sp/stronghold_imperial_guard.scar"

# The same group normally guards the big gun and gets a random movement order
# every ten seconds. Reuse that heartbeat rather than adding a second controller.
_RULES = """function K5Post20_Solo()
    local race="tyranids_race"
    return g_raceName==race and MetaMap_IsCoop()==false and
        MetaMap_GetAttackerRaceName()==race and MetaMap_GetPlayerRaceName()==race and
        Player_GetRaceName(g_Player1)==race and Cpu_IsCpuPlayer(g_Player1)==false and
        Player_GetRaceName(g_Player2)=="guard_race"
end

function K5Post20_Start()
    local ok,solo=pcall(K5Post20_Solo)
    K5Post20_Active=ok and solo==true
    K5Post20_Sent=false
    K5Post20_Once=false
end

function K5Post20_Held()
    local name="sg_centerSouthBase_defender4"
    return EGroup_Count("eg_convoyBase_listeningPost7")==1 and
        SGroup_Exists(name) and SGroup_CountSpawned(name)==1
end

function K5Post20_Deploy()
    if K5Post20_Once then return end
    K5Post20_Once=true
    if not K5Post20_Held() then return end
    local name="sg_centerSouthBase_defender4"
    local squad=SGroup_GetSpawnedSquadAt(name,1)
    if not squad or Squad_IsUnderAttack(squad)~=false then return end
    if Cmd_SetStance(name,STANCE_StandGround)==false then return end
    K5Post20_Sent=Cmd_MoveToMarker(name,"mkr_initialLP_troops")~=false
end

function K5Post20_OnDuty()
    if not K5Post20_Active or not K5Post20_Sent then return false end
    local ok,held=pcall(K5Post20_Held)
    if ok and held then return true end
    -- The ordinary movement controller will take survivors back to the gun.
    K5Post20_Sent=false
    return false
end

"""


def patch(script: bytes) -> bytes:
    """Insert guards only. Reject unknown layouts instead of guessing offsets."""
    text = script.decode("latin1")
    newline = "\r\n" if "\r\n" in text else "\n"
    if "K5Post20_" in text or 'g_raceName == "tyranids_race"' not in text:
        raise ValueError("Expected the adapted, unmodified K5 Guard mission")
    lines = text.splitlines(keepends=True)

    def anchor(code):
        found = [i for i, line in enumerate(lines) if line.strip() == code]
        if len(found) != 1:
            raise ValueError(f"Unexpected Guard mission anchor {code!r}")
        return found[0]

    def inside(function, code):
        start = anchor("function " + function + "()")
        at = anchor(code)
        if at <= start or any(x.startswith("function ") for x in lines[start+1:at]):
            raise ValueError(f"Unexpected scope for {code!r}")
        return at

    start = inside("Rule_GameStart", "Rule_AddOneShot(Rule_Create_And_Sync_Attacks, 0)")
    event = inside("Initial_IE_Event", "-- Produce an Initial Attack")
    timer = inside("Rule_Create_And_Sync_Attacks",
                   "Rule_AddInterval(Rule_Production_Initial_ListeningPost, g_timer_initialLP)")
    idle = inside("Rule_RandomMovement_Base",
                  'Rule_RandomMovement_Support("sg_centerSouthBase_defender4", "mkr_bigGun_underAttack")')
    inside("Rule_Create_Defending_Troops",
           'Rule_Produce_Guardsmen_Full("sg_centerSouthBase_defender4", "eg_HQInMainBase_Objective", "mkr_bigGun_underAttack")')
    stop = next(i for i in range(event, len(lines)) if lines[i].startswith("function "))
    body = "".join(lines[event:stop])
    if (body.count("Cmd_AttackMovePos(") != 3 or body.count("mkr_player_mainBase_HQ") != 3
            or body.count("mkr_initialLP_troops") != 3 or text.count('sg_centerSouthBase_defender4"') != 2):
        raise ValueError("Unknown post, wave or defender usage")

    def wrap(i, condition):
        lines[i] = "\tif " + condition + " then" + newline + lines[i] + "\tend" + newline

    # Activate only on a fresh game after the opening NIS. Keep the intro,
    # intel and K5 response. Never replay a wave after a failed transfer.
    lines[start] = "\t\tK5Post20_Start()" + newline + lines[start]
    lines[event] = ("\tif K5Post20_Active then" + newline +
                    "\t\tpcall(K5Post20_Deploy)" + newline + "\t\treturn" + newline +
                    "\tend" + newline + lines[event])
    wrap(timer, "not K5Post20_Active")
    wrap(idle, "not K5Post20_OnDuty()")
    lines.insert(anchor("function Rule_GameStart()"), _RULES.replace("\n", newline))
    return "".join(lines).encode("latin1")
