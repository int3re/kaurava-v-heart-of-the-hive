"""Display actual Soulstorm honour-guard state, without handling purchases.

Call patch(source) on commanderscreen inside health13._patch before the
damage captions. Call build(data) for reinforcescreen and autoresolve and
merge strings(lang) into K5.ucs. The two attack views share the same planet
callback contract. Inventory counters belong to reinforcescreen only.
"""
from pathlib import Path
import math
import struct

import gfx
from selection import block, bound, label, mat, num, packbits, place, push, tag, u

SWF = Path("art/ui/swf")
COMMANDER = SWF / "commanderscreen.gfx"
ARMY = SWF / "reinforcescreen.gfx"
RESOLVE = SWF / "autoresolve.gfx"
BASE = 18145901
_NAMES = ("k5Full", "k5Empty", "k5Partial")
_COLORS = (("76dfadff", "0a3327fa", "dbffebff"),
           ("e2ad65ff", "371e0bfa", "ffe3b4ff"),
           ("97dceaff", "123342fa", "dbf6ffff"))
_END = u(64) + u(0)  # ShowFrame, End
_SYMBOLS = (2, 22, 32, 34, 37, 39, 75, 83, 1001)


def strings(lang):
    return dict(enumerate({
        "Russian": ("Нанят", "Не нанят", "Частично"),
        "English": ("Hired", "Not hired", "Partial"),
    }[lang], BASE))


def _id(data):
    return int.from_bytes(data[:2], "little")


def _finish(raw):
    return raw[:4] + struct.pack("<I", len(raw)-8) + raw[8:]


def _records(raw, reserved):
    if not raw.startswith(b"GFX\x08") or _finish(raw) != raw:
        raise ValueError("Invalid honour guard GFX")
    records = list(gfx.tags(raw, 21))
    used = {_id(d) for _, k, d, _ in records if k in _SYMBOLS}
    if used.intersection(reserved):
        raise ValueError("Honour guard symbol collision")
    return records


def _card(i):
    """Decorate the portrait above loadMovie. Local x/y 18..410 remains
    inside both 256px portrait transforms, keeping the hit region unchanged.
    No mouse handlers or focusable controls are added.
    """
    base = 220 + 6*i
    line, bg, fg = _COLORS[i]
    definitions = block(base, 392, 8, line) + block(base+1, 8, 392, line)
    definitions += block(base+2, 392, 99, bg)
    definitions += label(base+3, 382, 88, 60, "$%d" % (BASE+i), fg, font=85)
    layers = b""
    if i == 1:
        definitions += block(base+4, 392, 392, "0b09137b")
        layers = place(base+4, 1, 18, 18)
    layers += place(base+2, 2, 18, 303) + place(base+3, 3, 23, 309)
    layers += place(base, 4, 18, 18) + place(base, 5, 18, 402)
    layers += place(base+1, 6, 18, 18) + place(base+1, 7, 402, 18)
    return definitions + tag(39, u(base+5) + u(1) + layers + _END)


def _squad(sprite):
    # ShowStartingSquad -> enabled, cost cleared. DisableStartingSquad ->
    # disabled, retail price tooltip. HideStartingSquad hides this whole clip.
    records = list(gfx.tags(sprite, 4))
    if ([t for _, k, t, _ in records if k == 43] != [b"enabled\0", b"disabled\0"]
        or [(t[1:5], t.endswith(b"Squad\0")) for _, k, t, _ in records if k == 26] !=
            [(u(1)+u(16), False), (u(3)+u(18), True), (u(1)+u(20), True)]):
        raise ValueError("Unexpected commander squad frames")
    first, second = [j for j, k, _, _ in records if k == 1]
    return (sprite[:first] + place(225, 5, 0, 0) + u(64) + tag(28, u(5))
            + sprite[first+2:second] + place(231, 5, 0, 0) + sprite[second:])


