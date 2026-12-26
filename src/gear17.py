"""Soulstorm wargear visibility on the wide K5 frontend, display-only.

In health13._patch call patch(_labels(source)) for 'wargear'. Append
callback() to the same movie's SetCommanderStatusInformation additions.
Merge strings(lang) into K5.ucs. The pointer and purchase handlers all
remain native, as do the panel animation and its wide translation.
"""
from pathlib import Path
import struct

import gfx
from selection import label, num, packbits, place, push, scaled, tag, u

PATH = Path("art/ui/swf/wargear.gfx")
BASE = 18145396
LEGEND = "k5GearLegend"
NO_POINTS, HAVE_POINTS = "k5Inspect", "k5Spend"
_LABEL_IDS = (210, 211, 212, 213)
_WRAP_ID = 214
_THIS = b"\x96\x02\x00\x04\x01"
_POINTS = b"\x96\x02\x00\x04\x03"
_GET, _SET = b"\x4e", b"\x4f"


def strings(lang):
    captions = {
        "Russian": ("Нет очков. Только описание.", "Двойной щелчок — выбор.",
                    "Выбрано сейчас", "Уже получено"),
        "English": ("No points. Inspect only.", "Double-click to choose.",
                    "Selected now", "Already owned"),
    }[lang]
    return dict(enumerate(captions, BASE))


def callback():
    """Only update visible labels on the existing stats callback.

    r3 is the same argument Soulstorm just put into AvailableSelectionsText.
    No game calls, register stores, input captures or polling are added.
    Missing/early child timelines simply skip their visibility update.
    """
    def when(test, body):
        return test + b"\x12\x9d\x02\0" + u(len(body)) + body

    legend = _THIS + b"".join(push(key) + _GET for key in ("stats_anim", "stats_panel", LEGEND))
    zero = _POINTS + b"\x4a" + push(0) + b"\x49"  # ToNumber accepts both 0 and "0"

    def alpha(field, value):
        return legend + push(field) + _GET + push("_alpha") + push(value) + _SET

    change = alpha(NO_POINTS, 0) + alpha(HAVE_POINTS, 100)
    change += when(zero, alpha(HAVE_POINTS, 0) + alpha(NO_POINTS, 100))
    for target in (NO_POINTS, HAVE_POINTS):
        change = when(legend + push(target) + _GET, change)
    return when(legend, change)


def _translation(x, y):
    return packbits("00" + num(16, 5) + num(round(x*20), 16) + num(round(y*20), 16))


def _row(sprite):
    """Move the interactive clip itself, not just its skull bitmaps.

    ItemStatus has its own internal +395.95,+223.70 translation. All four
    frames now sit between the research icon and the original title at a
    fixed offset. The unscaled name field keeps its entire retail width.
    """
    edits = []
    for _, kind, part, start in gfx.tags(sprite, 4):
        if kind != 26 or not part[0] & 2:
            continue
        if part[3:5] == u(90) and part.endswith(b"ItemStatus\0"):
            matrix, old = _translation(-711, -325), bytes.fromhex("1d10a4d380")
        elif part[3:5] == u(56) and part.endswith(b"Description\0"):
            matrix, old = _translation(-271, -96.8), bytes.fromhex("1d3f870e00")
        else:
            continue
        if part[5:10] != old or len(matrix) != len(old):
            raise ValueError("Unexpected wargear row matrix")
        edits.append((start + 5, matrix))
    if len(edits) != 2:
        raise ValueError("Wargear row clips not found")
    for start, replacement in edits:
        sprite = sprite[:start] + replacement + sprite[start + len(replacement):]
    return sprite


def _legend():
    """A noninteractive key below the points count, in stats-panel units.

    Use the two stock *shapes*, never the checkbox button/sprite. These
    carry no handlers. The original metal trim also stays at its old depth.
    """
    definitions = b""
    for j, char in enumerate(_LABEL_IDS):
        colour = ("ffcf89ff", "b7efd1ff", "ffebcaff", "ffd4c6ff")[j]
        definitions += label(char, 225 if j < 2 else 190, 25, 14,
                             "$%d" % (BASE + j), colour, font=49, align=0)
    sprite = u(_WRAP_ID) + u(1) + place(116, 1, 0, 0)
    # Both captions start hidden. The same callback that sets the count
    # updates them, including when a point is spent or returned.
    alpha0 = packbits("01" + num(10, 4) + num(256, 10)*3 + num(0, 10))
    for j, name in enumerate((NO_POINTS, HAVE_POINTS)):
        sprite += tag(26, b"\x2e" + u(2+j) + u(_LABEL_IDS[j]) + _translation(115, 30)
                      + alpha0 + name.encode("ascii") + b"\0")
    for j, shape in enumerate((68, 72)):
        y = 61 + 31*j
        sprite += tag(26, b"\x06" + u(4+2*j) + u(shape) + scaled(.56, 115, y))
        sprite += place(_LABEL_IDS[2+j], 5+2*j, 148, y)
    return definitions + tag(39, sprite + u(64) + u(0))


