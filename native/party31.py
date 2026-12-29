"""Opt-in DXP2 AVM1 layer. Inputs and outputs are bytes in memory only."""
import hashlib
import struct
import party28

p = party28.p
STOCK = {
    True: "515b94306b8124b854a23472ecf63ce2ed361ae4ebfcf626fe2480ba86b5020e",
    False: "cd6482d33ffaf1b34787ab608c87962f349871c1d2a16819867d0ba2d2ca4f17",
}
RACE_SCREEN = "98c5dace946aa0c772a3af4bb56ac6fdad2c9db5ac445b5b2bf4bd16fb9e325e"
LABELS = {
    "КАУРАВА  V     /     СЕРДЦЕ УЛЬЯ": "КРОНУС     /     DARK CRUSADE",
    "Весь рой под вашим": "Вся армия под вашим",
    "Общий флот-улей": "Одна армия на двоих",
}
KEYS = set(p.MAIN + p.MAP + ("Exit", "Confirm", "Party", "Ready"))
TYPES = (2, 6, 7, 10, 11, 14, 20, 21, 22, 32, 33, 34, 35, 36, 37, 39, 46, 48, 75, 83, 84, 1001)


def symbols(code):
    # Both names are two ASCII bytes. Branch offsets and action lengths stay intact.
    for field in sorted(KEYS):
        code = code.replace(("K5" + field + "\0").encode(), ("DC" + field + "\0").encode())
    return code


def _adapt(content, main, preview=False):
    """Only our newly generated tags. Never rewrite strings in a retail tag."""
    result = bytearray()
    for _, kind, data in p.segments(bytes(21) + content):
        if kind == 37:
            # DefineEditText contains a RECT after its two-byte character ID.
            offset = 2 + (5 + 4*(data[2] >> 3) + 7)//8
            old = (13 if main else (132 if preview else 291))
            p.require(data[offset:offset+4] == b"\x8d1" + p.u(old), "unexpected campaign edit text")
            font = b"\x8d0" + p.u(1) if preview else b"\x8d1" + p.u(13 if main else 132)
            data = data[:offset] + font + data[offset+4:]
            if not preview:
                for key, value in LABELS.items():
                    raw = key.encode() + b"\0"
                    if data.endswith(raw):
                        data = data[:-len(raw)] + value.encode() + b"\0"
        result += p.tag(kind, data if preview else symbols(data))
    return bytes(result)


def controls(main):
    skin = p.Plates(main)
    placed, hidden = p.pages(skin)
    extra, targets, last = party28._extra(main, False, skin.next)
    p.require(last < 65535, "too many Kronus symbols")
    layer = bytes(skin.defs) + placed + p.tag(12, hidden + b"\0") + extra
    return _adapt(layer, main), {**skin.clicks, **targets}


def patch(movie, main):
    """Patch one verified DXP2 movie. Callers must keep the original on failure."""
    p.require(hashlib.sha256(movie).hexdigest() == STOCK[main], "unsupported retail DXP2 movie")
    p.require(movie[:4] == (b"GFX\x07" if main else b"GFX\x08") and movie[8:17] == p.bound(1024, 768)
              and p.short(movie, 19) == (1 if main else 2), "unexpected DXP2 timeline")
    remainder = len(movie) - struct.unpack_from("<I", movie, 4)[0]
    p.require(remainder == 8, "unexpected GFX size")
    records = list(p.segments(movie))
    result = bytearray(movie[:21])
    inserted = font = False
    seen = set()
    for pos, (start, kind, data) in enumerate(records):
        if kind in (57, 71) and data.startswith(b"FontDecor.swf\0"):
            font = data.endswith(p.u(13 if main else 132) + b"FontDecor\0")
        if kind in TYPES:
            p.require(p.short(data) <= 800, "stock symbol conflict")
        if kind in (26, 28, 70):
            p.require(p.short(data, {26: 1, 28: 0, 70: 2}[kind]) < 900, "stock depth conflict")
        # Character 39 on the map is Rhean Jungle. Only route the main menu.
        if main and kind == 34 and p.short(data) in p.LAUNCH:
            button = p.short(data)
            p.require(button not in seen, "duplicate launcher")
            seen.add(button)
            result += p.tag(kind, symbols(p.route(data, p.LAUNCH[button])))
            continue
        if kind == 1 and not inserted:
            p.require(font, "missing DXP2 FontDecor")
            result += controls(main)[0]
            inserted = True
        end = records[pos+1][0] if pos + 1 < len(records) else len(movie)
        result += movie[start:end]
    p.require(inserted and (not main or seen == p.LAUNCH.keys()), "incomplete DXP2 menu")
    struct.pack_into("<I", result, 4, len(result)-remainder)
    return bytes(result)


