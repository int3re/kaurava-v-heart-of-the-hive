"""Five local Hierophant blueprints, ordered from the Trygon Warren.

The campaign's SCAR grants access and records the one-use reward. The
engine controls the cost, queue, support cap, cancellation and deployment.
"""
from contextlib import contextmanager
from pathlib import Path
import struct
import battle_gear12 as rgd

BASE = 18148200
ENTITY = "zz_k5_hierophant"
SQUAD = ENTITY+"_squad"
LEFT,RIGHT,CLAWS = (ENTITY+s for s in ("_gun_l","_gun_r","_talons"))
MODEL = "races/tyranids/troops/k5hierophant"
ICON = "tyranids_icons/k5_hierophant"
TROOPS = Path("attrib/ebps/races/tyranids/troops")
SQUADS = Path("attrib/sbps/races/tyranids")
WEAPONS = Path("attrib/weapon")
EBP = TROOPS/(ENTITY+".rgd")
SBP = SQUADS/(SQUAD+".rgd")
WARREN = TROOPS.parent/"structures/tyranids_relic_hive.rgd"
BUTTON = "sbps\\races\\tyranids\\"+SQUAD+".lua"
ACCESS,SPENT = (r"research\zz_k5_titan_"+s+".lua" for s in ("access","spent"))
BIO = TROOPS/"tyranids_biovores.rgd"
BROOD = SQUADS/"tyranids_squad_biovores.rgd"
VENOM = WEAPONS/"tyranids_venom_canon_carnifex.rgd"
TALON = WEAPONS/"tyranids_sct_talons_high_hivetyrant.rgd"
RANGE,NEAR = 49.,8.5
PRIORITIES = ("vehicle_high","vehicle_med","vehicle_low","building_high",
              "building_med","building_low","monster_high","monster_med")
# Relative armour piercing. A stationary pair deals ~149 nominal DPS to
# a heavy vehicle. A flanking infantry screen is a much worse target.
RANGED = {
    "vehicle_high":88., "vehicle_med":91., "vehicle_low":90.,
    "building_high":58., "building_med":63., "building_low":66.,
    "monster_high":46., "monster_med":35., "commander":15.,
    "infantry_low":5., "infantry_med":6., "infantry_high":8.,
    "infantry_heavy_med":11., "infantry_heavy_high":14., "air_med":0.,
}
MELEE = {
    "vehicle_high":42., "vehicle_med":44., "vehicle_low":50.,
    "building_high":34., "building_med":38., "building_low":40.,
    "monster_high":40., "monster_med":42., "commander":26.,
    "infantry_low":58., "infantry_med":60., "infantry_high":59.,
    "infantry_heavy_med":52., "infantry_heavy_high":46., "armour":0.,
}

