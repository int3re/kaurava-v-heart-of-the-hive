"""Offline tests for compiled GFX callbacks, using the existing HP interpreter."""
import struct
import sys
from pathlib import Path

import damage15
import gfx
import health13
from selection import push, u
from test_health13 import _function, _run


def _actions(raw):
    return next(d for _, k, d, _ in gfx.tags(raw, 21) if k == 12 and b"_raceIDS" in d)


def _panel(raw, movie):
    sprite = damage15._PANELS[movie][0]
    return next(d for _, k, d, _ in gfx.tags(raw, 21) if k == 39 and d[:2] == u(sprite))


def _hover(record, root):
    """Read both jump destinations in the actual rollover handler."""
    at = record.index(push("_root") + b"\x1c")
    length, = struct.unpack_from("<I", record, at-4)
    assert record[at+length:at+length+4] == b"\0\x40\0\0"
    script = record[at:at+length]
    pc, stack = 0, []
    while pc < len(script):
        opcode = script[pc]
        pc += 1
        if opcode >= 128:
            size, = struct.unpack_from("<H", script, pc)
            data = script[pc+2:pc+2+size]
            pc += 2+size
        if opcode == 0x96:
            while data:
                if data[0] == 0:
                    value, _, data = data[1:].partition(b"\0")
                    stack.append(value.decode())
                else:
                    assert data[0] == 7
                    stack.append(int.from_bytes(data[1:5], "little"))
                    data = data[5:]
        elif opcode == 0x1C:
            assert stack.pop() == "_root"
            stack.append(root)
        elif opcode == 0x4E:
            field = stack.pop()
            stack.append(stack.pop().get(field))
        elif opcode == 0x9D:
            if stack.pop():
                pc += int.from_bytes(data, "little")
        elif opcode == 0x99:
            pc += int.from_bytes(data, "little")
        elif opcode == 0x52:
            assert stack[1:] == [1, root, "ActivateTextToolTip"]
            assert script[pc:] == b"\x17\0"
            return stack[0]
        else:
            raise AssertionError(opcode)
    raise AssertionError("no tooltip call")


def _layout(movie, raw):
    _, fields = damage15._PANELS[movie]
    stock = _panel(gfx.get(movie), movie)
    built = _panel(raw, movie)
    assert built[:4] == stock[:4]
    children = list(gfx.tags(built, 4))
    stock_children = list(gfx.tags(stock, 4))
    assert len(children) == len(stock_children) + 2
    tips = []
    for i, (_, _, text_id, depth, tooltip) in enumerate(fields):
        _, _, original, custom = damage15._names(i)
        clone = next(d for _, k, d, _ in gfx.tags(raw, 21) if k == 37 and d[:2] == u(200+i))
        assert clone.endswith(("$%d\0" % (18145392+i)).encode())
        before = next(d for _, k, d, _ in stock_children if k == 26 and d[3:5] == u(text_id))
        named = next(d for _, k, d, _ in children if k == 26 and d[3:5] == u(text_id))
        assert named == b"\x26" + before[1:] + original.encode() + b"\0"
        dup = next(d for _, k, d, _ in children if k == 26 and d[3:5] == u(200+i))
        assert dup.startswith(b"\x2e" + u(depth) + u(200+i) + before[5:])
        assert dup.endswith(custom.encode() + b"\0")
        hover = next(d for _, k, d, _ in children if k == 26 and tooltip.encode() in d)
        old = next(d for _, k, d, _ in stock_children if k == 26 and tooltip.encode() in d)
        # Deepest trigger remains above the new label, in the same position.
        assert int.from_bytes(hover[1:3], "little") > depth
        assert hover[:old.index(b"\x96\x16\0\0$")-4] == old[:old.index(b"\x96\x16\0\0$")-4]
        assert hover.endswith(old[old.index(b"\0\x40\0\0\x31\0\0\0"):])
        assert _hover(hover, {}) == tooltip
        tips.append(hover)
    return tips


