"""Add the K5 attacker to the four race-table strongholds from the local DXP3 archive.

Call build(data) and check(data) on a staging Mod/Data directory. No installation,
game binaries or user profiles are touched. Original NIS files stay in DXP3.
"""
from pathlib import Path
import escort16
import hints16
import roles16
import re

# Mission-specific interjections only, never the main cutscene or objective logic.
_VOICES = {
    'imperial_guard': ('Artillary_FirstSpotter_Found',),
    'tau': ('Initial_Beachhead', 'FirstBase_Destroyed'),
    'eldar': ('Initial', 'Reveal_MainBase', 'Detect_Energy_Sources', 'Turrents_Found',
              'PostTeleport_CenterBase', 'GivePlayerBase'),
    'dark_eldar': ('Initial', 'FreeBuilders', 'FirstCage', 'FreeMostTroops',
                   'EarlyDarkEldarCharge', 'ShowTwoBases'),
}
_NIS = {
    'imperial_guard': ('hormagaunt', 'termagant', 'warrior', 'zoanthropes', 'carnifex', 'gargoyle'),
    'tau': ('genestealer', 'termagant', 'warrior'),
    'eldar': ('termagant', 'hormagaunt', 'warrior', 'carnifex'),
    'dark_eldar': ('termagant', 'hormagaunt', 'warrior', 'tyranids_digest_pool'),
}
# Use the campaign's cap-free squads for scripted assault and prisoner roles.
_START = {
    'tau': ('hormagaunt', 'termagant', 'warrior', 'termagant'),
    'eldar': ('hormagaunt', 'termagant', 'warrior'),
    'dark_eldar': ('hormagaunt', 'termagant', 'genestealer', 'termagant', 'warrior', 'hormagaunt'),
}
_STRUCTURES = {
    'g_HQ_blueprint': 'tyranids_hq',
    'g_bonus_generator': 'tyranids_digest_pool',
    'g_bonus_turret': 'tyranids_capillary_tower',
    'g_bonus_barracks': 'tyranids_gaunt_hive',
    'g_bonus_barracks2': 'tyranids_xeno_hive',
    'g_bonus_research': 'tyranids_warrior_hive',
}
_RACE_FN = 'function Rule_Player_Race_Dependant_Stuff()'
_RACE = 'g_raceName == "tyranids_race"'
# Tyranids.scar may have spawned the Will of the Hive while the mission delayed
# the HQ or prisoner release. Register it in the stock group for later orders.
_BUILDER = '''function K5Fortress_Builder(group, marker)
    local squads = Player_GetSquads(g_Player1)
    for index = 1, SGroup_CountSpawned(squads) do
        local squad = SGroup_GetSpawnedSquadAt(squads, index)
        if Squad_GetBlueprintName(squad) == g_Builder_blueprint then
            SGroup_Add(SGroup_CreateIfNotFound(group), squad)
            return
        end
    end
    Util_CreateSquadsAtMarker(g_Player1, group, g_Builder_blueprint, marker, 1)
end

'''


def _branch(name):
    fields = {
        'g_factionName': '$18145001', 'g_colorScheme': 'Moloch',
        'g_Builder_blueprint': 'tyranids_squad_woth', **_STRUCTURES,
    }
    if name == 'dark_eldar':
        fields['g_AirUnit_blueprint'] = 'tyranids_squad_gargoyle'
    prefix = 'g_prisoner_blueprint_' if name == 'dark_eldar' else 'g_starting_blueprint_'
    for i, unit in enumerate(_START.get(name, ()), 1):
        fields[prefix + str(i)] = roles16.SOLDIERS['tyranids_squad_' + unit]
    for i, role in enumerate(_NIS[name], 1):
        key = 'g_Nis_Blueprint' + (str(i) if i > 1 else '')
        fields[key] = roles16.actor(role)
    lines = [f'elseif {_RACE} then', '    g_intelEvent_raceId = 10']
    lines.extend(f'    {k} = "{v}"' for k, v in fields.items())
    lines.extend([
        '    t_building_exceptions = {"tyranids_adv_magma_vent", "tyranids_capillary_tower"}',
        '    t_unit_exceptions = {"tyranids_squad_woth", "tyranids_squad_resource", "tyranids_squad_spore_cluster_orbit"}',
    ])
    return '\n'.join(lines) + '\n'


