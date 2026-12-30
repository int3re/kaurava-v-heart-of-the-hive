"""Verify the deployed K5Brood script, root texture edges and finite lifetime."""
from pathlib import Path
import numpy as np
from lupa.lua51 import LuaRuntime
from world3d import walk
import roots192


def verify(scar):
    vm=LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
    vm.execute(Path(__file__).with_name("test_roots192.lua").read_bytes())
    vm.execute(scar)
    assert vm.globals().verifyRoots192()


def effect(payload,v):
    assert payload==roots192.event(v)
    raw,=[b for k,_,_,b,_ in walk(payload) if k=="DATAEVNT"]
    assert int.from_bytes(raw[:4],"little")==7
    pos=4
    def take():
        nonlocal pos
        size=int.from_bytes(raw[pos:pos+4],"little")
        pos+=4
        value=raw[pos:pos+size].decode("ascii")
        pos+=size
        return value
    opts={take():take() for _ in range(7)}
    assert opts["decal"]==f"k5\\root192_{v}" and pos==len(raw)
    assert abs(float(opts["decal_texel_size"])*128-7.5)<.001
    assert (opts["decal_lifetime"],opts["decal_fade_in"],opts["decal_fade_out"])==("10","2","2")


def check(data):
    scar=(data/"scar/winconditions/K5Brood.scar").read_bytes()
    assert scar.count(b"function K5Front_Root192(")==1
    verify(scar)
    masks=[]
    radius=np.hypot(*np.ogrid[-63.5:64,-63.5:64])
    for v in (0,1):
        effect((data/f"art/events/k5/root192_{v}.events").read_bytes(),v)
        blob=(data/f"art/decals/k5/root192_{v}.tga").read_bytes()
        assert blob[:18]==bytes.fromhex("000002000000000000000000800080002008")
        pixels=np.frombuffer(blob,dtype=np.uint8,offset=18).reshape(128,128,4)
        alpha=pixels[:,:,3].astype("f")/255
        assert not alpha[radius>=60].any()
        # At 7.5m width two 19px cores overlap over the longest step (2.2m).
        assert alpha[radius<19].min()>.4 and .12<alpha.mean()<.24
        assert pixels[:,:,2].mean()>2*pixels[:,:,1].mean()
        masks.append(alpha)
    assert np.abs(masks[1]-masks[0]).mean()>.065
    print("ROOTS PASS | 12-30m, 4 growth phases, loss, rewind, FX fallback, 64 sites, 8 links, 24 FX/tick")
