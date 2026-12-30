"""Offline tests of the honour guard and both assault planet timelines."""
from pathlib import Path
from itertools import combinations
import math
import struct
import sys

import elite17 as e
import gfx
from elite17 import _id
from selection import u


def _defs(raw):
    assert raw == e._finish(raw)
    records = list(gfx.tags(raw, 21))
    assert records[-1][1] == 0 and records[-1][3] == len(raw)
    symbols = {}
    for _, kind, data, _ in records:
        if kind in e._SYMBOLS:
            char = _id(data)
            assert char not in symbols
            symbols[char] = data
            if kind == 39:
                frames = list(gfx.tags(data, 4))
                assert frames[-1][1] == 0 and frames[-1][3] == len(data)
                assert _id(data[2:]) == sum(k == 1 for _, k, _, _ in frames)
    return symbols


def _actions(raw):
    return next(d for _, k, d, _ in gfx.tags(raw, 21) if k == 12 and len(d) > 500)


def _members(names, values):
    for name in reversed(names.split(".")):
        values = {name: values}
    return values


def _execute(actions, name, args, root=None):
    """Run actual AVM1 bodies. Mock only timeline playback and movie loads."""
    pool = actions[5:3+_id(actions[1:])].decode().split("\0")[:-1]
    code = e._function(actions, name)[1]
    pc, stack = 0, []
    pop = stack.pop
    while pc < len(code):
        op = code[pc]
        pc += 1
        if op >= 128:
            n = _id(code[pc:])
            part = code[pc+2:pc+2+n]
            pc += 2+n
        if op == 0x96:
            while part:
                kind, part = part[0], part[1:]
                if kind in (2, 3):
                    value = None
                elif kind == 0:
                    text, _, part = part.partition(b"\0")
                    value = text.decode()
                elif kind in (4, 5, 8):
                    idx, part = part[0], part[1:]
                    value = args[idx] if kind == 4 else bool(idx) if kind == 5 else pool[idx]
                elif kind == 9:
                    value, part = pool[_id(part)], part[2:]
                elif kind == 6:
                    value = struct.unpack("<d", part[4:8]+part[:4])[0]
                    part = part[8:]
                elif kind == 7:
                    value = struct.unpack_from("<i", part)[0]
                    part = part[4:]
                else:
                    raise ValueError(f"Unknown value {kind}")
                stack.append(value)
        elif op == 0x87:
            args[part[0]] = stack[-1]
        elif op == 0x17:
            pop()
        elif op == 0x4e:
            field = pop()
            stack.append(pop().get(field))
        elif op == 0x4f:
            value, field, target = pop(), pop(), pop()
            target[field] = value
        elif op == 0x3d:
            method, count = pop(), pop()
            assert method == "GetRaceStronghold" and count == 1
            stack.append(_execute(actions,method,{1:root,2:pop()}))
        elif op == 0x52:
            method, self, count = pop(), pop(), pop()
            # ClearAttackArrows encodes the zero argument count as a double.
            assert 0 <= count == int(count) <= len(stack)
            params = [pop() for _ in range(int(count))]
            result = None
            if method in ("gotoAndStop","gotoAndPlay"):
                if self is not None:  # AVM1 ignores empty slots on the other planets.
                    self["frame"], = params
            elif method in ("GetCommanderIcon","GetArrowIcon","GetAttackArrow","GetAIArrow"):
                result = _execute(actions,method,{1:self,2:params[0]})
            elif method == "removeMovieclip":
                assert not params
                self["removed"] = True
            elif method == "loadMovie":
                self["movie"], = params
            elif method in ("GetInventoryButton", "GetStartingSquad"):
                result = _execute(actions, method, {1: self, 2 if method == "GetStartingSquad" else 3: params[0]})
            elif method == "SetButtonDataCounts":
                _execute(actions, method, dict(enumerate(params, 1)))
            else:
                raise ValueError("Unexpected call "+method)
            stack.append(result)
        elif op in (0x47, 0x48, 0x49, 0x66):
            b, a = pop(), pop()
            stack.append(str(a)+str(b) if op == 0x47 else a < b if op == 0x48 else a == b)
        elif op == 0x4a:
            value = pop()
            try:
                stack.append(float(value))
            except (TypeError, ValueError):
                stack.append(float("nan"))
        elif op == 0x12:
            stack.append(not pop())
        elif op == 0x50:
            stack.append(pop()+1)
        elif op == 0x3e:
            return pop()
        elif op in (0x99, 0x9d):
            if op == 0x99 or pop():
                pc += struct.unpack("<h", part)[0]
        else:
            raise ValueError(f"Unexpected opcode {op:#x}")
    assert pc == len(code) and not stack


