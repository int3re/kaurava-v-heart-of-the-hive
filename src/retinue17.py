"""Private Tyranid weapon and retinue slots for the FreeUI taskbar.

Run after hud7.build in a clean stage. No gameplay, texture, shared FreeUI
or input changes. Only the two HUD files in the staged K5 overlay are used.
"""
from pathlib import Path
import re
import struct

import battle_gear12 as rgd

SCREEN = Path("art/ui/screens/gamescreen.screen")
TASKBAR = Path("game/taskbar.lua")
BUTTON = "K5Retinue"
_LEADERS = (BUTTON, "K5Retinue02", "K5Retinue03", "K5Retinue04")
_WEAPONS = tuple(f"K5Weapon{i:02}" for i in range(1,6))
_BASE = ("Upgrade01", "Upgrade02", "Upgrade03", "Upgrade04")
_CLONES = tuple(zip(_BASE, _LEADERS)) + tuple(zip(_BASE+("AddLeader",), _WEAPONS))
_IDS = tuple(range(721410, 721410 + 5*len(_CLONES)))
_SQUAD = b'ui = "ScarSquadCmdMenuTyranids"'
_OLD = b"uilist = list_multileader_upgrades,"
_ORIGINAL = b"uilist = list_tyranids_weapon_upgrades,"


def _button_list(names):
    return b"uilist = {" + b", ".join(b'"'+name.encode()+b'"' for name in names) + b"},"


_NEW = _button_list(_LEADERS)
_WEAPON_LIST = _button_list(_WEAPONS)


def _template(raw, name):
    marker = b'name = "'+name.encode()+b'"'
    if raw.count(marker) != 1:
        raise ValueError(f"Unexpected FreeUI {name} button")
    name_at = raw.index(marker)
    start = raw.rindex(b"{HitArea = ", 0, name_at)
    end = raw.index(b"visible = false}", name_at) + len(b"visible = false}")
    old = raw[start:end]
    if (b'"Taskbar_WeaponUpgrade"' not in old or b'buttonType = "ClickOnPress"' not in old
            or len(re.findall(rb"\bname = ",old)) != 1 or len(re.findall(rb"\bID = \d+",old)) != 5):
        raise ValueError("Unsupported FreeUI upgrade widget layout")
    return old, end


def _widget(raw):
    """Preserve each slot's style, counter, hit rectangle, hover and sound.

    Upgrade01 is also a target of deepstrike_modal and completed_research_c.
    Use separate controls for *both* weapon and leader selectors, including
    the fifth weapon slot which is ordinarily shared with AddLeader.
    """
    anchor = _template(raw, "AddLeader")[1]
    ids = iter(_IDS)
    block = bytearray()
    for template, name in _CLONES:
        source,_ = _template(raw, template)
        clone = source.replace(b'name = "'+template.encode()+b'"',b'name = "'+name.encode()+b'"')
        block += b",\r\n" + re.sub(rb"\bID = \d+", lambda m: b"ID = %d" % next(ids), clone)
    # Reject partial versions or duplicate IDs instead of extending a stale overlay.
    if raw.startswith(block, anchor):
        raw = raw[:anchor] + raw[anchor+len(block):]
    if any(b'name = "'+name.encode()+b'"' in raw for _,name in _CLONES):
        raise ValueError("FreeUI upgrade widget name already occupied")
    if set(_IDS).intersection(map(int, re.findall(rb"\bID = (\d+)",raw))):
        raise ValueError("FreeUI upgrade artwork ID already occupied")
    return raw[:anchor] + block + raw[anchor:]


def _binding(raw):
    """Only alter lists in the Tyranid squad selector. Keep the two original
    lists and the command buttons unchanged for other race/command menus.
    """
    if raw.count(_SQUAD) != 1:
        raise ValueError("Missing Tyranid squad command menu")
    start = raw.index(_SQUAD)
    end = raw.index(b"-- minimap",start)
    section = raw[start:end]
    if section.count(_NEW)==2 and section.count(_WEAPON_LIST)==1:
        section = section.replace(_NEW, _OLD).replace(_WEAPON_LIST, _ORIGINAL)
    if (section.count(_OLD) != 2 or section.count(_ORIGINAL) != 1
            or any(b'"'+name.encode()+b'"' in section for _,name in _CLONES)
            or not re.search(rb'original\s*=.+?'+_ORIGINAL+rb'.+?type = "weapon"',section,re.S)
            or not re.search(rb'multi\s*=\s*\{\s*\{\s*bind = "list",\s*'+_OLD, section)
            or not re.search(rb'multi_with_reinforce\s*=.+?'+_OLD, section, re.S)):
        raise ValueError("Unexpected FreeUI squad selector")
    return raw[:start] + section.replace(_OLD, _NEW).replace(_ORIGINAL, _WEAPON_LIST) + raw[end:]


