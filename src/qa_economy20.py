"""Read back campaign opponent tuples, supply branches and protected modes."""
import re
import struct

from lupa.lua51 import LuaRuntime

import battle_gear12 as gear
import economy20 as econ
import gfx


def _read(blob):
    lua = LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
    lua.execute("os,io,package,debug,require,python,loadfile,dofile=nil,nil,nil,nil,nil,nil,nil,nil")
    lua.execute(blob)
    return lua


def _commands(data):
    from qa_native import seq
    # The per-level multipliers stay in the retail game. Check both rates,
    # even if an extra controller disappears from the campaign table.
    names = ("Standard","Hard","Advanced")
    path = "attrib/tuning/ai_player.rgd"
    assert not (data/path).exists()
    table = gear._table(gear._read(gfx.a.read(path)))
    for keys in ((0x74CFF7F8,0xF8228361,0x35A39F7A),(0x333263DB,0x2A56FDD3,0x7E009E1A)):
        rates = [struct.unpack_from("<f",table[key][1])[0] for key in keys]
        assert [round(x,3) for x in rates]==[.8,.9,1.] and max(rates)<=1.
    reduced = 0
    for level,path in enumerate(econ.SETTINGS):
        original = gfx.a.read(path.as_posix())
        staged = (data/path).read_bytes()
        prefix=original.split(b"DifficultySettings =")[0]
        if (data.parent.parent/"k5-build.txt").read_bytes().strip() in (b"0.20.4 preview",b"0.20.5 preview",b"0.21.0 preview",b"0.21.2 preview",b"0.21.3 preview"):
            prefix=econ.operations20.strategy(prefix)
        assert staged.split(b"DifficultySettings =")[0]==prefix
        live = _read(staged).globals()
        # The strategic AI and the battle AI have distinct budgets.
        assert [(p.RequisitionCap, p.AttackProbability) for p in seq(live.Phases)] == [
            (1000,.25), (1000,.5), (1000,.75)]
        before = seq(_read(original).globals().DifficultySettings)
        after = seq(live.DifficultySettings)
        assert len(before)==len(after)==10
        for strength,(old,new) in enumerate(zip(before,after,strict=True),1):
            assert old.MilitaryStrength==new.MilitaryStrength==strength
            assert old.AIRank==new.AIRank==strength-1
            defenders = seq(old.AIOpponents)
            reduced += len(defenders)-1
            actor, = seq(new.AIOpponents)
            expected = ("Standard" if level==0 or level==1 and strength<9 or strength==1
                        else "Advanced" if level==2 and strength>=9 else "Hard")
            assert actor.Difficulty==expected and actor.Difficulty in names
            assert actor.Difficulty in [d.Difficulty for d in defenders]
    assert reduced==17
    for name in ("hive","pool","spores","ruins","wastes"):
        area = _read((data/f"scenarios/sp/k5_{name}.ter").read_bytes()).globals()
        assert area.StartingResourceBonus==0


def _supply(data):
    cases = 0
    for key,slots,req,bonus in (("imperial_guard",5,1500,0),("eldar",1,1500,0),
                                ("tau",2,2000,0),("dark_eldar",3,500,30000),
                                ("sisters",0,0,300000000000)):
        raw = (data/f"scenarios/sp/stronghold_{key}.scar").read_bytes()
        # Read the inserted block through its inner conditional end.
        clauses = re.findall(rb"(?ms)^[ \t]*do\r?\n([ \t]*local k5SoloSupply = .+?^[ \t]*end\r?\n)[ \t]*end\r?\n",raw)
        assert len(clauses)==raw.count(b"local k5SoloSupply = ")==(2 if key=="dark_eldar" else 1)
        # No matching grant should survive outside the guarded blocks.
        rest = raw
        for clause in clauses:
            rest = rest.replace(clause, b"", 1)
        assert not econ._TX.search(rest), key
        vm = _read(b"""
            g_Player1,g_Player2,g_Player3,g_Player4,g_Player5,g_Player7=1,2,3,4,5,7
            RT_Faith,RT_Souls=3,4
            function MetaMap_GetAttackerRaceName() return attack end
            function MetaMap_GetPlayerRaceName() return race end
            function Player_GetRaceName(p) assert(p==1) return owner end
            function Cpu_IsCpuPlayer(p) assert(p==1) return cpu end
            function MetaMap_IsCoop() return coop end
            function Player_SetAllResources(p,r,e,f)
                assert(p>1 and not seen[p] and f==0)
                seen[p]=true
                if solo and p>2 then assert(r==0 and e==0) end
                count=count+1 total=total+r power=power+e
            end
            function Player_AddResource(p,k,n)
                assert(p>1 and (k==3 or k==4))
                special=special+n
            end
        """)
        g = vm.globals()
        for field in ("Requisition","Power"):
            for side in ("AI","Player"):
                var = "g_amount"+field+"ToGive"+side
                if slots:
                    value, = re.findall(rb"(?m)^\s*"+var.encode()+rb"\s*=\s*(\d+)", raw)
                    g[var] = int(value)
        script = vm.compile(b"\n".join(clauses))
        swarm, other = "tyranids_race","guard_race"
        for mode in ("solo","coop","other","cpu","defence","wrong_owner","unknown"):
            g.race = other if mode=="other" else swarm
            g.owner = other if mode=="wrong_owner" else g.race
            g.attack = other if mode=="defence" else g.race
            g.cpu, g.coop, g.solo = mode=="cpu",mode=="coop",mode=="solo"
            if mode=="unknown":
                g.MetaMap_IsCoop=None
            vm.execute("seen={} count,total,power,special=0,0,0,0")
            script()
            assert g.count==slots
            if mode=="solo":
                assert (g.total,g.power,g.special)==(req,500 if slots else 0,0),key
            else:
                assert g.total==slots*(15000 if key=="dark_eldar" else 10000)
                assert g.power==slots*(10000 if key=="dark_eldar" else 5000)
                assert g.special==bonus
            cases+=1
    return cases


def _reject_changes():
    guard = gfx.a.read("scenarios/sp/stronghold_imperial_guard.scar")
    grants = list(econ._TX.finditer(guard))
    assert len(grants) == 5
    start, stop = grants[0].span()
    for script in (guard[:start] + guard[stop:],
                   guard.replace(grants[0][4], b"50000, 50000, 0", 1),
                   guard[:stop] + b"Rule_AnotherObjective()\n" + guard[stop:],
                   econ.fortress(guard, "imperial_guard")):
        try:
            econ.fortress(script, "imperial_guard")
        except ValueError:
            continue
        raise AssertionError("Unexpected defender supply accepted")
    for path in econ.SETTINGS:
        try:
            econ.single_command(econ.single_command(gfx.a.read(path.as_posix())))
        except ValueError:
            continue
        raise AssertionError("Second campaign patch should fail")


def check(data):
    _reject_changes()
    _commands(data)
    assert _supply(data)==35
    print("ECONOMY PASS | 30 single controllers, 17 duplicate slots removed, 5 provinces, 35 fortress cases, 7 rejected changes")