def _commander(raw):
    stock = gfx.get("commanderscreen")
    old, new = _defs(stock), _defs(raw)
    assert e.patch(raw) == raw
    assert old[26] == new[26] and new[21] == e._squad(old[21])
    assert old[18] == new[18] and old[20] == new[20]
    assert len([1 for _, k, d, _ in gfx.tags(raw, 21) if k == 71 and b"FontBody" in d]) == 1
    # Follow the sequential enabled -> disabled transition as a display list.
    active, frames = {}, {}
    for _, kind, data, _ in gfx.tags(new[21], 4):
        if kind == 43:
            state = data[:-1].decode()
        if kind == 26:
            depth = _id(data[1:])
            assert depth not in active
            active[depth] = _id(data[3:])
        if kind == 28:
            del active[_id(data)]
        if kind == 1:
            frames[state] = dict(active)
    assert frames == {"enabled": {1:16, 3:18, 5:225}, "disabled": {1:20, 5:231}}
    for i, char in enumerate((225, 231)):
        assert ("$%d" % (e.BASE+i)).encode() in new[char-2]
        assert all(k in (26, 1, 0) for _, k, _, _ in gfx.tags(new[char], 4))
        assert not any(d[0] & 0x80 for _, k, d, _ in gfx.tags(new[char], 4) if k == 26)
    actions = _actions(raw)
    for name in ("ShowStartingSquad","DisableStartingSquad","HideStartingSquad","GetStartingSquad"):
        assert e._function(actions, name)[1] == e._function(_actions(stock), name)[1]
    slots = {f"Squad{i}":{"Squad":{}} for i in range(14)}
    root = _members("PanelRight.PanelRight.Panels.StartingSquadMovie.StartingSquad", slots)
    for i, (key, slot) in enumerate(slots.items()):
        assert (b"FSCommand:ButtonClicked\0BonusUnit%02d\0" % i) in new[26]
        assert (key.encode()+b"\0") in new[26]
        for how in ("Hide", "Disable", "Show", "Disable", "Hide", "Show"):
            _execute(actions, how+"StartingSquad", {1:root, 3:i, 4:"icon", 5:"description", 6:i, 7:"unit", 8:"225"})
            assert slot["_visible"] == (how != "Hide")
            assert slot["toolTipName"] == ("" if how == "Hide" else "unit")
            if slot["_visible"]:
                assert slot["toolTipCost"] == ("225" if how == "Disable" else "")
                assert slot["Squad"]["movie"] == "img://icon"
                assert frames[slot["frame"]][5] == (225 if how == "Show" else 231)


