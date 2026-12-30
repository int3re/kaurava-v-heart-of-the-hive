"""Suppress only scripted human Tyranid power grants in DXP3 assaults."""
from pathlib import Path
import re
import struct


_ALL = "Player_SetAllResources(g_Player1, 1000, 300, 20)"
_SET = "Player_SetResource(g_Player1, RT_Power, g_amountPowerToGivePlayer)"
_ADD = "Player_AddResource(g_Player1, RT_Power, g_amountPowerToGivePlayer)"
_CAGE = _ADD.replace("Player)", "Player_PerCage)")
_GRANTS = {
    "imperial_guard": (_SET,), "eldar": (_SET,), "tau": (_SET, _ADD),
    "dark_eldar": (_SET, _ADD, _CAGE),
    "chaos_marines": (_ALL,), "necron": (_ALL,), "sisters": (_ALL,),
    "space_marines": (_ALL,), "ork": (),
}
_HUMAN = ("MetaMap_GetPlayerRaceName()=='tyranids_race' and "
          "type(Cpu_IsCpuPlayer)=='function' and Cpu_IsCpuPlayer(g_Player1)==false and "
          "type(Player_GetRaceName)=='function' and Player_GetRaceName(g_Player1)=='tyranids_race'")
_CALL = re.compile(r"^([ \t]*)(Player_\w*Resource\w*\(g_Player1, (?:RT_Power, |1000, )[^\r\n]*\))(\r?\n)", re.M)


def _block(match):
    indent,call,nl=match.groups()
    # Keep every original line, including CRLF. Combined grants also supply
    # requisition and population. Never make a second resource transaction.
    if call==_ALL:
        start=["if "+_HUMAN+" then", "    "+_ALL.replace(", 300,", ", 0,"), "else"]
    else:
        start=["if not ("+_HUMAN+") then"]
    return "".join(indent+s+nl for s in (*start,call,"end"))


def patch(text: str, key: str) -> str:
    grants=[m for m in _CALL.finditer(text) if "ToGiveNecron" not in m[2]]
    if _HUMAN in text or tuple(m[2] for m in grants)!=_GRANTS[key]:
        raise ValueError(f"{key}: unexpected player power grants")
    for m in reversed(grants):
        text=text[:m.start()]+_block(m)+text[m.end():]
    return text


def _costs(data):
    """Flag any new usable power price in the resolved Tyranid attributes."""
    import battle_gear12 as g
    from inputs19 import mod_inputs
    roots=(mod_inputs()/"Tyranids/Tyranids/Data/attrib",data/"attrib")
    files={p.relative_to(root).as_posix().lower():p for root in roots for p in root.rglob("*.rgd")
           if "tyranid" in p.relative_to(root).as_posix().lower() or p.name.lower().startswith("zz_k5")}
    assert "racebps/tyranids_race.rgd" in files
    def walk(table):
        for field,(tag,raw) in table.items():
            if tag!=100:
                continue
            row=g._table(raw)
            if field==0xE7056DB7 and 0x150FB7E0 in row:
                kind,power=row[0x150FB7E0]
                assert kind==0 and abs(struct.unpack_from("<f",power)[0])<1e-8, name
            # Empty squad leader slots carry unused stock 40-power defaults.
            if field==0x10997F0B:
                for kind,detail in row.values():
                    if kind==100:
                        entry=g._table(detail)
                        trooper=g._table(entry[0xDE9EA8AA][1])
                        if g._string(trooper[0x5ABB4D2B]):
                            walk(entry)
            else:
                walk(row)
    for name,p in files.items():
        walk(g._table(g._read(p.read_bytes())))
    return len(files)


def check(data):
    """Execute every guarded grant in isolation for human and CPU slots."""
    from lupa.lua51 import LuaRuntime
    data=Path(data)
    tests=0
    vm=LuaRuntime(register_eval=False, register_builtins=False)
    vm.execute('''
        io,os,package,debug,require,loadfile,dofile,python=nil,nil,nil,nil,nil,nil,nil,nil
        g_Player1,RT_Power=1,2
        g_amountPowerToGivePlayer,g_amountPowerToGivePlayer_PerCage=500,100
        function MetaMap_GetPlayerRaceName() return race end
        function Cpu_IsCpuPlayer(p) assert(p==1) return ai end
        function Player_GetRaceName(p) assert(p==1) return slot end
        function Player_SetAllResources(p,r,n,pop)
            assert(p==1 and r==1000 and pop==20)
            calls=calls+1 power=n
        end
        function Player_SetResource(p,k,n) assert(p==1 and k==2) calls=calls+1 power=n end
        function Player_AddResource(p,k,n) assert(p==1 and k==2) calls=calls+1 power=power+n end
    ''')
    g=vm.globals()
    tyr,guard="tyranids_race","guard_race"
    for key,grants in _GRANTS.items():
        src=(data/"scenarios/sp"/f"stronghold_{key}.scar").read_text("latin1")
        assert src.count(_HUMAN)==len(grants),key
        for call in grants:
            m,=[m for m in _CALL.finditer(src) if m[2]==call]
            block=_block(m)
            assert src.count(block)==1,key
            for g.race,g.slot,g.ai,swarm in ((tyr,tyr,False,True),(tyr,tyr,True,False),
                                             (guard,guard,False,False),(tyr,guard,False,False)):
                g.calls,g.power=0,0
                vm.execute(block)
                assert g.calls==int(not swarm or call==_ALL)
                assert g.power==(0 if swarm else {_ALL:300,_CAGE:100}.get(call,500))
                tests+=1
    print("ENERGY PASS | 9 strongholds,",tests,"grant checks,",_costs(data),"swarm attributes")
