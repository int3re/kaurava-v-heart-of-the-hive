"""Read back the ten mobile broods and check attachments on animated skin."""
from collections import Counter
import struct
import numpy as np

import broods192 as brood
import distance194
import pose15
from qa_crown191 import _contacts
import remesh15 as whm
from world3d import walk


def reference(label, src, dst, *, ordered=False):
    """Recover the previous render stage only after verifying the final bytes."""
    if brood.MAT.encode() not in dst:
        return dst
    import troops15
    assert label in brood.NAMES, label
    base = troops15._upgrade(src, label, ordered=ordered)
    sculpted = brood.patch(label, base)
    if dst != sculpted:
        import finish192
        assert dst == finish192.patch(label, sculpted), label
    return base


def _material(blob):
    fields = list(walk(blob))
    key = brood.MAT.encode("ascii")
    assert blob.count(key) == 4
    attr, = [b for k, _, _, b, _ in fields if k == "DATAATTR"]
    assert struct.unpack("<4I", attr) == (10, 512, 512, 10)
    bits, = [b for k, _, _, b, _ in fields if k == "DATADATA"]
    assert len(bits) == sum(max(4, 512 >> j)**2 for j in range(10))
    blocks = np.frombuffer(bits, "<u4").reshape(-1, 4)
    assert np.all(blocks[:, :2] == 0xffffffff)
    assert len(np.unique(blocks[:, 2])) > 150
    channels = [b for k, _, _, b, _ in fields if k == "DATACHAN"]
    assert len(channels) == 6 and channels[0][16:].startswith(key)
    assert not any(key in row for row in channels[1:])


def _geometry(mesh, islands):
    """Check individual shells, then retain indices to probe animated poses."""
    first = len(mesh.positions) - sum(n for _, n, _ in islands)
    assert 0 < first < len(mesh.positions) <= 65535
    assert mesh.faces.size <= 65535 and mesh.materials[-1].name == brood.MAT
    assert all(m.faces.max() < first for m in mesh.materials[:-1])
    uv = mesh.uv[first:]
    assert ((uv > 0) & (uv < 1)).all()
    assert np.allclose(whm._length(mesh.normals[first:]), 1, atol=1e-5)
    points = mesh.positions.astype(float)
    assert np.isfinite(points).all()
    faces = mesh.materials[-1].faces.astype(int)
    index = 0
    probes = []
    for bone, n, size in islands:
        sub = faces[index:index+size]
        assert np.array_equal(np.unique(sub), np.arange(first, first+n))
        joint = dict(mesh.palette)[bone]
        assert np.all(mesh.indices[first:first+n] == [joint, 255, 255, 255])
        assert np.all(mesh.weights[first:first+n] == [1, 0, 0, 0])
        edges = np.vstack([sub[:, [i, (i+1) % 3]] for i in range(3)])
        counts = Counter(map(tuple, edges))
        assert counts and all(v == counts[b, a] == 1 for (a, b), v in counts.items())
        x, y, z = points[sub].transpose(1, 0, 2)
        normals = np.cross(y-x, z-x)
        assert whm._length(normals).min() > 1e-9
        assert np.sum((x-points[first:first+n].mean(0))*normals) > 0
        probes.append(edges[edges[:, 0] < edges[:, 1]])
        index += size
        first += n
    assert index == len(faces)
    return probes


def _sample(name, model, probes):
    worst = float("inf")
    for mesh in model.meshes:
        if mesh.name not in probes:
            continue
        points = mesh.positions.astype(float)
        skin = points[np.vstack([m.faces for m in mesh.materials[:-1]])]
        lo, hi = skin.min(1), skin.max(1)
        for edges in probes[mesh.name]:
            segments = points[edges]
            # Cull distant host faces before testing each shell for separation.
            near = (lo <= segments.max((0, 1))) & (hi >= segments.min((0, 1)))
            count = _contacts(skin[near.all(1)], segments)
            assert count >= 10, (name, mesh.name, edges.min(), count)
            worst = min(worst, count)
    return worst