# Relic field IDs verified on the staging templates. See docs/TITANUNIT19.md.
FIELD = {
    "spawner_ext":0x0CC3C867, "squad_table":0x0BC7DE3C, "squad_01":0x998413EA, "squad_02":0xF4BEB137,
    "squad_hold_ext":0xAD8C244B, "holds_produced_squads":0x600E1806, "acceptable_type_01":0x801A211B,
    "ui_index_hint":0x13CB3140, "transport_type":0x00D59C1E, "activate_transport_ability":0x98FB5AC1,
    "requirements":0xE925FAF8, "required_1":0xEC225C7D, "required_2":0x2668C126,
    "required_3":0x781F4E8B, "required_10":0x87365E31, "required_11":0x3546A2AD,
    "max_squad_cap":0x6D9C62C4, "research_name":0x3580CCC4, "structure_name":0x77F45B50,
    "research_must_not_be_complete":0x064F6A16, "hide_the_button_when_failed":0x1FE65FA9,
    "is_display_requirement":0x97956297, "is_human_player_in_a_metamap_game":0x93D89AF4,
    "modifier_ext":0x0B860CA4, "synckill_ext":0x1D225EF8, "syncdeath_ext":0x63CF84F6,
    "infiltration_ext":0x339FBF39, "type_ext":0x105C0436, "can_be_possessed_by_enemy":0x865274F1,
    "summon_teleport_destination":0x850503E5, "single_player_only":0xE3352D9E,
    "type_armour":0x8955BEB5, "type_surface":0xF49011DA, "entity_blueprint_ext":0x794AAAA1,
    "animator":0x92B8C01E, "moving_ext":0x4B94C56B, "speed_max":0xFF8E60C4,
    "acceleration_time":0x4E912AB3, "deceleration_time":0x89F3213C, "rotation_rate":0xEC457BEB,
    "turning_behavior_template":0xC8DE4A1E, "corner_anticipation_time":0xF9046C1C,
    "health_ext":0x90255BA9, "hitpoints":0xF0A351FD, "armour":0x6273B874,
    "armour_minimum":0x844F3E07, "regeneration_rate":0x36C43493, "invulnerable":0xE3C8F5F1,
    "keep_persistent_body":0x822A0C4A, "can_be_repaired":0x2E5A28D5,
    "stay_in_pathfinding_after_dead_time":0xB499C76E, "get_back_up_chance":0xC58391C3,
    "damage_dealt_regeneration_factor":0x97670F57, "sight_ext":0x929B4F90,
    "sight_radius":0xE30EECFD, "special_attack_physics_ext":0x9500E64D, "mass":0xC4482489,
    "ui_ext":0xA279183E, "ui_info":0x092474F8, "icon_name":0x931D540E, "screen_name_id":0xF3E31B6E,
    "help_text_id":0x050315BB, "help_text_list":0x4E5C158E, "speech_directory":0x1EF21D40,
    "ui_hotkey_name":0xCD51558C, "ui_hide_button_when_unable_to_build":0x92D2B554,
    "cost_ext":0xE3506FDF, "time_cost":0x8A6E8012, "cost":0xE7056DB7, "time_seconds":0x0338164A,
    "requisition":0xE330DA1C, "power":0x150FB7E0, "combat_ext":0xFE9E5F5A, "hardpoints":0x5B60AD1B,
    "hardpoint_01":0x4890A31C, "hardpoint_02":0x1A37EF89, "hardpoint_04":0x845A985A,
    "weapon_table":0x6E57AC2A, "weapon_01":0x97C9A04C, "weapon_02":0x8D19915B,
    "name_for_this_weapon_choice":0xDBE0851F, "weapon":0x8F1A0EA1, "use_for_facing":0x260AEA64,
    "horizontal_aim_motion_variable_name":0x30344D35,
    "vertical_aim_motion_variable_name":0xD0B570B3, "attack_motion_variable_name":0x504AA907,
    "shoot_motion_variable_name":0x59BA8BFB, "hardpoint_weapon_variant_motion_name":0x85E14301,
    "muzzle":0x5E9D1448, "origin":0x7D198796, "x":0xD6D9AF33, "y":0x80FB84F8, "z":0x433AC680,
    "squad_requirement_ext":0x0D7E048C, "squad_cap_ext":0x0F0E2BE3, "support_cap_usage":0x0688D643,
    "squad_cap_usage":0x4FA5F61A, "squad_transportable_ext":0x4EACBB8F,
    "squad_reinforce_ext":0x7B636725, "squad_morale_ext":0xAEB9C0C0,
    "squad_modifier_apply_ext":0x9C217C32, "squad_ui_ext":0xBC66A3B7,
    "squad_combat_stance_ext":0x020DCACF, "ranged_attackrange":0x6DCC0C2C,
    "attack_priorities":0x732C5F0C, "squad_loadout_ext":0xE5E5A333, "unit_min":0xD20D05D5,
    "unit_max":0x951DDDCA, "trooper_base":0x885F1978, "type":0x5ABB4D2B,
    "ui_effective_against":0xB990FC8C, "accuracy_reduction_when_moving":0x05AD37CA,
    "reload_time":0x09CEA8A9, "accuracy":0xE205B1DA, "can_attack_air_units":0xA8738179,
    "fire_cone_angle":0x2E53FE0D, "min_range":0xB06B0615, "max_range":0xBC7BF425,
    "shot_delay_time":0xB1E3F5CA, "max_traverse_left":0xCB264998, "max_traverse_right":0xEEFD4313,
    "horizontal_traverse_speed":0x6C473C18, "obey_terrain_line_of_sight":0xC8DC311B,
    "melee_weapon":0x1EB4E75C, "area_effect":0x53DAF16E, "area_effect_information":0x6324AA64,
    "radius":0x8A6CE071, "weapon_damage":0x65C3A374, "armour_damage":0x5AFDBF9E,
    "min_damage":0x3801F697, "max_damage":0x13B8FCB6, "min_damage_value":0x44E670BC,
    "morale_damage":0x95662850, "armour_piercing_types":0xBA331AF5, "armour_type":0xB8FC682F,
    "armour_piercing_value":0xE205A6E6, "text_01":0x277F7F59, "text_02":0x17CDF3BF,
    "text_03":0x015BA553, "text_04":0x0EF8BC15, "text_05":0xDD0B0900, "text_06":0x4DDDB6B3,
    "text_07":0x545EB0A0, "text_08":0x3AC03B8B, "priority_01":0x19F78E84, "priority_02":0x669C9913,
    "priority_03":0x81BFCBC2, "priority_04":0x448E249D, "priority_05":0xBEDE60D8,
    "priority_06":0xC6CF4379, "priority_07":0x1B758684, "priority_08":0xFA7437E7,
}


