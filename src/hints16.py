"""Text-only tactical cues for the Tyranid attacker in four DXP3 strongholds.

Call patch(raw, key) on the already race-guarded scenario. The two older
settings tables and their nine original Intel entries remain unchanged.
"""
import re


BASE = 18145800
# Stable UCS order. 1 = ambient, 2 = tactical, 3 = immediate.
LINES = (
    ("imperial_guard", "Artillary_FirstSpotter_Found", 3,
     "Корректировщик наводит орудие! Рассредоточьте рой.",
     "A spotter is calling in artillery! Scatter the swarm."),
    ("tau", "Initial_Beachhead", 2,
     "Разрушьте пять зданий на посту тау. Там вырастет улей.",
     "Raze all five buildings at the Tau outpost to grow a hive."),
    ("tau", "FirstBase_Destroyed", 2,
     "Пост тау пал. Защитите улей, пока он растёт.",
     "The Tau outpost has fallen. Defend the growing hive."),
    ("eldar", "Initial", 2,
     "Ударьте по штабу эльдар в центре. У роя пока нет улья.",
     "Strike the central Eldar HQ. The swarm has no hive yet."),
    ("eldar", "Reveal_MainBase", 2,
     "Рой чует добычу за скалами. Там скрыт главный штаб эльдар.",
     "The swarm scents prey. The Eldar HQ lies behind the rocks."),
    ("eldar", "Detect_Energy_Sources", 3,
     "Скалы — мираж. Уничтожьте три генератора голограмм.",
     "The rocks are an illusion. Destroy all three hologram generators."),
    ("eldar", "Turrents_Found", 2,
     "Турели связаны. Разрушьте их общий генератор.",
     "One generator powers the turrets. Destroy it to silence them."),
    ("eldar", "PostTeleport_CenterBase", 2,
     "Эльдар стягивают силы с севера и юга. Прикройте фланги.",
     "Eldar forces gather to the north and south. Guard both flanks."),
    ("eldar", "GivePlayerBase", 3,
     "Штаб эльдар переместился. Защитите растущий улей.",
     "The Eldar HQ has moved. Protect the growing hive."),
    ("dark_eldar", "Initial", 2,
     "Часть роя в плену. Вскройте отмеченные клетки со строителями.",
     "Part of the brood is captive. Break open the marked builder cages."),
    ("dark_eldar", "FreeBuilders", 3,
     "Постройте Шпиль улья за 60 влияния, чтобы открыть другие постройки.",
     "Build the Hive for 60 Influence to unlock the other structures."),
    ("dark_eldar", "FirstCage", 1,
     "Клетка вскрыта. Связь с роем восстановлена.",
     "The cage is open. The brood rejoins the swarm."),
    ("dark_eldar", "FreeMostTroops", 1,
     "Половина клеток разбита. Освободите остальных.",
     "Half the cages are open. Free the rest of the brood."),
    ("dark_eldar", "EarlyDarkEldarCharge", 3,
     "Выводок под угрозой! Отразите натиск тёмных эльдар.",
     "Dark Eldar are charging. Shield the brood!"),
    ("dark_eldar", "ShowTwoBases", 2,
     "Базы тёмных эльдар на юго-востоке и юго-западе.",
     "Dark Eldar bases lie to the southeast and southwest."),
)


def strings(lang):
    return {BASE+i: ru if lang == "Russian" else en
            for i, (_, _, _, ru, en) in enumerate(LINES)}


def add_strings(localized, lang):
    values = strings(lang)
    overlap = set(localized).intersection(values)
    if overlap:
        raise ValueError(f"Stronghold caption IDs already in use: {sorted(overlap)}")
    localized.update(values)