def build(mods, data):
    data = Path(data)
    screen, task = data/SCREEN, data/TASKBAR
    raw = screen.read_bytes()
    # On a native 4:3 build hud7 writes only the screen. Wider builds already
    # have a local taskbar with the extra artwork slices. Preserve those.
    if b'K5artTaskbar2' in raw:
        source = task
    else:
        source = Path(mods)/"FreeUI/FreeUI/Data"/TASKBAR
    widget, bindings = _widget(raw), _binding(source.read_bytes())
    task.parent.mkdir(parents=True, exist_ok=True)
    screen.write_bytes(widget)
    task.write_bytes(bindings)


def _play_data(data):
    """Check the Rending Claws binding, base retinue and all 3 upgrades."""
    def read(rel):
        p = data/rel
        return rgd._table(rgd._read((p if p.is_file() else rgd.DEP/rel).read_bytes()))

    def sub(table, *keys):
        for k in keys:
            table = rgd._table(table[k][1])
        return table

    def number(row, field):
        assert row[field][0] == 0
        return struct.unpack_from("<f", row[field][1])[0]

    warrior = read("attrib/ebps/races/tyranids/troops/tyranids_warrior.rgd")
    option = sub(warrior,0xFE9E5F5A,0x5B60AD1B,0x1A37EF89,0x6E57AC2A,0x8D19915B)
    weapon = rgd._string(option[0x8F1A0EA1])
    assert weapon == r"weapon\tyranids_melee_warrior_rend.lua"
    claws = read("attrib/"+weapon.replace("\\","/")[:-4]+".rgd")
    assert rgd._string(sub(claws,0x092474F8)[0x931D540E]).lower()=="tyranids_icons/i_claw"
    assert number(sub(claws,0xE7056DB7,0xE7056DB7),0xE330DA1C)==20
    unit = "tyranids_genestealer_retinue_squad"
    squad = read("attrib/sbps/races/tyranids/tyranids_squad_broodlord.rgd")
    leaders = sub(squad,0x10997F0B)
    assert number(leaders,0x8A65B00E) == 2
    slot = sub(leaders,0x3D208D96)
    blueprint = rgd._string(sub(slot,0xDE9EA8AA)[0x5ABB4D2B])
    assert blueprint == "ebps\\races\\tyranids\\troops\\" + unit + ".lua"
    time = sub(slot,0xF07A0A01)
    assert number(time,0x0338164A) == 12
    assert number(sub(time,0xE7056DB7),0xE330DA1C) == 45
    icon = sub(read("attrib/"+blueprint.replace("\\","/")[:-4]+".rgd"),0xA279183E,0x092474F8)
    assert rgd._string(icon[0x931D540E]).lower() == "tyranids_icons/i_genestealer"
    for level in (1,2,3):
        path = f"attrib/research/tyranids_genestealer_upgrade_research_{level}.rgd"
        entries = sub(read(path),rgd.MODIFIERS)
        mods = {(rgd._name(row),rgd._string(row[rgd.TARGET])):row
                for _,row in rgd._modifier_rows(entries) if rgd.TARGET in row}
        assert number(mods["max_leaders_squad_modifier","tyranids_squad_broodlord"],rgd.VALUE) == 2
        assert number(mods["health_maximum_modifier",unit],rgd.VALUE) == 50


