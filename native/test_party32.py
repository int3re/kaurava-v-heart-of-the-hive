"""Verify the reversible campaign patch and the local installer delta.

Run with -B and a K5_WORK_ROOT. The optional --ruffle test replays the
staged retail timelines. --adapter supplies a locally built Menu28 QA binary.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch as override
import zlib

import party32 as ui
import child19
import test_menu28
import workspace19 as work

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "installer"))
import make_payload as payload

p = ui.p
CAMPAIGN = "scenarios/sp/kaurava.map"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def reject(call, exc=ValueError):
    try:
        call()
    except exc:
        return
    raise AssertionError("Invalid input accepted")


def package(game, mods, output):
    local = payload.Local(game, {n: mods / n for n in payload.deps16.NAMES})
    for key, raw in output.items():
        source = local.find("Mod/Data/" + key)
        p.require(source == ("DXP3", key), "Unexpected installer donor")
        donor = payload.bundle.patch_base(source[0], local.read(*source))
        diff = payload.delta(donor, raw)
        restored = payload.bundle.rebuild(donor, diff, len(raw))
        p.require(restored == raw and diff.startswith(payload.bundle.MAGIC) and len(diff) < len(raw),
                  "Installer delta did not reconstruct this movie")
        print(f"DXP3 {key} donor={len(donor)} target={len(raw)} delta={len(diff)} "
              f"zlib={len(zlib.compress(diff))}")


def prepare(files, game, data, mods):
    before = {name: ui._read(data / name) for name in (ui.BOARD, CAMPAIGN)}
    expected = ui.prepare(game, data)
    retail = ui.stock(game)
    first, board = (ui.unpatch(expected[name], name == ui.MAIN) for name in ui.FILES)
    p.require(first == retail[ui.MAIN] and ui.prepare(game, data) == expected, "Non-reproducible UI")
    package(game, mods, expected)

    # Work with just the three required inputs. A failure must put an earlier
    # board back exactly, without creating or replacing unrelated files.
    stage = files / "tiny/KauravaNative/Mod/Data"
    for name, blob in ((ui.BOARD, board), (CAMPAIGN, before[CAMPAIGN])):
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
    menu, mapfile = (stage / name for name in ui.FILES)
    original = ui.prepare(game, stage)
    p.require(original == expected, "Staging differs")
    foreign = menu.with_name(menu.name + ".k5-32")
    foreign.write_bytes(b"reserved")
    reject(lambda: ui.install(game, stage), FileExistsError)
    p.require(foreign.read_bytes() == b"reserved" and mapfile.read_bytes() == board, "Foreign file touched")
    foreign.unlink()
    with override.object(Path, "rename", side_effect=OSError("test interrupted publish")):
        reject(lambda: ui.install(game, stage), OSError)
    p.require(not menu.exists() and mapfile.read_bytes() == board and
              not list(menu.parent.glob("*.k5-32")), "Incomplete rollback")

    menu.write_bytes(b"unrelated mod content")
    reject(lambda: ui.install(game, stage))
    p.require(menu.read_bytes() == b"unrelated mod content", "Foreign override touched")
    menu.unlink()
    (stage / CAMPAIGN).write_bytes(before[CAMPAIGN].replace(b'"K5_Ruins"', b'"KX_Ruins"'))
    reject(lambda: ui.install(game, stage))
    (stage / CAMPAIGN).write_bytes(before[CAMPAIGN])
    reject(lambda: ui._stage(work.root() / "current/KauravaNative/Mod/Data"))
    reject(lambda: ui.patch(first[:-1] + b"!", True))
    reject(lambda: ui.patch(retail[ui.BOARD], False))
    reject(lambda: ui.patch(board.replace(b"K5_Ruins", b"KX_Ruins"), False))
    reject(lambda: ui.patch(expected[ui.BOARD], False))
    reject(lambda: ui.patch(ui.SGA(game / "DXP2/DXP2Data.sga").read(ui.MAIN), True))
    for main in (True, False):
        name = ui.MAIN if main else ui.BOARD
        broken = expected[name].replace(b"K5Focus32\0", b"KxFocus32\0", 1)
        reject(lambda: ui.unpatch(broken, main))
        p.require(p.set_field("", "K5Ready", True) not in expected[name], "self-arming overlay")
        p.require(expected[name].count(b"K5Focus32\0") == 1, "duplicate menu layer")

    p.require(ui.install(game, stage) == (ui.BOARD, ui.MAIN), "Expected a new UI")
    p.require(not ui.install(game, stage), "Repeat installation not idempotent")
    p.require(all(ui._read(stage / name) == blob for name, blob in expected.items()), "Wrong staged UI")
    p.require(all(ui._read(data / name) == value for name, value in before.items()), "Source changed")
    print("PARTY32 STAGE OK reversible=2 idempotent=1 interrupted=1 unchanged=1")
    return stage


def replay(files, game, stage, package, adapter=None):
    env = dict(os.environ)
    env.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path(os.environ["LOCALAPPDATA"]) / "ms-playwright"))
    for name in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOME"):
        target = files / name
        target.mkdir()
        env[name] = str(target)
    result = child19.run(files, [sys.executable, "-B", HERE / "test_movie32.py", game, stage, package],
                         cwd=files, env=env, stdout=subprocess.PIPE, timeout=220, creationflags=FLAGS)
    result.check_returncode()
    observed = json.loads(result.stdout)
    actual = [" ".join(observed[key]) for key in ("main", "board")]
    stock = test_menu28.tape(game, stage).splitlines()
    p.require(actual == stock[:2], "Mismatch between button activations and Menu28 controls")
    print("PARTY32 MOVIE OK", observed["counts"], "commands", [len(s.split()) for s in actual])
    if adapter:
        # Supply actual FSCommand pairs collected by the browser. The rest of
        # the packet is the regular C++ runner's offline campaign fixture.
        packet = "\n".join(actual + stock[2:]) + "\n"
        run = child19.run(files, [adapter], cwd=files, env=env, input=packet.encode("ascii"),
                          stdout=subprocess.PIPE, timeout=30, creationflags=FLAGS)
        run.check_returncode()
        p.require(run.stdout.decode("ascii").strip() == test_menu28.EXPECTED, "Unexpected adapter result")
        print("PARTY32 REPLAY", test_menu28.EXPECTED)


def check(game, data, mods, ruffle=None, adapter=None):
    if adapter and not ruffle:
        raise ValueError("--adapter requires --ruffle")
    with work.session("party32") as files:
        stage = prepare(files, game, data, mods)
        if ruffle:
            replay(files, game, stage, ruffle, adapter)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--game", type=Path, required=True)
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--mods", type=Path, required=True)
    cli.add_argument("--ruffle", type=Path)
    cli.add_argument("--adapter", type=Path)
    args = cli.parse_args()
    check(*(path.absolute() if path else None for path in vars(args).values()))
