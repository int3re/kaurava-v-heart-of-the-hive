"""Read the five original K5 attack layouts. Export only a coarse schematic.

The planner uses static terrain and markers. It cannot know the current camera,
scenario triggers, enemy fire, occupied plots, structures or unit footprints.
"""
from collections import deque
import math
import re
import struct

SITES = ("hive", "pool", "spores", "ruins", "wastes")
KINDS = ("starting_position", "relic_struct", "strategic_point_flag", "strategic_objective_struct")


def tile(point):
    x, z = point
    if not (-128 <= x < 128 and -128 <= z < 128):
        raise ValueError(f"Outside the playable square {point}")
    return int((z + 128) // 2) * 128 + int((x + 128) // 2)


def centre(index):
    z, x = divmod(index, 128)
    return 2 * x - 127, 2 * z - 127


def visible(a, b, clearance):
    # The grid is at 2 m. Check every quarter metre and leave a buffer of at
    # least one grid cell. This prevents diagonal clipping at a blocked corner.
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = max(1, math.ceil(math.hypot(dx, dz) * 4))
    return all(clearance[tile((a[0] + dx * i / n, a[1] + dz * i / n))] >= 3 for i in range(n + 1))


def trace(start, relic, clearance):
    begin, end = tile(start), tile(relic)
    if min(clearance[begin], clearance[end]) < 3:
        raise ValueError("Blocked deployment or objective")
    todo = deque([begin])
    parent = {begin: None}
    while todo and end not in parent:
        cell = todo.popleft()
        for other in (cell - 128, cell + 128, cell - 1, cell + 1):
            if not (0 <= other < len(clearance)) or abs(cell % 128 - other % 128) > 1:
                continue
            if other not in parent and clearance[other] >= 3:
                parent[other] = cell
                todo.append(other)
    if end not in parent:
        raise ValueError("No clear passage")
    trail = []
    pos = end
    while pos is not None:
        trail.append(centre(pos))
        pos = parent[pos]
    trail.reverse()
    trail[0], trail[-1] = start, relic
    # Remove staircase bends without cutting across the impassable mask.
    result = [start]
    left = 0
    while left < len(trail) - 1:
        left = next(i for i in range(len(trail) - 1, left, -1) if visible(trail[left], trail[i], clearance))
        result.append(trail[left])
    assert len(result) >= 2 and result[-1] == relic
    return result


def read_layout(file):
    from world3d import walk, vals
    from invasion9 import unpackbp
    rows = list(walk(file.read_bytes()))

    def only(name):
        raw, = (body for tag, _, _, body, _ in rows if tag == name)
        return raw

    blueprints = unpackbp(only("DATAEBPT"))
    markers = {key: [] for key in KINDS}
    for tag, _, _, raw, _ in rows:
        if tag != "DATAENTI":
            continue
        name = blueprints[vals(raw, 4, "I")[0]].replace("\\", "/").split("/")[-1].removesuffix(".rgd")
        if name in markers:
            x, _, z = vals(raw, 44, "3f")
            assert x.is_integer() and z.is_integer()
            markers[name].append((int(x), int(z)))

    assert [len(markers[key]) for key in KINDS] == [4, 2, 12, 3]
    assert len({point for points in markers.values() for point in points}) == 21
    starts, relics, flags, objectives = [sorted(markers[k], key=lambda p: (-p[1], p[0])) for k in KINDS]
    assert starts == [(-96, 96), (96, 96), (-96, -96), (96, -96)]
    imp, pr = only("DATAIMAP"), only("DATAPRMP")
    assert struct.unpack_from("<II", imp) == (128, 128)
    assert struct.unpack_from("<IIfII", pr) == (128, 128, 2, 1, 7)
    mask, clearance = imp[8:], pr[20:]
    assert len(mask) == len(clearance) == 128 * 128 and set(mask) == {0, 1}
    assert all((c == 0) == bool(w) for w, c in zip(mask, clearance))
    assert all(not mask[tile(p)] for p in starts + relics + flags + objectives)
    # Compression is lossless here. Every 4x4 block is a single navigation sector.
    walls = []
    for z in range(0, 128, 4):
        for x in range(0, 128, 4):
            value, = {mask[128 * (z + k) + x + j] for k in range(4) for j in range(4)}
            if value:
                walls.append(z // 4 * 32 + x // 4)
    h = only("DATAHMAP")
    assert struct.unpack_from("<II", h) == (257, 257) and len(h) == 8 + 257 ** 2
    # Sample the original height field inside the playable square. The UI
    # interpolates contours from this 33x33 relief. It contains no texture data.
    relief = [h[8 + 257 * z + x] for z in range(64, 193, 4) for x in range(64, 193, 4)]
    low, high = min(relief), max(relief)
    assert high > low
    contours = "".join(format(round(15 * (r - low) / (high - low)), "x") for r in relief)
    routes = [[trace(a, b, clearance) for b in relics] for a in starts]
    return dict(starts=starts, relics=relics, flags=flags, objectives=objectives,
                walls=walls, relief=contours, routes=routes)


def atlas(sp, ru):
    import invasion9
    maps = []
    for slot, site in enumerate(SITES):
        lines = (sp / f"k5_{site}.ter").read_text("latin1")
        name, = re.findall(r'(?m)^Name\s*=\s*"\$(\d+)"', lines)
        mission, = re.findall(r'(?m)^MissionFileAttacking\s*=\s*"([^"]+)"', lines)
        assert mission == "4p_k5_" + invasion9.tags[slot]
        layout = read_layout(sp / (mission + ".sgb"))
        assert set(layout["relics"]) == set(invasion9.relics[slot])
        assert set(layout["objectives"]) == set(invasion9.centres[slot])
        assert set(layout["flags"]) == set(invasion9.economy(slot))
        maps.append(dict(site=site, name=ru[int(name)], **layout))
    return maps