def strings(lang):
    if lang not in ("Russian","English"):
        raise ValueError(lang)
    rows = (
        ("Биотитан «Иерофант»", "Hierophant Bio-Titan"),
        ("Осадное существо. Можно вырастить только один раз за бой.",
         "Siege organism. Can be spawned only once per battle."),
        ("Две тяжёлые биопушки бьют по технике и укреплениям.",
         "Twin dire bio-cannons target vehicles and fortifications."),
        ("Держите перед ним заслон. Вблизи пушки не стреляют.",
         "Screen it with the swarm. Its guns cannot fire at close range."),
        ("Медленно поворачивает. Не может захватывать точки.",
         "Turns slowly and cannot capture strategic points."),
        ("Отряд из одной особи. Пополнение недоступно.",
         "A single creature. Cannot reinforce."),
        ("Тяжёлые биопушки", "Dire bio-cannons"),
        ("Приоритетная цель — тяжёлая техника. Бьют только по наземным целям.",
         "Prefers heavy vehicles. Targets ground units only."),
        ("Дальность от 8,5 до 49. При движении точность падает.",
         "Range 8.5 to 49. Less accurate while moving."),
        ("Титанические серповидные когти", "Titanic scything talons"),
        ("Ближняя защита. Передние конечности пронзают противника.",
         "Close defence. Pierces the enemy with its forelimbs."),
        ("Особенно опасны для пехоты, прорвавшейся под биопушки.",
         "Effective against infantry that get inside the guns' minimum range."),
        ("Удерживайте три вражеские крепости. Дайте созреть Логову тригона рядом с двумя постройками и уничтожьте 40 врагов.",
         "Hold three enemy strongholds. Let the Trygon Warren mature beside two structures and kill 40 enemies."),
        ("- Чтобы вырастить Иерофанта в одиночной кампании, удерживайте три вражеские крепости.",
         "- To grow a Hierophant in the solo campaign, hold three enemy strongholds."),
        ("- Дайте Логову созреть рядом с двумя постройками, затем уничтожьте 40 врагов.",
         "- Let the Warren mature beside two structures, then kill 40 enemies."),
    )
    return {BASE+i:pair[lang=="English"] for i,pair in enumerate(rows)}


def _sub(table,*keys):
    for key in keys:
        tag,b = table[FIELD[key]]
        if tag!=100:
            raise ValueError("Expected a table in "+key)
        table = rgd._table(b)
    return table