def patch(raw):
    """Only replace the frame contents. Preserve the 14 retail hit targets,
    panel motion, tooltips, costs, and the original Show/Disable/Hide calls.
    """
    if b"$18145901\0" in raw and b"$18145902\0" in raw:
        return raw
    records = _records(raw, range(220, 232))
    at, _, sprite, start = next(r for r in records if r[1] == 39 and _id(r[2]) == 21)
    # This stock FontBody import follows the card in the same frame.
    # Move the exact import once, ahead of the first new text field.
    fi, _, font, fp = next(r for r in records if r[1] == 71 and r[2].startswith(b"FontBody.swf\0"))
    end = fp + len(font)
    if not font.endswith(u(85)+b"FontBody\0") or not at < fi < next(j for j, k, _, _ in records if k == 1):
        raise ValueError("Unexpected commander font order")
    return _finish(raw[:at] + raw[fi:end] + _card(0) + _card(1) + tag(39, _squad(sprite))
                   + raw[start+len(sprite):fi] + raw[end:])


def _army_tag(i):
    """Neutral initial state. The retail counter callback reveals one tag."""
    base = 310 + 4*i
    line, bg, fg = _COLORS[i]
    definitions = block(base, 133, 20, bg) + block(base+1, 3, 20, line)
    definitions += label(base+2, 124, 22, 15, "$%d" % (BASE+i), fg, font=68)
    layers = place(base, 1, 0, 0) + place(base+1, 2, 0, 0) + place(base+2, 3, 5, -2)
    definitions += tag(39, u(base+3) + u(1) + layers + _END)
    hidden = packbits("01" + num(10, 4) + num(256, 10)*3 + num(0, 10))
    child = tag(26, b"\x2e" + u(10+i) + u(base+3) + mat(59, 33) + hidden
                + _NAMES[i].encode("ascii") + b"\0")
    return definitions, child


def _row(sprite):
    # Only the 11 honour-guard rows use sprite 75. Separate garrison/building
    # rows retain sprite 254 and never receive any status text. Move the two
    # number fields up by ten units. Touch neither +/- nor any tooltip zones.
    edits = []
    for at, kind, child, start in gfx.tags(sprite, 4):
        if kind != 26:
            continue
        if child == b"\x26"+u(7)+u(70)+bytes.fromhex("1896a258")+b"Cost\0":
            edits.append((at, start+len(child), place(70, 7, 60, 5, "Cost")))
        elif child == b"\x26"+u(9)+u(74)+bytes.fromhex("1aac302b00")+b"UnitCounts\0":
            marks = b"".join(_army_tag(i)[1] for i in range(3))
            edits.append((at, start+len(child), place(74, 9, 138, -6, "UnitCounts")+marks))
        elif 10 <= _id(child[1:]) <= 12:
            raise ValueError("Army status depth collision")
    if len(edits) != 2:
        raise ValueError("Unexpected cost/count clips")
    for start, end, change in reversed(edits):
        sprite = sprite[:start] + change + sprite[end:]
    return sprite


def _indicator():
    # SetInventoryButtonDataCounts just sent r2 (widget), r3 (current)
    # and r4 (maximum) to the retail renderer. Never infer a hire from a
    # price, influence, unlocked territory, button or image.
    def when(test, body):
        return test + b"\x12\x9d\x02\0" + u(len(body)) + body

    def reg(i):
        return b"\x96\x02\x00\x04" + bytes([i])

    def mark(i):
        return reg(2) + push(_NAMES[i]) + b"\x4e"

    def alpha(i, n):
        return mark(i) + push("_alpha") + push(n) + b"\x4f"

    current, maximum = reg(3)+b"\x4a", reg(4)+b"\x4a"
    clear = b"".join(alpha(i, 0) for i in range(3))
    valid = when(current+maximum+b"\x49", alpha(0, 100))
    valid += when(current+push(0)+b"\x49", alpha(1, 100))
    valid += when(push(0)+current+b"\x48", when(current+maximum+b"\x48", alpha(2, 100)))
    # An empty counter is unknown, not zero. String "0" remains valid.
    valid = when(reg(3)+push("")+b"\x47"+push("")+b"\x49\x12", valid)
    valid = when(reg(3)+b"\x96\x01\0\x02\x49\x12", valid)
    update = clear + when(push(0)+maximum+b"\x48", valid)
    for i in range(3):
        update = when(mark(i), update)
    return when(reg(2), update)


