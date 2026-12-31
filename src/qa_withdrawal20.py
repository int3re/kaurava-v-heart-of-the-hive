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
         "noPost cut writeFail spawnFail partial preloaded wrongRace cappedHP "
         "instant captured intercepted blocked late repaired blind legacy hurt lostVehicle supportFull "
         "gunFail cutTrip noTruck").split()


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


def roster_check(scar):
    import gfx
    import battle_gear12 as gear
    import struct
    import re
    state=ops.vm()
    state.execute(withdrawal20.script())
    db=gfx.a
    units={Path(p).stem:p for p in db.files if p.startswith("attrib/sbps/races/") and p.endswith(".rgd")}
    gear_count=0
    for race in HQ:
        base=state.globals().K5Ret20_Kit(race,1).bp
        carrier=state.globals().K5Command21_Policy(race)[1]
        assert units[carrier].split("/")[3]==units[base].split("/")[3],race
        for slot in (1,2):
            kit=state.globals().K5Ret20_Kit(race,slot)
            assert units[kit.bp].split("/")[3]==units[base].split("/")[3]
            raw=db.read(units[kit.bp])
            caps=gear._table(gear._table(gear._read(raw))[0x0F0E2BE3][1])
            actual=[struct.unpack_from("<f",caps[key][1])[0] for key in (0x4FA5F61A,0x0688D643)]
            assert actual==([kit.cap,0] if slot==1 else [0,kit.cap]),(race,kit.bp,actual)
            names=re.findall(rb"ebps\\[a-zA-Z0-9_\\]+",raw)
            troops=["attrib/"+p.decode().replace("\\","/").lower()+".rgd" for p in names]
            for weapon in kit.guns.values():
                assert any(p in db.files and b"weapon\\"+weapon.encode()+b".lua\x00" in db.read(p) for p in troops),weapon
                gear_count+=1
    assert "Player_AddResource(" not in scar and "Player_SetResource(" not in scar
    print("COLUMNS 21 PASS - 9 carriers, 18 squad caps and",gear_count,"weapon bindings")


def memory(scar):
    state=ops.vm()
    state.execute(ops._fixture())
    state.execute(scar)
    state.execute("""
        function TestIntel21(foe,kind,index,weak)
            local policy=K5Command21_Policy(foe)
            local s={observed={[kind]=weak and 2 or 3},plan={counter=policy[3],screen=policy[2]}}
            local d=K5Field20_Doctrine(foe)
            local previous=d.focus
            s.intel=K5Command21_Intel(s)
            K5Command21_Adjust(s,d)
            assert(s.intel==(weak and 0 or index))
            assert(d.focus==(weak and previous or kind))
            if not weak then
                if index==3 then assert(d.lead[1]==policy[3])
                elseif index==2 then assert(d.follow[1]=="fast")
                else assert(d.follow[1]==policy[2]) end
            end
        end
    """)
    for race in HQ:
        for index,kind in enumerate(("brood","synapse","heavy"),1):
            for weak in (False,True):
                state.globals().TestIntel21(race,kind,index,weak)
    print("REPORTS 21 PASS - 54 doctrine checks with strong and insufficient sightings")