def check(data):
    values = damage15.profile(data)
    assert values == ("100-150", "176-200")
    for lang in ("Russian", "English"):
        text = damage15.strings(lang)
        assert set(text) == set(range(18145392, 18145396))
        assert all(len(text[k]) <= 16 for k in (18145392, 18145393))
        assert "50–100" in text[18145394] and "22–25" in text[18145395]
        loc = data.parent / "Locale" / lang / "K5.ucs"
        if loc.exists():
            lines = loc.read_text("utf16").splitlines()
            assert all(lines.count(f"{key}\t{line}") == 1 for key, line in text.items())
    scenarios = 0
    for movie, (end, hp_reg, names) in health13._STATS.items():
        path = data / health13.gearwide12.DIRECTORY / (movie + ".gfx")
        raw = path.read_bytes()
        assert health13._patch(raw, movie, health13._ranges(data), values) == raw
        tips = _layout(movie, raw)
        actions = _actions(raw)
        size, count = struct.unpack_from("<HH", actions, 1)
        pool = actions[5:size+3].decode().split("\0")[:-1]
        assert len(pool) == count
        icon = _function(actions, health13._RACE_PARAM)
        original = _function(_actions(gfx.get(movie)), health13._RACE_PARAM)
        assert icon.startswith(original)
        icon = icon[len(original):]
        stats = _function(actions, end)
        fields = damage15._PANELS[movie][1]
        import balance185
        before, after = (4010, 5200) if (data / balance185.TUNING).is_file() else (5010, 6500)
        import brood186
        if brood186.present(data):
            # One personal health row on Normal, while Tyranid-only UI damage
            # overrides still follow the same callbacks as the stock HUD.
            before, after = 4002, 5200
            if (data.parents[1]/"k5-build.txt").read_text("ascii").strip() in ("0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
                after = 2600
        for race in ("tyranids_race", "guard_race", "tau_race"):
            for melee in (0, "0", "0.0", "71-78", 73, "—"):
                for ranged in (0, "0", "0.0", 87, "—"):
                    for sequence in ("is", "si", "isi", "sis"):
                        panel = {s: {} for s in pool}
                        args = {i: i+12 for i in range(2, 8)}
                        args[hp_reg] = before
                        for i, (_, reg, *_) in enumerate(fields):
                            args[reg] = (melee, ranged)[i]
                            _, _, native, extra = damage15._names(i)
                            panel[native] = {"_visible": True}
                            panel[extra] = {"_alpha": 0}
                        root = {names[0]: {names[1]: panel}}
                        for action in sequence:
                            if action == "i":
                                _run(icon, pool, {1: root, 3: race})
                            else:
                                _run(stats, pool, {**args, 1: root})
                        for step, turn in enumerate((race, "eldar_race", "tyranids_race")):
                            if step:
                                _run(icon, pool, {1: root, 3: turn})
                            nid = turn == "tyranids_race"
                            assert panel[names[2]]["text"] == (after if nid else before)
                            for i, (name, register, _, _, tip) in enumerate(fields):
                                raw_value = args[register]
                                swap = nid and raw_value in (0, "0", "0.0")
                                _, _, native, extra = damage15._names(i)
                                assert panel[native]["_visible"] == (not swap)
                                assert panel[extra]["_alpha"] == (100 if swap else 0)
                                assert panel[name]["text"] == (values[i] if swap else raw_value)
                                assert _hover(tips[i], root) == ("$%d" % (18145394+i) if swap else tip)
                            scenarios += 1
                        # Same race, a fresh stats event supplying a real value for
                        # one row only. A stale base label must not persist.
                        args[fields[0][1]], args[fields[1][1]] = 98, 0
                        _run(stats, pool, {**args, 1: root})
                        assert panel[fields[0][0]]["text"] == 98
                        assert panel[fields[1][0]]["text"] == values[1]
                        assert _hover(tips[0], root) == fields[0][-1]
                        assert _hover(tips[1], root) == "$18145395"
                        scenarios += 1
    print("AVM1 DAMAGE PASS -", scenarios, "callback scenarios, captions and hover text on both screens")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
