"""Give Tyranid retinues an independent FreeUI upgrade widget.

Run after hud7.build. This is a staged screen + taskbar overlay. No gameplay
table, icon texture, input manager or shared FreeUI file is modified.
"""
from pathlib import Path
import re
import struct

import battle_gear12 as rgd

SCREEN = Path("art/ui/screens/gamescreen.screen")
TASKBAR = Path("game/taskbar.lua")
BUTTON = "K5Retinue"
_IDS = tuple(range(721410, 721415))
_SQUAD = b'ui = "ScarSquadCmdMenuTyranids"'
_OLD = b"uilist = list_multileader_upgrades,"
_NEW = (b'uilist = {"K5Retinue", list_multileader_upgrades[2], '
        b'list_multileader_upgrades[3], list_multileader_upgrades[4]},')


def _widget(raw):
    """Clone the serialized Upgrade01 after HUD sizing, preserving its local
    style, counter, hit rectangle, hover, disabled state and activation sound.
    Both widgets start hidden and only the active upgrade binding reveals it.
    """
    if raw.count(b'name = "K5Retinue"') == 1:
        return raw
    marker = b'name = "Upgrade01"'
    if raw.count(marker) != 1:
        raise ValueError("Unexpected FreeUI first upgrade button")
    name = raw.index(marker)
    start = raw.rindex(b"{HitArea = ", 0, name)
    end = raw.index(b"visible = false}", name) + len(b"visible = false}")
    old = raw[start:end]
    art_ids = re.findall(rb"\bID = (\d+)", old)
    if (b'"Taskbar_WeaponUpgrade"' not in old or b'buttonType = "ClickOnPress"' not in old
            or len(re.findall(rb"\bname = ",old)) != 1 or len(art_ids) != len(_IDS)):
        raise ValueError("Unsupported FreeUI upgrade widget layout")
    if set(_IDS).intersection(map(int, re.findall(rb"\bID = (\d+)",raw))):
        raise ValueError("FreeUI retinue artwork ID already occupied")
    new = old.replace(marker, b'name = "K5Retinue"')
    ids = iter(_IDS)
    new = re.sub(rb"\bID = \d+", lambda m: b"ID = %d" % next(ids), new)
    # Keep it above the inactive placeholder. Other bindings and their IDs
    # are not rewritten. In particular keep AddLeader as the squad's trooper.
    return raw[:end] + b",\r\n" + new + raw[end:]


def _binding(raw):
    """Only reroute the first leader entry of the two Tyranid multi modes.

    Upgrade01 also receives deepstrike_modal (command_icons/droppod) and
    completed_research_c in the separate command menu. Let them continue
    to use Upgrade01, with no writes to the actual genestealer button.
    """
    if raw.count(_SQUAD) != 1:
        raise ValueError("Missing Tyranid squad command menu")
    start = raw.index(_SQUAD)
    end = raw.index(b"-- minimap",start)
    section = raw[start:end]
    if section.count(_NEW) == 2 and _OLD not in section:
        return raw
    if (section.count(_OLD) != 2 or b'"K5Retinue"' in raw or
            not re.search(rb'multi\s*=\s*\{\s*\{\s*bind = "list",\s*'+_OLD, section)
            or not re.search(rb'multi_with_reinforce\s*=.+?'+_OLD, section, re.S)):
        raise ValueError("Unexpected FreeUI multi-leader lists")
    return raw[:start] + section.replace(_OLD, _NEW) + raw[end:]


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
    """Check paid retinue, base squad capacity and all 3 upgrades from RGD."""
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
    assert task.count(b'"K5Retinue"') == 2 and task.count(_NEW) == 2
    tooltips = (mods/"FreeUI/FreeUI/Data/game/taskbar_tooltips.lua").read_bytes()
    inc = b'import([[taskbar_tooltips.lua]])'
    assert task.count(inc) == 1
    vm = fresh()
    vm.execute(screen)
    vm.execute("UPVALUES={{},{},{}}")
    vm.execute(task.replace(inc,tooltips))
    # Compare both tables recursively. The only allowed differences in the
    # cloned button are its private name and five art IDs.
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
        local source=one(group.Children,"name","Upgrade01")
        local shadow=one(group.Children,"name","K5Retinue")
        assert(not shadow.visible and shadow.type=="Button" and shadow.HitArea[1].type=="Rectangle")
        local function match(a,b)
            if type(a)~="table" then assert(a==b) return end
            for k,v in pairs(a) do
                if k=="ID" then assert(v~=b[k])
                elseif not (a==source and k=="name") then match(v,b[k]) end
            end
            for k in pairs(b) do assert(a[k]~=nil) end
        end
        match(source,shadow)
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
            local layouts={multi="AddLeader",multi_with_reinforce="Reinforce"}
            for mode,troop in pairs(layouts) do
                local lists={}
                for _,list in ipairs(modes[mode]) do
                    local rep=list.content[1]
                    assert(rep.bind=="upgrade_repeat" and rep.content[1].bind=="upgrade_button")
                    assert(rep.content[1].tt==tooltip_upgrade_squad)
                    lists[rep.type]=list.uilist
                end
                assert(lists.troop[1]==troop and #lists.leader==4)
                assert(lists.leader[1]==shadow.name and lists.leader[1]~=pod.ui)
                for j=2,4 do assert(lists.leader[j]==list_multileader_upgrades[j]) end
            end
            assert(modes.original[3].uilist==list_tyranids_weapon_upgrades)
        end
    ''')
    for art in _IDS:
        assert len(re.findall(rb"\bID = %d\b" % art, screen)) == 1
    _play_data(data)
    print("RETINUE PASS - independent upgrade, 2 selectors x 2 modes, cost 45, 12s, base 2, 3 researches")
