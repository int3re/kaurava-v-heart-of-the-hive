"""Independent campaign gear checks on the final 0.18.6 files."""
from pathlib import Path
import math
import struct
import re

import battle_gear12 as g
import brood186 as b
from qa_native import lua, seq


def _effects(root):
    fields = g._table(root[g.MODIFIERS][1])
    assert len(root[g.MODIFIERS][1])%4 == 0
    for _,row in g._modifier_rows(fields):
        kind = g._name(row)
        name = g._string(row[g.TARGET])
        if kind in (b.HP, b.SPEED):
            assert b"tp_mod_usage_multiplication.lua" in row[0x5FB72C11][1]
            assert b"tp_mod_apply_to_entity_type.lua" in row[0x3E1E5AA6][1]
        yield kind, name, round(struct.unpack_from('<f',row[g.VALUE][1])[0],5)


def check(data):
    data = Path(data)
    gear = seq(lua(data/'scenarios/sp/races/tyranids_race.race').WarGear)
    expected = ("hivetyrant_carapace","hivetyrant_adrenal","hivetyrant_implant",
                "hivetyrant_warp_field","hivetyrant_toxic_miasma","hivetyrant_wings",
                "warrior_adrenal_glands","warrior_ext_carapace","warrior_leaping",
                "hormagaunt_adrenal_glands")
    assert [item.Research for item in gear] == [b.name(k) for k in expected]
    assert [item.Icon for item in gear] == list(range(44,54))
    rows = []
    for i,entry in enumerate(gear):
        path = data/"attrib/research"/(entry.Research+".rgd")
        root = g._table(g._read(path.read_bytes()))
        rows.append(list(_effects(root)))
        if i not in (0,8):
            continue
        assert root[b.SHORTCUT] == (3,bytes(4))
        requirements = [g._string(g._table(blob)[g.TYPE])
                        for kind,blob in g._table(root[g.REQUIREMENTS][1]).values() if kind==100]
        assert requirements == [r"requirements\required_none.lua"]*11
        for label in (entry.Name,entry.Description,entry.Specification):
            assert root[b.UI][1].count(label.encode("utf-16le"))==1
        for suffix in (".dds","_preview.dds"):
            assert (data/"art/ui/swf/icons"/(entry.Research+suffix)).is_file()
    hero = "tyranids_hive_tyrant_hg_dxp3"
    assert sorted(rows[0]) == sorted([(b.HP,hero,1.3),("default_weapon_modifier_hardpoint3",hero,2.)])
    assert sorted(rows[8]) == sorted([(b.SPEED,"tyranids_warrior",1.10),
                                     (b.SPEED,"tyranids_warrior_hvy",1.10),
                                     (b.SPEED,hero,1.08),("default_weapon_modifier_hardpoint10",hero,2.)])
    # Keep the ten external campaign names and original order in the Tyranid
    # research catalogue. Check the building separately, including game mode.
    hive = g._read((data/b.HIVE).read_bytes())
    route = g._table(hive)[b.BUILDING_RESEARCH][1]
    ref = g._table(g._read((g.DEP/b.HIVE).read_bytes()))[b.BUILDING_RESEARCH][1]
    skirmish = b.name(b.SKIRMISH)
    assert route.count(skirmish.encode())==1
    assert route.replace(skirmish.encode(),gear[0].Research.encode()) == ref
    assert all(gear[i].Research.encode('ascii') not in hive for i in (0,8))
    baseline = {p.stem for p in (g.DEP/"attrib/research").glob("tyranids_*.rgd")}
    staged = {p.stem for p in (data/"attrib/research").glob("tyranids_*.rgd")}
    assert staged-baseline == {skirmish} and skirmish>max(baseline)
    assert [sorted(baseline).index(v.Research) for v in gear]==[20,19,21,23,22,24,34,35,36,25]
    stock = g._table(g._read(g._research(g.DEP,b.CARAPACE).read_bytes()))
    existing = g._table(g._read(g._research(data,b.SKIRMISH).read_bytes()))
    assert all(stock[t]==existing[t] for t in b.DEFAULTS)
    assert [x for x in _effects(existing) if x[1]!=hero]==list(_effects(stock))
    # Aggregate every combination in the original save order. Repeated
    # targets in separate research files are the regression being exercised.
    for mask in range(1<<len(rows)):
        def multipliers(effect,unit):
            return [value for i,r in enumerate(rows) if mask & (1<<i)
                    for tag,target,value in r if (tag,target)==(effect,unit)]
        assert multipliers(b.HP,hero) == ([1.30] if mask&1 else [])
        for unit in ("tyranids_warrior","tyranids_warrior_hvy","tyranids_ravener"):
            assert multipliers(b.HP,unit)==([1.33333] if mask&128 else [])
            speed=multipliers(b.SPEED,unit)
            expected=([1.5] if mask&64 else []) + ([1.1] if mask&256 and unit!="tyranids_ravener" else [])
            assert speed==expected and math.prod(speed)<1.651
    for lang in ("Russian","English"):
        text=(data.parent/'Locale'/lang/'K5.ucs').read_text('utf16')
        for index,figures in [(0,('30',)),(7,('33','6')),(8,('10','8'))]:
            content,=re.findall(r"^"+gear[index].Specification[1:]+r"\t(.+)$",text,re.M)
            assert all(v in content for v in figures)
    print("GEAR 186 PASS - 1024 loadouts, 2 campaign-only technologies, 0 duplicate health bonuses, "
          "Warrior movement up to 1.65x from rewards, Russian and English")


if __name__=="__main__":
    import sys
    check(sys.argv[1])
