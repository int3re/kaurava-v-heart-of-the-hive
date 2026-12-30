from pathlib import Path
from lupa.lua51 import LuaRuntime
import air15
import ecology18

CASES=("alone combat range max commander invalid remove saved end many paired second "
       "stronghold ai other out partner thin far stats_error nostats density kill "
       "reset loss reload caps fx_error no_fx decal_error lost_input swarm").split()


def runtime():
    vm=LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil print=function() end")
    return vm


def check(data,scar):
    import qa_resin18
    qa_resin18.check_script(data,scar,ecology18.SRC)
    for name,args in ecology18.PARTICLES.items():
        fx=data/"art/fx/k5"
        vm=runtime()
        payload=(fx/(name+".lua")).read_bytes()
        assert payload==ecology18.definition(name)
        assert (data/"art/events/k5"/(name+".events")).read_bytes()==air15.payload(name)
        assert (fx/(args[3].lower()+".tga")).is_file()
        vm.execute(payload)
        types=vm.globals().fxtypes
        assert len(types)==2
        params=[{p.name:p.value for p in types[i].fx.properties.values()} for i in [1,2]]
        assert params[0]["Emitter_Loop"]==0 and params[1]["Loop"]==0
        assert params[0]["Emitter_Duration"]+params[1]["Duration"]<6
        assert params[1]["Texture"]=="K5/"+args[3]+".TGA"
    for lang in ["Russian","English"]:
        d=dict((int(i),s) for i,s in (line.split("\t",1) for line in
            (data.parent/"Locale"/lang/"K5.ucs").read_text("utf16").splitlines()))
        for i,s in ecology18.strings(lang).items():
            assert d[i]==s and len(s)<192,(i,s)
    for case in CASES:
        vm=runtime()
        vm.execute(Path(__file__).with_name("test_ecology18.lua").read_bytes())
        vm.execute(scar)
        try:
            assert vm.globals().verifyEco(case),case
            if case=="swarm":
                print("SWARM ECOLOGY PASS |",vm.globals().swarmStats)
            if case=="density" and vm.globals().bloomStats:
                print("BLOOM PASS |",vm.globals().bloomStats)
        except Exception as e:
            raise AssertionError(case) from e
    print("ECOLOGY PASS -",len(CASES),"healing, digestion, reload, exclusion and FX cases")