def _function(actions, name):
    """Return size-field offset and AVM1 body for a retail DefineFunction2."""
    n = _id(actions[1:])
    pool = actions[5:n+3].decode().split("\0")[:-1]
    index = pool.index(name)
    key = b"\x08"+bytes([index]) if index < 256 else b"\x09"+u(index)
    marker = b"\x96"+u(len(key))+key+b"\x8e"
    if actions.count(marker) != 1:
        raise ValueError("Missing or ambiguous "+name)
    p = actions.index(marker) + len(marker)
    offset = p + _id(actions[p:])
    end = offset + 2 + _id(actions[offset:])
    if actions[end] != 0x4f:
        raise ValueError("Unexpected function terminator "+name)
    return offset, actions[offset+2:end]


def _army(raw):
    records = _records(raw, range(310, 322))
    at, _, sprite, body = next(r for r in records if r[1] == 39 and _id(r[2]) == 75)
    if not any(j < at and k == 71 and t.endswith(u(68)+b"FontBody\0") for j,k,t,_ in records):
        raise ValueError("Missing army FontBody")
    start, _, actions, ap = next(r for r in records if r[1] == 12 and b"SetInventoryButtonDataCounts\0" in r[2])
    offset, code = _function(actions, "SetInventoryButtonDataCounts")
    if not (ap+len(actions) <= at and len(code) == 40 and
            actions[:offset].endswith(b"\x05index\0\x03unitCount\0\x04unitMax\0")):
        raise ValueError("Unexpected inventory callback")
    after_actions = ap + len(actions)
    augmented = code + _indicator()
    actions = actions[:offset] + u(len(augmented)) + augmented + actions[offset+2+len(code):]
    definitions = b"".join(_army_tag(i)[0] for i in range(3))
    return _finish(raw[:start] + tag(12, actions) + raw[after_actions:at]
                   + definitions + tag(39, _row(sprite)) + raw[body+len(sprite):])


_STOP = tag(12, b"\x07\0")


def _attack_positions():
    """Project the actual five commander markers in the attack camera.

    The GFx stage measures 1024 x 768 even with the widescreen side rails.
    Inset along the camera rays on screen to leave the rim clear for the
    pointer tips. Geometry order differs from .ter / callback order.
    """
    import world3d as w
    eye, _ = w.zoom_pose(1)
    forward = w.unit(w.add(w.C, w.mul(eye, -1)))
    right = w.unit(w.cross((0, 1, 0), forward))
    up = w.cross(forward, right)
    result = {}
    for j, name in enumerate(w.ids):
        point = w.add(w.C, w.mul(w.norm(j, .5, .68), w.R + .025))
        delta = w.add(point, w.mul(eye, -1))
        def dot(axis):
            return sum(a*b for a, b in zip(delta, axis))
        scale = .84 * 384 / math.tan(.89884454/2) / dot(forward)
        # Leave space for the crest and for the pass along the western rim.
        dx = {"k5_hive":35, "k5_pool":12, "k5_ruins":12}.get(name,0)
        result[name] = (round(512 + scale * dot(right))+dx, round(384 - scale * dot(up)))
    return result


def _attack_paths(nodes):
    """Same eight undirected edges as the overview. Route the long passes
    along opposite limbs so that no two paths cross at a fictitious junction.
    """
    from routes7 import curve
    controls = {
        ("hive","pool"): ((470,258),(428,268)),
        ("hive","spores"): ((520,286),(527,316)),
        ("hive","ruins"): ((479,304),(445,396)),
        ("hive","wastes"): ((711,219),(687,529)),
        ("pool","ruins"): ((402,324),(412,407)),
        ("spores","wastes"): ((567,386),(544,448)),
        ("pool","wastes"): ((252,432),(376,530)),
        ("spores","ruins"): ((440,314),(443,431)),
    }
    return {("k5_"+a,"k5_"+b):curve(nodes["k5_"+a],*via,nodes["k5_"+b])[::4]
            for (a,b),via in controls.items()}