def _unpacked(name, packed, ordered):
    """Rebuild the four-section reference for per-joint contact and pose checks."""
    import troops15
    src = (troops15.ART / brood.TROOPS / (name + ".whm")).read_bytes()
    base = troops15._upgrade(src, name, ordered=ordered)
    whm._audit(whm.read(src), whm.read(base))
    # Keep any final combat animation changes from the staged model.
    ref = whm.read(base)
    ref._source = packed._source
    assert ref.bones == packed.bones
    assert [(m.name, m.parent) for m in ref.meshes] == [(m.name, m.parent) for m in packed.meshes]
    brood._check_visibility(packed)
    body, head = (_slot(ref, part) for part in ("body", "head"))
    skin, plates = (_slot(packed, part) for part in ("body", "head"))
    assert set(skin.palette) == set(body.palette + head.palette)
    assert len(skin.palette) <= 32 and len(skin._prefix) > len(body._prefix)
    assert plates.materials[0].name == brood.MAT
    assert skin.materials[0].name == body.materials[0].name == head.materials[0].name
    assert len(skin.materials) == len(plates.materials) == 1
    cut = len(body.positions)
    assert np.array_equal(skin.faces, np.vstack((body.faces, head.faces + cut)))
    shell_faces = []
    start = 0
    for m in (head, body):
        pieces = [(bone, part) for slot, bone, part in brood.sites(name) if slot == m.name]
        offset = len(m.positions)
        brood._attach(m, pieces)
        shell_faces.append(m.materials[-1].faces.astype(int) - offset + start)
        start += len(m.positions) - offset
    assert np.array_equal(plates.faces, np.vstack(shell_faces))
    _same_buffers(ref, packed, brood.VERTEX)
    return ref


def _slot(model, name):
    mesh, = [m for m in model.meshes if m.name == name]
    return mesh


def _same_buffers(ref, packed, fields):
    body, head = (_slot(ref, part) for part in ("body", "head"))
    skin, plates = (_slot(packed, part) for part in ("body", "head"))
    b, h = (int(m.materials[-1].faces.min()) for m in (body, head))
    for field in fields:
        x, y = getattr(body, field), getattr(head, field)
        assert np.array_equal(getattr(skin, field), np.vstack((x[:b], y[:h]))), field
        assert np.array_equal(getattr(plates, field), np.vstack((y[h:], x[b:]))), field


def _inspect(name, blob, ordered=False):
    model = whm.read(blob)
    assert whm.write(model) == blob
    packed = model if name in brood.PACKED else None
    if packed:
        model = _unpacked(name, packed, ordered)
    keys = [b[4:].decode("ascii") for tag, _, _, b, _ in walk(blob) if tag == "DATASSHR"]
    assert keys[-1] == brood.MAT and keys.count(brood.MAT) == 1
    layout = {}
    for part, bone, (points, _, faces) in brood.sites(name):
        layout.setdefault(part, []).append((bone, len(points), len(faces)))
    probes = {}
    triangles = 0
    for mesh in model.meshes:
        assert sum(m.name == brood.MAT for m in mesh.materials) == int(mesh.name in layout)
        if mesh.name in layout:
            probes[mesh.name] = _geometry(mesh, layout[mesh.name])
            triangles += len(mesh.materials[-1].faces)
    assert probes.keys() == layout.keys() and 0 < triangles <= brood.BUDGET[name]
    if name == "warrior":
        for i, crests in enumerate(({"crest1"}, {"crest2"}, {"crest2", "crest3"}), 1):
            active = pose15.visible(model, "idle_all_1", .1, [f"vis_crest_{i}"])
            assert {part for part in active if part.startswith("crest")} == crests
    worst = _sample(name, model, probes)
    clips = pose15.animations(model)
    for prefixes in (("idle_1", "idle_all_1"), ("run_1", "move_1", "move_all_1"),
                     ("melee_attack_1", "melee_attack_stfr_1", "melee_attack_bs_ds",
                      "melee_1", "sync_kill_1")):
        clip = next(c for c in clips if c.startswith(prefixes))
        for t in (0., .42, .84):
            posed = pose15.pose(model, clip, t)
            if packed:
                _same_buffers(posed, pose15.pose(packed, clip, t), ("positions", "normals"))
            worst = min(worst, _sample(name, posed, probes))
    return sum(map(len, probes.values())), triangles, worst


def check(data):
    shader = (data / brood.RSH).read_bytes()
    _material(shader)
    assert shader == brood.material((data / brood.chitin18.RSH).read_bytes())
    stats = [_inspect(name, (data / brood.TROOPS / (name+".whm")).read_bytes(), distance194.enabled(data))
             for name in brood.NAMES]
    pieces, triangles, crossings = zip(*stats)
    assert pieces == (4, 5, 5, 4, 11, 12, 12, 12, 9, 16)
    print("BROODS PASS |", len(stats), "combat WHMs |", sum(pieces), "closed shells |",
          sum(triangles), "extra triangles | 9 poses per WHM | min skin crossings", min(crossings))
