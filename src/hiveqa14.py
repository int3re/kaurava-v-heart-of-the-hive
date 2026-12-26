"""Play the packaged K5 siege in a fresh Lua 5.1 sandbox for each case."""
from hashlib import sha256
from pathlib import Path

from lupa.lua51 import LuaRuntime, LuaError


ROOT = Path(__file__).resolve().parent
RACES = ("guard_race", "space_marine_race", "chaos_marine_race", "eldar_race",
         "dark_eldar_race", "ork_race", "tau_race", "sisters_race", "necron_race")
CASES = tuple(f"{side}:{race}" for race in RACES for side in ("attack", "defend")) + (
    "other", "coop", "owner", "observer", "allied", "no_api", "no_pcall",
    "query_error", "unknown", "off_axis", "no_swarm", "no_attacker",
    "ended", "ended_intro", "ended_first", "ended_wake", "ended_fall", "swarm_dead", "attacker_dead",
    "placement_east", "placement_west", "placement_nest", "camera_error", "orders_error",
    "missing_squad", "nil_squad", "no_fx", "silent", "audio_error", "objective_error",
    "scuttle", "reverse", "both", "skip", "held", "extra_base",
)


def _play(script, case):
    vm = LuaRuntime(encoding="ascii", register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
    vm.execute((ROOT / "test_hive14.lua").read_bytes(), name="@test_hive14.lua")
    vm.execute(script, name="@K5Brood.scar")
    try:
        if vm.globals().verifyHive(case) is not True:
            raise AssertionError(f"Unverified siege scenario: {case}")
    except LuaError as err:
        raise AssertionError(f"Siege case {case}: {err}") from err


def check(data):
    """Validate the actual staged SCAR, including the terrain effect handler."""
    data = Path(data)
    shipped = (data / "scar/winconditions/K5Brood.scar").read_text("ascii")
    start = "K5PulseGroups=K5PulseGroups or {{},{},{}}"
    assert shipped.count(start) == shipped.count("Scar_AddInit(K5Hive_Init)") == 1
    script = shipped[shipped.index(start):]
    assert not any(token in script for token in ("verifyHive", "@K5_", "K5Probe",
                                                 "K5Rehearsal", "SiegeRehearsal", "SiegePlay", "sg_qa14_", "World_SetTeamWin", "World_SetGameOver"))
    for case in CASES:
        _play(script, case)
    voices = set()
    for name in ("echo", "pulse", "last", "wake", "fall", "hold"):
        path = data / f"sound/speech/nis/k5_hive_{name}.fda"
        clip = path.read_bytes()
        assert clip.startswith(b"Relic Chunky") and b"FOLDFDA " in clip and path.with_suffix(".rat").is_file()
        voices.add(sha256(clip).digest())
    assert len(voices) == 6
    print(f"HIVE LUA PASS - {len(CASES)} cases, 9 opposing factions in both roles, 6 voice clips")
