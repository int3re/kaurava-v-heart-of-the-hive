"""K5 Tyrant brood mutations. Apply to a private post-battle_gear12 stage.

Four already purchased research IDs retain their squad modifiers. In combat
each shares a cosmetic hardpoint with one existing mutation. DE's stock
default_weapon_modifier_hardpoint1..10 are additive, so dummy entries 1,2,3,4
select none, existing, new, both. Real weapons and their actions are untouched.
"""
from pathlib import Path
import re
import struct

import battle_gear12 as gear
import brood186
from biomorphs import slots
from world3d import chunk, parts, integer, string, header, pack, walk

RACE = Path("scenarios/sp/races/tyranids_race.race")
PREVIEW = Path("art/ui/3d_models/k5_wargear.whe")
TARGET = gear.TITAN + gear.SUFFIX
# Zero-based .race order, not the alphabetically sorted screen.
RESEARCH = ("hivetyrant_carapace","hivetyrant_adrenal","hivetyrant_implant",
            "hivetyrant_warp_field","hivetyrant_toxic_miasma","hivetyrant_wings",
            "warrior_adrenal_glands","warrior_ext_carapace","warrior_leaping",
            "hormagaunt_adrenal_glands")
# New clip, previous slot, HP index, RGD key, combat clause variable, boost, amount.
LAYERS = (
    ("k5rage",  2, 8,0x679CFBE6,"k5spiket","keen_sight_radius_modifier",4.0),
    ("k5plate", 3, 9,0x3766A053,"k5spikel","health_meleedamage_received_modifier",.94),
    ("k5leap",  4,10,0x212A0F34,"k5venomx","speed_maximum_modifier",1.08),
    ("k5gland", 5, 4,gear.SHOULDER,"shoulder","health_regeneration_modifier",2.0),
)
WEAPON_TABLE, VARIANT, FILE = 0x6E57AC2A, 0xDBE0851F, 0x8F1A0EA1
WEAPON_ENTRIES = (0x97C9A04C, 0x8D19915B, 0xAD6B39EC, 0x3B4DB9A8)
SWITCH = ("", "Chaos_Assault_Cannon", "Chaos_Autocannon", "Chaos_Battlecannon")
DUMMY = r"weapon\tyranids_dummy_weapon.lua"
ADDITION = b"tp_mod_usage_addition.lua"
MULTIPLY = b"tp_mod_usage_multiplication.lua"

def strings(lang):
    if lang == "Russian":
        desc = ("Гребень ярости", "Хитиновые наплечники", "Пружинные отростки", "Грудные железы")
        spec = ("Воины быстрее и сильнее. Тиран обнаруживает скрытых врагов на 4 м дальше.",
                "Воины живучее. Тиран получает на 6 % меньше урона в ближнем бою.",
                "Воины быстрее. Скорость Тирана растёт на 8 %.",
                "Ганты быстрее и сильнее. Тиран восстанавливает ещё 2 ОЗ в секунду.")
        return {18145056+i:v for i,v in enumerate(desc)} | {18145066+i:v for i,v in enumerate(spec)}
    if lang != "English":
        raise ValueError(lang)
    names = ("Extended Carapace", "Adrenal Glands", "Implant Attack", "Warp Field",
             "Toxic Miasma", "Wings", "Warrior Fury", "Warrior Carapace",
             "Warrior Leap", "Hormagaunt Adrenal Glands")
    desc = ("Tyrant armour", "Tyrant reflexes", "Tyrant melee", "Psychic defence",
            "Tyrant aura", "Tyrant mobility", "Predator crest", "Shoulder plates",
            "Spring tendrils", "Thoracic glands")
    spec = ("The Tyrant gains 30% more health in battle.",
            "The Tyrant moves faster and hits harder in melee.",
            "The Tyrant deals more melee damage.",
            "Reduces incoming damage.",
            "Weakens nearby enemy attacks.",
            "The Tyrant can fly over obstacles.",
            "Warriors gain speed and damage. Tyrant detection range increases by 4 m.",
            "Warriors gain health. The Tyrant takes 6% less melee damage.",
            "Warriors move faster. The Tyrant gains 8% movement speed.",
            "Gaunts gain speed and damage. The Tyrant regenerates 2 more HP per second.")
    return {start+i:v for start,items in ((18145020,names),(18145050,desc),(18145060,spec))
            for i,v in enumerate(items)}


