"""Vertex reuse for swarm views without relying on unverified WHM LODs.

The only operation allowed is a permutation of intact triangles within
an opaque draw range. UV seams, normals, bone weights, skinning, material
order, vertex buffers and near-view silhouettes remain untouched.
"""
from functools import lru_cache
import struct
from pathlib import Path
import numpy as np
from world3d import walk

SIZES = (8, 16, 32)
TARGETS = {"hormagaunt", "rangedgaunt", "spinegaunt", "warrior", "carnifex",
           "carnifex_khazi", "carnifex_skiller", "oldoneeye", "trygon"}
BASE = "art/ebps/races/tyranids/texture_share/"
SKINS = {BASE + n for n in ("hormagaunt", "spinegaunt", "termagaunt", "warrior",
                            "warrior_weapons", "carnifex", "trygon")}


def enabled(data):
    marker = Path(data).parents[1] / "k5-build.txt"
    return marker.is_file() and marker.read_text("ascii").strip() in ("0.19.4 preview","0.19.5 preview","0.19.6 preview","0.19.7 preview","0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview")


@lru_cache(maxsize=12)
def opaque(path):
    """Check all valid BC2 alpha texels. Ignore padding of sub-4px mips."""
    chunks = list(walk(path.read_bytes()))
    attr, = [v for k, _, _, v, _ in chunks if k == "DATAATTR"]
    payload, = [v for k, _, _, v, _ in chunks if k == "DATADATA"]
    fmt, width, height, count = struct.unpack("<4I", attr)
    if fmt != 10 or width != height or width not in (512, 1024) or count != width.bit_length():
        return False
    alpha = np.frombuffer(payload, "u1").reshape(-1, 16)[:, :8]
    if len(alpha) != sum(max(1, width >> (j + 2))**2 for j in range(count)):
        return False
    return (np.all(alpha[:-2] == 255) and alpha[-2, 0] == alpha[-2, 2] == 255 and
            int(alpha[-1, 0]) & 15 == 15)


def misses(rows, size):
    """Post-transform FIFO model, not a graphics API or a frame-time estimate."""
    last = {}
    count = 0
    for tri in rows:
        for index in tri:
            if count - last.get(index, -size) >= size:
                last[index] = count
                count += 1
    return count


def permutation(rows):
    adjacent = {}
    for i, tri in enumerate(rows):
        for v in tri:
            adjacent.setdefault(v, set()).add(i)
    order = []
    used = bytearray(len(rows))
    cache = []

    def score(k):
        tri = rows[k]
        return (-sum(v in cache for v in tri), sum(len(adjacent[v]) for v in tri), k)

    for seed in range(len(rows)):
        if used[seed]:
            continue
        i = seed
        while True:
            used[i] = 1
            order.append(i)
            for v in rows[i]:
                adjacent[v].discard(i)
                if v in cache:
                    cache.remove(v)
                cache.append(v)
            del cache[:-16]
            vertex = min((v for v in reversed(cache) if adjacent[v]),
                         key=lambda v: len(adjacent[v]), default=None)
            if vertex is None:
                break
            i = min(adjacent[vertex], key=score)
    return order


@lru_cache(maxsize=128)
def _stream(raw):
    faces = np.frombuffer(raw, "<u2").reshape(-1, 3)
    before = faces.tolist()
    order = permutation(before)
    if sorted(order) != list(range(len(before))):
        raise ValueError("Missing or repeated WHM triangle")
    arranged = faces[order]
    after = arranged.tolist()
    if any(misses(after, n) >= misses(before, n) for n in SIZES):
        return raw
    return arranged.tobytes()


def optimize(name, model, art):
    if name not in TARGETS:
        return
    for mesh in model.meshes:
        for mat in mesh.materials:
            if (mat.name in SKINS and len(mat.faces) >= 48 and
                    opaque(art / (mat.name + ".rsh"))):
                raw = _stream(mat.faces.astype("<u2", copy=False).tobytes())
                mat.faces = np.frombuffer(raw, "<u2").reshape(-1, 3).copy()


def audit(original, ordered):
    """Rebuild the unoptimized stream and verify exactly equal surface data."""
    import remesh15 as whm
    old, new = whm.read(original), whm.read(ordered)
    counts = np.zeros((2, len(SIZES)), dtype=np.int64)
    for a, b in zip(old.meshes, new.meshes, strict=True):
        for src, dst in zip(a.materials, b.materials, strict=True):
            if np.array_equal(src.faces, dst.faces):
                continue
            assert src.name == dst.name and src.name in SKINS
            before, after = src.faces.tolist(), dst.faces.tolist()
            assert sorted(before) == sorted(after)
            costs = np.array([[misses(rows, n) for n in SIZES] for rows in (before, after)])
            assert (costs[1] < costs[0]).all()
            counts += costs
            dst.faces = src.faces
    # Undoing only face order must restore every byte, including motion data.
    assert whm.write(new) == original
    return counts


def swarm(data):
    """Reproduce the 0.19.3 comparison, including untouched draw ranges."""
    import qa_mass192
    counts, batches = qa_mass192.scene(data)
    assert tuple(counts) == (256, 856552, 1185428, 1612), counts
    total = np.zeros(len(SIZES), dtype=np.int64)
    for model, _, number, active in batches:
        for mesh in model.meshes:
            if mesh.name in active:
                # Count a cold cache for every material of every instance.
                for mat in mesh.materials:
                    rows = mat.faces.tolist()
                    total += number * np.array([misses(rows, n) for n in SIZES])
    return total


def check_swarm(data):
    baseline = np.array([2200216, 1951688, 1790120])
    total = swarm(data)
    assert (total * 100 <= baseline * 80).all(), total
    # Ensure unreferenced and repeated indices do not accidentally count
    # as misses, and distinguish FIFO from LRU on a shared edge.
    assert misses([(0, 1, 2), (0, 3, 0)], 3) == 5
    print("SWARM INDEX PASS - 256 models, FIFO 8/16/32 misses", baseline, "->", total)
