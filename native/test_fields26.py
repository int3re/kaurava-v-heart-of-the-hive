"""Verify the attack catalog against a staged campaign and a local DE installation.

Only for the offline harness. SGB data and optional archived battle checkpoints
are read locally and passed on stdin. The install is never used for output.
"""
from pathlib import Path
import argparse
import collections
import hashlib
import math
import re
import runpy
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from sga import SGA

fixture = runpy.run_path(str(HERE / 'test-host17.py'))
u, text, chunk, root = (fixture[key] for key in ("u", "text", "chunk", "root"))
BANNERS = {0: "hormagaunt", 1: "termagant", 6: "hormagaunt", 10: "hormagaunt",
           14: "genestealer", 18: "termagant", 22: "termagant",
           24: "hormagaunt", 30: "termagant"}
TYPES = (b"strategic_point_flag.rgd", b"strategic_objective_struct.rgd", b"relic_struct.rgd")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def scenarios(sp):
    rule = (sp.parent.parent / "scar/winconditions/K5Brood.scar").read_text("latin1")
    for marker in ("K5Brood", "K5Landing"):
        require(re.search(rf"^{marker}\s*=\s*{marker}\s+or\s+\{{", rule, re.M),
                "Missing campaign rule " + marker)
    raw = (sp / "kaurava.map").read_text("latin1")
    rows, = re.findall(r"^Territories\s*=\s*\{(.*?)\}", raw, re.M | re.S)
    stripped = re.sub(r"--\[\[.*?\]\]", "", rows, flags=re.S)
    names = re.findall(r'^\s*"([a-zA-Z0-9_-]+)"', stripped, re.M)
    require(len(names) == len(set(names)) == 36, "Territory count")
    for site, name in enumerate(names):
        data = (sp / (name.lower() + ".ter")).read_text("latin1")
        stem, = re.findall(r'^MissionFileAttacking\s*=\s*"([a-zA-Z0-9_ -]+)"', data, re.M)
        if site not in BANNERS:
            require('"K5Brood"' in data and re.search(r'^ScriptedMission\s*=\s*false', data, re.M),
                    "Missing K5 skirmish configuration " + name)
        else:
            require(re.search(r'^ScriptedMission\s*=\s*true', data, re.M) and stem.startswith("Stronghold_"),
                    "Wrong headquarters type " + name)
            script = (sp / (stem.lower() + ".scar")).read_text("latin1")
            scenes = set(re.findall(r"Util_StartNIS\s*\(\s*EVENTS\.(\w+)", script))
            require(scenes and scenes <= {"NIS_Intro", "NIS_Opening", "NIS_Outro", "NIS_Victory", "NIS_Closing"},
                    "Check NIS gate " + name)
        yield site, stem


def children(data):
    p = 0
    while p < len(data):
        tag = data[p:p+8]
        version, length, label = struct.unpack_from("<III", data, p + 8)
        p += 20 + label
        require(p + length <= len(data), "Short chunk")
        yield tag, version, data[p:p+length]
        p += length
    require(p == len(data), "Unknown suffix")


def parts(data, *tags):
    for tag in tags:
        data, = [payload for key, _, payload in children(data) if key == tag.encode("ascii")]
    return data


def points(data):
    world = parts(data, "FOLDSCEN", "FOLDSMEG")
    table = parts(world, "DATAEBPT")
    n, = struct.unpack_from("<I", table)
    p, types = 4, []
    for _ in range(n):
        size, = struct.unpack_from("<I", table, p)
        p += 4
        key = table[p:p+size].lower().replace(b"\\", b"/").split(b"/")[-1]
        p += size
        types.append(TYPES.index(key) + 1 if key in TYPES else 0)
    require(p == len(table), "Wrong blueprint table")
    for key, _, data in children(parts(world, "FOLDENTL")):
        if key == b"FOLDENTY":
            info = parts(data, "DATAENTI")
            kind = types[struct.unpack_from("<I", info, 4)[0]]
            if kind:
                x, z = struct.unpack_from("<f4xf", info, 44)
                require(math.isfinite(x) and math.isfinite(z), "Marker coordinates")
                yield kind, x, z