@contextmanager
def _edit(table,*keys):
    branch = [table]
    for key in keys:
        branch.append(_sub(branch[-1],key))
    yield branch[-1]
    for i in reversed(range(len(keys))):
        branch[i][FIELD[keys[i]]] = 100,rgd._pack(branch[i+1])


def _set(table,**values):
    # Keep every following record at the same alignment. RGD type 3 is
    # ASCII, type 4 is UTF-16LE and booleans can carry trailing padding.
    for key,value in values.items():
        code = rgd.TYPE if key=="ref" else FIELD[key]
        kind,old = table[code]
        if kind==0 and type(value) in (float,int):
            raw = struct.pack("<f",value)+old[4:]
        elif kind==2 and isinstance(value,bool):
            raw = bytes([value])+old[1:]
        elif kind in (3,4) and isinstance(value,str):
            raw = (value+"\0").encode("ascii" if kind==3 else "utf-16le")
            raw += bytes((len(old)-len(raw))%4)
        else:
            raise ValueError(f"Unexpected RGD field {key}, type {kind}")
        table[code] = kind,raw


def _drop(table,*keys):
    for key in keys:
        kind,b = table.pop(FIELD[key])
        if kind!=100 or len(b)%4:
            raise ValueError("Unsafe extension boundary in "+key)


def _info(table,offset,length,icon):
    with _edit(table,"ui_info") as info:
        _set(info,icon_name=icon,screen_name_id="$"+str(BASE+offset),help_text_id="$0")
        with _edit(info,"help_text_list") as hints:
            for i in range(1,9):
                idx = BASE+offset+i if i<=length else 0
                if offset==0 and i==6:
                    idx = BASE+12
                _set(hints,**{f"text_{i:02}":"$"+str(idx)})


def _priority(table):
    for i,kind in enumerate(PRIORITIES,1):
        with _edit(table,"attack_priorities",f"priority_{i:02}") as row:
            code = {"vehicle":90107,"building":90102,"monster":90106}[kind.split("_")[0]]
            _set(row,ref="type_armour\\tp_"+kind+".lua",screen_name_id="$"+str(code))


def _cost(table):
    _set(table,time_seconds=0.)
    with _edit(table,"cost") as row:
        _set(row,requisition=0.,power=0.)


def _weapon(table,gun):
    ranged = gun!=CLAWS
    if ranged:
        _set(table,accuracy=.85,accuracy_reduction_when_moving=.65,reload_time=151/30,
             min_range=NEAR,max_range=RANGE,can_attack_air_units=False,
             shot_delay_time=.18 if gun==RIGHT else 0.,fire_cone_angle=7.,
             max_traverse_left=-28.,max_traverse_right=28.,horizontal_traverse_speed=46.,
             obey_terrain_line_of_sight=True)
        _priority(table)
    else:
        _set(table,accuracy=.85,reload_time=61/30)
    _set(table,ui_hotkey_name="")
    _info(table,6 if ranged else 9,2,"tyranids_icons/i_venom" if ranged else "tyranids_icons/i_scyth")
    with _edit(table,"ui_effective_against") as row:
        ids = (90107,90102) if ranged else (90104,90105)
        for i in range(8):
            _set(row,**{f"text_{i+1:02}":"$"+str(ids[i] if i<2 else 0)})
    with _edit(table,"cost") as row:
        _cost(row)
    with _edit(table,"area_effect","weapon_damage","armour_damage") as damage:
        lo,hi,minimum,morale = (450,550,15,20) if ranged else (210,310,16,30)
        _set(damage,min_damage=lo,max_damage=hi,min_damage_value=minimum,morale_damage=morale)
        powers = dict(RANGED if ranged else MELEE)
        with _edit(damage,"armour_piercing_types") as armour:
            for key,(tag,raw) in armour.items():
                if tag!=100:
                    continue
                entry = rgd._table(raw)
                kind = rgd._string(_sub(entry,"armour_type")[rgd.TYPE])
                kind = kind.removeprefix("type_armour\\tp_").removesuffix(".lua")
                _set(entry,armour_piercing_value=powers.pop(kind))
                armour[key] = 100,rgd._pack(entry)
        if powers:
            raise ValueError("Missing armour targets "+str(powers))


