"""Pass actual AVM1 command pairs and local checkpoints to the C++ fixture."""
from pathlib import Path
from functools import lru_cache
import argparse
import hashlib
import re
import struct
import subprocess

import party28
from test_fields26 import FLAGS, SGA, chunk, fixture, require, root, text, u
import party21 as menu
import qa_party21

EXPECTED = "MENU28 OK sessions=10 launchers=3 exits=10 retries=10 loss=6 legacy=2 kronus=25"


@lru_cache(maxsize=2)
def kronus(game):
    """Read the real DXP2 topology when available. The save is always synthetic."""
    count = 25
    if game:
        archive = SGA(game / "DXP2/DXP2Data.sga")
        main = archive.read("art/ui/swf/metamap_mainmenu.gfx")
        board = archive.read("art/ui/swf/metamap.gfx")
        require(menu.short(board, 19) == 2, "unexpected Kronus timeline")
        require(b"K5Party" not in main + board, "stock DXP2 already altered")
        for key in menu.LAUNCH.values():
            require(main.count(menu.fs("ButtonClicked", key)) == 1, "missing DXP2 launcher")
        definition = archive.read("scenarios/sp/kronus.map").decode("latin1")
        table, = re.findall(r"^Territories\s*=\s*\{(.*?)\}", definition, re.M | re.S)
        sites = re.findall(r'"([^"]+)"', table)
        require(len(sites) == len(set(sites)) == count, "Kronus territories")
        links = set()
        for name in sites:
            require(menu.fs("ButtonClicked", name) in board, "missing selectable territory")
            ter = archive.read(f"scenarios/sp/{name}.ter").decode("latin1")
            entries = re.findall(r'^(MissionFile\w+)\s*=\s*"([^"]+)"', ter, re.M)
            require(len(entries) == 3 and {key for key, _ in entries} == {
                "MissionFileAttacking", "MissionFileAttackingConquered", "MissionFileDefending"
            }, "incomplete Kronus mission list")
            for key, stem in entries:
                require(("scenarios/sp/" + stem + ".sgb").lower() in archive.files, stem)
                links.add((name, key))
        print(f"DXP2 STOCK OK buttons=3 territories={len(sites)} mission_links={len(links)}")
    records = [
        chunk("DATAMMCD", 2001, u(1) + u(0)),
        chunk("DATAMMPL", 2004, u(500)),
        chunk("DATAMMRA", 2008, u(8) + bytes(8 * 36 + 28)),
        chunk("DATAMMTR", 2002, u(count) + bytes(count * 29)),
        chunk("DATAMMWG", 2001, u(0)),
        *(chunk(tag, 2000, u(0)) for tag in ("DATAMMPE", "DATAMMSP", "DATAMMHG")),
    ]
    info = chunk("DATASGFI", 2000, text(b"synthetic"))
    return root(chunk("FOLDSGMM", 2000, info + chunk("FOLDMMCS", 2002, b"".join(records))))


def events(before, main):
    # Reuse the reversible 0.21 stock-route check. Removing our 0.28
    # records in memory must get that exact intermediate timeline back.
    qa_party21.validate(before, main)
    baseline = menu.patch(before, main)
    movie = party28.patch(before, main)
    begin = next(i for i, t, _ in menu.segments(baseline) if t == 1)
    end = next(i for i, t, _ in menu.segments(movie) if t == 1)
    require(baseline[:4] + baseline[8:] == movie[:4] + movie[8:begin] + movie[end:],
            "changed original movie")
    require(len(movie) - struct.unpack_from("<I", movie, 4)[0] ==
            len(before) - struct.unpack_from("<I", before, 4)[0], "size convention")
    for clip in party28.EXTRA:
        require(menu.set_field(clip, "_visible", False) in movie[begin:end], "not hidden")
    require(menu.set_field("", "K5Ready", True) not in movie, "self activation")
    actions = set()
    for _, kind, payload in menu.segments(movie):
        if kind != 34:
            continue
        for cmd, value in re.findall(rb"FSCommand:(K5Party)\x00([A-Za-z]+)\x00", payload):
            name, key = cmd.decode("ascii"), value.decode("ascii")
            require(menu.fs(name, key) in payload, "invalid action encoding")
            actions.add((name, key))
            if key in party28.ACTIONS:
                require(menu.fs("PlaySound", "MetaMap/FE_MMSFX_button_click") in payload,
                        "missing stock click")
    expected = {"Cancel", "Retry", *party28.ACTIONS}
    expected.update({"Solo", "Host", *menu.LAUNCH.values()} if main else {"Prev", "Next", "Refresh", "Invite"})
    require(actions == {("K5Party", key) for key in expected}, f"wrong GFX actions {actions}")
    return " ".join("/".join(pair) for pair in sorted(actions))


def tape(game=None, data=None, saved=None):
    if (game is None) != (data is None):
        raise ValueError("Provide both a DE directory and staged K5 Data, or neither")
    if game:
        first = SGA(game / "DXP3/DXP3Data.sga").read("art/ui/swf/metamap_mainmenu.gfx")
        second = (data / "art/ui/swf/metamap.gfx").read_bytes()
        if b"K5Focus32\0" in second:
            import party32
            installed = (data / party32.MAIN).read_bytes()
            require(party32.unpatch(installed, True) == first, "unexpected Kaurava V main menu")
            second = party32.unpatch(second, False)
    else:
        first, second = qa_party21.fixture(True), qa_party21.fixture(False)
    stock = fixture["strategy"](0xffffffff) if saved is None else saved.hex()
    return "\n".join((events(first, True), events(second, False), stock, kronus(game),
                      fixture["strategy"](32, supply=590), ""))


def probe(exe, packet, expected=None):
    result = subprocess.run([exe], cwd=exe.parent, input=packet, text=True, timeout=30,
                            encoding="utf-8", capture_output=True, creationflags=FLAGS)
    if expected is not None:
        require(result.returncode == 1 and result.stderr.strip() == expected,
                f"mutation escaped {expected!r}, got {result.returncode} {result.stderr!r}")
        return
    require(result.returncode == 0 and result.stdout.strip() == EXPECTED,
            f"menu harness {result.returncode} {result.stdout} {result.stderr}")
    return result.stdout.strip()


def check(exe, game, data, corpus):
    print("SYNTHETIC", probe(exe, tape()))
    if game or data:
        print("LOCAL GFX", probe(exe, tape(game, data)))
    if corpus:
        # Only the existing offline QA archive, never search user profiles.
        names = ("savegame0.cmp", "savegame3.cmp", "savegame6.cmp")
        runs = [p for p in corpus.glob("*/inspect") if p.is_dir() and
                all((p / filename).is_file() for filename in names)]
        require(len(runs) == 1, "expected one archived two-battle run")
        for name in names:
            path = runs[0] / name
            require(not path.is_symlink() and path.resolve().is_relative_to(corpus.resolve()) and
                    0 < path.stat().st_size < 1048576, "invalid fixture")
            raw = path.read_bytes()
            before = hashlib.sha256(raw).digest()
            print("RECORDED", name, probe(exe, tape(game, data, raw)))
            require(hashlib.sha256(path.read_bytes()).digest() == before, "archive changed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("executable", type=Path)
    cli.add_argument("--game", type=Path)
    cli.add_argument("--data", type=Path)
    cli.add_argument("--corpus", type=Path)
    args = cli.parse_args()
    check(args.executable.resolve(strict=True), args.game, args.data, args.corpus)
