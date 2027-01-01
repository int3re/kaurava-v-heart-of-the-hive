"""Read back the Warren order, two gated technologies, unit and weapons."""
import itertools
from pathlib import Path
import struct
import numpy as np

import battle_gear12 as rgd
import locale7
import pose15
import remesh15 as whm
import titanunit19 as titan
from qa_strike184 import _records,_markers,_matrices,_Reader
from titanunit19 import FIELD,_sub
from world3d import string


def _layout(table):
    offset = 0
    for kind,raw in table.values():
        if kind in (0,1,100):
            assert offset%4==0
        if kind==4:
            assert offset%2==0 and raw.endswith(b"\0\0")
        if kind==3:
            assert b"\0" in raw
        if kind==100:
            _layout(rgd._table(raw))
        offset += len(raw)


def _read(path):
    body = rgd._read(path.read_bytes())
    table = rgd._table(body)
    assert rgd._pack(table)==body
    _layout(table)
    return table


def _value(table,key):
    kind,raw = table[rgd.TYPE if key=="ref" else FIELD[key]]
    if kind==3:
        return rgd._string((kind,raw))
    if kind==4:
        return raw.decode("utf-16le").strip("\0")
    if kind==2:
        assert raw[0] in (0,1)
        return bool(raw[0])
    assert kind==0,key
    return struct.unpack_from("<f",raw)[0]


def _expect(table,**expected):
    for k,target in expected.items():
        actual = _value(table,k)
        if type(target) in (float,int):
            assert abs(actual-target)<1.e-5,(k,actual,target)
        else:
            assert actual==target,(k,actual,target)


def _priority(table):
    expected = ("vehicle_high","vehicle_med","vehicle_low","building_high",
                "building_med","building_low","monster_high","monster_med")
    for i,kind in enumerate(expected,1):
        _expect(_sub(table,"attack_priorities",f"priority_{i:02}"),ref="type_armour\\tp_"+kind+".lua")


def _gates(data,unit,squad):
    building = _read(data/titan.WARREN)
    menu = _sub(building,"spawner_ext","squad_table")
    _expect(menu,squad_01=r"sbps\races\tyranids\tyranids_squad_trygon.lua",squad_02=titan.BUTTON)
    assert rgd._pack(menu).count(titan.BUTTON.encode())==1
    _expect(_sub(building,"ui_ext","ui_info","help_text_list"),
            text_01="$18425392",text_02="$18425393",text_03="$18425037",
            text_04="$18425395",text_05="$18148213",text_06="$18148214")
    _expect(_sub(unit,"ui_ext"),ui_index_hint=2.)
    _expect(_sub(_read(data/titan.TROOPS/"tyranids_trygon.rgd"),"ui_ext"),ui_index_hint=1.)
    # The same split as in the Warrior Hive. No trip through the reserve.
    hold = _sub(building,"squad_hold_ext")
    _expect(hold,holds_produced_squads=True)
    _expect(_sub(hold,"acceptable_type_01"),ref=r"type_transportable\transport_terminator.lua")
    transport = _sub(squad,"squad_transportable_ext")
    _expect(transport,activate_transport_ability=False)
    _expect(_sub(transport,"transport_type"),ref=r"type_transportable\transport_greater_daemons.lua")
    req = _sub(squad,"squad_requirement_ext","requirements")
    _expect(_sub(req,"required_10"),ref=r"requirements\required_structure.lua",
            structure_name=r"ebps\races\tyranids\structures\tyranids_relic_hive.lua",is_display_requirement=True)
    meta = _sub(req,"required_11")
    _expect(meta,ref=r"requirements\required_human_player_metamap_game.lua",
            is_human_player_in_a_metamap_game=True,is_display_requirement=False)
    _expect(_sub(req,"required_2"),ref=r"requirements\required_squad_cap.lua",
            max_squad_cap=1.,is_display_requirement=False)
    flags = []
    for slot,name,invert in (("required_1","zz_k5_titan_access",False),("required_3","zz_k5_titan_spent",True)):
        gate = _sub(req,slot)
        _expect(gate,ref=r"requirements\required_research.lua",research_name="research\\"+name+".lua",
                hide_the_button_when_failed=True,research_must_not_be_complete=invert,is_display_requirement=False)
        flags.append(_value(gate,"research_must_not_be_complete"))
        tech = _read(data/"attrib/research"/(name+".rgd"))
        assert not list(rgd._modifier_rows(rgd._table(tech[rgd.MODIFIERS][1])))
    cost = _sub(unit,"cost_ext","time_cost")
    caps = _sub(squad,"squad_cap_ext")
    _expect(cost,time_seconds=100.)
    _expect(_sub(cost,"cost"),requisition=950.,power=0.)
    _expect(caps,support_cap_usage=5.,squad_cap_usage=0.)
    # Evaluate the static gates at either side of every threshold. The
    # engine remains the authority on when a queued order counts as a unit.
    accepted = []
    for state in itertools.product((False,True),repeat=6):
        human,access,spent,occupied,paid,room = state
        if (human==_value(meta,"is_human_player_in_a_metamap_game") and
                access!=flags[0] and spent!=flags[1] and
                int(occupied)<_value(_sub(req,"required_2"),"max_squad_cap") and
                949+paid>=_value(_sub(cost,"cost"),"requisition") and
                4+room>=_value(caps,"support_cap_usage")):
            accepted.append(state)
    assert accepted==[(True,True,False,False,True,True)]


