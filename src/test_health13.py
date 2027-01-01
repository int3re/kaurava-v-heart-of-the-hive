"""Exercise the HP callbacks with actual staged GFX files. No running game needed."""
import struct
import sys
from pathlib import Path

import gfx
import health13


def _function(actions, last_argument):
    p = actions.index(last_argument) + len(last_argument)
    size, = struct.unpack_from("<H", actions, p)
    assert actions[p+size+2] == 0x4F  # SetMember after DefineFunction2
    return actions[p+2:p+size+2]


def _run(script, pool, registers):
    """Interpreter for the AVM1 subset in the shipped stat setters and our delta."""
    i, stack = 0, []
    while i < len(script):
        opcode = script[i]
        i += 1
        if opcode >= 128:
            length, = struct.unpack_from("<H", script, i)
            data = script[i+2:i+2+length]
            i += 2+length
        if opcode == 0x96:  # Push
            p = 0
            while p < len(data):
                kind = data[p]
                p += 1
                if kind == 0:
                    end = data.index(b"\0", p)
                    stack.append(data[p:end].decode())
                    p = end + 1
                elif kind == 7:
                    stack.append(struct.unpack_from("<i", data, p)[0])
                    p += 4
                elif kind in (4, 8):
                    stack.append((registers if kind == 4 else pool)[data[p]])
                    p += 1
                else:
                    raise ValueError(f"Unknown push type {kind}")
        elif opcode == 0x4E:
            field = stack.pop()
            stack.append(stack.pop().get(field))
        elif opcode == 0x4F:
            value, field, node = stack.pop(), stack.pop(), stack.pop()
            node[field] = value
        elif opcode == 0x4A:
            try:
                stack.append(float(stack.pop()))
            except (TypeError, ValueError):
                stack.append(float("nan"))
        elif opcode == 0x49:
            stack.append(stack.pop() == stack.pop())
        elif opcode == 0x11:
            a, b = stack.pop(), stack.pop()
            stack.append(bool(a or b))
        elif opcode == 0x12:
            stack.append(not stack.pop())
        elif opcode == 0x9D:
            if stack.pop():
                i += struct.unpack("<h", data)[0]
        else:
            raise ValueError(f"Unknown instruction {opcode:#x}")
    assert not stack and i == len(script)


def check(data):
    health13.check(data)
    scenarios = 0
    for movie, (end, hp_reg, names) in health13._STATS.items():
        path = data / health13.gearwide12.DIRECTORY / (movie + ".gfx")
        src = gfx.get(movie)
        dst = path.read_bytes()
        def root(raw):
            return next(q for _, k, q, _ in gfx.tags(raw, 21) if k == 12 and b"_raceIDS" in q)
        actions = root(dst)
        length, count = struct.unpack_from("<HH", actions, 1)
        pool = actions[5:length+3].decode().split("\0")[:-1]
        assert len(pool) == count
        original_icon = _function(root(src), b"_raceIDS\0")
        icon = _function(actions, b"_raceIDS\0")
        assert icon.startswith(original_icon)
        # Skip only the original loadMovie call. Run the entire native stats
        # function, including writes to kills, conquests, damage and points.
        icon = icon[len(original_icon):]
        stats = _function(actions, end)
        stock = _function(root(src), end)
        assert stats.startswith(stock)
        hp_field = names[2]
        tests = {2500:2500, 2503:2500, 2505:3250, 2508:3250,
                 5000:5000, 5006:5000, 5010:6500, 5016:6500,
                 6250:6250, 6257:6250, 6258:6250, 6259:6250,
                 6262:8125, 6263:8125, 6265:8125, 6270:8125, 6274:8125,
                 6457:6457, 6500:6500, 8125:8125, 0:0, "—":"—"}
        import balance185
        if (data / balance185.TUNING).is_file():
            tests = {2000:2000, 2003:2000, 2005:2600, 2008:2600,
                     4000:4000, 4006:4000, 4010:5200, 4016:5200,
                     5000:5000, 5007:5000, 5008:5000, 5009:5000,
                     5012:6500, 5013:6500, 5015:6500, 5020:6500, 5024:6500,
                     2505:2505, 4012:4012, 5010:5010, 6250:6250,
                     6263:6263, 5200:5200, 6500:6500, 0:0, "—":"—"}
        import brood186
        if brood186.present(data):
            tests = {2000:2000, 2001:2600, 2003:2000, 2004:2600,
                     4000:4000, 4002:5200, 4006:4000, 4008:5200,
                     5000:5000, 5002:6500, 5003:6500,
                     5007:5000, 5008:5000, 5009:5000, 5010:6500, 5012:6500,
                     2005:2005, 4010:4010, 5015:5015, 5024:5024,
                     2505:2505, 6250:6250, 5200:5200, 6500:6500, 0:0, "—":"—"}
        if (data.parents[1]/"k5-build.txt").read_text("ascii").strip() in ("0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
            tests = {2000:2000,2001:2600,2003:2000,2004:2600,
                     2500:2500,2501:3250,2502:3250,2503:2500,2504:2500,2505:3250,
                     4000:2000,4002:2600,4006:2000,4008:2600,
                     5000:2500,5002:3250,5003:3250,5007:2500,5008:2500,5009:2500,
                     5010:3250,5012:3250,2600:2600,3250:3250,0:0,"—":"—"}
        for race in ("tyranids_race", "tau_race", "space_marine_race"):
            for value, expected in tests.items():
                for raw in (value, str(value)):
                    for sequence in ("is", "si", "isi", "sis"):
                        panel = {s: {} for s in pool}
                        root_clip = {names[0]: {names[1]: panel}}
                        ordinary = {s: {} for s in pool}
                        args = {i: i+12 for i in range(2, 8)}
                        args[hp_reg] = raw
                        _run(stock, pool, {**args, 1: {names[0]: {names[1]: ordinary}}})
                        for item in sequence:
                            if item == "i":
                                _run(icon, pool, {1: root_clip, 3: race})
                            else:
                                _run(stats, pool, {**args, 1: root_clip})
                        if race == "tyranids_race":
                            assert str(panel[hp_field]["text"]) == str(expected), (movie, raw, sequence)
                            _run(icon, pool, {1: root_clip, 3:"tau_race"})
                        assert panel == ordinary, (movie, raw, sequence)
                        scenarios += 1
    print("AVM1 HEALTH PASS -", scenarios, "callback scenarios")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