# Do not retain actor references, function values or tables in the save. The
# only pending cue is a noncritical instruction delayed by an immediate one.
_HELPERS = """-- K5Hint16. All text is localized. Keep the existing objective timers.
K5Hint16_Id = K5Hint16_Id or 0
K5Hint16_Time = K5Hint16_Time or 0
K5Hint16_Priority = K5Hint16_Priority or 0
K5Hint16_Next = K5Hint16_Next or 0

function K5Hint16_Gone(group)
    return EGroup_Exists(group) and EGroup_Count(group)==0
end

function K5Hint16_Current(id)
@CURRENT@
    return true
end

function K5Hint16_Hide()
    if K5Hint16_Id>0 and type(pcall)=="function" then
        pcall(W40k_HideSystemMessage,"$"..K5Hint16_Id)
    end
    K5Hint16_Id=0
    K5Hint16_Time=0
    K5Hint16_Priority=0
end

function K5Hint16_Stop()
    K5Hint16_Next=0
    if K5Hint16_Id>0 then
        K5Hint16_Hide()
        if type(pcall)=="function" then pcall(Rule_Remove,K5Hint16_Tick) end
    end
end

function K5Hint16_Present(id,priority)
    if K5Hint16_Id==0 then
        Rule_AddInterval(K5Hint16_Tick,1)
    else
        K5Hint16_Hide()
    end
    K5Hint16_Id=id
    K5Hint16_Priority=priority
    K5Hint16_Time=priority==1 and 4 or 6
    local ok,result=pcall(W40k_ShowSystemMessage,"$"..id)
    if not ok or result==false then K5Hint16_Stop() end
end

function K5Hint16_Tick()
    K5Hint16_Time=K5Hint16_Time-1
    local valid,current=pcall(K5Hint16_Current,K5Hint16_Id)
    if valid and current and K5Hint16_Time>0 then return end
    local nextId=K5Hint16_Next
    K5Hint16_Next=0
    if nextId>0 then
        local ok,stillNeeded=pcall(K5Hint16_Current,nextId)
        if ok and stillNeeded then
            K5Hint16_Present(nextId,2)
            return
        end
    end
    if K5Hint16_Id==0 then
        pcall(Rule_Remove,K5Hint16_Tick)
    else
        K5Hint16_Stop()
    end
end

function K5Hint16_Request(id,priority)
    if g_raceName~="tyranids_race" or type(pcall)~="function" or
       type(W40k_ShowSystemMessage)~="function" or type(W40k_HideSystemMessage)~="function"
       or type(Rule_AddInterval)~="function" or type(Rule_Remove)~="function"
       or K5Hint16_Id==id then return end
    local ok,current=pcall(K5Hint16_Current,id)
    if not ok or not current then return end
    if priority==1 and K5Hint16_Id>0 then return end
    if priority==2 and K5Hint16_Priority==3 then
        K5Hint16_Next=id
        return
    end
    K5Hint16_Next=0
    pcall(K5Hint16_Present,id,priority)
end

"""

# These checks are read-only and use each scenario's own groups and flags.
_CURRENT = {
    "imperial_guard": """    if id==18145800 then return not K5Hint16_Gone("eg_MegaBasilisk_Objective") end""",
    "tau": """    if id==18145801 then return not K5Hint16_Gone("eg_defenseBase_Buildings_Objective") end""",
    "eldar": """    if id==18145804 or id==18145805 then
        return not g_AllHoloRocksDestroyed and not g_AllEldarHQDestroyed
    end
    if id==18145806 then
        return not K5Hint16_Gone("eg_super_turret_Objective") and
               not K5Hint16_Gone("eg_hologram_generator_turrets")
    end
    if id==18145807 then
        return not (K5Hint16_Gone("eg_northBase_supportPortal1") and
                    K5Hint16_Gone("eg_northBase_supportPortal2") and
                    K5Hint16_Gone("eg_southBase_aspectPortal1") and
                    K5Hint16_Gone("eg_southBase_aspectPortal2"))
    end""",
    "dark_eldar": """    if id==18145809 or id==18145810 then
        return not g_playerHQ_built and not g_player_hq_created
    end
    if id==18145811 then return g_prisonerCage_numFreed==1 end
    if id==18145812 then return g_prisonerCage_numFreed==5 end
    if id==18145813 then
        return SGroup_Exists("sg_firstTroops") and SGroup_Count("sg_firstTroops")>0
    end""",
}

_GUARD = re.compile(
    r'(?m)^([ \t]*)if g_raceName ~= "tyranids_race" then\s+'
    r'Util_StartIntel\(g_ie_(\w+)_Array\[g_intelEvent_raceId\]\)\s+end[ \t]*(\r?\n)'
)


def patch(raw, key):
    """Add independent cues after the existing guards. No stock byte rewritten."""
    text = raw.decode("latin1")
    if "K5Hint16_" in text:
        raise ValueError(f"{key}: stronghold hints already present")
    events = {event: (BASE+i, priority)
              for i, (name, event, priority, _, _) in enumerate(LINES) if name == key}
    guards = list(_GUARD.finditer(text))
    loads = list(re.finditer(r"(?m)^function OnGameRestore\(\)[ \t]*(\r?\n)", text))
    exits = list(re.finditer(r"(?m)^([ \t]*)Rule_RemoveAll\(\)[ \t]*\r?$", text))
    if (key not in _CURRENT or [g[2] for g in guards] != list(events) or
            len(loads) != 1 or len(exits) != (3 if key in ("dark_eldar", "eldar") else 2)):
        raise ValueError(f"{key}: unexpected Intel guards, restore or exit rules")
    load = loads[0]
    nl = load[1]
    helper = _HELPERS.replace("@CURRENT@", _CURRENT[key]).replace("\n", nl)
    inserts = [(load.start(), helper), (load.end(), "\tK5Hint16_Stop()" + nl)]
    for m in exits:
        inserts.append((m.start(), m[1] + "K5Hint16_Stop()" + nl))
    for m in guards:
        ident, priority = events[m[2]]
        inserts.append((m.end(), f"{m[1]}K5Hint16_Request({ident},{priority}){m[3]}"))
    for offset, extra in sorted(inserts, reverse=True):
        text = text[:offset] + extra + text[offset:]
    return text.encode("latin1")
