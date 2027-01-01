"""Verify the shipped player curves, original campaign and all award prices.

These are attribute and budget scenarios, never an RTS simulation.
"""
from pathlib import Path
import math
import struct
from itertools import permutations

import balance185 as b
import battle_gear12 as g
import gfx


def _float(row, field):
    kind, binary = row[field]
    assert kind == 0
    return struct.unpack_from("<f", binary)[0]


def _hp(data, stem):
    path = data / g.EBP.parent / (stem + ".rgd")
    table = g._table(g._read(path.read_bytes()))
    health = g._table(table[b.HEALTH][1])
    return _float(health, b.HP), _float(health, b.REGEN)


def _tuning(data):
    src = gfx.a.read(b.TUNING.as_posix())
    dst = (data / b.TUNING).read_bytes()
    assert src[:36] == dst[:36] and src[40:44] == dst[40:44]
    vanilla, tuned = (g._table(g._read(x)) for x in (src, dst))
    # Only the two campaign tables may change, never the skirmish tuning.
    expected = {data / b.TUNING}
    marker=(data.parents[1] / "k5-build.txt").read_text("ascii").strip()
    titan=marker in ("0.19.0 preview","0.19.1 preview","0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")
    if marker=="0.18.8 preview" or titan:
        import difficulty188
        expected.add(data / difficulty188.ENEMY)
    assert set((data / b.TUNING.parent).glob("*.rgd")) == expected
    assert tuned[b.HARD] == vanilla[b.HARD]
    assert set(tuned) == set(vanilla) == {b.EASY, b.NORMAL, b.HARD}
    if marker in ("0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
        return _fair(data,vanilla,tuned)
    totals = {}
    life = set()
    for group in (b.BROODS, b.SPECIALISTS, b.BEHEMOTHS):
        for short in group:
            assert short not in life and short not in ("hive_tyrant_hg_dxp3", "hive_tyrant")
            life.add(short)
    assert len(life) == 28
    assert "trygon" in b.BEHEMOTHS and "warrior" in b.SPECIALISTS and "termagant" in b.BROODS
    # Read the active modifiers back from the shipped file, independently
    # reconstruct the basic difficulty table and compare every original byte.
    for difficulty, bonus, count in ((b.EASY, 2.5, 28), (b.NORMAL, 2, 18), (b.HARD, 1, 0)):
        orig = g._table(vanilla[difficulty][1])
        fields = g._table(tuned[difficulty][1])
        assert fields[g.SLOTS[0]] == orig[g.SLOTS[0]]
        actual = {}
        for slot, row in g._modifier_rows(fields):
            name = g._string(row[g.TARGET])
            assert g._name(row) == "health_maximum_modifier"
            assert b._ref(row, 0x5FB72C11) == b.MULTIPLY
            if slot == g.SLOTS[0]:
                assert not name and _float(row, g.VALUE) == bonus
                continue
            assert name not in actual
            if titan and name=="zz_k5_hierophant":
                assert difficulty!=b.HARD
                assert math.isclose(_float(row,g.VALUE), .8 if difficulty==b.EASY else .9,abs_tol=1.e-6)
            else:
                assert name.startswith("tyranids_") and name[9:] in life
            assert b._ref(row, b.APPLICATION) == b.ENTITY_TYPE
            assert _hp(data, name)[0] > 1
            actual[name] = _float(row, g.VALUE)
            assert 0 < actual[name] < 1 and b._ref(orig, slot) == g.EMPTY
            fields[slot] = orig[slot]
        assert len(actual) == count+int(titan and difficulty!=b.HARD)
        if titan:
            gain=bonus*actual.get("zz_k5_hierophant",1.)
            assert round(gain*_hp(data,"zz_k5_hierophant")[0])=={b.EASY:20800,b.NORMAL:18720,b.HARD:10400}[difficulty]
        tuned[difficulty] = 100, g._pack(fields)
        for group, scale in ((b.BROODS, (2.25, 2., 1.)), (b.SPECIALISTS, (2.10, 1.90, 1.)),
                             (b.BEHEMOTHS, (2., 1.80, 1.))):
            for name in group:
                coefficient = bonus * actual.get("tyranids_" + name, 1)
                totals.setdefault(name, []).append(coefficient)
                assert math.isclose(coefficient, scale[len(totals[name]) - 1], abs_tol=1e-6)
    assert g._pack(tuned) == g._read(src)
    assert all(easy > normal > hard for easy,normal,hard in totals.values())
    assert _hp(data, "tyranids_hive_tyrant") == (2500, 4)
    assert _hp(data, "tyranids_hive_tyrant_hg_dxp3") == (2000, 2.5)
    for name, points in (("warrior", [1260,1140,600]), ("termagant", [405,360,180]),
                         ("carnifex", [10000,9000,5000]), ("trygon", [16000,14400,8000])):
        assert [round(factor * _hp(data, "tyranids_" + name)[0]) for factor in totals[name]] == points


def _fair(data,vanilla,tuned):
    # Derive the target set from the actual troop directory, independently
    # of the list used to generate the attributes.
    names = {p.stem for p in (data/g.EBP.parent).glob("*.rgd")}
    names -= {"tyranids_"+s for s in ("hive_tyrant - copia","spore_cluster_orbit",
                                     "starting_res","woth","woth_backup")}
    assert len(names)==33
    for level, stock, expected in ((b.EASY,2.5,1.25),(b.NORMAL,2.,1.),(b.HARD,1.,1.)):
        orig = g._table(vanilla[level][1])
        fields = g._table(tuned[level][1])
        assert fields[g.SLOTS[0]] == orig[g.SLOTS[0]]
        found = set()
        for key,row in g._modifier_rows(fields):
            if key==g.SLOTS[0]:
                assert _float(row,g.VALUE)==stock
                continue
            name=g._string(row[g.TARGET])
            assert name in names and name not in found
            assert b._ref(row,b.APPLICATION)==b.ENTITY_TYPE and _hp(data,name)[0]>1
            assert g._name(row)=="health_maximum_modifier" and b._ref(row,0x5FB72C11)==b.MULTIPLY
            assert stock*_float(row,g.VALUE)==expected and b._ref(orig,key)==g.EMPTY
            fields[key]=orig[key]
            found.add(name)
        assert found==(set() if level==b.HARD else names)
        assert g._pack(fields)==vanilla[level][1]
    for name,hp in (("tyranids_hive_tyrant_hg_dxp3",2000),("tyranids_warrior",600),
                    ("tyranids_termagant",180),("tyranids_carnifex",5000),
                    ("zz_k5_tervigon",2400),("zz_k5_hierophant",10400)):
        assert _hp(data,name)[0]==hp
    assert _hp(data,"tyranids_hive_tyrant_hg_dxp3")[1]==2.5


def _budget(data):
    from qa_native import lua, seq
    sp = data / "scenarios/sp"
    graph = lua(sp / "kaurava.map")
    race = lua(sp / "races/tyranids_race.race")
    cost = dict(race.BonusSquadCosts)
    prices = dict(termagant=225, hormagaunt=250, genestealer=275, warrior=475, ravener=350,
                  lictor=375, zoanthropes=550, carnifex=850, gargoyle=300)
    assert cost == {prefix + "tyranids_squad_" + name: amount
                    for name,amount in prices.items() for prefix in ("", "k5_")}
    home = lua(sp / "k5_hive.ter")
    assert home.OwnerPrimary == "tyranids_race"
    assert not any(row.Race == "tyranids_race" for row in seq(home.VictoryBonusSquads))
    prices_by_site = {}
    for location in seq(home.NeighborTerritories):
        site = lua(sp / (location.lower()+".ter"))
        assert site.OwnerPrimary == "guard_race"
        award, = [v for v in seq(site.VictoryBonusSquads) if v.Race == "tyranids_race"]
        assert award.Count == 1
        prices_by_site[location] = cost[award.Blueprint]
    assert prices_by_site == dict(K5_Pool=475, K5_Spores=225, K5_Ruins=275, K5_Wastes=350)
    # A deterministic spending model, not an assumption about the AI. Buy one
    # guard after each win. One income payment between successive victories.
    # No discounts, garrison spending, defensive victories or other income.
    start = (graph.EasyStartingRequisition, graph.NormalStartingRequisition, graph.HardStartingRequisition)
    assert start == (900, 800, 700)
    assert sum(prices_by_site.values()) == 1325
    pay = {k: lua(sp / (k.lower()+".ter")).PlanetaryRequisition for k in prices_by_site}
    assert home.PlanetaryRequisition == 100 and set(pay.values()) == {25}
    trials = 0
    for funds, expected_delay in zip(start, (0, 1, 1)):
        for order in permutations(prices_by_site):
            balance, income, delay = funds, home.PlanetaryRequisition, 0
            for turn, key in enumerate(order):
                if turn:
                    balance += income
                income += pay[key]
                if balance < prices_by_site[key]:
                    assert turn >= 2
                    balance += income
                    delay += 1
                balance -= prices_by_site[key]
                assert balance >= 0
            assert delay == expected_delay
            assert funds != 900 or balance == 25
            trials += 1
    assert trials == 72
    assert max(a+c for i,a in prices_by_site.items() for j,c in prices_by_site.items() if i!=j) == 825


def check(data):
    data = Path(data)
    _tuning(data)
    _budget(data)
    print("BALANCE PASS - campaign HP by unit and level, "
          "campaign Tyrant, both award key sets, 72 budget scenarios")


if __name__ == "__main__":
    import sys
    check(sys.argv[1])
