"""Verify the assembled effects and every stronghold ownership mask."""
from pathlib import Path
import math
import re
import struct
from lupa.lua51 import LuaRuntime

import adapt19 as a


def verify(script):
    lua = LuaRuntime(register_eval=False, register_builtins=False)
    lua.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
    lua.execute(Path(__file__).with_name("test_adapt19.lua").read_bytes())
    lua.execute(script)
    assert lua.globals().verifyAdapt19() == 525
    if "function K5Commander_Lock19(" in script:
        assert lua.globals().verifyCommander19() == 1024
        print("COMMANDER LOCK PASS | 1024 gear sets, attack, defence, re-entry and 4 controls")
    print("ADAPT PASS | 512 ownership combinations on attack, defence and reload, 13 controls")


def check(data, scar):
    import battle_gear12 as g
    import brood186 as b
    data = Path(data)
    if isinstance(scar, bytes):
        scar = scar.decode("ascii")
    scar = scar.replace("\r\n", "\n")
    section = a.script(a.stock_order())
    assert scar.count(section.strip()) == scar.count("pcall(K5Adapt_Apply19,") == 1
    if "function K5Commander_Lock19(" in section:
        assert scar.index("pcall(K5Gear_Report,") < scar.index("pcall(K5Commander_Lock19,")
    verify(section)
    for lang in ("Russian", "English"):
        raw = (data.parent / "Locale" / lang / "K5.ucs").read_text("utf16")
        ucs = {int(k):v for k,v in (s.split("\t",1) for s in raw.splitlines())}
        assert all(ucs[k] == v for k,v in a.strings(lang).items())
    research = data / "attrib/research"
    assert {p.stem for p in research.glob(a.PREFIX + "*.rgd")} == {a.PREFIX+t.blueprint for t in a.TRAITS}
    sp = data / "scenarios/sp"
    total = 0
    for i, t in enumerate(a.TRAITS):
        note = "$" + str(a.BASE + 4*i + 3)
        text = (sp / (t.territory.lower() + ".ter")).read_text("latin1")
        assert text.count(note)==1 and note in re.search(r"History\s*=\s*\{(.*?)\}", text, re.S)[1]
        assert f'OwnerPrimary = "{t.race}_race"' in text
        root = g._table(g._read((research / (a.PREFIX + t.blueprint + ".rgd")).read_bytes()))
        for key,d in b._defaults().items():
            assert root[key] == d
        ids = re.findall(rb'\$\x00((?:[0-9]\x00){8})', root[b.UI][1])
        assert sorted(int(v[::2]) for v in ids) == [a.BASE + 4*i + j for j in range(3)]
        mods = dict(g._modifier_rows(g._table(root[g.MODIFIERS][1])))
        assert set(mods)==set(g.SLOTS[:len(t.targets)])
        for slot,target in zip(g.SLOTS, t.targets):
            row = mods[slot]
            assert g._name(row) == t.modifier + "_modifier"
            assert g._string(row[g.TARGET]) == "tyranids_" + target
            assert b"tp_mod_apply_to_entity_type.lua" in row[0x3E1E5AA6][1]
            mode = "addition" if t.modifier in ("health_regeneration", "sight_radius", "keen_sight_radius") else "multiplication"
            assert ("tp_mod_usage_" + mode + ".lua").encode() in row[0x5FB72C11][1]
            assert math.isclose(struct.unpack("<f",row[g.VALUE][1])[0], t.amount, rel_tol=1e-6)
            total += 1
    forts = list(sp.glob("stronghold_*.scar"))
    assert len(forts)==9
    for path in forts:
        body = path.read_text("latin1")
        assert body.count(section.strip())==1 and body.count("pcall(K5Adapt_Apply19,p)")==1, path
        if "function K5Commander_Lock19(" in section:
            assert body.index("MetaMap_UpdatePlayerWargear(g_Player1)") < body.index("pcall(K5Commander_Lock19,g_Player1)")
    print(f"ADAPT DATA PASS | 9 capitals, {total} troop modifiers, 9 fortress deployments and RU/EN records")


if __name__ == "__main__":
    import sys
    d = Path(sys.argv[1])
    check(d, (d/"scar/winconditions/K5Brood.scar").read_bytes())