def _attack_roads():
    from routes7 import arc, line, clip
    nodes = _attack_positions()
    paths = list(_attack_paths(nodes).values())
    dots = [arc(x,y,2.4) for x,y in nodes.values()]
    # Native stage units are 20 twips. A dark bed keeps the light paths
    # readable across both white ice and dark rock at the pole.
    definitions = line(640,paths,68,"102031ea",(0,0)) + line(641,paths,26,"f4f8eaf4",(0,0))
    definitions += line(642,dots,164,"111e2bf8",(0,0)) + line(643,dots,107,"fff9dfff",(0,0))
    return definitions + clip(644,b"".join(place(i,i-639,0,0) for i in range(640,644)))


def _attack_tip():
    # A single closed, solid DefineShape3 triangle. Three thin nested strokes
    # work at overview scale but leave holes when magnified on the attack map.
    bits = "000101"+num(16,5)+num(240,16)+num(340,16)+"1"
    for dx,dy in ((160,0),(-80,220),(-80,-220)):
        bits += "11"+num(14,4)+"1"+num(dx,16)+num(dy,16)
    return tag(32,u(645)+bound(32,32)+b"\x01\0"+bytes.fromhex("fffceeff")+
               b"\x00\x10"+packbits(bits+"000000"))


def _attack_art(pulse):
    """Reuse our map pin and sigil. Pulse graphics referenced by a retail
    movie are local to it, so never import metamap's timeline or flash IDs.
    """
    import routes7
    old = {(k, _id(d)):d for _, k, d, _ in gfx.tags(gfx.get("metamap"), 21)
           if k in (1001, 2, 39)}
    art = b"".join(_attack_tip() if _id(d) == 645 else tag(k,d)
                   for _, k, d, _ in gfx.tags(routes7.hive(old))
                   if _id(d) in (630,631,632,635,636,645,646,647))
    art += _attack_roads()
    def layer(char, factor, x, y):
        # A fourfold crest needs more bits than the small overview pins.
        transform = packbits("1"+num(20,5)+num(round(65536*factor),20)*2+
                             "0"+num(16,5)+num(20*x,16)+num(20*y,16))
        return tag(26, b"\x06"+u(1)+u(char)+transform)
    # Keep the centre under the stock Pulse highlight and tip 77px below
    # the clip origin, including when a Tyranid army visits planets I-IV.
    art += routes7.clip(638, layer(632, 3.4, -38, -18))
    ref = b"\x06"+u(1)+u(_id(pulse)-3)+b"\0"
    if pulse.count(ref) != 1 or b"no_Pulse\0" not in pulse:
        raise ValueError("Unexpected commander pulse template")
    art += tag(39, u(633)+pulse[2:].replace(ref,b"\x06"+u(1)+u(638)+b"\0"))
    # A fallen Hive must not display a different faction's disabled artwork.
    return art + tag(39, u(637)+u(2)+_STOP+tag(43,b"enabled\0")+
                     layer(636,4,32,32)+u(64)+tag(28,u(1))+
                     _STOP+tag(43,b"disabled\0")+_END)


def _attack_frame(sprite):
    """Preserve the complete retail timeline, then clear ALL surviving
    depths before the fifth planet. This includes the unnamed gate bitmap.
    """
    active, labels = set(), []
    for _, kind, data, _ in gfx.tags(sprite,4):
        if kind == 26:
            active.add(_id(data[1:]))
        elif kind == 28:
            active.remove(_id(data))
        elif kind == 43:
            labels.append(data)
    if (_id(sprite[2:]) != 4 or not sprite.endswith(_END) or
        labels != [b"Kaurava_"+k+b"\0" for k in (b"I",b"II",b"III",b"IV")]):
        raise ValueError("Unexpected retail planet timeline")
    clear = b"".join(tag(28,u(depth)) for depth in sorted(active))
    positions = _attack_positions()
    hx, hy = positions["k5_hive"]
    # Routes sit under every marker. Leave room for both army and arrow
    # beside a shared node when attacking a defended province.
    items = place(644,1,0,0,"K5Roads") + place(637,2,hx-105,hy-46,"stronghold_tyranids")
    for i, (name, (x, y)) in enumerate(positions.items()):
        items += place(634,3+i,x-29,y-87,"commander_icon_"+name)
        items += place(639,8+i,x+6,y-20,"arrow_"+name)
    return (sprite[:2]+u(5)+sprite[4:-2]+clear+_STOP+
            tag(43,b"Kaurava_V\0")+items+_END)


