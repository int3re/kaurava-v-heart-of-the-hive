"""Inspect the actual serialized Tyrant plates, including both frontend rigs."""
from collections import Counter
import numpy as np
import chitin18
import crown191
import remesh15 as whm
import tyrant19 as ty


def _contacts(host, segments):
    """Count distinct shell edges crossing the original skin in bind pose."""
    lo, hi = host.min(1), host.max(1)
    left, right = segments.min(1)[:, None], segments.max(1)[:, None]
    j, k = np.where(((left <= hi) & (right >= lo)).all(2))
    x, y, z = host[k].transpose(1, 0, 2)
    src, dst = segments[j].transpose(1, 0, 2)
    d, e, g = dst - src, y - x, z - x
    h = np.cross(d, g)
    det = (e * h).sum(1)
    r = src - x
    c = np.cross(r, e)
    with np.errstate(divide="ignore", invalid="ignore"):
        u = (r * h).sum(1) / det
        v = (d * c).sum(1) / det
        t = (g * c).sum(1) / det
    hit = (np.abs(det) > 1e-12) & (u > 0) & (v > 0) & (u + v < 1) & (t > 0) & (t < 1)
    return len(set(j[hit]))


def _examine(mesh, start, sizes, bone, probe):
    n = len(mesh.positions)
    assert n == start + sum(sizes)
    assert mesh.materials[-1].name == chitin18.MAT
    assert all(p.faces.max() < start for p in mesh.materials[:-1])
    joint = dict(mesh.palette)[bone]
    assert np.all(mesh.indices[start:] == [joint, 255, 255, 255])
    assert np.all(mesh.weights[start:] == [1, 0, 0, 0])
    assert np.allclose(whm._length(mesh.normals[start:]), 1, atol=1e-5)
    uv = mesh.uv[start:]
    assert ((uv > 0) & (uv < 1)).all()
    points = mesh.positions.astype(float)
    assert np.isfinite(points).all()
    faces = mesh.faces.astype(int)
    exterior = faces.max(1) >= start
    assert (exterior == (faces.min(1) >= start)).all()
    skin = points[faces[~exterior]]
    shells = [ids for ids in chitin18.islands(mesh) if min(ids) >= start]
    assert [len(ids) for ids in shells] == sizes
    for ids in shells:
        assert ids == list(range(ids[0], ids[0] + len(ids)))
        sub = faces[(faces.min(1) >= ids[0]) & (faces.max(1) <= ids[-1])]
        edges = np.vstack([sub[:, [i, (i+1) % 3]] for i in range(3)])
        counts = Counter(map(tuple, edges))
        assert counts and all(v == counts[b, a] == 1 for (a, b), v in counts.items())
        x, y, z = points[sub].transpose(1, 0, 2)
        normals = np.cross(y - x, z - x)
        assert whm._length(normals).min() > 1e-8
        assert np.sum((x - points[ids].mean(0)) * normals) > 0
        if probe:
            distinct = edges[edges[:, 0] < edges[:, 1]]
            assert _contacts(skin, points[distinct]) >= 10, (mesh.name, ids[0])


def check(data):
    reference = whm.read((data / ty.CAMPAIGN).read_bytes())
    original = ty._mesh(reference, "basebody").positions[:400]
    base = np.c_[original, np.ones(400)]
    for path in (ty.CAMPAIGN, ty.BASE, ty.FRONT, ty.GEAR):
        model = reference if path == ty.CAMPAIGN else whm.read((data / path).read_bytes())
        actual = ty._mesh(model, "basebody").positions[:400]
        space = np.linalg.lstsq(base, actual, rcond=None)[0]
        assert np.linalg.det(space[:3]) > .10 and np.max(abs(base @ space - actual)) < 1e-4
        for name, start, sizes, bone in (
                ("basehead", 1749, [240]*4, crown191.SKULL),
                ("basebody", 6954, [156]*6 + [288]*2, crown191.THORAX)):
            source = ty._mesh(reference, name).positions[start:]
            mesh = ty._mesh(model, name)
            _examine(mesh, start, sizes, bone, path == ty.CAMPAIGN)
            expected = np.c_[source, np.ones(len(source))] @ space
            assert np.max(abs(expected - mesh.positions[start:])) < 2e-4, (name, path)
    print("PASS Moloch armour | 4 models | 12 closed shells each | bone, UV and skin contact")
