"""Check the real deployed convoy branch and local resin geometry."""
from pathlib import Path
from lupa.lua51 import LuaRuntime


def verify(scar):
    lua = LuaRuntime(register_eval=False, register_builtins=False)
    lua.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
    lua.execute(Path(__file__).with_name("test_front19.lua").read_bytes())
    lua.execute(scar)
    assert lua.globals().verifyFront19()
    print("FRONT PASS | connection span, saturation, no stacking, levels 0-6, convoy and recovery")


def check(scar):
    if isinstance(scar,bytes):
        scar=scar.decode("ascii")
    assert Path(__file__).with_name("K5Front19.scar").read_text("ascii").strip() in scar
    assert scar.count("pcall(K5Front_CityOutcome19)")==1
    assert scar.count("pcall(K5Base17_CityOutcome19)")==1
    assert scar.count("pcall(K5Film_BaseCapture19,")==1
    assert scar.count("pcall(K5Film_BaseRestore19,")==1
    verify(scar)