def _army(raw, modern=True):
    stock = gfx.get("reinforcescreen")
    old, new = _defs(stock), _defs(raw)
    if modern:
        _battle(raw,e._army(stock),239)
    else:
        assert raw == e._army(stock)
    for char in old:
        if char != 75 and not (modern and char in (214,239)):
            assert new[char] == old[char]
    def controls(row):
        return [d for _, k, d, _ in gfx.tags(row,4) if k == 26 and _id(d[1:]) in (1,3,5,13,15)]
    assert len(controls(old[75])) == 5 and controls(old[75]) == controls(new[75])
    for i, name in enumerate(e._NAMES):
        assert name.encode()+b"\0" in new[75]
        assert ("$%d" % (e.BASE+i)).encode() in new[312+4*i]
    actions = _actions(raw)
    callback = "SetInventoryButtonDataCounts"
    assert e._function(actions, callback)[1] == e._function(_actions(stock),callback)[1] + e._indicator()
    old_actions = _actions(stock)
    for fn in ("SetButtonDataCounts","SetForwardBaseButtonDataCounts","GetInventoryButton"):
        assert e._function(actions,fn)[1] == e._function(old_actions,fn)[1]
    def row():
        return {"UnitCounts":{"UnitCount": {}, "UnitMaximum":{}}, **{mark:{"_alpha":0} for mark in e._NAMES}}
    units = {f"Units{i}":row() for i in range(11)}
    root = _members("MainScreen.LeftSidebar.LeftRail.LeftRailPanel.Inventory", units)
    for i, slot in enumerate(units.values()):
        for cur, cap, status in ((0,1,1),(1,1,0),("0","1",1),("1","1",0),(1,2,2),(2,2,0),(0,0,None),
                                 (2,1,None),(0,1,1),(None,1,None),("",1,None),("-",1,None),(-1,1,None)):
            _execute(actions, callback, {1:root, 3:cur, 4:cap, 5:i})
            assert slot["UnitCounts"]["UnitCount"]["text"] == cur
            assert slot["UnitCounts"]["UnitMaximum"]["text"] == cap
            for j, mark in enumerate(e._NAMES):
                assert slot[mark]["_alpha"] == (100 if j == status else 0), (i,cur,cap,mark)
    # A garrison reuses this function but has no marks. Preserve the count.
    units["Units0"] = {"UnitCounts":{"UnitCount": {}, "UnitMaximum":{}}}
    _execute(actions, callback, {1:root, 3:2, 4:5, 5:0})
    assert units["Units0"] == {"UnitCounts":{"UnitCount":{"text":2}, "UnitMaximum":{"text":5}}}
    _execute(actions, callback, {1:root, 3:2, 4:5, 5:14})


def _roads(symbols, anchors):
    from routes7 import line, arc, roads
    nodes = e._attack_positions()
    routes = e._attack_paths(nodes)
    assert len(routes) == 8 and len(nodes) == 5
    assert set(map(frozenset,routes)) == set(map(frozenset,roads(nodes)))
    assert [(_id(d[1:]),_id(d[3:])) for _,k,d,_ in gfx.tags(symbols[644],4)
            if k == 26] == [(1,640),(2,641),(3,642),(4,643)]
    assert all(k in (26,1,0) for _,k,_,_ in gfx.tags(symbols[644],4))
    for symbol,group,width,colour in (
            (641,list(routes.values()),26,"f4f8eaf4"),
            (643,[arc(x,y,2.4) for x,y in nodes.values()],107,"fff9dfff")):
        assert symbols[symbol] == line(symbol,group,width,colour,(0,0))[6:]
    # One opaque fill and no outlines for the entire pointer.
    assert symbols[645][11:19] == bytes.fromhex("0100fffceeff0010")
    def side(a,b,p):
        return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
    for (a,b),path in routes.items():
        assert path == [nodes[a],nodes[b]]
        for x,y in [tuple((a*(100-i)+b*i)/100 for a,b in zip(path[0],path[-1])) for i in range(101)]:
            assert math.dist((512,384),(x,y)) < 195
            hx,hy = anchors["stronghold_tyranids"]
            if "k5_hive" not in (a,b):
                assert abs(hx-x)>28 or abs(hy-y)>28
            for name in nodes:
                px,py = anchors["commander_icon_"+name]
                assert math.dist((x,y),(px,py-61)) > 22
                if name not in (a,b):
                    assert math.dist((x,y),nodes[name]) > 25
    for u_path,v_path in combinations(routes.values(),2):
        for a,b in zip(u_path,u_path[1:]):
            for c,d in zip(v_path,v_path[1:]):
                assert not (side(a,b,c)*side(a,b,d) < 0 and side(c,d,a)*side(c,d,b) < 0)