def frontiers(scar,roads,capitals,ordinary,areas):
    """Check both sides of each army's threshold on the compiled campaign graph."""
    threshold={"guard_race":3,"sisters_race":3,"ork_race":1,"dark_eldar_race":1,
               "necron_race":4,"tau_race":4,"chaos_marine_race":2,
               "space_marine_race":2,"eldar_race":2}
    assert set(threshold)==set(HQ)
    state=ops.vm()
    state.execute(ops._fixture())
    state.execute(scar)
    plan=state.execute("""
        local owners, power
        function MetaMap_GetDefenderRaceIndex() return 4 end
        function MetaMap_GetTerritoryOwnerRaceIndex(i) return owners[i] and 4 or 5 end
        function MetaMap_GetTerritoryMilitaryStrength(i) return type(power)=="table" and power[i] or power end
        return function(site,race,held,rank)
            owners,power=held,rank
            local s={site=site,foe=race,defence=4,depth=K5Field20_Supply(site,race)}
            K5Command21_Plan(s,s)
            if type(rank)=="table" then
                local d=K5Field20_Doctrine(race)
                K5Command21_Adjust(s,d)
                return s.depth,s.plan.fronts,d.delay,K5Ret20_Destination(s)
            end
            return s.plan
        end
    """)
    total=0
    for race,limit in threshold.items():
        seen=set()
        for site in sorted(ordinary):
            near=roads[site]
            home=capitals["tyranids_race"]
            # The attacking player's stronghold cannot change owner here.
            options=[x for x in near if x!=home]
            for n in range(len(options)+1):
                for lost in combinations(options,n):
                    held=set(roads)-set(lost)-{home}
                    reachable={site}
                    queue=deque([site])
                    while queue:
                        for target in roads[queue.popleft()]:
                            if target in held and target not in reachable:
                                reachable.add(target)
                                queue.append(target)
                    isolated=capitals[race] not in reachable
                    perimeter=capitals[race] in near and capitals[race] in held
                    exposed=len(set(near)-held)
                    owners=state.table_from(dict.fromkeys(held,True))
                    for power in (limit,limit+1):
                        decision=plan(site,race,owners,power)
                        expected=isolated or (power<=limit and (exposed>=2 or perimeter))
                        assert decision.fronts==exposed and decision.perimeter==perimeter
                        assert decision.hold==expected,(race,site,power,lost,expected)
                        seen.add((isolated,expected))
                        total+=1
        assert seen=={(True,True),(False,True),(False,False)},race
    print("FRONTS 21 PASS -",total,"garrison threshold and ownership combinations")

    # Changing the first conquest can isolate three provinces, or expose
    # a second front without breaking their connection to the capital.
    strengths=state.table_from({i:a.StartingMilitaryStrength for i,a in enumerate(areas)})
    def opening(site,*lost,owner="OwnerPrimary"):
        held={i:True for i,a in enumerate(areas) if a[owner]=="guard_race" and i not in lost}
        assert site in held
        return plan(site,"guard_race",state.table_from(held),strengths)
    assert opening(34)==(2,1,20,32)
    assert opening(32)==opening(33)==(3,1,20,35)
    assert opening(34,32)==(2,2,44,33)
    assert opening(32,34)==opening(33,34)==(-1,2,44,35)
    assert opening(35,34)==(-1,2,44,32)
    assert opening(35,34,32,33)==(-1,4,44,None)
    assert opening(34,owner="OwnerSecondary")==(-1,2,44,32)
    print("KAURAVA V PASS - opening, three cut-off garrisons, second front and last stand")


def commanders(scar):
    # Exercise complete interval callbacks on the same nine armies with the
    # campaign snapshot available, independently of the fallback tests.
    fixture=ops._fixture()
    total=0
    for race,hq in HQ.items():
        style,earliest=ops.EXPECTED[race]
        for site in sorted(qa_tactics19.ORDINARY):
            for level,case in enumerate(("standard","hard","wave"),1):
                for isolated in (False,True):
                    vm=ops.vm()
                    vm.execute(fixture)
                    vm.execute(scar)
                    g=vm.globals()
                    assert g.testField20(case,site,race,hq,style,isolated,True)
                    s=g.K5Field20
                    assert s.level==level and not s.commandFault and not s.retFault and not s.done
                    assert s.plan and bool(s.plan.hold)==isolated
                    assert s.launched==earliest+72*isolated,(race,level,isolated,s.launched)
                    total+=1
    print("COMMAND 21 PASS -",total,"complete orders with ordinary campaign context")


def check(data, scar):
    roster_check(withdrawal20.script())
    commanders(scar)
    memory(scar)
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
    tests=[(kind,race) for race in HQ for kind in ("normal","convoy","ambush","motor","vehicleOnly","lostPost")]+[(case,"guard_race") for case in CASES]
    fixtures=dict(qa_outposts19.fixtures(sp,keys))
    ordinary=qa_tactics19.ORDINARY
    roads,capitals=operations20.graph(sp,keys)
    frontiers(scar,roads,capitals,ordinary,[q.lua(sp/(key.lower()+".ter")) for key in keys])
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
                    result=state.globals().testWithdrawal20("motor","guard_race",HQ["guard_race"],route)
                except Exception as exc:
                    raise AssertionError((name,a,b,site,str(exc))) from exc
                if site==a:
                    saved=dict(result.items())
                    assert set(saved)=={"profile","bank","value"} and all(isinstance(s,str) for s in saved.values())
    print("ROADS 20 PASS -",len(edges),"directed links, two independent VMs per link, both rules")
    print("WITHDRAWAL 20 PASS -",total,"two-battle and refusal scenarios, 9 factions, 2 victory rules")
