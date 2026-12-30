"""Install the Menu28 AVM1 layer into staged Kaurava V campaign data.

This module only edits a private working copy. It never writes to the game,
the live mod or the source archives. Both movies require a game-owned Menu28
receiver. The solo path needs no receiver and never sends an invitation.
"""
from functools import lru_cache
from hashlib import sha256
import os
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import party28
from sga import SGA
import workspace19 as work

p = party28.p
MAIN = "art/ui/swf/metamap_mainmenu.gfx"
BOARD = "art/ui/swf/metamap.gfx"
FILES = (MAIN, BOARD)
STOCK = {
    MAIN: "cb321d17f002ec7d7000280e869bc95b8525b5724d160accb5c7921d02a26aa2",
    BOARD: "23d621034be10b409945fa6db91150546fd34b0e762a966ef4434cfe03c41d32",
}
SITES = ("K5_Hive", "K5_Pool", "K5_Spores", "K5_Ruins", "K5_Wastes")
LABELS = {14, 18, 22, 25, 30, 35, 38, 41, 46, 49, 52, 53, 55, 58}
FOCUS = "K5Focus32"
PANELS = ("Sidebar", "LegendMovie", "UIOverlay", "Resources", "RaceIconPanel", "CheatButtons")
require = p.require


def _member(obj, field):
    return p.ROOT + (p.push(obj) + b"\x4e" if obj else b"") + p.push(field) + b"\x4e"


def _assign(obj, field, expression):
    return p.ROOT + (p.push(obj) + b"\x4e" if obj else b"") + p.push(field) + expression + b"\x4f"


def _focus(main, character, *, legacy=False):
    # A modal mouse shield cannot stop Tab/Enter activating the stock controls
    # underneath. Make only the stock group(s) ineligible for focus while the
    # overlay is visible. Leave them completely untouched on a solo startup.
    names = (p.MAIN if main else p.MAP) + ("Confirm",)
    modals = [s for s in names if s != "Linked"]
    initial = False if legacy else 0
    active = p.boolean(False) if legacy else p.push(0)
    for index, name in enumerate(modals):
        # Track the exact page. When two modal panels swap without an
        # intervening solo frame, Enter must drop the old hidden target.
        active += _member("K5" + name, "_visible")
        active += b"\x11" if legacy else p.push(1 << index) + b"\x0c\x0a"  # multiply, add
    prior = _member("", "K5Blocked32")
    toggle = _assign("", "K5Blocked32", prior + b"\x12" if legacy else active)
    for group in (("Panel",) if main else PANELS):
        toggle += _assign(group, "tabChildren", prior + b"\x12")
    # Clear the last keyboard target when changing layers. No listener or
    # shortcut on the stock movie is replaced.
    toggle += (b"\x96\x06\0\x02\x07\x01\0\0\0" + p.push("Selection") + b"\x1c" +
               p.push("setFocus") + b"\x52\x17")
    check = active + prior + b"\x66\x9d\x02\0" + p.u(len(toggle)) + toggle
    frame = p.tag(12, check + b"\0") + p.SHOW
    return (p.tag(12, p.set_field("", "K5Blocked32", initial) + b"\0") +
            p.tag(39, p.u(character) + p.u(2) + frame * 2 + p.END) +
            p.place(character, 911, 0, 0, FOCUS))


