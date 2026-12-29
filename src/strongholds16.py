"""Adapt five DXP3 strongholds locally, with no changes to any stock race."""
from pathlib import Path
import escort16
import roles16
import re
import struct

import gfx


SP = Path("scenarios/sp")
RACE = "tyranids_race"
HQ = "tyranids_hq"
WOTH = "tyranids_squad_woth"
TYRANT = "tyranids_squad_hive_tyrant_hg_dxp3"
FORCE = "$18145001"
PALETTE = "Moloch"

# Indexed by the shared g_Nis_Blueprint variables read by the corresponding
# retail NIS. The Necron opening needs #1 before any player base exists.
# Sisters reserve #4 for scenery. The other four scripts use #4 for aircraft.
_GROUND = ("hormagaunt", "termagant", "carnifex", "gargoyle")
SCENES = {
    "chaos_marines": _GROUND + ("hive_tyrant_hg_dxp3", "warrior", "hive_guard"),
    "necron": ("termagant", "warrior", "carnifex", "gargoyle"),
    "ork": _GROUND,
    "sisters": ("termagant", "hormagaunt", "warrior", None),
    "space_marines": _GROUND,
}
FORWARD = {
    "generator": "tyranids_digest_pool",
    "turret": 0,  # no turret is offered by the campaign's ReinforcementStructures
    "barracks": "tyranids_gaunt_hive",
    "barracks2": "tyranids_xeno_hive",
    "research": "tyranids_warrior_hive",
}
# The digestion pool and spore chimney can both train squads. Only non-
# production structures are ignored by this family's existing Lose() rule.
NONPRODUCTION = ("tyranids_adv_magma_vent", "tyranids_capillary_tower")
NONCOMBAT = (WOTH, "tyranids_squad_resource", "tyranids_squad_spore_cluster_orbit")


def _scene(key):
    return {"g_Nis_Blueprint" + (str(i) if i > 1 else ""):
            roles16.actor(squad)
            for i, squad in enumerate(SCENES[key], 1)}


def _lua_list(names):
    return "{" + ", ".join(f'"{name}"' for name in names) + "}"


def _branches(key):
    setup = [f'factionname = "{FORCE}"', f'colorscheme = "{PALETTE}"']
    setup += [f'{slot} = "{bp}"' for slot, bp in _scene(key).items()]
    # Tyranids.scar supplies a WOTH after 0.4 seconds if it finds none.
    # An opening NIS can finish either before or after this automatic grant.
    # Honour Guard and commander still come from the normal campaign list.
    create = [
        f'Entity_CreateBuildingMarker(Player, "eg_Player_HQ", "{HQ}", "mkr_Player_HQ", 1)',
        'local k5army = Player_GetSquads(Player)',
        'local k5builder = nil',
        'for k5i=1,SGroup_CountSpawned(k5army) do',
        '\tlocal k5unit = SGroup_GetSpawnedSquadAt(k5army,k5i)',
        f'\tif Squad_GetBlueprintName(k5unit) == "{WOTH}" then k5builder=k5unit break end',
        'end',
        'if k5builder then',
        '\tSGroup_Add(SGroup_CreateIfNotFound("sg_Player_Builder"),k5builder)',
        'else',
        f'\tUtil_CreateSquadsAtMarkerEx(Player, "sg_Player_Builder", "{WOTH}", "mkr_Player_Builder", 1, 1)',
        'end',
        't_building_exceptions = ' + _lua_list(NONPRODUCTION),
        't_unit_exceptions = ' + _lua_list(NONCOMBAT),
    ]
    if key == 'ork':
        # The retail HQ marker (-62,-132) sits on an impassable tile.
        # The new pad is clear on both pathing layers and inside the plateau.
        create[0] = f'Entity_CreateBuildingPosition(Player, "eg_Player_HQ", "{HQ}", World_Pos(-70,25,-102), 1)'
    elif key == 'space_marines':
        # The marker is adjacent to a blocked landing tile in DE. Move
        # back within the starting clearing, preserving the player area.
        create[0] = f'Entity_CreateBuildingPosition(Player, "eg_Player_HQ", "{HQ}", World_Pos(114,4,-112), 1)'
    forward = [f'g_bonus_{k} = "{v}"' if v else f'g_bonus_{k} = 0' for k, v in FORWARD.items()]
    race = "MetaMap_GetPlayerRaceName()"
    result = {
        "OnGameSetup": (race, setup),
        "Rule_CreatePlayerBases": ("Race", create),
        "ForwardBases": (race, forward),
        "IntelligentlyMoveAttacks": ("Race", [f'hqbp = "{HQ}"']),
    }
    if key == "space_marines":
        result["SkullProbes"] = (race, ['bp = "tyranids_gaunt_hive"'])
    return result


def _path(key):
    return SP / f"stronghold_{key}.scar"


