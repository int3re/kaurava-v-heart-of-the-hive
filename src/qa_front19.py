"""Check the real deployed convoy branch and local resin geometry."""
from pathlib import Path
from hashlib import sha256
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
    scar=scar.replace("\r\n","\n")
    if "K5Front_Root192" in scar:
        assert Path(__file__).with_name("K5Front19.scar").read_text("ascii").strip() in scar
    else:
        # Published 0.19.0 and 0.19.1 still use a single marker per link.
        start = scar.index("-- The hospital detail has three possible")
        end = scar.index("-- Solo campaign only.",start)
        old = scar[start:end].strip().encode("ascii")
        assert sha256(old).hexdigest()=="d943770e2c219337c6b8ead9a49ecf2ae49327b3ba3dca7476a4877b070ce613"
    assert scar.count("pcall(K5Front_CityOutcome19)")==1
    assert scar.count("pcall(K5Base17_CityOutcome19)")==1
    assert scar.count("pcall(K5Film_BaseCapture19,")==1
    assert scar.count("pcall(K5Film_BaseRestore19,")==1
    verify(scar)