class _Plates32(p.Plates):
    """Make keyboard activation match the physical outline of each control."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.outlines = {}
        self.shields = []

    def sprite(self, content):
        if self.shields and content.startswith(p.place(self.shields[0], 1, -1176, -147)):
            require(len(self.shields) == 3, "Incomplete modal backdrop")
            # The three widescreen blockers must catch stray mouse presses,
            # but would otherwise add three empty stops to the Tab order.
            setup = bytearray()
            for n, ident in enumerate(self.shields, 1):
                x, name = (n - 2) * 1024 - 152, "Shield" + str(n)
                old = p.place(ident, n, x, -147)
                require(content.count(old) == 1, "Unknown modal backdrop")
                content = content.replace(old, p.place(ident, n, x, -147, name), 1)
                setup += p.push(name) + b"\x1c" + p.push("tabEnabled") + p.boolean(False) + b"\x4f"
            # Some planets have anonymous parent clips. A visible modal uses
            # an explicit ordered set so Tab cannot select a territory below.
            buttons = re.findall(rb"Act[A-Z][A-Za-z]*\0", content)
            require(len(set(buttons)) == len(buttons) > 0, "Invalid modal controls")
            for index, name in enumerate(buttons, 1):
                setup += (p.push(name[:-1].decode("ascii")) + b"\x1c" + p.push("tabIndex") +
                          p.push(index) + b"\x4f")
            content += p.tag(12, bytes(setup) + b"\0")
            self.shields.clear()
        ident = super().sprite(content)
        if content.startswith(p.u((26 << 6) | 63)) and content[6] == 6:
            self.outlines[ident] = p.short(content, 9)
        return ident

    def button(self, items, code):
        if not code:
            ident = super().button(items, code)
            self.shields.append(ident)
            return ident
        # A nested MovieClip in the HitTest state accepts mouse clicks but
        # loses Enter in AVM1. Use the same original bevel as a direct shape.
        require([mask for mask, *_ in items] == [9, 2, 4], "Unknown button states")
        first = items[0][1]
        return super().button([(1, first, 0, 0), *items[1:], (8, self.outlines[first], 0, 0)], code)


@lru_cache(maxsize=4)
def _layout(main, plates):
    skin = plates(main)
    placed, hidden = p.pages(skin)
    extra, positions, last = party28._extra(main, False, skin.next, plates=plates)
    require(last < 65534, "Too many menu symbols")
    layer = bytes(skin.defs) + placed + p.tag(12, hidden + b"\0") + extra
    return layer, {**skin.clicks, **positions}, last


@lru_cache(maxsize=2)
def controls(main):
    layer, clicks, last = _layout(main, _Plates32)
    layer += _focus(main, last + 1)
    if not main:
        # Non-modal, same footprint as the linked session's exit button.
        # Never opt in from ActionScript. Only a live map reader can show it.
        skin = _Plates32(False)
        skin.next = last + 1
        invite = p.Clip(skin, "InviteHere", (410, 52))
        invite.button(0, 0, 204, 40, "Пригласить друга", "InviteHere", True)
        placed = p.place(invite.done(), 912, 410, 52, "K5InviteHere")
        require(skin.next < 65535, "Too many map symbols")
        layer += bytes(skin.defs) + placed + p.tag(12, p.set_field("K5InviteHere", "_visible", False) + b"\0")
        clicks = {**clicks, **skin.clicks}
    return layer, clicks


def _labels(raw, forward):
    """Mark only the stock static captions as non-selectable.

    In a player using device fonts the text itself otherwise absorbs a click
    in the middle of the button. Preserve text, font, positioning and sounds.
    """
    out = bytearray(raw)
    found = set()
    for pos, kind, body in p.segments(raw):
        if kind != 37 or p.short(body) not in LABELS:
            continue
        ident = p.short(body)
        offset = 2 + (5 + 4*(body[2] >> 3) + 7)//8
        flag = 0x21 if forward else 0x31
        require(ident not in found and body[offset:offset+4] == bytes((0x8d, flag, 13, 0)) and
                re.search(rb"\$320100[0-4]\0$", body), "Unexpected stock caption")
        start = pos + (6 if p.short(raw, pos) & 63 == 63 else 2)
        out[start + offset + 1] ^= 0x10
        found.add(ident)
    require(found == LABELS, "Incomplete caption set")
    return bytes(out)


def _length(body, overhead):
    return body[:4] + struct.pack("<I", len(body)-overhead) + body[8:]


def _first(movie):
    return next(i for i, t, _ in p.segments(movie) if t == 1)


def patch(source, main):
    if main:
        require(sha256(source).hexdigest() == STOCK[MAIN], "Unknown DXP3 main menu")
    else:
        require(all(source.count(p.fs("ButtonClicked", name)) == 1 for name in SITES),
                "Not a Kaurava V campaign map")
    require(b"K5Focus32" not in source, "Menu32 already installed")
    raw = party28.patch(source, main)
    layer, _ = controls(main)
    pos = _first(raw)
    old, positions, _ = _layout(main, p.Plates)
    expected = positions if main else {**positions, ("InviteHere", "InviteHere"): (512, 72)}
    require(raw[pos-len(old):pos] == old and expected == controls(main)[1], "Menu28 layout changed")
    # Only the namespaced UI layer is inserted. Subsequent map frames, local
    # route highlights and all existing animation keyframes remain untouched.
    overhead = len(source) - struct.unpack_from("<I", source, 4)[0]
    result = _length(raw[:pos-len(old)] + layer + raw[pos:], overhead)
    return _labels(result, True) if main else result


def unpatch(movie, main):
    """Reconstruct the validated input in memory for repeated builds and QA."""
    layer, _ = controls(main)
    pos = _first(movie)
    overhead = len(movie) - struct.unpack_from("<I", movie, 4)[0]
    require(overhead in (0, 8), "Invalid movie length")
    if pos < len(layer) + 21 or movie[pos-len(layer):pos] != layer:
        # Earlier developer builds used a single flag for all modal panels.
        # Accept only the exact known byte sequences for verified upgrades.
        for plates, legacy in ((p.Plates, True), (_Plates32, True), (_Plates32, False)):
            old, _, last = _layout(main, plates)
            old += _focus(main, last + 1, legacy=legacy)
            if pos >= len(old) + 21 and movie[pos-len(old):pos] == old:
                break
        else:
            raise ValueError("Unknown campaign overlay")
        movie = _length(movie[:pos-len(old)] + layer + movie[pos:], overhead)
        pos = _first(movie)
    body = movie[:pos-len(layer)] + movie[pos:]
    if main:
        body = _labels(body, False)
        # All three retail launcher tags have long headers. Keep every other
        # record, including the original Back and Save button, byte-for-byte.
        result = bytearray(body[:21])
        for offset, kind, content in p.segments(body):
            header = 6 if p.short(body, offset) & 63 == 63 else 2
            if kind == 34 and p.short(content) in p.LAUNCH:
                name = p.LAUNCH[p.short(content)]
                branch = p.dispatch(name)
                old = p.fs("ButtonClicked", name)
                idx = 3 + p.short(content, 3)
                require(content[idx+4:idx+4+len(branch)] == branch and header == 6, "Unknown routing")
                original = (content[:idx] + p.u(p.short(content, idx) - len(branch) + len(old)) +
                            content[idx+2:idx+4] + old + content[idx+4+len(branch):])
                result += p.tag(kind, original)
            else:
                result += body[offset:offset+header+len(content)]
        body = bytes(result)
    source = _length(body, overhead)
    require(patch(source, main) == movie, "Overlay verification failed")
    return source


def _read(path):
    work._absolute(path.parent)
    info = work._simple(path, directory=False)
    require(0 < info.st_size <= 2_000_000, "Invalid campaign resource size")
    return path.read_bytes()


def stock(game_dir):
    archive = SGA(Path(game_dir) / "DXP3/DXP3Data.sga")
    assets = {}
    for key, screen in zip(FILES, ("metamapmainmenu", "metamapmapview"), strict=True):
        source = archive.read(key)
        require(sha256(source).hexdigest() == STOCK[key], "Unsupported DXP3 resource " + key)
        wrapper = archive.read("art/ui/screens/" + screen + ".screen").lower().replace(b"\\", b"/")
        route = b"generic:" + key[:-4].encode("ascii") + b".swf"
        require(wrapper.count(route) == 1, "Unsupported campaign screen")
        assets[key] = source
    return assets


def prepare(game_dir, staged_data):
    """Pure generation from DXP3 and a modded map. No setup, profile or I/O writes."""
    data = Path(staged_data)
    campaign = _read(data / "scenarios/sp/kaurava.map")
    require(all(campaign.count(b'"' + key.encode() + b'"') == 1 for key in (*SITES, "tyranids_race")),
            "Missing Kaurava V campaign")
    original = stock(game_dir)
    board = _read(data / BOARD)
    if b"K5Party\0" in board:
        board = unpatch(board, False)
    first, second = patch(original[MAIN], True), patch(board, False)
    require(unpatch(first, True) == original[MAIN] and unpatch(second, False) == board,
            "Non-reversible menu change")
    if os.path.lexists(data / MAIN):
        existing = _read(data / MAIN)
        if existing not in (original[MAIN], first):
            require(b"K5Focus32\0" in existing and unpatch(existing, True) == original[MAIN],
                    "Unexpected menu override")
    return {MAIN: first, BOARD: second}


def _stage(staged_data):
    # This writer is intentionally unavailable for installed and current data.
    root = work.root()
    data = work._absolute(staged_data)
    relative = data.relative_to(root / "temp")
    require(len(relative.parts) >= 4 and relative.parts[1] == "files" and
            tuple(s.lower() for s in relative.parts[-2:]) == ("mod", "data"),
            "A private staged Mod/Data directory is required")
    slot = root / "temp" / relative.parts[0]
    work._verify(slot, root)
    work._simple(data)
    work._simple(work._absolute(data / "art/ui/swf"))
    return data


def install(game_dir, staged_data):
    """Update an isolated build after generating the strategic map. Idempotent."""
    data = _stage(staged_data)
    output = prepare(game_dir, data)
    current = {key: _read(data / key) if os.path.lexists(data / key) else None for key in FILES}
    changed = [key for key in (BOARD, MAIN) if output[key] != current[key]]
    pending, applied = {}, []
    try:
        for key in changed:
            name = data / (key + ".k5-32")
            with name.open("xb") as file:
                pending[key] = name
                file.write(output[key])
            require(_read(name) == output[key], "Incomplete staged menu write")
        for key in changed:
            target = data / key
            _stage(data)
            if current[key] is None:
                pending[key].rename(target)
            else:
                require(_read(target) == current[key], "Campaign changed during staging")
                pending[key].replace(target)
            applied.append(key)
        require(all(_read(data / name) == blob for name, blob in output.items()), "Menu write failed")
    except BaseException:
        for key in reversed(applied):
            target = _stage(data) / key
            require(_read(target) == output[key], "Refusing to overwrite an unexpected file")
            if current[key] is None:
                target.unlink()
            else:
                target.write_bytes(current[key])
        raise
    finally:
        for path in pending.values():
            if os.path.lexists(path):
                _stage(data)
                work._simple(path, directory=False)
                path.unlink()
    return tuple(changed)