def _one(text, pattern, name):
    hits = list(re.finditer(pattern, text, re.M))
    if len(hits) != 1:
        raise ValueError(f'{name} has {len(hits)} matches for {pattern}')
    return hits[0]


def _patch(name, original, *, patrol=True):
    """Insert only, leaving every original line and its encoding in place."""
    text = original.decode('latin1')
    nl = '\r\n' if '\r\n' in text else '\n'
    edits = []

    def add(offset, extra):
        edits.append((offset, extra.replace('\n', nl)))

    rule = _one(text, '^' + re.escape(_RACE_FN), name)
    branch = _one(text, r'^[ \t]*elseif g_raceName == "tau_race"', name)
    if not rule.end() < branch.start() < text.find('\nfunction ', rule.end()) or _RACE in text:
        raise ValueError(f'{name} unexpected player setup')
    add(rule.start(), _BUILDER)
    add(branch.start(), ''.join('    ' + line for line in _branch(name).splitlines(True)))

    if name == 'dark_eldar':
        # The retail objective still controls the entire victory chain.
        helper = Path(__file__).with_name("K5Breakout211.scar").read_text("ascii")
        hq = _one(text, r"^[ \t]*--Does Player Have HQ\?", name)
        setup = _one(text, r"^[ \t]*-- Restrict the Player From Building Bases", name)
        add(setup.start(), "        K5Breakout211_Start()\n")
        # Tyranids place directly from orbit. Keep only the other structures
        # locked, even before the first objective check or any prisoner event.
        def wrap(begin, end, condition, alternative=""):
            left = _one(text, r"^[ \t]*"+re.escape(begin), name)
            right = _one(text, r"^[ \t]*"+re.escape(end), name)
            if not left.start() <= right.start():
                raise ValueError(f"{name}: reversed guards for {begin}")
            add(left.start(), f"        if {condition} then\n")
            add(text.index(nl, right.end()), alternative + "\n        end")

        lock = "Player_RestrictBuilding( g_Player1, g_HQ_blueprint )"
        wrap(lock, lock, "not K5Breakout211")
        rescue = "Rule_AddInterval(Rule_FreeBuilders_Objective,1)"
        wrap(rescue, rescue, "not K5Breakout211",
             "\n        else\n            Rule_AddInterval(Rule_BuildHQ_Objective,1)"
             "\n            Rule_AddInterval(Rule_FreeTroops_Objective,1)")
        remove = "Rule_Remove(Rule_EndGame_Defeat_Builders)"
        wrap(remove, remove, "not K5Breakout211")
        # No worker squads, leaders or loss condition for the three stock
        # worker cells. The retail counter and per-cell reward still apply.
        leaders = _one(text, r'^[ \t]*SGroup_AddLeaders\("sg_player_freePrisoner"\.\.i\)', name)
        add(text.index(nl, leaders.end()), "\n        end")
        unlock = _one(text, r"^[ \t]*Player_UnRestrictBuilding\( g_Player1, g_HQ_blueprint \)", name)
        first = text.rindex("if g_HQ_blueprint ~= 0 then", setup.end(), unlock.start())
        last = _one(text, r"^[ \t]*-- if the objective exists & all the player HQ is built", name)
        assert setup.end() < first < unlock.start() < last.start() < hq.start()
        add(text.rfind('\n', 0, first)+1, "        if not K5Breakout211 then\n")
        add(last.start(), "        end\n")
        add(hq.start(), "    K5Breakout211_Site()\n")
        built = _one(text, r"^[ \t]*g_playerHQ_built = true", name)
        add(text.index(nl, built.end()), "\n            K5Breakout211_Stop()")
        for stop in re.finditer(r"^[ \t]*Rule_RemoveAll\(\)", text, re.M):
            add(stop.start(), "    K5Breakout211_Stop()\n")
        # Never query an empty group or remove a nonexistent ping if Vect
        # died before the HQ objective. Keep the final stock victory rule.
        start = text.index("function Rule_KillVect_Objective()")
        end = text.index("function Rule_EstablishBaseOfOperation_Objective()", start)
        for token, test in (("g_vect_ping = Objective_PingPosition", 'SGroup_Count("sg_Vect_Objective") > 0'),
                            ("Objective_PingRemove(Objective_KillVect.title_id", "g_vect_ping ~= nil")):
            pos = text.index(token, start, end)
            left = text.rfind("\n", start, pos) + 1
            right = text.index(nl, pos, end)
            add(left, "        if not K5Breakout211_Solo() or " + test + " then\n")
            add(right, "\n        end")
        pattern = r'Util_CreateSquadsAtMarkerEx\(g_Player1, "sg_player_freePrisoner"\.\.i,g_array_prisonerCage_prisoner\[i\], "mkr_prisonerCage_"\.\.i, 1,20\)'
        condition = _RACE + ' and i >= 7 and i <= 9'
        args = '"sg_player_freePrisoner"..i, "mkr_prisonerCage_"..i'
    else:
        pattern = r'Util_CreateSquadsAtMarker\(g_Player1 , "sg_player_mainBase_builder", g_Builder_blueprint, "mkr_player_mainBase_builder", [13]\)'
        condition = _RACE
        args = '"sg_player_mainBase_builder", "mkr_player_mainBase_builder"'
    maker = _one(text, r'^[ \t]*'+pattern, name)
    guard = "        if not K5Breakout211 or i < 7 or i > 9 then\n" if name == 'dark_eldar' else ""
    add(maker.start(), guard + f'    if {condition} then\n        K5Fortress_Builder({args})\n    else\n')
    add(maker.end(), '\n    end')

    count = text.count('[g_intelEvent_raceId]')
    if count != len(_VOICES[name]):
        raise ValueError(f'{name} unexpected voice references {count}')
    for event in _VOICES[name]:
        call = 'Util_StartIntel(g_ie_' + event + '_Array[g_intelEvent_raceId])'
        line = _one(text, r'^[ \t]*' + re.escape(call), name)
        add(line.start(), '    if g_raceName ~= "tyranids_race" then\n')
        add(line.end(), '\n    end')
    for pos, extra in sorted(edits, reverse=True):
        text = text[:pos] + extra + text[pos:]
    result = escort16.patch(hints16.patch(text.encode('latin1'), name), name)
    if name == "dark_eldar":
        marker = _RACE_FN.encode("ascii")
        if result.count(marker) != 1:
            raise ValueError("Missing or repeated stronghold setup")
        result = result.replace(marker, (helper + "\n").replace("\n", nl).encode("ascii") + marker)
    if patrol and name=="imperial_guard":
        import opening20
        return opening20.patch(result)
    return result


def _targets(data):
    import gfx
    for name in _VOICES:
        path = 'scenarios/sp/stronghold_' + name + '.scar'
        original = gfx.a.read(path)
        yield name, Path(data) / path, original, _patch(name, original)


def build(data):
    pending = []
    for name, path, original, patched in _targets(data):
        if path.exists():
            current = path.read_bytes()
            if current == patched:
                continue
            if current != original or path.is_symlink():
                raise ValueError(f'{name} already contains local changes')
        pending.append((path, patched))
    for path, patched in pending:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(patched)


def check(data):
    from lupa.lua51 import LuaRuntime
    vm = LuaRuntime(encoding='latin1', register_eval=False, register_builtins=False)
    for name, path, _, patched in _targets(data):
        if path.read_bytes() != patched:
            raise ValueError(f'{name} does not match the K5 stronghold patch')
        vm.compile(patched, name=path.name)
