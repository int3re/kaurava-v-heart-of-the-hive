"""Kaurava campaign opponent limits and solo Swarm fortress supply.

Do not globally change CPU tuning, race economies or the skirmish AI.
"""
from pathlib import Path
import re

import gfx
import operations20

SETTINGS = tuple(Path(f"ai/metamap/settings{i}.ai") for i in range(3))
RANKS = ("Easy", "Standard", "Hard", "Advanced")
_EXPECTED = {
    "imperial_guard": ((2, 3, 4, 5, 7), ()),
    "eldar": ((2,), ()),
    "tau": ((2, 4), ()),
    "dark_eldar": ((2, 3, 4), (2, 3, 4)),
    "sisters": ((), (2, 3, 4)),
}
_HUMAN = ("type(MetaMap_IsCoop)=='function' and MetaMap_IsCoop()==false and "
          "type(MetaMap_GetAttackerRaceName)=='function' and MetaMap_GetAttackerRaceName()=='tyranids_race' and "
          "MetaMap_GetPlayerRaceName()=='tyranids_race' and type(Player_GetRaceName)=='function' and "
          "Player_GetRaceName(g_Player1)=='tyranids_race' and type(Cpu_IsCpuPlayer)=='function' and "
          "Cpu_IsCpuPlayer(g_Player1)==false")
_TX = re.compile(rb"(?m)^([ \t]*)Player_(SetAllResources|AddResource)\(\s*g_Player([2-9]),[ \t]*([^\r\n)]+)\)([ \t]*\r?\n)")


def fortress(raw, key):
    """Retain the original branch for other campaigns and unknown ownership."""
    found = list(_TX.finditer(raw))
    ids = tuple(tuple(int(m[3]) for m in found if m[2] == kind)
                for kind in (b"SetAllResources", b"AddResource"))
    if ids != _EXPECTED.get(key, ((), ())) or b"k5SoloSupply" in raw:
        raise ValueError(f"{key}: changed scripted defender grants")
    if not found:
        return raw
    # Group contiguous calls without moving the surrounding objective code.
    for kind in (b"AddResource", b"SetAllResources"):
        group = [m for m in found if m[2] == kind]
        if not group:
            continue
        start, end = group[0].start(), group[-1].end()
        if raw[start:end] != b"".join(m[0] for m in group):
            raise ValueError(f"{key}: unrelated logic within grants")
        indent = group[0][1]
        nl = b"\r\n" if group[0][5].endswith(b"\r\n") else b"\n"
        def line(s):
            return indent + s.encode("ascii") + nl
        # A local variable confined to the block also keeps re-entry stateless.
        branch = line("do") + line("    local k5SoloSupply = "+_HUMAN)
        if kind == b"SetAllResources":
            branch += line("    if k5SoloSupply then")
            for m in group:
                if m[4].strip() != b"g_amountRequisitionToGiveAI, g_amountPowerToGiveAI, 0":
                    raise ValueError(f"{key}: unknown initial stockpile")
                # One conventional starting allocation for the whole side.
                # Cutscene, convoy, spotter and other script slots receive zero.
                share = "g_amountRequisitionToGivePlayer, g_amountPowerToGivePlayer" if m[3]==b"2" else "0, 0"
                branch += line(f"        Player_SetAllResources(g_Player{int(m[3])}, {share}, 0)")
            branch += line("    else")
        else:
            expected = b"RT_Faith, 100000000000" if key=="sisters" else b"RT_Souls, 10000"
            if any(m[4].strip()!=expected for m in group):
                raise ValueError(f"{key}: unknown special resource")
            branch += line("    if not k5SoloSupply then")
        raw = raw[:start] + branch + raw[start:end] + line("    end") + line("end") + raw[end:]
    return raw


def single_command(raw):
    """Pick the stronger existing controller. Keep AIRank, strength and phases."""
    table = re.compile(rb'(AIOpponents\s*=\s*\{)((?:\s*\{\s*Difficulty\s*=\s*"\w+",\s*\},?)+)(\s*\})')
    def limit(match):
        opts = re.findall(rb'Difficulty\s*=\s*"(\w+)"', match[2])
        if len(opts)==1:
            return match[0]
        if len(opts)!=2:
            raise ValueError("Unexpected army count")
        level = max((x.decode("ascii") for x in opts), key=RANKS.index)
        return match[1]+b' { Difficulty = "'+level.encode("ascii")+b'", },'+match[3]
    script, n = table.subn(limit,raw)
    if n!=10 or raw==script:
        raise ValueError("Unexpected campaign difficulty table")
    return script


def build(data):
    campaign = (data/"scenarios/sp/kaurava.mmcamp").read_bytes()
    if b'AISettingsFile = "Settings"' not in campaign:
        raise ValueError("Unexpected campaign controller")
    for path in SETTINGS:
        source = gfx.a.read(path.as_posix())
        dest = data/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as out:
            out.write(operations20.strategy(single_command(source)))