def layer(patched, main):
    """Return only the original overlay inserted into this particular movie."""
    expected, positions = controls(main)
    end = next(i for i, t, _ in p.segments(patched) if t == 1)
    raw = patched[end-len(expected):end]
    p.require(raw == expected, "mismatched UI overlay")
    return raw, positions


def project(patched, main, page, title="", detail="", ready=True):
    """Render the tested overlay on a neutral QA plate in Ruffle.

    No stock artwork, game font, gameplay logic or external resources leave
    the GFX reader. Device fonts replace the two imported FontDecor IDs.
    """
    raw, targets = layer(patched, main)
    p.require(page in ("", "Exit", "Confirm") + (p.MAIN if main else p.MAP), "wrong surface")
    skin = p.Plates(main, device=True)
    skin.next = 1
    canvas = p.Clip(skin)
    canvas.rect(0, 0, 1024, 768, "101519")
    for x in range(32, 1024, 48):
        canvas.rect(x, 0, 1, 768, "68574442")
    for y in range(24, 768, 48):
        canvas.rect(0, y, 1024, 1, "68574442")
    canvas.rect(0, 0, 1024, 70, "131315")
    canvas.rect(0, 68, 1024, 1, "9a7d54")
    canvas.txt(18, 19, 255, 22, "КРОНУС", p.GOLD)
    canvas.txt(720, 24, 270, 16, "DARK CRUSADE   /   0.31", p.GREY)
    canvas.txt(0, 702, 1024, 16, "ПРОВЕРКА ИНТЕРФЕЙСА     /     ВНЕ ИГРЫ", p.GREY)
    if main:
        for i, name in enumerate(p.LAUNCH.values()):
            # These synthetic shapes exercise the exact injected branch. The
            # original button, tooltip and rollover handlers stay in the GFX.
            p.require(symbols(p.dispatch(name)) in patched, "missing launcher branch")
            canvas.button(332, 263+i*85, 360, 61, ("Загрузить", "Начать", "Продолжить")[i], name, i == 1)
    else:
        canvas.button(304, 332, 416, 62, "Проверка перекрытия", "Underlay")
    p.require(skin.next < 800, "fixture namespace collision")
    code = b"\x07"
    if ready is not None:
        code += p.set_field("", "DCReady", ready)
    if page:
        active = "DC" + page
        if page not in ("Mode", "Empty", "Exit", "Confirm"):
            code += p.set_field(active + ".Title", "text", title)
            if page != "Linked":
                code += p.set_field(active + ".Detail", "text", detail)
        code += p.set_field(active, "_visible", True)
    face = b"_serif"
    font = p.tag(48, p.u(1) + b"\0\0" + bytes([len(face)]) + face + p.u(0) + p.u(2))
    body = p.bound(1024, 768) + p.u(30 * 256) + p.u(1) + p.tag(9, b"\x13\x15\x1e") + font
    body += symbols(bytes(skin.defs) + bytes(canvas.body))
    body += _adapt(raw, main, preview=True) + p.tag(12, code + b"\0") + p.SHOW + p.END
    return b"FWS\x08" + struct.pack("<I", len(body) + 8) + body, {**skin.clicks, **targets}