def _mount(table,slot,gun,x,y,z):
    with _edit(table,"combat_ext","hardpoints",slot) as hardpoint:
        if gun==LEFT:
            _set(hardpoint,use_for_facing=True)
            # The spore-mine upgrade must not survive as an alternate gun.
            with _edit(hardpoint,"weapon_table","weapon_02") as old:
                _set(old,weapon="",name_for_this_weapon_choice="")
        elif gun==RIGHT:
            # Only the main gun drives fire1. One WHE action animates both
            # barrels while the two weapon tables determine shot timing.
            _set(hardpoint,use_for_facing=False,horizontal_aim_motion_variable_name="",
                 vertical_aim_motion_variable_name="",attack_motion_variable_name="",
                 shoot_motion_variable_name="",hardpoint_weapon_variant_motion_name="")
        with _edit(hardpoint,"weapon_table","weapon_01") as row:
            _set(row,weapon="weapon\\"+gun+".lua",name_for_this_weapon_choice=gun)
            with _edit(row,"origin") as pos:
                _set(pos,x=x,y=y,z=z-1.6)
            with _edit(row,"muzzle") as pos:
                _set(pos,x=x,y=y,z=z)


def _entity(table):
    _drop(table,"synckill_ext","syncdeath_ext","infiltration_ext")
    with _edit(table,"entity_blueprint_ext") as row:
        _set(row,animator=MODEL)
    with _edit(table,"type_ext") as row:
        _set(row,can_be_possessed_by_enemy=False,summon_teleport_destination=False,single_player_only=True)
        with _edit(row,"type_armour") as armour:
            _set(armour,ref=r"type_armour\tp_monster_high.lua",screen_name_id="$90106")
        with _edit(row,"type_surface") as surface:
            _set(surface,ref=r"type_surface\tp_stone.lua")
    with _edit(table,"moving_ext") as row:
        _set(row,speed_max=12.,rotation_rate=46.,acceleration_time=2.4,deceleration_time=1.2,
             turning_behavior_template="walker",corner_anticipation_time=.35)
    with _edit(table,"health_ext") as row:
        _set(row,hitpoints=10400.,armour=100.,armour_minimum=3.,regeneration_rate=2.,
             invulnerable=False,get_back_up_chance=0.,damage_dealt_regeneration_factor=0.,
             keep_persistent_body=False,can_be_repaired=False,stay_in_pathfinding_after_dead_time=0.)
    with _edit(table,"sight_ext") as row:
        _set(row,sight_radius=35.)
    with _edit(table,"special_attack_physics_ext") as row:
        _set(row,mass=120.)
    with _edit(table,"ui_ext") as row:
        _set(row,speech_directory="speech/races/tyranids/carnifex",ui_hotkey_name="",
             ui_index_hint=2.,ui_hide_button_when_unable_to_build=False)
        _info(row,0,5,ICON)
    with _edit(table,"cost_ext","time_cost") as row:
        _set(row,time_seconds=100.)
        with _edit(row,"cost") as resources:
            _set(resources,requisition=950.,power=0.)
    # Muzzle flashes sit 0.20 m beyond the 6.70 m barrel tips.
    _mount(table,"hardpoint_01",LEFT,-2.39,4.86,6.9)
    _mount(table,"hardpoint_02",RIGHT,2.39,4.86,6.9)
    _mount(table,"hardpoint_04",CLAWS,0.,.75,4.35)