def check(data):
    """Evaluate the actual post-build screen and FreeUI Lua binding tables."""
    from qa_native import fresh, mods
    if not __debug__:
        raise RuntimeError("Run retinue checks without -O")
    data = Path(data)
    screen, task = (data/SCREEN).read_bytes(), (data/TASKBAR).read_bytes()
    assert _widget(screen) == screen and _binding(task) == task
    assert task.count(_NEW)==2 and task.count(_WEAPON_LIST)==1
    for _,name in _CLONES:
        assert task.count(b'"'+name.encode()+b'"')==(2 if name in _LEADERS else 1)
    tooltips = (mods/"FreeUI/FreeUI/Data/game/taskbar_tooltips.lua").read_bytes()
    inc = b'import([[taskbar_tooltips.lua]])'
    assert task.count(inc) == 1
    vm = fresh()
    vm.execute(screen)
    vm.execute("UPVALUES={{},{},{}}")
    vm.execute(task.replace(inc,tooltips))
    # Compare both tables recursively. The only allowed differences in the
    # nine cloned buttons are their private names and art IDs.
    vm.execute(r'''
        local function one(t,key,value)
            local found
            for _,a in ipairs(t) do
                if a[key]==value then assert(not found) found=a end
            end
            return assert(found)
        end
        local group=Screen.Widgets
        for _,id in ipairs({"grpBackground","grpTaskbar","grpUpgrades"}) do
            group=one(group.Children,"name",id)
        end
        local function match(a,b,source)
            if type(a)~="table" then assert(a==b) return end
            for k,v in pairs(a) do
                if k=="ID" then assert(v~=b[k])
                elseif not (a==source and k=="name") then match(v,b[k],source) end
            end
            for k in pairs(b) do assert(a[k]~=nil) end
        end
        local leaders={"K5Retinue","K5Retinue02","K5Retinue03","K5Retinue04"}
        local weapons={"K5Weapon01","K5Weapon02","K5Weapon03","K5Weapon04","K5Weapon05"}
        local seen={}
        for i,base in ipairs({"Upgrade01","Upgrade02","Upgrade03","Upgrade04","AddLeader"}) do
            local source=one(group.Children,"name",base)
            assert(list_tyranids_weapon_upgrades[i]==base)
            for _,name in ipairs({weapons[i],leaders[i]}) do
                assert(not seen[name]) seen[name]=true
                local shadow=one(group.Children,"name",name)
                assert(not shadow.visible and shadow.type=="Button" and shadow.HitArea[1].type=="Rectangle")
                match(source,shadow,source)
            end
        end
        assert(commandsmall_buttons.deepstrike_modal=="Upgrade01")
        assert(list_multileader_upgrades[1]=="Upgrade01")
        for _,selection in ipairs({selection_squads_single,selection_squads_multi}) do
            local command=one(selection,"ui","ScarCmdMenuTyranids")
            local menu=one(selection,"ui","ScarSquadCmdMenuTyranids")
            local modes=one(menu.dependant,"bind","selector_squad_type")
            local drop=one(command.dependant,"bind","build_structures_menu")
            local pod=one(drop.exclusive,"bind","deepstrike_modal")
            local research=one(command.dependant,"bind","completed_research_c")
            assert(pod.ui=="Upgrade01" and research.ui==pod.ui)
            assert(not seen[pod.ui] and not seen[research.ui])
            local layouts={original="Reinforce",multi="AddLeader",multi_with_reinforce="Reinforce"}
            for mode,troop in pairs(layouts) do
                local lists={}
                for _,list in ipairs(modes[mode]) do
                    local rep=list.content[1]
                    assert(rep.bind=="upgrade_repeat" and rep.content[1].bind=="upgrade_button")
                    assert(rep.content[1].tt==tooltip_upgrade_squad)
                    lists[rep.type]=list.uilist
                end
                assert(lists.troop[1]==troop)
                if mode=="original" then
                    assert(lists.leader[1]=="AddLeader" and #lists.weapon==5)
                    for j=1,5 do assert(lists.weapon[j]==weapons[j]) end
                else
                    assert(#lists.leader==4)
                    for j=1,4 do assert(lists.leader[j]==leaders[j]) end
                end
            end
        end
    ''')
    ids = list(map(int,re.findall(rb"\bID = (\d+)",screen)))
    assert all(ids.count(art)==1 for art in _IDS)
    _play_data(data)
    print("RETINUE PASS - 5 weapon and 4 leader slots, 2 selectors x 3 modes, claws 20, retinue 45/12s, base 2, 3 researches")