def _weapon(table,melee):
    _expect(table,melee_weapon=melee,accuracy=.85)
    _expect(_sub(table,"area_effect","area_effect_information"),radius=0.)
    damage = _sub(table,"area_effect","weapon_damage","armour_damage")
    ap = {}
    for tag,raw in _sub(damage,"armour_piercing_types").values():
        if tag!=100:
            continue
        row = rgd._table(raw)
        name = _value(_sub(row,"armour_type"),"ref").removeprefix("type_armour\\tp_").removesuffix(".lua")
        assert name not in ap
        ap[name] = _value(row,"armour_piercing_value")
    assert len(ap)==15
    if melee:
        _expect(table,reload_time=61/30)
        _expect(damage,min_damage=210.,max_damage=310.)
        assert ap["infantry_med"]>ap["vehicle_high"] and ap==titan.MELEE
        return
    _expect(table,min_range=8.5,max_range=49.,can_attack_air_units=False,
            reload_time=151/30,obey_terrain_line_of_sight=True)
    _expect(damage,min_damage=450.,max_damage=550.,min_damage_value=15.)
    _priority(table)
    assert ap==titan.RANGED
    # Twin stationary shots against armour 100, ignoring movement,
    # terrain, firing arcs, overkill, target changes and other effects.
    mean = (_value(damage,"min_damage")+_value(damage,"max_damage"))/2
    pair = 2*mean*_value(table,"accuracy")/_value(table,"reload_time")
    assert 147<pair*ap["vehicle_high"]/100<150
    assert 96<pair*ap["building_high"]/100<100
    assert pair*ap["infantry_low"]/100<9 and ap["air_med"]==0


def _guns(data,unit):
    model_path = data/"art/ebps"/titan.MODEL
    model = whm.read(model_path.with_suffix(".whm").read_bytes())
    whe = model_path.with_suffix(".whe").read_bytes()
    markers = _markers(model._source)
    events = _records(whe,"DATAEVNT")
    stream = _Reader(_records(whe,"DATAMTON")["fire1"])
    assert [stream.text() for _ in range(stream.count())]==["fire1"]
    assert stream.take("IB")== (0,1)
    cues = [(stream.text(),stream.take("f")[0]) for _ in range(stream.count())]
    duration = pose15._tracks(model,"fire1")[2]
    assert abs(duration-151/30)<.00001
    found = {}
    for slot,(tag,raw) in _sub(unit,"combat_ext","hardpoints").items():
        if tag!=100:
            continue
        hardpoint = rgd._table(raw)
        for key,(kind,b) in _sub(hardpoint,"weapon_table").items():
            if kind!=100:
                continue
            row = rgd._table(b)
            path = _value(row,"weapon")
            if not path:
                continue
            name = _value(row,"name_for_this_weapon_choice")
            assert key==FIELD["weapon_01"] and name not in found
            assert path=="weapon\\"+name+".lua"
            found[name] = slot
            weapon = _read(data/titan.WEAPONS/(name+".rgd"))
            _weapon(weapon,name==titan.CLAWS)
            if name==titan.CLAWS:
                continue
            right = name==titan.RIGHT
            event = "fire_canon_r" if right else "fire_canon"
            marker = "marker_canon_r" if right else "marker_canon"
            assert string(marker) in events[event]
            delay = _value(weapon,"shot_delay_time")
            assert abs(delay-(.18 if right else 0.))<1.e-6
            assert len([1 for n,t in cues if n==event and abs(t-delay)<1.e-6])==1
            bone,offset = markers[marker]
            j = next(i for i,boneinfo in enumerate(model.bones) if boneinfo.name==bone)
            frame = _matrices(model,"fire1",[delay/duration])[0,j]@offset
            xyz = [_value(_sub(row,"muzzle"),axis) for axis in ("x","y","z")]
            assert (xyz[0]>0)==right and np.linalg.norm(xyz-frame[:3,3])<.08
            if not right:
                _expect(hardpoint,shoot_motion_variable_name="Weapon_Range_Firing_Main",use_for_facing=True)
    assert found=={titan.LEFT:FIELD["hardpoint_01"],titan.RIGHT:FIELD["hardpoint_02"],
                   titan.CLAWS:FIELD["hardpoint_04"]}


