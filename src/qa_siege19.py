"""Cost, progress and cross-save gates for the regular solo battle."""
from pathlib import Path
import re
from lupa.lua51 import LuaRuntime

import siege19


def verify(scar, *, integrated=False):
    vm=LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
    vm.execute(Path(__file__).with_name("test_siege19.lua").read_bytes())
    vm.execute(scar)
    assert vm.globals().verifySiege19()==534
    print("SIEGE PASS | 512 ownership combinations, 22 controls, no scripted spawns")
    if integrated:
        assert vm.globals().verifySiegeRadio19()
        print("SIEGE RADIO PASS | mission, scene, letterbox, last grant, timeout and exit")


def check(data,scar):
    import battle_gear12 as g
    import adapt19, mother19
    raw=scar.decode("ascii") if isinstance(scar,bytes) else scar
    assert raw.count(siege19.script().strip())==1
    assert raw.count("if K5Siege19_Update then K5Siege19_Update(sites,now) end")==1
    assert not re.search(r"Squad_(Spawn|Create)|Player_SetResource|World_Set",siege19.script())
    import qa_resin18
    qa_resin18.check_script(data,raw,Path(__file__).with_name("K5Resin.scar"))
    parts=[adapt19.script(adapt19.stock_order()),mother19.script(),siege19.script()]
    for item in parts:
        assert item.strip() in raw
    verify(raw, integrated=True)
    for tech in siege19.TECH:
        root=g._table(g._read((data/"attrib/research"/(tech+".rgd")).read_bytes()))
        assert not list(g._modifier_rows(g._table(root[g.MODIFIERS][1])))
        assert b"k5_hierophant" in root[mother19.INFO][1]
    for lang in ("Russian","English"):
        text=(data.parent/"Locale"/lang/"K5.ucs").read_text("utf16")
        for i,label in siege19.strings(lang).items():
            assert text.splitlines().count(str(i)+"\t"+label)==1
    print("SIEGE DATA PASS | 2 neutral flags, 9 bilingual messages")
