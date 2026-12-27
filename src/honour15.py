"""Separate honour guard from squads trained at the hive.

Use campaign-only squad blueprints with the stock unit, upgrades and campaign price.
Retain the original cost keys for existing campaign saves. The bonus table
uses the new names only for awards that have yet to be earned.
"""
from pathlib import Path
import re
import shutil
import struct
from collections import Counter

import balance185
import reserves15 as reserve
import siege_units14 as squad
import siege_research15 as research

NAMES = {reserve.SQUAD + short: "k5_" + reserve.SQUAD + short for short in reserve.HONOUR}
SBPS = Path("attrib/sbps/races/tyranids")
RACE = Path("scenarios/sp/races/tyranids_race.race")
ICONS = Path("art/ui/swf/icons")
AWARD = re.compile(r'(\{\s*Race\s*=\s*"tyranids_race",\s*Blueprint\s*=\s*")'
                   r'(tyranids_squad_[a-z_]+)("\s*,\s*Count\s*=\s*1\s*\})')


def build(data):
    data = Path(data)
    for old, new in NAMES.items():
        clone = data / SBPS / (new + ".rgd")
        if not clone.is_file():
            raise ValueError(f"Missing honour guard squad {new}")
        for suffix in (".dds", "_large.dds"):
            shutil.copyfile(data / ICONS / (old + suffix), data / ICONS / (new + suffix))
    path = data / RACE
    text = path.read_bytes().decode("latin1")
    anchor = "BonusSquadCosts = {\r\n"
    prices = "".join(f"    {v} = {balance185.COSTS[n]},\r\n" for n,v in zip(reserve.HONOUR, NAMES.values(), strict=True))
    if text.count(anchor)!=1 or "k5_tyranids_squad_" in text:
        raise ValueError("Rebuild the race from its original declaration")
    path.write_bytes(text.replace(anchor,anchor+prices,1).encode("latin1"))
    changed = 0
    for p in (data / reserve.SP).glob("*.ter"):
        old = p.read_bytes().decode("latin1")
        new, count = AWARD.subn(lambda m:m[1]+NAMES[m[2]]+m[3], old)
        if count:
            if count!=1: raise ValueError("Ambiguous guard award "+p.name)
            p.write_bytes(new.encode("latin1"))
            changed += 1
    if changed!=26: raise ValueError(f"Expected 26 awards, found {changed}")


def check(data):
    from qa_native import lua, seq
    data = Path(data)
    faction = lua(data / RACE)
    cost = dict(faction.BonusSquadCosts)
    assert len(cost) == 2*len(NAMES)
    balanced = (data / balance185.TUNING).is_file()
    for index,(old,new) in enumerate(NAMES.items()):
        assert cost[old] == cost[new] == (balance185.COSTS[reserve.HONOUR[index]] if balanced else 125+index*50)
        for suffix in (".dds", "_large.dds"):
            assert (data / ICONS / (old+suffix)).read_bytes() == (data / ICONS / (new+suffix)).read_bytes()
        original = data / SBPS / (old+".rgd")
        if not original.is_file():
            original = reserve.rgd.DEP / SBPS / (old+".rgd")
        base = original.read_bytes()
        values = [struct.unpack_from("<f", base, offset)[0] for offset in squad._caps(base)]
        assert sum(values)>0, old
        clone = (data / SBPS / (new+".rgd")).read_bytes()
        assert all(clone[p:p+4] == bytes(4) for p in squad._caps(clone))
    for group in (faction.ReinforcementSquads,faction.DeepStrikeSquads):
        assert [x.Blueprint for x in seq(group)] == [reserve.SQUAD+n for n in reserve.GARRISON]
    for path in (data/"attrib/ebps/races/tyranids").rglob("*.rgd"):
        assert not any(n.encode("ascii") in path.read_bytes() for n in NAMES.values()), path
    hits=Counter()
    for path in (data / "attrib/research").glob("tyranids*.rgd"):
        entries=research._rows(path.read_bytes())[1]
        hits.update(name for _,name,_ in research._squad_rows(entries) if name in NAMES.values())
    assert hits == Counter({NAMES[reserve.SQUAD+n]:count for n,count in (
        ("termagant",3),("hormagaunt",3),("genestealer",3),("gargoyle",3),("zoanthropes",2))}),hits
    print("HONOUR PASS - 9 cap-free awards, legacy costs, 18 icons, 14 research targets, production still paid")