def _strings_for(data,lang):
    text=strings(lang)
    if not brood186.present(data):
        return text
    # Keep these short enough for the native detail panel.
    if lang=="Russian":
        text.update({18145060:"Тиран получает на 30 % больше здоровья.",
                     18145067:"Воинам и Пожирателям недр +33 % ОЗ. Урон по Тирану в ближнем бою -6 %.",
                     18145068:"Воины движутся на 10 % быстрее, Тиран на 8 %."})
    elif lang=="English":
        text.update({18145067:"Warriors and Raveners gain 33% health. The Tyrant takes 6% less melee damage.",
                     18145068:"Warriors move 10% faster. The Tyrant moves 8% faster."})
    return text


def _localize(data, lang):
    path=data.parent/"Locale"/lang/"K5.ucs"
    lines=path.read_bytes().decode("utf16").splitlines(keepends=True)
    wanted=_strings_for(data,lang)
    for i,line in enumerate(lines):
        key=line.partition("\t")[0]
        if key.isdigit() and int(key) in wanted:
            end=line[len(line.rstrip("\n\r")):]
            lines[i]=key+"\t"+wanted.pop(int(key))+end
    assert not wanted
    path.write_bytes("".join(lines).encode("utf16"))


def _race(raw):
    for i,(tag,*_) in enumerate(LAYERS,6):
        old=b'ClauseKey="<none>", ClauseValueOn="<none>"'
        new=f'ClauseKey="{tag}", ClauseValueOn="k5_on"'.encode()
        key=f'Research="tyranids_{RESEARCH[i]}_research"'.encode()
        assert raw.count(key)==1
        a=raw.index(key)
        b=raw.index(b"}",a)
        if new not in raw[a:b]:
            assert raw[a:b].count(old)==1
            raw=raw[:a]+raw[a:b].replace(old,new)+raw[b:]
    return raw


def _sub(obj,*keys):
    for key in keys:
        obj=gear._table(obj[key][1])
    return obj


def _put(obj,key,val):
    raw=gear._pack(val)
    assert obj[key][0]==100 and (len(raw)-len(obj[key][1]))%4==0
    obj[key]=(100,raw)


def _assign(row,key,value):
    raw=value.encode("ascii")+b"\0"
    row[key]=(3,raw+bytes((len(row[key][1])-len(raw))%4))


def _hero(blob):
    entity=gear._table(gear._read(blob))
    combat=_sub(entity,gear.COMBAT)
    pts=_sub(combat,gear.HARDPOINTS)
    for _,_,_,point,variable,_,_ in LAYERS:
        hp=_sub(pts,point)
        assert gear._string(hp[0x85E14301]).lower()=="weapon_range_upgrade_"+variable
        weapons=_sub(hp,WEAPON_TABLE)
        for i,key in enumerate(WEAPON_ENTRIES):
            item=_sub(weapons,key)
            if i<2:
                assert gear._string(item[FILE])==DUMMY and gear._string(item[VARIANT])==SWITCH[i]
                continue
            assert gear._string(item[FILE]) in ("",DUMMY)
            assert gear._string(item[VARIANT]) in ("",SWITCH[i])
            _assign(item,FILE,DUMMY)
            _assign(item,VARIANT,SWITCH[i])
            _put(weapons,key,item)
        _put(hp,WEAPON_TABLE,weapons)
        _put(pts,point,hp)
    _put(combat,gear.HARDPOINTS,pts)
    _put(entity,gear.COMBAT,combat)
    return gear._pack(entity)


def _entries(blob):
    return _sub(gear._table(gear._read(blob)),gear.MODIFIERS)


