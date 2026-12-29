"""In-memory campaign UI for the Menu28 adapter and synthetic QA movies.

No game installation, player data or packaged assets are written by this module.
"""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import party21 as p

ACTIONS = ("AskLeave", "Keep", "Leave")
EXTRA = ("K5Exit", "K5Confirm")


def _extra(menu, device, start, state="", *, plates=p.Plates):
    p.require(state in ("", "Exit", "Confirm"), "unknown menu state")
    skin = plates(menu, device=device)
    skin.next = start
    exit_button = p.Clip(skin, "Exit", (410, 52))
    exit_button.button(0, 0, 204, 40, "Покинуть сеанс" if menu else "Играть одному", "AskLeave")
    first = p.place(exit_button.done(), 909, 410, 52, "K5Exit")

    confirmation = p.Clip(skin, "Confirm", (152, 147))
    confirmation.foil()
    confirmation.txt(38, 82, 644, 28, "Покинуть сеанс?" if menu else "Продолжить в одиночку?")
    confirmation.badge(360, 179, True)
    if menu:
        lines = ("Вы вернётесь в меню кампании.", "Карта похода останется у ведущего.")
    else:
        lines = ("Напарник потеряет связь с этим походом.", "Управление всей армией вернётся к вам.")
    for row, text in enumerate(lines):
        confirmation.txt(42, 221 + 33 * row, 636, 19, text, p.GREY)
    confirmation.button(84, 310, 263, 56, "Остаться вдвоём", "Keep", True)
    confirmation.button(369, 310, 263, 56, "Выйти" if menu else "Играть одному", "Leave")
    second = p.place(confirmation.done(), 910, 152, 147, "K5Confirm")

    visible = b"".join(p.set_field(key, "_visible", key == "K5" + state) for key in EXTRA)
    return bytes(skin.defs) + first + second + p.tag(12, visible + b"\0"), skin.clicks, skin.next


def _insert(body, menu, device=False, state=""):
    p.require(body[:3] == (b"FWS" if device else b"GFX"), "unknown container")
    overhead = len(body) - struct.unpack_from("<I", body, 4)[0]
    p.require(overhead in (0, 8), "unknown size convention")
    records = list(p.segments(body))
    ids = {p.short(d) for _, k, d in records
           if k in (2, 6, 7, 10, 11, 14, 20, 21, 22, 32, 33, 34, 35, 36, 37, 39, 46, 48, 75, 83, 84, 1001)}
    for _, k, d in records:
        if k in (26, 28, 70):
            p.require(p.short(d, {26: 1, 28: 0, 70: 2}[k]) < 909, "unexpected foreground")
    start = max(ids)
    p.require(start < 65000 and b"K5Linked\0" in body, "unexpected symbol table")
    extra, positions, last = _extra(menu, device, start, state)
    p.require(last < 65535, "too many UI symbols")
    pos = next(i for i, t, _ in records if t == 1)
    result = body[:4] + struct.pack("<I", len(body) + len(extra) - overhead) + body[8:pos] + extra + body[pos:]
    return result, positions


def patch(movie, menu):
    """Only for KauravaNative. A rejected SDK binding leaves K5Ready disabled."""
    return _insert(p.patch(movie, menu), menu)[0]


def sample(menu, confirm=False):
    """Standalone, original shapes for a local player. No stock files required."""
    base, _ = p.sample("Linked", True, menu, "Связь установлена", "")
    # Keep the test label clear of the active-session controls. Only this
    # synthetic movie contains a top-level test title at (0, 34).
    marker, = [d for _, k, d in p.segments(base) if k == 26 and d[5:] == p.mat(0, 34)]
    base = base.replace(marker, marker[:5] + p.mat(0, 118), 1)
    base = base.replace(b"0.21     /", b"0.28     /", 1)
    return _insert(base, menu, True, "Confirm" if confirm else "Exit")
