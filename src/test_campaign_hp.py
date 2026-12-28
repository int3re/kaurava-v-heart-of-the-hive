"""Synthetic tests for the read-only multiplier audit. No game inputs needed."""
from pathlib import Path
import struct
import tempfile
import unittest

import audit_campaign_hp as audit


def word(value):
    return struct.pack("<I", value)


def block(tag, *parts, version=2000):
    data = b"".join(parts)
    return struct.pack("<8sIII", tag.encode("ascii"), version, len(data), 0) + data


def sized(text):
    return word(len(text)) + text


def effect(key, factor, target=b"", operation=1):
    row = struct.pack("<IIffIII", key, 0, factor, 1, 2, int(not target), 0)
    return block("DATAMODI", row, sized(target), word(operation), bytes(5),
                 sized(audit.HP), b"\0", version=2001)


def controller(count, bindings, bucket):
    return block("FOLDMODC", block("DATAMODD", word(count)), *(
        block("DATAMDAC", word(len(bindings)), bytes(4),
              *(word(i+1) + word(k) for i, k in enumerate(bindings)))
        if j == bucket else block("DATAMDAC", bytes(8)) for j in range(count)))


def side(slot, faction, ai, bindings, bucket=2):
    header = bytes([ai])+bytes(72)+sized(faction)+bytes(29)
    state = block("FOLDSIGP", block("DATASIPD", header, version=2003),
                  controller(28, [], 2), controller(165, bindings, bucket), version=2005)
    return block("FOLDEPIC", block("DATAPIDI", word(slot)), state)


def group(slot, objects):
    return block("FOLDPLYR", block("DATAINFO", word(slot), b"hidden-layout-name"),
                 block("DATAEGRP", word(len(objects)), *map(word, objects)), version=2001)


def entity(key, index):
    return block("FOLDENTY", block("DATAENTI", word(key), word(index), bytes(48), version=2001))


def fixture(value=.6, bucket=2, links=(2,), owners=(51, 52), operation=1,
            extra=b"", race=b"guard_race", second_ai=1, second_slot=21):
    # The unlinked .4 entry must never influence the outcome.
    box = block("FOLDMODM", effect(1, 2.5), effect(4, .4), effect(2, value, operation=operation),
                effect(3, .84, b"example"), extra, version=2001)
    types = block("DATAEBPT", word(2), sized(b"x.rgd"), sized(b"races\\troops\\" + audit.GUARD))
    actors = block("FOLDENTL", entity(10, 0), entity(51, 1), entity(52, 1))
    refs = block("FOLDPLLS", group(9, [10]), group(21, owners))
    # Reverse slot order. Ownership must follow numeric identity.
    players = block("FOLDEPLS", side(second_slot, race, second_ai, links, bucket),
                    side(9, b"tyranids_race", 0, [1]))
    world = block("FOLDSMEG", types, actors, refs, players, version=2002)
    return audit.MAGIC+block("FOLDSVGM", block("FOLDXWLD", box), world, version=2005)


class Bindings(unittest.TestCase):
    def test_links(self):
        rows = audit.inspect(fixture())
        self.assertEqual(rows, [
            dict(ai=False, race="tyranids_race", entities=1, guardsmen=0, factor=2.5, typed=0),
            dict(ai=True, race="guard_race", entities=2, guardsmen=2, factor=.6, typed=0)])
        self.assertEqual(audit.inspect(fixture(links=[4]))[1]["factor"], .4)
        self.assertEqual(audit.inspect(fixture(value=.9))[1]["factor"], .9)
        self.assertEqual(audit.inspect(fixture(links=[3, 2]))[1], dict(rows[1], typed=1))
        lines = "\n".join(audit.present(rows))
        self.assertNotIn("hidden-layout-name", lines)
        self.assertIn("Игрок · Тираниды · ×2,5", lines)
        self.assertIn("Гвардия · ×0,6 · рядовых гвардейцев 2", lines)
        empty = audit.inspect(fixture(owners=[]))
        self.assertNotIn("Гвардия", "\n".join(audit.present(empty)))

    def test_invalid(self):
        for config in (dict(links=[]), dict(links=[3]), dict(links=[7]), dict(links=[2, 4]),
                       dict(second_ai=0), dict(second_slot=9), dict(race=b"not_a_unit"),
                       dict(extra=effect(2, .7)), dict(owners=[51, 51]), dict(owners=[10]),
                       dict(owners=[89]), dict(bucket=3), dict(value=float("nan")),
                       dict(value=float("inf")), dict(value=-1), dict(operation=0)):
            with self.subTest(case=config), self.assertRaises(ValueError):
                audit.inspect(fixture(**config))

    def test_bounds(self):
        raw = fixture()
        for bad in (raw[1:], raw[:-3], raw + raw, raw.replace(b"DATAMDAC", b"DATA____", 1),
                    raw.replace(b"DATAMODI"+word(2001), b"DATAMODI"+word(2002), 1),
                    raw[:36]+word(0xffffffff)+raw[40:]):
            with self.subTest(size=len(bad)), self.assertRaises((ValueError, struct.error)):
                audit.inspect(bad)

    def test_file(self):
        data = fixture()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "copy.sav"
            path.write_bytes(data)
            self.assertEqual(audit.read_copy(path), audit.inspect(data))
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