def _extra(data,layer):
    tag,prev,index,point,var,effect,amount=layer
    switch="default_weapon_modifier_hardpoint"+str(index)
    for source,name,target,value in (
        (RESEARCH[prev],switch,TARGET,2.0),
        (("carnifex_regeneration" if tag=="k5gland" else "hivetyrant_adrenal"),
         ("keen_sight_radius_modifier" if tag=="k5rage" else
          "health_regeneration_modifier" if tag=="k5gland" else "speed_maximum_modifier"),
         ("tyranids_carnifex" if tag=="k5gland" else TARGET),amount)):
        table=_entries(gear._research(data,source).read_bytes())
        row,=[r for _,r in gear._modifier_rows(table)
              if gear._name(r)==name and gear._string(r[gear.TARGET])==target]
        _assign(row,gear.TYPE,"modifiers\\"+(switch if name==switch else effect)+".lua")
        _assign(row,gear.TARGET,TARGET)
        row[gear.VALUE]=(0,struct.pack("<f",value))
        assert b"tp_mod_apply_to_entity_type.lua" in row[0x3E1E5AA6][1]
        assert (MULTIPLY if name=="speed_maximum_modifier" else ADDITION) in row[0x5FB72C11][1]
        yield row


def _research(blob,new):
    root=gear._table(gear._read(blob))
    table=_sub(root,gear.MODIFIERS)
    for row in new:
        prev=[r for _,r in gear._modifier_rows(table) if gear._string(r[gear.TARGET])==TARGET
              and gear._name(r)==gear._name(row)]
        if prev:
            assert prev==[row]
            continue
        key=next(k for k,(kind,_) in table.items() if kind==100 and gear._string(_sub(table,k)[gear.TYPE])==gear.EMPTY)
        _put(table,key,row)
    _put(root,gear.MODIFIERS,table)
    return gear._pack(root)


def _encode(actions):
    def group(rows):
        return integer(len(rows))+b"".join(string(label)+integer(flag)+(string(key) if flag<2 else b"")
                                          for label,flag,key in rows)
    return integer(len(actions))+b"".join(string(name)+group(m)+group(kids) for name,(m,kids) in actions.items())


def _clauses(front):
    for i,(tag,prev,_,_,variable,_,_) in enumerate(LAYERS,6):
        motion="vis_"+tag
        if front:
            yield ("k5_slot_"+str(i),tag,"k5_on",motion,(motion,))
        else:
            key="weapon_range_upgrade_"+variable
            yield (tag,key,SWITCH[2].lower(),motion,(motion,))
            yield (tag+"_both",key,SWITCH[3].lower(),motion+"_both",(slots[prev][2],motion))


def _controller(raw,front):
    if b"vis_k5rage" in raw:
        return raw
    more=dict.fromkeys(("FOLDCLST","FOLDCONL","FOLDMTRE"),b"")
    for tag,*_ in LAYERS:
        clip="vis_"+tag
        m=integer(1)+string(clip)+pack("IBII",0,1,0,1)+bytes(39)
        more["FOLDMTRE"]+=chunk("DATAMTON",4,m,clip)
    extra=list(_clauses(front))
    for label,key,value,_,_ in extra:
        clause=integer(2)+string(key)+integer(0)+string(value)+string("<none>")
        more["FOLDCLST"]+=chunk("DATACLAS",2,clause,label)
        more["FOLDCONL"]+=chunk("DATACOND",1,integer(1)+string(label),label)
    out=header
    for tag,n,v,body,_ in parts(raw,24):
        if tag=="FOLDREBP":
            pieces=[]
            for k,nm,ver,payload,_ in parts(body):
                if k=="DATAACTS":
                    acts=gear._actions(payload)
                    assert _encode(acts)==payload
                    targets=[children for _,children in acts.values()
                             if ("vis_wings",0,"k5_slot_5" if front else "wings") in children]
                    assert targets
                    for label,_,_,action,motions in extra:
                        assert action not in acts
                        for children in targets:
                            children.append((action,0,label))
                        acts[action]=([(m,3,"") for m in motions],[])
                    payload=_encode(acts)
                pieces.append(chunk(k,ver,payload+more.get(k,b""),nm))
            body=b"".join(pieces)
        out+=chunk(tag,v,body,n)
    return out