def check(data):
    if not __debug__:
        raise RuntimeError("Enable assertions for release QA")
    data = Path(data)
    unit,squad = (_read(data/path) for path in (titan.EBP,titan.SBP))
    _expect(_sub(unit,"entity_blueprint_ext"),animator=titan.MODEL)
    _expect(_sub(unit,"health_ext"),hitpoints=10400.,regeneration_rate=2.,armour=100.,
            invulnerable=False,get_back_up_chance=0.,can_be_repaired=False)
    _expect(_sub(unit,"type_ext"),single_player_only=True)
    _expect(_sub(unit,"type_ext","type_armour"),ref=r"type_armour\tp_monster_high.lua")
    _expect(_sub(unit,"moving_ext"),speed_max=12.,rotation_rate=46.,turning_behavior_template="walker")
    _expect(_sub(unit,"sight_ext"),sight_radius=35.)
    _expect(_sub(squad,"squad_loadout_ext"),unit_min=1.,unit_max=1.)
    _expect(_sub(squad,"squad_loadout_ext","trooper_base"),
            type=r"ebps\races\tyranids\troops\zz_k5_hierophant.lua")
    stance = _sub(squad,"squad_combat_stance_ext")
    _expect(stance,ranged_attackrange=49.)
    _priority(stance)
    for key in ("squad_reinforce_ext","squad_modifier_apply_ext","squad_morale_ext"):
        assert FIELD[key] not in squad
    for key in ("synckill_ext","syncdeath_ext","infiltration_ext"):
        assert FIELD[key] not in unit
    paths = {titan.SBP,titan.EBP,*(titan.WEAPONS/(name+".rgd") for name in (titan.LEFT,titan.RIGHT,titan.CLAWS))}
    assert {f.relative_to(data) for f in (data/"attrib").rglob("zz_k5_hierophant*.rgd")}==paths
    import balance185 as tuning, difficulty188 as difficulty
    for f in (data/"attrib").rglob("*.rgd"):
        b = f.read_bytes().lower()
        if f.relative_to(data) in paths:
            assert not any(n in b for n in (b"biovore",b"spores_toxin",b"spores_bioacid",b"melee_termagant")),f
        elif f.relative_to(data)==tuning.TUNING:
            # Only the two entity-specific health adjustments are permitted.
            rows = difficulty.read_health(difficulty.levels(f.read_bytes()))
            fair = (data.parents[1]/"k5-build.txt").read_text("ascii").strip() in ("0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")
            assert [r.get(titan.ENTITY, 1) for r in rows] == ([.5,.5,1] if fair else [.8,.9,1])
            assert b.count(b"zz_k5_hierophant")==2
        elif f.relative_to(data)!=titan.WARREN:
            assert b"zz_k5_hierophant" not in b,f
    for info in (_sub(unit,"ui_ext","ui_info"),_sub(squad,"squad_ui_ext","ui_info")):
        _expect(info,icon_name=titan.ICON,screen_name_id="$18148200")
        _expect(_sub(info,"help_text_list"),text_06="$18148212")
    for lang in ("Russian","English"):
        strings = locale7.original(data.parent/"Locale"/lang/"K5.ucs")
        assert all(strings[k]==v for k,v in titan.strings(lang).items())
        warren = strings[18425390]
        if lang=="Russian":
            warren = warren.replace("Логово ","Логову ")
        assert warren in strings[18148212]
    for folder,suffix in itertools.product(("ingame","ingame_disabled"),("","__multi")):
        raw = (data/"art/ui"/folder/(titan.ICON+suffix+".tga")).read_bytes()
        assert raw[2]==2 and struct.unpack_from("<HHB",raw,12)==(128,128,32)
    _gates(data,unit,squad)
    _guns(data,unit)
    print("HIEROPHANT PASS - 5 RGD, Warren slot 2, 64 gate cases, two timed guns and melee")


if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data",type=Path)
    check(parser.parse_args().data)