def _panel(sprite):
    matches = [z for z in gfx.tags(sprite, 4)
               if z[1] == 26 and z[2] == b"\x06" + u(19) + u(116) + b"\0"]
    if len(matches) != 1:
        raise ValueError("Unexpected stats trim")
    at, _, part, body = matches[0]
    return sprite[:at] + place(_WRAP_ID, 19, 0, 0, LEGEND) + sprite[body+len(part):]


def patch(raw):
    if (LEGEND.encode()+b"\0") in raw:
        return raw
    if not raw.startswith(b"GFX\x08") or struct.unpack_from("<I", raw, 4)[0] != len(raw)-8:
        raise ValueError("Invalid retail wargear GFX")
    records = list(gfx.tags(raw, 21))
    used = {int.from_bytes(d[:2], "little") for _, k, d, _ in records
            if k in (2, 22, 32, 34, 37, 39, 75, 83, 1001)}
    if used.intersection((*_LABEL_IDS, _WRAP_ID)):
        raise ValueError("Wargear symbol collision")
    for cid, change in ((121, _panel), (94, _row)):
        at, _, sprite, body = next(r for r in records if r[1] == 39 and r[2][:2] == u(cid))
        if cid == 121:
            right = at
        elif at >= right:
            raise ValueError("Unexpected sprite order")
        extra = _legend() if cid == 121 else b""
        raw = raw[:at] + extra + tag(39, change(sprite)) + raw[body+len(sprite):]
    return raw[:4] + struct.pack("<I", len(raw)-8) + raw[8:]


def _defs(raw):
    return {int.from_bytes(d[:2], "little"): d for _, k, d, _ in gfx.tags(raw, 21)
            if k in (2, 22, 32, 34, 37, 39, 83, 1001)}


def _verify(raw):
    """Test compiled GFX and the live data flow with no game or VM launch."""
    from test_health13 import _function, _run

    if not __debug__:
        raise RuntimeError("Run wargear checks without -O")
    assert struct.unpack_from("<I", raw, 4)[0] == len(raw)-8
    stock = gfx.get("wargear")
    old, new = _defs(stock), _defs(raw)
    assert patch(raw) == raw and new[94] == _row(old[94])
    # Input handlers, highlights, all four states, ten item indices, and
    # entrance/exit animations must be identical to the installed game.
    for cid in (35, 38, 48, 53, *range(54, 94), 95, 100, 101, 102, 122):
        assert old[cid] == new[cid], cid
    extra = _defs(b"\0"*21 + _legend())
    assert all(new[cid] == extra[cid] for cid in (*_LABEL_IDS, _WRAP_ID))
    assert any(k == 26 and d[3:5] == u(_WRAP_ID) and d.endswith(LEGEND.encode()+b"\0")
               for _, k, d, _ in gfx.tags(new[121], 4))
    # Character 90 contains buttons 66 and 69, with display-only versions
    # 70 and 73 for the two disabled states. Native release/rollover routing
    # follows the moved parent. Confirm the full rectangle is within row 55.
    for sx, tx, w in ((.75, 395.95, 45), (.75111, 395.90, 44.95)):
        x0, x1 = -711+tx, -711+tx+sx*w
        y0, y1 = -325+223.7, -325+223.7+sx*w
        assert -321.7 < x0-1 and x1 < -271-2 and -271+276 < 50.35
        assert -359.65 < x0 < x1 < 50.35 and -104.25 < y0 < y1 < -64.25
    assert b"handleRelease\0" in new[66] and b"handleRelease\0" in new[69]
    assert b"ItemStatus\0" in new[94] and b"HighlightSelection\0" in new[94]
    root = next(d for _, k, d, _ in gfx.tags(raw, 21) if k == 12 and b"avail_selection\0" in d)
    stats = _function(root, b"avail_selection\0")
    assert stats.endswith(callback())
    pool = root[5:3+int.from_bytes(root[1:3], "little")].decode().split("\0")[:-1]
    panel = {s: {} for s in pool}
    stage = {"stats_anim": {"stats_panel": panel}}
    for key in (None, {}, {NO_POINTS: {"_alpha": 0}}, {NO_POINTS: {"_alpha": 0}, HAVE_POINTS: {"_alpha": 0}}):
        panel[LEGEND] = key
        for points in (0, 1, "0", "2", 7, 0):
            _run(stats, pool, {1: stage, 2: 100, 3: points, 4: 6250, 5: 176})
            assert panel["AvailableSelectionsText"]["text"] == points
            if key and HAVE_POINTS in key:
                assert key[NO_POINTS]["_alpha"] == (0 if int(points) else 100)
                assert key[HAVE_POINTS]["_alpha"] == (100 if int(points) else 0)


def check(data):
    data = Path(data)
    _verify((data / PATH).read_bytes())
    for lang in ("Russian", "English"):
        lines = (data.parent / "Locale" / lang / "K5.ucs").read_text("utf16").splitlines()
        for key, text in strings(lang).items():
            assert [v for v in lines if v.startswith(str(key)+"\t")] == [f"{key}\t{text}"]
    print("GEAR PASS - all 10 stock item buttons, 4 skull states, localized counter guidance")