def build(data):
    data=Path(data)
    for i,layer in enumerate(LAYERS,6):
        path=gear._research(data,RESEARCH[i])
        blob=path.read_bytes()
        gear._write(path,blob,_research(blob,_extra(data,layer)))
    blob=(data/gear.EBP).read_bytes()
    gear._write(data/gear.EBP,blob,_hero(blob))
    for path in (PREVIEW,gear.CONTROLLER):
        (data/path).write_bytes(_controller((data/path).read_bytes(),path==PREVIEW))
    (data/RACE).write_bytes(_race((data/RACE).read_bytes()))
    for lang in ("Russian","English"):
        _localize(data,lang)

def _tracks(raw,front):
    # Evaluate equality clauses on the serialized controller, never on a list
    # of planned activations. Confirm the same links in all combat actions.
    from io import BytesIO
    parts_=list(walk(raw))
    def refs(tag):
        rows=[(n.rstrip(b"\0").decode(),d) for k,n,_,d,_ in parts_ if k==tag]
        assert len(dict(rows))==len(rows)
        return dict(rows)
    clauses=refs("DATACLAS")
    conditions=refs("DATACOND")
    motions=refs("DATAMTON")
    actions=gear._actions(next(d for k,_,_,d,_ in parts_ if k=="DATAACTS"))
    core=("vis_wings",0,"k5_slot_5" if front else "wings")
    anchors={k for k,(_,kids) in actions.items() if core in kids}
    assert ({"idle"} if front else {"idle","die","move","melee_attack","jump_flying"})<=anchors
    extra=set()
    for label,key,value,action,clips in _clauses(front):
        assert clauses[label]==integer(2)+string(key)+integer(0)+string(value)+string("<none>")
        assert conditions[label]==integer(1)+string(label)
        assert actions[action]==([(c,3,"") for c in clips],[])
        assert {k for k,(_,kids) in actions.items() if (action,0,label) in kids}==anchors
        extra.add(label)
    originals=({"k5_slot_"+str(i) for i in range(6)} if front
               else {"carap2","adrenal","wings","k5spiket","k5spikel","k5venomx"})
    rows=[]
    def text(stream):
        return stream.read(struct.unpack("<I",stream.read(4))[0]).decode("ascii")
    for action,flag,label in actions["idle"][1]:
        if label not in originals|extra:
            continue
        assert flag==0 and conditions[label]==integer(1)+string(label)
        buf=BytesIO(clauses[label])
        assert buf.read(4)==integer(2)
        key=text(buf)
        assert buf.read(4)==integer(0)
        value=text(buf)
        assert text(buf)=="<none>" and not buf.read()
        clips=[]
        assert not actions[action][1]
        for name,mode,cond in actions[action][0]:
            assert mode==3 and not cond
            m=BytesIO(motions[name])
            assert m.read(4)==integer(1)
            clips.append(text(m))
        rows.append((key,value,clips))
    assert len(rows)==len(originals|extra)
    return rows


def _resolve(rows,values):
    return sorted(clip for key,value,clips in rows if values.get(key)==value for clip in clips)


