"""Independent checks for both shipped difficulty tables and three frontend hints."""
from pathlib import Path
import struct
import sys
import re

import battle_gear12 as g
import balance185 as b
import gfx
import difficulty188 as d


def check(data):
    src = gfx.a.read(d.ENEMY.as_posix())
    current = (data/d.ENEMY).read_bytes()
    reference = g._table(g._read(src))
    actual = g._table(g._read(current))
    # Compare complete RGD fields, including any otherwise unused slots.
    assert reference[b.EASY] != reference[b.HARD]
    reference[b.EASY] = reference[b.HARD]
    assert g._pack(reference) == g._read(current)
    assert d.read_health(actual) == [{"": 1.0}, {}, {"": 1.0}]
    player = (data/b.TUNING).read_bytes()
    assert [row.get("", 1) for row in d.read_health(d.levels(player))] == [2.5, 2, 1]
    # No outgoing/incoming damage, accuracy or other difficulty-only effects.
    marker=(data.parents[1]/"k5-build.txt").read_text("ascii").strip()
    titan=marker in ("0.19.0 preview","0.19.1 preview","0.19.2 preview","0.19.3 preview","0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")
    fair = marker in ("0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")
    counts_player = (34,34,0) if fair else (29+int(titan),19+int(titan),0)
    for raw, counts in ((current, (1, 0, 1)), (player, counts_player)):
        for level, count in zip((b.EASY, b.NORMAL, b.HARD), counts):
            body = g._table(g._read(raw))[level][1]
            links = re.findall(rb"modifiers\\([a-zA-Z0-9_]+)\.lua\0", body)
            assert len(links) == 45 and links.count(b"health_maximum_modifier") == count
            assert links.count(b"no_modifier") == 45 - count
    for raw in (current, player):
        for name in (b"max_damage_weapon_modifier", b"accuracy_weapon_modifier"):
            root = d.levels(raw)
            fields = g._table(root[b.EASY][1])
            row = g._table(fields[g.SLOTS[0]][1])
            row[g.TYPE] = 3, b"modifiers\\" + name + b".lua\0"
            fields[g.SLOTS[0]] = 100, g._pack(row)
            root[b.NORMAL] = 100, g._pack(fields)
            try:
                d.read_health(root)
            except ValueError as exc:
                assert "Unexpected difficulty modifier" in str(exc)
            else:
                raise AssertionError("Unexpected damage or accuracy accepted")
    original = gfx.get("selectdifficultyscreen")
    menu = (data/d.MENU).read_bytes()
    # This stock GFX has three final ShowFrame tags and End past its length field.
    assert len(menu) == len(original) == 25608 and struct.unpack_from("<I", menu, 4)[0] == 25600
    assert menu[25600:] == b"\x40\0"*3 + b"\0\0"
    assert list(gfx.tags(menu, 21))[-1] == (25606, 0, b"", 25608)
    for i in range(3):
        prefix = b"X_button_over\0\x96\x16\0\0$"
        old = prefix + str(3203004+i).encode() + b"\0"
        new = prefix + str(8871881+i).encode() + b"\0"
        assert menu.count(new) == 1
        menu = menu.replace(new, old)
    assert original == menu
    for lang in ("Russian", "English"):
        raw = (data.parent / "Locale" / lang / "K5.ucs").read_text("utf16")
        entries = [line.split("\t", 1) for line in raw.splitlines()]
        lookup = {int(i): line for i, line in entries}
        assert len(entries) == len(lookup)
        for i, factor in enumerate(("2,5" if lang == "Russian" else "2.5", "2", "1")):
            text = lookup[8871881+i]
            assert text == d.TIPS[lang][i] and len(text) <= 95
            if fair:
                expect = ("1,25" if lang=="Russian" else "1.25") if i==0 else "1"
                assert "×"+expect in text and text.count("×1") == (3 if i<2 else 2)
            else:
                assert "×"+factor in text and text.count("×1")==2
    print("DIFFICULTY PASS - 6 sides/levels, 270 slots, neutral damage, 4 probes, 6 hints")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run this check with assertions enabled")
    check(Path(sys.argv[1]))
