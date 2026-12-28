"""Verify the comparison displayed in docs/balance.html against an actual DE install.

This optional test reads the staged .race and squad references, then a single
trooper from each faction. The Captain, Archon and Tau Commander may also
have escorts. Their escorts are excluded from the one-entity comparison.
"""
import ast
from pathlib import Path
import re
import sys

import balance185 as tuning
import battle_gear12 as rgd
import brood186 as gear
import gfx
from qa_balance185 import _float
from qa_native import lua


# The order is the order in the planner, independent of EBP iteration order.
COMMANDERS = (
    ("tyranids", "tyranids_hive_tyrant_hg_dxp3"),
    ("ork", "ork_warboss_advance_sp"),
    ("space_marine", "force_commander_advance_sp"),
    ("necron", "necron_lord_advance_sp"),
    ("dark_eldar", "dark_eldar_leader_archon_hg_dxp3"),
    ("chaos_marine", "chaos_lord_advance_sp"),
    ("sisters", "sisters_canoness_advance_sp"),
    ("eldar", "eldar_farseer_advance_sp"),
    ("tau", "tau_commander_advance_sp"),
    ("guard", "guard_leaders_captain_advance_sp"),
)


def _members(data, faction, entity):
    name = lua(data / "scenarios/sp/races" / (faction + "_race.race")).CommanderName
    prefix = "attrib/sbps/races/"
    paths = {path for path in gfx.a.files if path.startswith(prefix) and path.endswith("/" + name + ".rgd")}
    paths.update(p.relative_to(data).as_posix() for p in (data / prefix).rglob(name + ".rgd"))
    assert len(paths) == 1, (faction, name, paths)
    squad = paths.pop()
    raw = (data / squad).read_bytes() if (data / squad).is_file() else gfx.a.read(squad)
    troops = set(re.findall(rb"ebps\\races\\[a-z_]+\\troops\\[a-z0-9_]+\.lua\x00",raw.lower()))
    target, = (v for v in troops if v.endswith(("\\" + entity + ".lua\0").encode("ascii")))
    ebp = "attrib/" + target.decode("ascii").replace("\\", "/")[:-4] + "rgd"
    if faction == "tyranids":
        assert ebp == rgd.EBP.as_posix()
        raw = (data / ebp).read_bytes()
    else:
        assert not (data / ebp).exists()
        raw = gfx.a.read(ebp)
    fields = rgd._table(rgd._read(raw))
    hp = rgd._table(fields[tuning.HEALTH][1])
    return _float(hp, tuning.HP), _float(hp, tuning.REGEN)


def _links(data):
    # A technology that can still be bought from another structure could
    # affect both modes. Resolve overrides before looking at live references.
    paths = {}
    for root in (rgd.DEP, data):
        for extension in ("*.rgd", "*.race", "*.scar", "*.ai", "*.lua"):
            for p in root.rglob(extension):
                paths[p.relative_to(root).as_posix().lower()] = p
    keys = [gear.name(k).encode("ascii") for k in (gear.CARAPACE, gear.LEAP, gear.SKIRMISH)]
    seen = {key: set() for key in keys}
    for path, source in paths.items():
        raw = source.read_bytes().lower()
        if path.endswith((".ai", ".lua", ".scar")):
            raw = b"\n".join(line.partition(b"--")[0] for line in raw.splitlines())
        for key in keys:
            if key in raw or key.decode("ascii").encode("utf-16le") in raw:
                seen[key].add(path)
    assert seen[keys[0]] == seen[keys[1]] == {"scenarios/sp/races/tyranids_race.race"}, seen
    assert seen[keys[2]] == {gear.HIVE.as_posix()}, seen


def check(data, page):
    data = Path(data)
    html = Path(page).read_text(encoding="utf-8")
    rows = ast.literal_eval(re.search(r"^const commanders=(\[.*?^\])",html,re.M|re.S)[1])
    values = [_members(data,*item) for item in COMMANDERS]
    assert len({name for name,_,_ in rows}) == len(COMMANDERS)
    assert values == [(hp,regen) for _,hp,regen in rows], values
    _links(data)
    print("ROSTER PASS - 10 commander EBP comparisons, campaign and skirmish references isolated")


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[2] if len(sys.argv)>2 else Path(__file__).resolve().parents[1]/"docs/balance.html")