def _attack_actions(actions):
    # SetPlanet already calls UIOverlay.TerritoryOverlay.gotoAndStop(name).
    # Only the lookup tables and their two clearing loops are incomplete.
    from metamap import order
    def reg(i):
        return b"\x96\x02\x00\x04"+bytes([i])
    for name, prefix in (("GetCommanderIcon","commander_icon_"), ("GetArrowIcon","arrow_"),
                         ("GetRaceStronghold","stronghold_")):
        offset, code = _function(actions,name)
        stronghold = name == "GetRaceStronghold"
        arg = b"_index\0" if stronghold else b"_territoryIndex\0"
        if not (actions[:offset].endswith(b"\x02"+arg) and code.startswith(reg(2))):
            raise ValueError("Unexpected argument for "+name)
        extra = b""
        for index, key in ([(10,"tyranids")] if stronghold else enumerate(order,31)):
            body = reg(1)+push("UIOverlay")+b"\x4e"+push("TerritoryOverlay")+b"\x4e"
            body += push(prefix+key.lower())+b"\x4e\x3e"
            extra += reg(2)+push(index)+b"\x49\x12\x9d\x02\0"+u(len(body))+body
        actions = actions[:offset]+u(len(code)+len(extra))+extra+actions[offset+2:]
    return expand_resets(actions,"ClearArrows")


def expand_resets(actions, arrows):
    """Keep the original loops, including their branch offsets. Each must
    clear the same five extra slots supported by the territory lookups."""
    for name in ("ClearCommanderIcons",arrows):
        offset, code = _function(actions,name)
        test = b"\x96\x07\0\x04\x02\x07"+u(31)+u(0)+b"\x48"
        if code.count(test) != 1:
            raise ValueError("Unexpected loop bound for "+name)
        code = code.replace(test,test[:6]+u(36)+test[8:])
        actions = actions[:offset+2]+code+actions[offset+2+len(code):]
    return actions


def _battle(raw, planet):
    records = _records(raw,range(630,648))
    sprites = {_id(d):d for _, k, d, _ in records if k == 39}
    commander, arrow, pulse = planet-25, planet-24, planet-50
    movie = bytearray(raw[:21])
    patched = []
    for at, kind, data, start in records:
        if kind == 12 and b"SetPlanet\0" in data:
            movie += tag(12,_attack_actions(data))
            patched.append("actions")
        elif kind == 39 and _id(data) in (commander,arrow):
            mobile = _id(data) == commander
            if _id(data[2:]) != (10 if mobile else 3) or not data.endswith(b"disabled\0"+_END):
                raise ValueError("Unexpected attack pin timeline")
            if mobile:
                movie += _attack_art(sprites[pulse])
                data = (data[:2]+u(11)+data[4:-2]+_STOP+tag(43,b"commander_icon_tyranids_race\0")
                        +place(633,1,0,0,"Icon")+_END)
                movie += tag(39,data)
            else:
                movie += raw[at:start+len(data)]
            # K5 slots must stay empty until their individual callback.
            movie += tag(39,u(634 if mobile else 639)+u(_id(data[2:])+1)+_STOP+u(64)+data[4:])
            patched.append(_id(data))
        elif kind == 39 and _id(data) == planet:
            movie += tag(39,_attack_frame(data))
            patched.append(planet)
        else:
            movie += raw[at:start+len(data)]
    if len(patched) != 4 or set(patched) != {"actions", commander, arrow, planet}:
        raise ValueError("Incomplete attack overlay")
    return _finish(bytes(movie))


def build(data):
    path = Path(data) / ARMY
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_battle(_army(gfx.get("reinforcescreen")),239))
    (Path(data)/RESOLVE).write_bytes(_battle(gfx.get("autoresolve"),71))


def check(data):
    from test_elite17 import check as verify
    verify(Path(data))
