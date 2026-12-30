"""Read back the controller, event sockets, alpha borders and Lua effects."""
import numpy as np
from lupa.lua51 import LuaRuntime
from world3d import walk, integer, string
import discharge192 as fx
from qa_titan19 import _events
from qa_strike184 import _markers
import pose15
import remesh15 as whm


def check(data):
    for name in fx.NAMES:
        vm=LuaRuntime()
        lua=(data/fx.FX/(name+".lua")).read_bytes()
        assert lua==fx.effect(name)
        vm.execute(lua)
        assert vm.eval('#fxtypes==2 and fxtypes[1].fx.style=="STYLE_SPRAY" and fxtypes[2].fx.style=="STYLE_RING"')
        spray,ring=({p.name:p.value for p in vm.globals().fxtypes[i].fx.properties.values()} for i in (1,2))
        assert not spray["Emitter_Loop"] and not ring["Loop"]
        assert spray["Emitter_Duration"]+ring["Duration"]<3.1
        assert ring["Billboard"] and ring["Texture"]=="K5/"+name.upper()+".TGA"
        raw=(data/fx.FX/(name+".tga")).read_bytes()
        assert raw[12:18]==bytes([128,0,128,0,32,8])
        pixels=np.frombuffer(raw,"u1",offset=18).reshape(128,128,4)
        assert not pixels[[0,-1]].any() and not pixels[:,[0,-1]].any()
        assert pixels[...,3].max()>160 and len(np.unique(pixels[...,3]))>120
    for titan,path in enumerate(fx.CONTROLLERS):
        raw=(data/path).read_bytes()
        model=(data/path.with_suffix(".whm")).read_bytes()
        nodes=_markers(model)
        body=whm.read(model)
        table={key.rstrip(b"\0").decode():d for tag,key,_,d,_ in walk(raw) if tag=="DATAEVNT"}
        clips={key.rstrip(b"\0").decode():d for tag,key,_,d,_ in walk(raw) if tag=="DATAMTON"}
        links=[("k5_break","ichor192","marker_chest_front" if titan else "waist"),
               ("k5_exhale","ova192","marker_neck_front" if titan else "waist")]
        if titan:
            links.extend([("fire_canon","acid192","marker_canon"),("fire_canon_r","acid192","marker_canon_r")])
            assert b"biovore_muzzle_combo" not in raw
        for key,name,point in links:
            assert point in nodes
            assert table[key]==integer(2)+string("marker")+string(point)+string("fx")+string("k5\\"+name)
        for clip,extra in fx.CUES[titan].items():
            events=list(_events(clips[clip]))
            assert [pair for pair in events if pair[0].startswith("k5_")]==list(extra)
            assert all(0<=time<pose15._tracks(body,clip)[2] for key,time in events if key.startswith("k5_"))
            if clip.startswith("die"):
                assert any(key.startswith("sound_bodyfall") for key,time in events)
    print("DISCHARGE PASS | 2 muzzles, 3 idle animations, 3 deaths, 3 finite effects")
