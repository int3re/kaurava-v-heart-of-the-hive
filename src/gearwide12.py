"""Align the campaign commander and wargear panels with the HUD margins."""
from pathlib import Path
import struct
from gfx import get, tags
from selection import num, packbits, tag

DIRECTORY = Path("art/ui/swf")
MOVIES = {
    "wargear": {b"panel_anim": 1, b"UnlockGearMovie": 1, b"stats_anim": -1},
    # PanelRight contains trophies, honour guard, Wargear and Back. The
    # commander and both cursor-relative tooltips stay in their own layers.
    "commanderscreen": {b"PanelRight": 1, b"PanelStatsAnim": -1},
}


def _offset(data):
    # FreeUI has already been laid out for this particular build. Keep 12
    # stage pixels clear of the edges for the shadow and entrance overshoot.
    from qa_native import lua
    layout = data / "art/ui/screens/gamescreen.screen"
    if not layout.is_file():
        return 0  # 4:3 builds use unmodified FreeUI
    screen = lua(layout).Screen
    bg = next(w for w in screen.Widgets.Children.values() if w.name == "grpBackground")
    return max(0, round((-1024 * bg.position[1] - 12) * 20))


def _shift(name, side, offset):
    # Scaleform may drop a dynamically loaded race badge when it leaves the
    # original 4:3 stage entirely. Retain part of its right edge on that stage.
    if name in (b"PanelStatsAnim", b"stats_anim"):
        offset = min(offset, 124 * 20)
    return side * offset


def _placement(kind, record, sides):
    # Named PlaceObject2 on the main timeline, without colour or event flags.
    if kind != 26 or record[0] != 0x26:
        return None
    name = next((s for s in sides if record.endswith(s + b"\0")), None)
    if name is None:
        return None
    matrix = record[5:-len(name)-1]
    bits = ''.join(num(b, 8) for b in matrix)
    pos = 0
    for _ in range(2):  # scale, rotation
        if bits[pos] == '1':
            pos += 6 + 2 * int(bits[pos+1:pos+6], 2)
        else:
            pos += 1
    n = int(bits[pos:pos+5], 2)
    if n == 0 or (pos + 5 + 2*n + 7)//8 != len(matrix):
        raise ValueError(f"Unexpected transform for {name!r}")

    def signed(start):
        return int(bits[start:start+n], 2) - (int(bits[start]) << n)

    return name, bits[:pos], signed(pos+5), signed(pos+5+n), n


def _reflow(source, offset, sides):
    # Retail GFX stores the payload length, excluding the eight-byte signature.
    if not source.startswith(b"GFX\x08") or len(source) - 8 != struct.unpack_from('<I', source, 4)[0]:
        raise ValueError("Invalid campaign movie")
    seen = set()
    result = bytearray()
    cursor = 0
    for start, kind, record, body in tags(source, 21):
        item = _placement(kind, record, sides)
        if item is None:
            continue
        name, prefix, x, y, n = item
        if name in seen:
            raise ValueError(f"Duplicate placement of {name!r}")
        seen.add(name)
        x += _shift(name, sides[name], offset)
        n = max(n, abs(x).bit_length()+1)
        mat = packbits(prefix + num(n, 5) + num(x, n) + num(y, n))
        # Move the animated parent once, including all ten entries, purchase
        # targets, Continue and stat tooltip buttons. Keep the mouse surface
        # and root TextToolTip at their native cursor-relative coordinates.
        result.extend(source[cursor:start])
        result.extend(tag(kind, record[:5] + mat + name + b'\0'))
        cursor = body + len(record)
    if seen != set(sides):
        raise ValueError(f"Missing campaign clips {set(sides) - seen}")
    result.extend(source[cursor:])
    struct.pack_into('<I', result, 4, len(result) - 8)
    return bytes(result)


def build(data):
    offset = _offset(data)
    (data / DIRECTORY).mkdir(parents=True, exist_ok=True)
    for movie, sides in MOVIES.items():
        target = data / DIRECTORY / (movie + ".gfx")
        target.write_bytes(_reflow(get(movie), offset, sides))


def check(data):
    offset = _offset(data)
    for movie, sides in MOVIES.items():
        source = get(movie)
        built = (data / DIRECTORY / (movie + ".gfx")).read_bytes()
        _check_movie(source, built, offset, sides)
        print(movie.upper(), "PASS - side and stats offsets", offset/20, min(offset/20,124), "stage px")


def _check_movie(source, built, offset, sides):
    assert built[:4] == source[:4] and built[8:21] == source[8:21]
    assert len(built) - 8 == struct.unpack_from('<I', built, 4)[0]
    seen = set()
    for old, new in zip(tags(source, 21), tags(built, 21), strict=True):
        assert old[1] == new[1]
        a = _placement(old[1], old[2], sides)
        if a is None:
            assert old[2] == new[2]  # buttons, scripts, masks, animation timelines
            continue
        b = _placement(new[1], new[2], sides)
        assert b and a[:2] == b[:2] and a[3] == b[3] and old[2][:5] == new[2][:5]
        assert b[2] - a[2] == _shift(a[0], sides[a[0]], offset)
        seen.add(a[0])
    assert seen == set(sides)
