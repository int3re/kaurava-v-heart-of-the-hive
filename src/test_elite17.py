"""Offline test of honour-guard frame, tooltip and counter callbacks in staged GFX."""
from pathlib import Path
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


def _execute(actions, name, args):
    """Run actual AVM1 bodies. Only one movie load and timeline stop are mocked."""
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
        elif op == 0x52:
            method, self, count = pop(), pop(), pop()
            params = [pop() for _ in range(count)]
            result = None
            if method == "gotoAndStop":
                self["frame"], = params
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


def _army(raw):
    stock = gfx.get("reinforcescreen")
    old, new = _defs(stock), _defs(raw)
    assert raw == e._army(stock)
    for char in old:
        if char != 75:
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


def check(data):
    if not __debug__:
        raise RuntimeError("Run honour guard tests without -O")
    _commander((data/e.COMMANDER).read_bytes())
    _army((data/e.ARMY).read_bytes())
    for lang in ("Russian","English"):
        lines = (data.parent/"Locale"/lang/"K5.ucs").read_text("utf16").splitlines()
        for key, text in e.strings(lang).items():
            assert [v for v in lines if v.startswith(str(key)+"\t")] == [f"{key}\t{text}"]
    print("ELITE PASS - 14 native commander slots, 11 army rows, 84 frame + 143 count transitions, 2 locales")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
