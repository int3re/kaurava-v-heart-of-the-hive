from pathlib import Path
import numpy as np
from lupa.lua51 import LuaRuntime
from world3d import walk
import resin18

CASES="other skirmish no_fx error end alone levels loss range loaded building owners cap paired".split()


def check(data,scar):
    if isinstance(scar,bytes):
        scar=scar.decode('ascii')
    assert resin18.SRC.read_text('ascii').strip() in scar
    for v in (0,1):
        p=data/f'art/decals/k5/resin_{v}.tga'
        pixels=np.frombuffer(p.read_bytes(),dtype=np.uint8,offset=18).reshape(512,512,4)
        alpha=pixels[:,:,3]
        assert not alpha[[0,-1],:].any() and not alpha[:,[0,-1]].any()
        assert alpha[170:342,170:342].mean()>165 and 32<alpha.mean()<95
        assert pixels[:,:,2].mean()>2*pixels[:,:,1].mean()
        for level,d in enumerate(resin18.DIAMETERS,1):
            payload=(data/f'art/events/k5/resin_{v}_{level}.events').read_bytes()
            assert payload==resin18.event(v,level)
            raw,=[b for k,_,_,b,_ in walk(payload) if k=='DATAEVNT']
            assert int.from_bytes(raw[:4],'little')==7
            pos=4
            def take():
                nonlocal pos
                size=int.from_bytes(raw[pos:pos+4],'little')
                pos+=4
                s=raw[pos:pos+size].decode('ascii')
                pos+=size
                return s
            opts={take():take() for _ in range(7)}
            assert opts['decal']==f'k5\\resin_{v}' and pos==len(raw)
            assert abs(float(opts['decal_texel_size'])*512-d)<.001
            assert float(opts['decal_lifetime'])>8 and float(opts['decal_fade_out'])<8
    for case in CASES:
        vm=LuaRuntime(register_eval=False,register_builtins=False)
        vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
        vm.execute(Path(__file__).with_name("test_resin18.lua").read_bytes())
        vm.execute(scar)
        assert vm.globals().verifyResin(case),case
    print("RESIN PASS - 2 membranes, 12 timed decals, 14 density, placement and lifetime cases")