def _patched(raw, key):
    """Insert complete, race-guarded clauses. Keep even the stock CR/CRLF mix."""
    for fn, (query, lines) in _branches(key).items():
        declaration = rb"(?m)^function[ \t]+" + fn.encode() + rb"\(\)"
        anchors = list(re.finditer(declaration, raw))
        if len(anchors) != 1:
            raise ValueError(f"{key}: expected one {fn}")
        pos = anchors[0].end()
        limit = raw.find(b"\nfunction ", pos)
        region = raw[pos:None if limit == -1 else limit]
        pattern = (rb'(?m)^([ \t]*)elseif[ \t]+' + re.escape(query.encode()) +
                   rb'[ \t]*==[ \t]*"tau_race"[ \t]+then[ \t]*(\r*\n)')
        matches = list(re.finditer(pattern, region))
        if len(matches) != 1:
            raise ValueError(f"{key}: unexpected race switch in {fn}")
        target = matches[0]
        indent, newline = target.groups()
        code = [f'elseif {query} == "{RACE}" then'] + ['\t' + line for line in lines]
        insert = b"".join(indent + line.encode("ascii") + newline for line in code)
        at = pos + target.start()
        raw = raw[:at] + insert + raw[at:]
    return escort16.patch(raw, key)


def _expected(key):
    original = gfx.a.read(_path(key).as_posix())
    return original, _patched(original, key)


def build(data):
    """Build inside a staging Data folder. Never overwrite another script delta."""
    data = Path(data)
    pending = {}
    for key in SCENES:
        path = data / _path(key)
        original, output = _expected(key)
        if path.exists():
            contents = path.read_bytes()
            if contents == output:
                continue
            if contents != original:
                raise ValueError(f"Existing stronghold override left intact: {path}")
        pending[path] = output
    (data / SP).mkdir(parents=True, exist_ok=True)
    for path, output in pending.items():
        path.write_bytes(output)


def _markers(data, key):
    # Only inspect the live script's map variant. Repeat-attack skirmish
    # maps have a separate layout and are deliberately untouched.
    path = _path(key).with_suffix(".sgb")
    raw = (data / path).read_bytes() if (data / path).exists() else gfx.a.read(path.as_posix())
    labels = ["mkr_Player_HQ", "mkr_Player_Builder"]
    if key in ("ork","space_marines"):
        import reserves15
        import numpy as np
        import math
        markers,_=reserves15._markers(raw)
        marine=key=="space_marines"
        assert markers["mkr_Player_HQ"][1]==((126.0,4.75,-121.0) if marine else (-62.0,25.0,-132.0))
        x,z=(114,-112) if marine else (-70,-102)
        for kind,n,offset,expected in (("DATAIMAP",256,8,0),("DATAIMPA",256,12,2),("DATAHMAP",513,8,16 if marine else 100)):
            field=next(b for k,_,_,b,_ in reserves15.walk(raw) if k==kind)
            grid=np.frombuffer(field,"u1",offset=offset).reshape(n,n)
            u,v=n//2+x//2,n//2+z//2
            assert grid[v,u]==expected
            if kind=="DATAHMAP":
                assert np.ptp(grid[v-6:v+7,u-6:u+7])<=(4 if marine else 3)
            else:
                assert np.all(grid[v-6:v+7,u-6:u+7]==expected)
        assert all(math.hypot(p[0]-x,p[2]-z)>=9 for name,(_,p) in markers.items()
                   if name.startswith("MM_Reinforcement") or name=="mkr_Player_Builder")
    labels.extend("MM_Reinforcement" + str(i) for i in (0, 1, 2, 3, 10, 11, 13))
    for name in labels:
        token = struct.pack("<I", len(name)) + name.encode()
        assert token in raw, (key, name)


def _check_data(data):
    # A standalone check can run before the rest of K5 has been staged.
    # In a complete build verify the actual race rather than shadowing its
    # wargear, squad list, forward-base choices or localized force name.
    race = data / SP / "races/tyranids_race.race"
    if race.exists():
        source = race.read_text("latin1")
        for field, value in (("CommanderName", TYRANT), ("TeamColour", PALETTE), ("ForceName", FORCE)):
            assert re.search(rf'(?m)^{field}\s*=\s*"{re.escape(value)}"', source), field
        block = source.split("ReinforcementStructures", 1)[1].split("ReinforcementSquads", 1)[0]
        assert set(re.findall(r'Blueprint\s*=\s*"([^"]+)"', block)) == set(FORWARD.values()) - {0}
        assert (data / "art/team_colours/tyranids_race" / (PALETTE + ".teamcolour")).is_file()


def check(data):
    """Validate all five generated scenarios without starting the game."""
    from lupa.lua51 import LuaRuntime
    data = Path(data)
    _check_data(data)
    vm = LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
    for key in SCENES:
        original, expected = _expected(key)
        raw = (data / _path(key)).read_bytes()
        assert raw == expected, key
        # The shared grant helper checks the race independently of the
        # original scripted mission branches. Remove only its exact bytes.
        import adapt19
        helper = adapt19.script(adapt19.stock_order()).encode("ascii")
        regular = raw.replace(b"\r\n", b"\n")
        assert regular.count(helper)==1
        assert regular.replace(helper,b"",1).count(b'"tyranids_race"') == len(_branches(key))
        for hook in (b"MetaMap_UpdatePlayerWargear(", b"MetaMap_GetRaceStartingSquadsList(",
                     b"MetaMap_GetAttackingRaceStartingEntitiesList("):
            assert raw.count(hook) == original.count(hook) == 1, (key, hook)
        _markers(data, key)
        vm.compile(raw)
    print("STRONGHOLDS PASS - 5 DXP3 missions, 21 race branches, base and reinforcement markers")