def stage(sgb):
    payload = sgb[24:]
    world = parts(payload, "FOLDSCEN", "FOLDWSTC")
    path = parts(world, "FOLDMSTC", "FOLDPFDR", "DATAPRMP")
    hmap = parts(world, "FOLDTERR", "FOLDTFAC", "FOLDCHAN", "DATAHMAP")
    w, d, tile, _, _ = struct.unpack_from("<IIfII", path)
    require((w, d) in {(128, 128), (256, 256), (256, 128), (128, 256), (512, 256)}
            and tile == 2 and len(path) == 20 + w*d, "Unexpected path dimensions")
    require(struct.unpack_from("<II", hmap) == (w*2+1, d*2+1), "Unexpected height dimensions")
    radius = max(w, d) - 2
    # Compute in metres, independently of the integer implementation.
    coord = [(n-127) / 127 * radius for n in range(255)]
    row = [int((v+d) // tile) * w if abs(v) <= d-2 else None for v in coord]
    col = [int((v+w) // tile) if abs(v) <= w-2 else None for v in coord]
    walk = path[20:]
    grid = bytes(2 if z is None or x is None else bool(walk[z+x]) for z in row for x in col)
    height = bytes(hmap[8 + int((.5 + j/32) * d) * (w*2+1) + int((.5 + i/32) * w)]
                   for j in range(33) for i in range(33))
    flags = []
    for kind, x, z in points(payload):
        require(abs(x) <= w - 2 and abs(z) <= d - 2, "Point in margin")
        address = lambda m: math.floor(127.5 + 127 * m / radius)
        k = address(x) + address(z)*255
        flags.append((k, kind, x, z))
    require(flags and len({f[0] for f in flags}) == len(flags), "Ambiguous markers")
    return w, d, grid, height, sorted(flags)


def battle(site, stem, broken=False):
    # The independent fixture exercises schema checks. Only the optional
    # second pass with --corpus reads previously recorded campaign saves.
    if site in BANNERS:
        shared = ['t_unit_exceptions = {}', 't_building_exceptions = {}',
                  'g_Nis_Blueprint = "tyranids_squad_k5nis_' + BANNERS[site] + '"']
        if site in {0, 14, 18, 30}:
            fields = ['g_factionName = "$18145001"', 'g_colorScheme = "Moloch"',
                      'g_raceName = "tyranids_race"', 'g_HQ_blueprint = "tyranids_hq"',
                      'g_Builder_blueprint = "tyranids_squad_woth"']
        else:
            fields = ['factionname = "$18145001"', 'colorscheme = "Moloch"',
                      'g_bonus_generator = "tyranids_digest_pool"',
                      'g_bonus_barracks = "tyranids_gaunt_hive"',
                      'g_bonus_barracks2 = "tyranids_xeno_hive"',
                      'g_bonus_research = "tyranids_warrior_hive"']
        cfg = "\n".join(shared + fields) + "\n"
        if broken:
            cfg = cfg.replace("Moloch", "unknown")
    else:
        marker = {31: "K5Hive", 32: "K5Delta", 33: "K5Delta", 34: "K5Port", 35: "K5Masts"}
        cfg = "K5Brood = {}\n" + marker.get(site, "K5Landing") + ("Fake" if broken else "") + " = {}\n"
    module = text(b"DXP3")
    header = chunk("DATAWMHD", 2001, bytes(8)+module)
    name = b"DATA:Scenarios\\SP\\" + stem.encode("ascii")
    desc = chunk("DATASDSC", 2, bytes(16)+module+u(0)+text(name))
    world = chunk("FOLDAPPD", 2, chunk("FOLDGINF", 2, chunk("FOLDWMAN", 2, desc)))
    data = chunk("DATALCFG", 1, cfg.encode("ascii"))
    state = chunk("FOLDSMEG", 2002, chunk("FOLDSCAR", 2, chunk("FOLDSCAR", 2, data)))
    return root(chunk("FOLDSVGM", 2005, header+world+chunk("FOLDSREF", 2, desc)+state))


def archived(folder, by_name):
    result = {}
    if not folder:
        return result
    for p in sorted(folder.glob("*/inspect/savegame*.sav")):
        if p.is_symlink() or not p.is_file() or not re.fullmatch(r"savegame[0-9]+\.sav", p.name, re.I):
            continue
        require(p.resolve().is_relative_to(folder.resolve()) and p.stat().st_size <= 16*1024*1024,
                "Invalid archive fixture")
        raw = p.read_bytes()
        body = parts(raw[24:], "FOLDSVGM")
        if not body:
            # Aborted writes in the archived test corpus have an empty root.
            # Still send them to the native reader as explicit rejection tests.
            result.setdefault(0, []).append((p, hashlib.sha256(raw).digest(), False))
            continue
        desc = parts(body, "FOLDSREF", "DATASDSC")
        pos = 20 + struct.unpack_from("<I", desc, 16)[0]
        pos += 4 + 2 * struct.unpack_from("<I", desc, pos)[0]
        size, = struct.unpack_from("<I", desc, pos)
        scenario = desc[pos+4:pos+4+size].decode("ascii").lower()
        site = by_name.get(scenario)
        require(site is not None, "Archive includes an unrelated scenario")
        cfg = parts(body, "FOLDSMEG", "FOLDSCAR", "FOLDSCAR", "DATALCFG")
        # A stock skirmish played on a K5 map does not enable co-op.
        expected = site in BANNERS or b"K5Brood" in cfg
        result.setdefault(site, []).append((p, hashlib.sha256(raw).digest(), expected))
    return result


def exercise(site, stem, sgb, dimensions, snapshots=(), diagrams=False):
    """Build one stdin fixture. Never include a path or write a scenario to disk."""
    w, d, grid, height, marks = dimensions
    raw = [f"{site} {w} {d} {len(marks)} {len(snapshots)} {int(diagrams)}", stem, sgb.hex(),
           grid.hex(), height.hex(), fixture["strategy"](site), battle(site, stem),
           battle(site, stem.upper() if site < 31 else stem), battle(site, stem, True)]
    raw.extend(f"{pos} {typ} {x} {z}" for pos, typ, x, z in marks)
    raw.extend(snapshots)
    return ("\n".join(raw)+"\n").encode("ascii")


def test(executable, game, data, build, corpus=None, diagrams=False):
    require(re.fullmatch("[a-f0-9]{64}", build), "Expected campaign build marker")
    sp = data / "scenarios/sp"
    directory = executable.resolve().parent
    if diagrams:
        require(not directory.is_relative_to(game.resolve()) and not directory.is_relative_to(data.resolve()),
                "Render only in the separate lab folder")
        require(not any(directory.glob("field26-*.svg")), "Existing diagrams")
    stock = SGA(game / "DXP3/DXP3Data.sga")
    entries = list(scenarios(sp))
    by_name = {"data:scenarios\\sp\\" + stem.lower(): i for i, stem in entries}
    require(len(by_name) == len(entries), "Shared scenario name")
    recordings = archived(corpus, by_name)
    totals, shapes, cells = collections.Counter(), collections.Counter(), collections.Counter()
    count = failures = 0
    for site, stem in entries:
        name = stem.lower() + ".sgb"
        sgb = (sp/name).read_bytes() if (sp/name).is_file() else stock.read("scenarios/sp/" + name)
        dimensions = stage(sgb)
        w, d, grid, _, marks = dimensions
        snapshots = []
        for p, stamp, valid in recordings.get(site, []):
            snapshot = p.read_bytes()
            require(hashlib.sha256(snapshot).digest() == stamp, "Recording changed before read")
            snapshots.append(("Y" if valid else "N") + snapshot.hex())
            failures += int(not valid)
        request = exercise(site, stem, sgb, dimensions, snapshots, diagrams)
        result = subprocess.run([executable, "field26", build], input=request,
                                cwd=directory, capture_output=True, timeout=45, creationflags=FLAGS)
        expect = f"FIELD26 OK {site} {len(marks)} {len(snapshots)}"
        if result.returncode or result.stdout.decode("utf8").strip() != expect:
            raise RuntimeError(f"{site} {stem}: {result.returncode} {result.stdout!r} {result.stderr!r}")
        if diagrams:
            picture = directory / f"field26-{site}.svg"
            require(picture.is_file() and picture.read_text("utf8").endswith("</svg>"), "Missing diagram")
        for p, stamp, _ in recordings.get(site, []):
            require(hashlib.sha256(p.read_bytes()).digest() == stamp, "Recording changed during test")
        count += len(snapshots)
        totals.update(kind for _, kind, _, _ in marks)
        cells.update(grid)
        shapes[(w, d)] += 1
    require(totals == {1: 578, 2: 83, 3: 79} and len(shapes) == 5, "K5 campaign layout drift")
    print(f"FIELDS OK maps={len(entries)} cells={sum(cells.values())} open={cells[1]} blocked={cells[0]} "
          f"margin={cells[2]} shapes={len(shapes)} flags={totals[1]} objectives={totals[2]} "
          f"relics={totals[3]} accepted={count-failures} rejected={failures} "
          f"recordedSites={sum(any(rec[2] for rec in group) for group in recordings.values())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("build")
    parser.add_argument("--corpus", type=Path, help="Local offline QA recordings only")
    parser.add_argument("--diagrams", action="store_true")
    args = parser.parse_args()
    test(args.executable.resolve(strict=True), args.game, args.data, args.build, args.corpus, args.diagrams)
