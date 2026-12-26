"""HQ-only defeat in ordinary Tyranid campaign battles. Lua 5.1 offline."""
from pathlib import Path
import os
import re
from lupa.lua51 import LuaRuntime

import hq17
import shared17
import qa_shared17 as common
from sga import SGA


CASES = (
    "lose", "reverse", "defence", "two_ai", "two_hq", "unfinished_spare", "damaged",
    "construction", "dead_start", "late_ai", "late_slot", "late_player", "secondary_only",
    "barracks_start", "variant", "variant_ai", "relocating", "reload", "pending", "old_save",
    "reload_slot", "tie", "pair_host", "pair_guest", "pair_victory", "pair_loss",
    "unknown", "no_api", "other_player", "stronghold", "extra_foe", "neutral", "wrong_teams",
)
FOES = (
    ("tau_race","tau_hq"), ("ork_race","ork_hq"), ("space_marine_race","space_marine_hq"),
    ("chaos_marine_race","chaos_hq"), ("eldar_race","eldar_hq"), ("sisters_race","sisters_hq"),
    ("dark_eldar_race","dark_eldar_hq"),
)
MOBILE = (("necron_race","monolith"), ("mechanicus_race","mechanicus_hq"),
          ("xenos_hunters_race","alien_hunters_hq"))
GUARD = ("guard_race","guard_hq")


def verify(sp,brood,tyr):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    root = Path(os.environ["GAME"])
    dxp3 = SGA(root / "DXP3/DXP3Data.sga")
    w40k = SGA(root / "W40k/W40kData.sga")
    player = w40k.read("scar/player.scar").decode("latin1").replace("\r","")
    util = dxp3.read("scar/scarutil.scar").decode("latin1").replace("\r","")
    scripts = [common._FIXTURE, common._function(player,"Player_IsAllied"),
               common._function(player,"Player_HasBuildingsExcept"),
               common._function(util,"Util_CheckOneTeamLeft"),
               Path(__file__).with_name("test_hq17.lua").read_bytes(), brood]
    keys = re.findall(r'"([^"]+)"', re.search(r'(?s)Territories\s*=\s*\{(.*?)--\[\[',
                        (sp/"kaurava.map").read_text("latin1"))[1])
    excluded = {0, 1, 3, 6, 10, 11, 14, 15, 16, 18, 22, 23, 24, 26, 30, 31}
    assert len(keys)==36 and keys[31]=="K5_Hive"
    assert set(hq17.eligible(sp,keys))==set(range(len(keys)))-excluded
    cases = [("excluded" if t in excluded else "win",t,*GUARD) for t in range(len(keys))]
    cases += [(scenario,34,*GUARD) for scenario in CASES]
    cases += [("win",35,*foe) for foe in FOES]
    cases += [("excluded",35,*foe) for foe in MOBILE]
    total=0
    for name,source in (("Tyranids",tyr),("DXP3",dxp3.read(shared17.REL.as_posix()))):
        rule = shared17.patch(source)
        for scenario in cases:
            vm=LuaRuntime(unpack_returned_tuples=True)
            for script in scripts:
                vm.execute(script)
            vm.execute(rule)
            try:
                vm.globals().testHQ17(*scenario)
            except Exception as exc:
                raise AssertionError(f"{name} {scenario}") from exc
            total+=1
    print(f"HQ PASS - {total} cases, both rules, 20 ordinary maps, 16 protected maps")
    return total


def check(mods,data):
    if (data/shared17.REL).read_bytes()!=shared17.patch(shared17._source(mods)):
        raise ValueError("Annihilate override differs from the verified rule")
    return verify(data/"scenarios/sp",(data/"scar/winconditions/K5Brood.scar").read_bytes(),
                  shared17._source(mods))