def _battle(raw, stock, planet):
    assert raw == e._battle(stock,planet)
    old, new = _defs(stock), _defs(raw)
    commander, arrow = planet-25, planet-24
    for symbol in old:
        if symbol in (planet,commander):
            assert new[symbol][4:].startswith(old[symbol][4:-2])
            assert _id(new[symbol][2:]) == _id(old[symbol][2:])+1
        else:
            assert new[symbol] == old[symbol]
    for blank, original in ((634,commander),(639,arrow)):
        assert new[blank][4:] == e._STOP+u(64)+new[original][4:]
    assert b"commander_icon_tyranids_race\0" in new[commander]
    assert b"k5sigil" in new[630]
    assert all(name+b"\0" in new[633] for name in (b"Pulse",b"no_Pulse"))
    # All local references, including the pulse effect, must resolve within
    # this GFX file. The overview uses different character numbers.
    for char in (632,633,634,636,637,638,639,commander):
        for _, k, d, _ in gfx.tags(new[char],4):
            if k == 26 and d[0]&2:
                assert _id(d[3:]) in new

    active, frames = {}, {}
    for _, k, d, _ in gfx.tags(new[planet],4):
        if k == 43:
            name = d[:-1].decode()
        elif k == 26:
            depth = _id(d[1:])
            assert d[0]&2 and depth not in active
            active[depth] = d
        elif k == 28:
            del active[_id(d)]
        elif k == 1:
            frames[name] = dict(active)
    assert list(frames) == ["Kaurava_"+s for s in ("I","II","III","IV","V")]
    assert len(frames["Kaurava_V"]) == 12
    # Each placement here uses selection.place (a five-byte MATRIX).
    slots, anchors = {}, {}
    for d in frames["Kaurava_V"].values():
        assert d[0] == 0x26 and d[-1] == 0 and d[5] >> 1 == 16
        field = d[10:-1].decode()
        char = slots[field] = _id(d[3:])
        if field == "K5Roads":
            assert d == e.place(644,1,0,0,field)[6:]
            continue
        matrix = int.from_bytes(d[5:10],"big")
        x,y = ((matrix >> 17)&65535)/20, ((matrix >> 1)&65535)/20
        # Pin tip, fortress centre or arrow origin on the 1024x768 stage.
        xy = (x+16,y+77) if char == 634 else (x+20,y+20) if char == 637 else (x,y)
        assert math.dist(xy,(512,384)) < 193, (field,xy)
        assert all(math.dist(xy,other) >= 20 for other in anchors.values()), (field,xy)
        anchors[field] = xy
    keys = ("k5_hive","k5_pool","k5_spores","k5_ruins","k5_wastes")
    assert slots == {"stronghold_tyranids":637,"K5Roads":644,
                     **{"commander_icon_"+s:634 for s in keys}, **{"arrow_"+s:639 for s in keys}}
    _roads(new,anchors)
    # Check GFx coordinates against the serialized commander-marker geometry
    # and final camera rotation rather than the generator's world-up formula.
    from world3d import anchor, ids, zoom_pose
    from qa_orbit182 import basis, disk
    eye, rotation = zoom_pose(1)
    for j,key in enumerate(ids):
        body = anchor(j)
        x,y,_ = disk((eye,basis(rotation)),struct.unpack_from("<3f",body,len(body)-12),0)
        x = 512 + .87*(x-512)
        y = 384 + .87*(y-384)
        px,py = e._pin_offset(key)
        if key=="k5_hive": assert math.dist(anchors["stronghold_tyranids"],(x,y)) < .71
        assert math.dist(anchors["commander_icon_"+key],(x+px,y+py)) < .71
        assert 20 < math.dist(anchors["arrow_"+key],(x,y)) < 38

    def script(movie):
        return next(d for _, k, d, _ in gfx.tags(movie,21) if k == 12 and b"SetPlanet\0" in d)
    action, base = script(raw), script(stock)
    for fn in ("SetPlanet","SetArmyStrongholdState","SetTerritoryCommanderIcon","ClearCommanderIcon",
               "ShowMoveArrow","ShowAttackArrow"):
        assert e._function(action,fn)[1] == e._function(base,fn)[1]
    class MemberNames(dict):
        def get(self,key):
            return key
    reference = _members("UIOverlay.TerritoryOverlay",MemberNames())
    for fn, count in (("GetCommanderIcon",31),("GetArrowIcon",31),("GetRaceStronghold",10)):
        for i in [*range(count),-1,36]:
            assert _execute(action,fn,{1:reference,2:i}) == _execute(base,fn,{1:reference,2:i})

    overlay = {slot:{"Icon":{}} for slot in slots}
    root = _members("UIOverlay.TerritoryOverlay",overlay)
    for label in frames:
        _execute(action,"SetPlanet",{1:root,2:label})
        assert overlay["frame"] == label
    for enabled in (False,True):
        _execute(action,"SetArmyStrongholdState",{2:enabled,3:10},root)
        assert overlay["stronghold_tyranids"]["frame"] == ("enabled" if enabled else "disabled")
    for index,key in enumerate(keys,31):
        pin, flag = overlay["commander_icon_"+key], overlay["arrow_"+key]
        for race, pulse in (("guard_race",False),("tyranids_race",True)):
            _execute(action,"SetTerritoryCommanderIcon",{1:root,4:race,6:pulse,7:index})
            assert pin["frame"] == "commander_icon_"+race
            assert pin["Icon"]["frame"] == ("Pulse" if pulse else "no_Pulse")
        for mode in ("Move","Attack"):
            _execute(action,"Show"+mode+"Arrow",{1:root,3:index})
            assert flag["frame"] == mode.lower()
    _execute(action,"ClearCommanderIcons",{1:root})
    _execute(action,"ClearArrows",{1:root})
    assert all(overlay[key]["frame"] == "disabled" for key in slots if key.startswith(("commander_","arrow_")))
    assert overlay["K5Roads"] == {"Icon":{}}
    assert overlay["stronghold_tyranids"]["frame"] == "enabled"