def _check_data(data):
    from qa_native import lua,seq
    race=lua(data/RACE)
    items=seq(race.WarGear)
    assert len(items)==10 and race.CommanderName==gear.SQUAD+gear.SUFFIX
    for lang in ("Russian","English"):
        content=(data.parent/"Locale"/lang/"K5.ucs").read_text("utf16").splitlines()
        for code,value in _strings_for(data,lang).items():
            assert [x for x in content if x.startswith(f"{code}\t")]==[f"{code}\t{value}"]
    front=_tracks((data/PREVIEW).read_bytes(),True)
    battle=_tracks((data/gear.CONTROLLER).read_bytes(),False)
    points=_sub(gear._table(gear._read((data/gear.EBP).read_bytes())),gear.COMBAT,gear.HARDPOINTS)
    switches={3:0xAF7D02AC,5:0x7EBB0E23,**{layer[2]:layer[3] for layer in LAYERS}}
    selectors={}
    for index,key in switches.items():
        hp=_sub(points,key)
        choices=[]
        for slot in WEAPON_ENTRIES[:(3 if index==3 else 2 if index==5 else 4)]:
            sel=_sub(hp,WEAPON_TABLE,slot)
            assert gear._string(sel[FILE])==DUMMY
            choices.append(gear._string(sel[VARIANT]).lower())
        assert tuple(choices)==tuple(s.lower() for s in SWITCH[:len(choices)])
        selectors[index]=(gear._string(hp[0x85E14301]).lower(),choices)

    visual=[]
    for i,entry in enumerate(items):
        assert entry.Research==brood186.name(RESEARCH[i])
        assert entry.Icon==44+i and entry.AIVictoriesRequired==i+1
        assert entry.Name==f"$181450{20+i}" and entry.Description==f"$181450{50+i}"
        assert entry.Specification==f"$181450{60+i}"
        path=gear._research(data,RESEARCH[i])
        rows=[row for _,row in gear._modifier_rows(_entries(path.read_bytes()))]
        hero=[row for row in rows if gear._string(row[gear.TARGET])==TARGET]
        switch,=[row for row in hero if gear._name(row).startswith("default_weapon_modifier_hardpoint")]
        assert ADDITION in switch[0x5FB72C11][1] and b"tp_mod_apply_to_entity_type.lua" in switch[0x3E1E5AA6][1]
        number=int(gear._name(switch).split("hardpoint")[-1])
        plus=struct.unpack_from("<f",switch[gear.VALUE][1])[0]
        assert (number,plus)==((3,2),(5,1),(8,1),(9,1),(10,1),(4,1),(8,2),(9,2),(10,2),(4,2))[i]
        visual.append((number,int(plus)))
        if i>=6:
            # Preserve the selected campaign template and both hero rows.
            added=list(_extra(data,LAYERS[i-6]))
            baseline=_entries((gear.DEP/path.relative_to(data)).read_bytes())
            original=[row for _,row in gear._modifier_rows(baseline)]
            if i==8 and brood186.present(data):
                assert len(original)==2
                for item in original:
                    assert gear._name(item)==brood186.SPEED
                    assert item[gear.VALUE]==(0,struct.pack("<f",1.5))
                    item[gear.VALUE]=0,struct.pack("<f",1.1)
            assert sorted(gear._pack(row) for row in rows)==sorted(map(gear._pack,original+added))
            assert len(hero)==2
    clips=[slots[j][2] for j in range(6)]+["vis_"+tag for tag,*_ in LAYERS]
    assert len(set(clips))==10
    for mask in range(1024):
        keys={i:0 for i in switches}
        settings={}
        expected=[]
        for j,item in enumerate(items):
            on=mask & (1<<j)
            settings[item.ClauseKey]=item.ClauseValueOn if on else item.ClauseValueDefault
            if on:
                i,n=visual[j]
                keys[i]+=n
                expected.append(clips[j])
        actual={k:options[keys[i]] for i,(k,options) in selectors.items()}
        assert _resolve(front,settings)==_resolve(battle,actual)==sorted(expected), mask
    return clips


def check(data):
    data=Path(data)
    if not __debug__:
        raise RuntimeError("Run evolution QA without -O")
    clips=_check_data(data)
    for path in (PREVIEW,gear.CONTROLLER):
        raw=(data/path.with_suffix(".whm")).read_bytes()
        available=[n.rstrip(b"\0").decode() for k,n,_,_,_ in walk(raw) if k=="FOLDANIM"]
        meshes=[n.rstrip(b"\0").decode() for k,n,_,_,_ in walk(raw) if k=="FOLDMSLC"]
        assert all(available.count(name)==1 for name in clips),path
        assert all(meshes.count(tag)==1 for tag,*_ in LAYERS),path
    print("EVOLUTION PASS - 1024 loadouts, 10 shared preview/combat clips, 4 personal effects, 2 languages")
