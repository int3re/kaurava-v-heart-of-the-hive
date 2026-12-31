"""Two consecutive battles, linked only by the same mock campaign profile."""
import os
from collections import deque
from itertools import combinations
from pathlib import Path

import operations20
import qa_tactics19
import qa_base17 as base
import qa_outposts19
import qa_operations20 as ops
import qa_shared17 as common
import shared17
import withdrawal20


HQ = {
    "guard_race": "guard_hq", "ork_race": "ork_hq", "sisters_race": "sisters_hq",
    "space_marine_race": "space_marine_hq", "chaos_marine_race": "chaos_hq",
    "tau_race": "tau_hq", "eldar_race": "eldar_hq", "necron_race": "monolith",
    "dark_eldar_race": "dark_eldar_hq",
}
CASES = ("empty leader hero hit broken protected attached busy dead noRoute failedWin loss "
         "duplicate stale corrupt invalid changedOwner coop visible near danger cap reenabled "
         "noPost cut writeFail spawnFail partial preloaded wrongRace cappedHP").split()


def selection(scripts, roads, capitals, ordinary):
    """Compare direct exits against independent distances from the capital."""
    vm=ops.vm()
    for chunk in scripts:
        vm.execute(chunk)
    choose=vm.execute("""
        local owners, power
        function MetaMap_GetTerritoryOwnerRaceIndex(i) return owners[i] and 4 or 5 end
        function MetaMap_GetTerritoryMilitaryStrength(i) return power[i] end
        return function(site,race,held,rank)
            owners,power=held,rank
            return K5Ret20_Destination({site=site,foe=race,defence=4})
        end
    """)
    total=0
    for race in HQ:
        capital=capitals[race]
        for src in sorted(ordinary):
            exits=sorted(ordinary.intersection(roads[src]))
            for count in range(len(exits)+1):
                for allowed in combinations(exits,count):
                    held=(set(roads)-set(exits)-{src,31}) | set(allowed)
                    distances={capital:0}
                    queue=deque([capital])
                    while queue:
                        at=queue.popleft()
                        for target in roads[at]:
                            if target in held and target not in distances:
                                distances[target]=distances[at]+1
                                queue.append(target)
                    for ranks in (dict.fromkeys(exits,5),dict(zip(exits,range(len(exits),0,-1)))):
                        def priority(i):
                            return i not in distances,ranks[i],distances.get(i,0),i
                        expected=min(allowed,key=priority,default=None)
                        # The conquered province is still friendly during the last HQ check.
                        owners=vm.table_from(dict.fromkeys(held|{src},True))
                        actual=choose(src,race,owners,vm.table_from(ranks))
                        assert actual==expected,(race,src,allowed,ranks,expected,actual)
                        total+=1
    print("EXITS 20 PASS -",total,"ownership, tie-break and supply cases")


def check(data, scar):
    import qa_native as q
    assert __debug__ and set(HQ)==set(ops.EXPECTED)
    assert scar.count(withdrawal20.script().strip())==1
    assert scar.count("pcall(K5Ret20_Save,change)")==1
    assert scar.count("pcall(K5Ret20_Update,s,cpu,home,alert)")==1
    for lang in ("Russian","English"):
        ucs=(data.parent/"Locale"/lang/"K5.ucs").read_text("utf-16").splitlines()
        for key,line in withdrawal20.strings(lang).items():
            assert ucs.count(f"{key}\t{line}")==1,(lang,key)
    root=Path(os.environ["GAME"])
    dxp3=base.SGA(root/"DXP3/DXP3Data.sga")
    w40k=base.SGA(root/"W40k/W40kData.sga")
    player=w40k.read("scar/player.scar").decode("latin1").replace("\r","")
    util=dxp3.read("scar/scarutil.scar").decode("latin1").replace("\r","")
    sp=data/"scenarios/sp"
    keys=q.seq(q.lua(sp/"kaurava.map").Territories)
    fixture="\n".join(Path(__file__).with_name(name).read_text("ascii")
                      for name in ("test_base17.lua","test_withdrawal20.lua"))
    scripts=[common._FIXTURE,base.flags(sp,keys),common._function(player,"Player_IsAllied"),
             common._function(player,"Player_HasBuildingsExcept"),
             common._function(util,"Util_CheckOneTeamLeft"),fixture,scar]
    tests=[("normal",race) for race in HQ]+[(case,"guard_race") for case in CASES]
    fixtures=dict(qa_outposts19.fixtures(sp,keys))
    ordinary=qa_tactics19.ORDINARY
    roads,capitals=operations20.graph(sp,keys)
    selection(scripts,roads,capitals,ordinary)
    edges=[(a,b) for a in sorted(ordinary) for b in roads[a] if b in ordinary]
    assert set(fixtures)==ordinary-set(range(32,36))
    assert {a for a,b in edges}=={b for a,b in edges}==ordinary
    total=0
    mods=Path(os.environ["K5_MODS_ROOT"])
    for name,source in (("Tyranids",shared17._source(mods)),("DXP3",dxp3.read(shared17.REL.as_posix()))):
        rule=shared17.patch(source)
        def fresh():
            state=ops.vm()
            for chunk in scripts:
                state.execute(chunk)
            state.execute(rule)
            return state
        for case,race in tests:
            state=fresh()
            try:
                state.globals().testWithdrawal20(case,race,HQ[race])
            except Exception as exc:
                raise AssertionError((name,case,race,str(exc))) from exc
            total+=1
        # Recreate the second world from its own map. Only three strings
        # leave the source VM, exactly as with a saved campaign profile.
        for a,b in edges:
            saved={}
            for site in (a,b):
                state=fresh()
                layout=state.execute(fixtures[site]) if site in fixtures else None
                route=state.table(src=a,dst=b,map=layout,**saved)
                try:
                    result=state.globals().testWithdrawal20("normal","guard_race",HQ["guard_race"],route)
                except Exception as exc:
                    raise AssertionError((name,a,b,site,str(exc))) from exc
                if site==a:
                    saved=dict(result.items())
                    assert set(saved)=={"profile","bank","value"} and all(isinstance(s,str) for s in saved.values())
    print("ROADS 20 PASS -",len(edges),"directed links, two independent VMs per link, both rules")
    print("WITHDRAWAL 20 PASS -",total,"two-battle and refusal scenarios, 9 factions, 2 victory rules")