def _overview(raw):
    """A commander leaving K5 must disappear from its previous territory.
    Test the three display lists through their own AVM1 reset operations."""
    script = next(d for _, k, d, _ in gfx.tags(raw,21) if k == 12 and b"GetCommanderIcon\0" in d)
    class Slots(dict):
        def get(self,key):
            return self.setdefault(key,{"action":{}})
    fill = Slots(attackarrows=Slots())
    root = _members("UIOverlay.Fill",fill)
    def slots(method):
        cells = [_execute(script,method,{1:root,2:i}) for i in range(36)]
        assert len(set(map(id,cells))) == 36 and None not in cells
        return cells
    commanders = slots("GetCommanderIcon")
    attacks = slots("GetAttackArrow")
    ai = slots("GetAIArrow")
    _execute(script,"ClearCommanderIcons",{1:root})
    _execute(script,"ClearAttackArrows",{1:root})
    for i in range(36):
        assert commanders[i]["frame"] == "disabled"
        assert attacks[i]["action"]["removed"] is True
        assert ai[i]["frame"] == "blank"


def check(data):
    if not __debug__:
        raise RuntimeError("Run honour guard tests without -O")
    _commander((data/e.COMMANDER).read_bytes())
    marker = data.parents[1]/"k5-build.txt"
    modern = not marker.is_file() or not marker.read_text("ascii").startswith(("0.17.","0.18."))
    _army((data/e.ARMY).read_bytes(),modern)
    if modern:
        _overview((data/e.SWF/"metamap.gfx").read_bytes())
        _battle((data/e.RESOLVE).read_bytes(),gfx.get("autoresolve"),71)
        print("ATTACK PASS - 2 movies, 5 planet labels, 8 roads, 5 nodes, 36 territory slots, 10 races, native resets")
    for lang in ("Russian","English"):
        lines = (data.parent/"Locale"/lang/"K5.ucs").read_text("utf16").splitlines()
        for key, text in e.strings(lang).items():
            assert [v for v in lines if v.startswith(str(key)+"\t")] == [f"{key}\t{text}"]
    print("ELITE PASS - 14 native commander slots, 11 army rows, 84 frame + 143 count transitions, 2 locales")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