def _gate(data,table):
    def example(file):
        body = rgd._read((data/SQUADS/file).read_bytes())
        return _sub(rgd._table(body),"squad_requirement_ext","requirements","required_2")
    meta = example("tyranids_squad_hive_tyrant_hg_dxp3.rgd")
    template = example("tyranids_squad_gaunt_won.rgd")
    if (rgd._string(meta[rgd.TYPE])!=r"requirements\required_human_player_metamap_game.lua"
            or rgd._string(template[rgd.TYPE])!=r"requirements\required_research.lua"):
        raise ValueError("Unexpected Tyranids campaign requirements")
    with _edit(table,"squad_requirement_ext","requirements") as req:
        req[FIELD["required_11"]] = 100,rgd._pack(meta)
        for key,research,invert in (("required_1",ACCESS,False),("required_3",SPENT,True)):
            row = template.copy()
            _set(row,research_name=research,research_must_not_be_complete=invert,
                 hide_the_button_when_failed=True,is_display_requirement=False)
            req[FIELD[key]] = 100,rgd._pack(row)
        with _edit(req,"required_2") as cap:
            _set(cap,max_squad_cap=1.)
        with _edit(req,"required_10") as here:
            _set(here,structure_name=r"ebps\races\tyranids\structures\tyranids_relic_hive.lua")


def _squad(data,table):
    # Preserve the non-reserve transport class used by the Warrior and
    # Carnifex. Only a transport_terminator can be held in this structure.
    _drop(table,"squad_reinforce_ext","squad_morale_ext","squad_modifier_apply_ext")
    _gate(data,table)
    with _edit(table,"squad_loadout_ext") as row:
        _set(row,unit_min=1.,unit_max=1.)
        with _edit(row,"trooper_base") as unit:
            _set(unit,type="ebps\\races\\tyranids\\troops\\"+ENTITY+".lua")
    with _edit(table,"squad_cap_ext") as row:
        _set(row,squad_cap_usage=0.,support_cap_usage=5.)
    with _edit(table,"squad_combat_stance_ext") as row:
        _set(row,ranged_attackrange=RANGE)
        _priority(row)
    with _edit(table,"squad_ui_ext") as row:
        _info(row,0,5,ICON)


def _button(table):
    with _edit(table,"spawner_ext","squad_table") as menu:
        if (rgd._string(menu[FIELD["squad_01"]])!=r"sbps\races\tyranids\tyranids_squad_trygon.lua"
                or rgd._string(menu[FIELD["squad_02"]]) not in ("",BUTTON)):
            raise ValueError("The Trygon Warren's second slot is not available")
        _set(menu,squad_02=BUTTON)
    # The unit button is hidden before access. Put the unlock hint on
    # the Warren too, preserving all four existing Trygon instructions.
    with _edit(table,"ui_ext","ui_info","help_text_list") as tips:
        for key,code in (("text_05",BASE+13),("text_06",BASE+14)):
            tag,raw = tips[FIELD[key]]
            target = "$"+str(code)
            if tag!=4 or raw.decode("utf-16le").strip("\0") not in ("$0",target):
                raise ValueError("Occupied Trygon Warren hint "+key)
            _set(tips,**{key:target})


def build(data):
    data = Path(data)
    pending = {}
    for src,dst in ((WARREN,WARREN),(BIO,EBP),(BROOD,SBP),(VENOM,WEAPONS/(LEFT+".rgd")),
                    (VENOM,WEAPONS/(RIGHT+".rgd")),(TALON,WEAPONS/(CLAWS+".rgd"))):
        original = (data/src).read_bytes()
        table = rgd._table(rgd._read(original))
        if dst==WARREN:
            _button(table)
        elif dst==EBP:
            _entity(table)
        elif dst==SBP:
            _squad(data,table)
        else:
            _weapon(table,dst.stem)
        body = rgd._pack(table)
        if any(name in body.lower() for name in (b"biovore",b"tyranids_melee_termagant")):
            raise ValueError("Unexpected legacy weapon in "+dst.name)
        pending[dst] = original,body
    for dst,(original,body) in pending.items():
        rgd._write(data/dst,original,body)
