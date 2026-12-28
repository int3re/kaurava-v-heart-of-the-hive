"""Drive the menu, campaign clock, Lua adapter and panel together in one local process.

No game process, Steam runtime or user saves. The order deliberately jumps
between territories to exercise loading. It is not a legal sequence of turns.
"""
from pathlib import Path
import re
import subprocess
import sys
from test_fields26 import FLAGS, SGA, battle, fixture, require, scenarios, stage


def generate(game, data, wanted=None):
    stock = SGA(game / "DXP3/DXP3Data.sga")
    sp = data / "scenarios/sp"
    sites = dict(scenarios(sp))
    order = [34, 35, 3, 23, 30, 19, 31, 32, 33]
    order += [i for i in sites if i not in order]
    if wanted is not None:
        order = wanted
    home = 0xffffffff
    lines = [str(len(order)), fixture["strategy"](home, 800)]
    for index, site in enumerate(order):
        stem = sites[site]
        path = "scenarios/sp/" + stem.lower() + ".sgb"
        sgb = (data/path).read_bytes() if (data/path).is_file() else stock.read(path)
        w, d, grid, _, marks = stage(sgb)
        # One real flag target and an open location away from its marker.
        flag, kind, x, z = marks[0]
        open_cell = next(i for i,free in enumerate(grid)
                         if free == 1 and abs(i%255-flag%255) + abs(i//255-flag//255) > 24)
        lines.extend([f"{site} {flag} {kind} {x} {z} {open_cell} {w} {d}", path, sgb.hex(),
                      fixture["strategy"](site, 810+index), battle(site, stem),
                      fixture["strategy"](home, 900+index, True, kept=True)])
    return ("\n".join(lines)+"\n").encode("ascii")


def test(executable, game, data, build):
    require(bool(re.fullmatch("[a-f0-9]{64}", build)), "Campaign marker")
    packet = generate(game, data)
    result = subprocess.run([executable, "campaign27", build], input=packet, cwd=executable.parent,
                            capture_output=True, creationflags=FLAGS, timeout=100)
    expected = ("CAMPAIGN OK sites=36 invitations=1 contacts=2 prepares=36 returns=36 "
                "saves=36 scenes=72 captures=36 changes=36 resumes=72 defeat=1 cleanup=1")
    require(result.returncode == 0 and result.stdout.decode("utf8").strip() == expected,
            f"Combined run failed {result.returncode} {result.stdout!r} {result.stderr!r}")
    print(expected, flush=True)


if __name__ == "__main__":
    test(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:4]), sys.argv[4])
