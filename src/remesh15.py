"""WHM v2 mesh reader and crease-aware subdivision for campaign models.

All bind vertices are in model space, including rigid attachments. Skin indices
are global skeleton indices, not offsets in the mesh's list of used bones.
Positions, normals, texture coordinates and bone order use the original axes.
"""
from dataclasses import dataclass, field, replace
from pathlib import Path
import struct
import numpy as np


MODELS = (
    "art/ebps/races/tyranids/troops/k5titan_fe.whm",
    "art/ui/3d_models/k5_frontend.whm",
    "art/ui/3d_models/k5_wargear.whm",
)
_FILE = b"Relic Chunky\r\n\x1a\0\x01\0\0\0\x01\0\0\0"
_SKIN = np.dtype([("weights", "<f4", (3,)), ("indices", "u1", (4,))])
_HEADER = struct.Struct("<8sIII")


@dataclass(frozen=True)
class Bone:
    name: str
    parent: int
    position: tuple  # local translation
    rotation: tuple  # local quaternion (x, y, z, w)


@dataclass
class Material:
    name: str
    faces: np.ndarray  # global mesh vertex indices, M x 3


@dataclass
class Mesh:
    name: str
    parent: int  # rigid attachment, -1 if unparented or skinned
    positions: np.ndarray
    normals: np.ndarray
    uv: np.ndarray
    indices: np.ndarray  # N x 4, padding 255
    weights: np.ndarray  # N x 4, zero for unused slots
    materials: list
    palette: tuple  # (bone name, global index) pairs
    _prefix: bytes = field(repr=False)

    @property
    def faces(self):
        return self.materials[0].faces if len(self.materials) == 1 else np.vstack([m.faces for m in self.materials])


@dataclass
class Model:
    bones: list
    meshes: list
    _source: bytes = field(repr=False)


def _chunks(data, start=0):
    p = start
    while p < len(data):
        kind, version, length, n = _HEADER.unpack_from(data, p)
        p += _HEADER.size
        if p + n + length > len(data):
            raise ValueError(f"Truncated {kind} chunk")
        name = data[p:p+n]
        p += n
        yield kind, version, name, data[p:p+length]
        p += length


def _u32(data, p):
    return struct.unpack_from("<I", data, p)[0]


def _text(data, p):
    length = _u32(data, p)
    if length > len(data) - p - 4:
        raise ValueError("Invalid WHM string length")
    return data[p+4:p+4+length].decode("latin1"), p + 4 + length


def _bones(raw):
    bones = []
    p = 4
    for _ in range(_u32(raw, 0)):
        name, p = _text(raw, p)
        parent, *transform = struct.unpack_from("<i7f", raw, p)
        p += 32
        bones.append(Bone(name, parent, tuple(transform[:3]), tuple(transform[3:])))
    if p != len(raw):
        raise ValueError("Unexpected skeleton data")
    return bones


def _mesh(raw, name, parent):
    opaque, used, triangles, reserved, nbones = struct.unpack_from("<IBIII", raw)
    if used != 1 or reserved or nbones > 255:
        raise ValueError(f"{name}: unsupported WHM mesh header")
    p = 17
    palette = []
    for _ in range(nbones):
        label, p = _text(raw, p)
        palette.append((label, _u32(raw, p)))
        p += 4
    prefix = raw[:p]
    n, fmt = struct.unpack_from("<II", raw, p)
    p += 8
    if not 0 < n <= 65535 or fmt != (39 if nbones else 37):
        raise ValueError(f"{name}: unsupported vertex layout {fmt} / {n}")
    xyz = np.frombuffer(raw, "<f4", n*3, p).reshape(n, 3).copy()
    p += 12*n
    weights = np.zeros((n, 4), dtype="<f4")
    if nbones:
        skin = np.frombuffer(raw, _SKIN, n, p)
        p += 16*n
        indices = skin["indices"].copy()
        weights[:, :3] = skin["weights"]
        weights[:, 3] = np.where(indices[:, 3] != 255, np.maximum(0, 1-weights[:, :3].sum(1)), 0)
    else:
        indices = np.full((n, 4), 255, dtype=np.uint8)
        if 0 <= parent < 255:
            indices[:, 0], weights[:, 0] = parent, 1
    normals = np.frombuffer(raw, "<f4", n*3, p).reshape(n, 3).copy()
    p += 12*n
    uv = np.frombuffer(raw, "<f4", n*2, p).reshape(n, 2).copy()
    p += 8*n
    flag, count = struct.unpack_from("<II", raw, p)
    p += 8
    if flag or not count:
        raise ValueError(f"{name}: unsupported material header")
    materials = []
    for _ in range(count):
        texture, p = _text(raw, p)
        num = _u32(raw, p)
        p += 4
        if num % 3 or not num:
            raise ValueError(f"{name}: incomplete triangle")
        faces = np.frombuffer(raw, "<u2", num, p).reshape(-1, 3).copy()
        p += num * 2
        first, span, extra = struct.unpack_from("<HHI", raw, p)
        p += 8
        if extra or faces.min() != first or faces.max() != first + span - 1 or first + span > n:
            raise ValueError(f"{name}: invalid material draw range")
        materials.append(Material(texture, faces))
    if sum(len(m.faces) for m in materials) != triangles or raw[p:] != bytes(12):
        raise ValueError(f"{name}: unsupported WHM mesh tail")
    return Mesh(name, parent, xyz, normals, uv, indices, weights, materials, tuple(palette), prefix)


def read(blob):
    """Read a WHM byte string. Mesh records retain their file order, including duplicates."""
    data = bytes(blob)
    if data[:24] != _FILE:
        raise ValueError("Expected Relic WHM v2")
    bones, entries, parents = [], [], {}
    for kind, _, _, top in _chunks(data, 24):
        if kind != b"FOLDRSGM":
            continue
        for key, version, _, raw in _chunks(top):
            if key == b"DATASKEL":
                if version != 5:
                    raise ValueError("Unsupported skeleton")
                bones = _bones(raw)
            if key != b"FOLDMSGR":
                continue
            for tag, _, n, payload in _chunks(raw):
                if tag == b"FOLDMSLC":
                    label = n.rstrip(b"\0").decode("latin1")
                    for child, ver, _, inner in _chunks(payload):
                        if child == b"DATADATA":
                            if ver != 2:
                                raise ValueError(f"{label}: WHM vertex format {ver}")
                            entries.append((label, inner))
                elif tag == b"DATADATA":
                    p = 4
                    for _ in range(_u32(payload, 0)):
                        name, p = _text(payload, p)
                        parents[name.lower()] = struct.unpack_from("<i", payload, p+4)[0]
                        p += 8
                    if p != len(payload):
                        raise ValueError("Unexpected attachment data")
    meshes = [_mesh(raw, name, parents[name.lower()]) for name, raw in entries]
    if not meshes:
        raise ValueError("Missing WHM geometry")
    return Model(bones, meshes, data)


def _encode(mesh, source):
    n = len(mesh.positions)
    if not 0 < n <= 65535:
        raise ValueError(f"{mesh.name}: 16-bit vertex limit")
    for array, width in ((mesh.positions, 3), (mesh.normals, 3), (mesh.uv, 2)):
        if array.shape != (n, width):
            raise ValueError(f"{mesh.name}: invalid vertex array")
        if not np.isfinite(array).all():
            # Six legacy Ripper animation controls contain unused NaN UVs.
            # Only pass those through if the original bytes match exactly.
            start = len(mesh._prefix) + 8 + n*(40 if mesh.palette else 24)
            if array is not mesh.uv or source[start:start+8*n] != array.tobytes():
                raise ValueError(f"{mesh.name}: non-finite vertex data")
    if not mesh.materials:
        raise ValueError(f"{mesh.name}: no materials")
    # Keep _prefix as the original source layout for the bounds/UV reads.
    # Grouping sections can change the number of global joints per slot.
    prefix = bytearray(mesh._prefix[:13])
    struct.pack_into("<I", prefix, 5, sum(len(mat.faces) for mat in mesh.materials))
    prefix.extend(struct.pack("<I", len(mesh.palette)))
    for label, joint in mesh.palette:
        key = label.encode("latin1")
        prefix.extend(struct.pack("<I", len(key)) + key + struct.pack("<I", joint))
    result = [prefix, struct.pack("<II", n, 39 if mesh.palette else 37),
              np.asarray(mesh.positions, dtype="<f4").tobytes()]
    if mesh.palette:
        if mesh.indices.shape != (n, 4) or mesh.weights.shape != (n, 4):
            raise ValueError(f"{mesh.name}: expected four skin columns")
        allowed = {255} | {idx for _, idx in mesh.palette}
        if not set(np.unique(mesh.indices)) <= allowed:
            raise ValueError(f"{mesh.name}: bone missing from mesh palette")
        if (not np.isfinite(mesh.weights).all() or mesh.weights.min() < -1e-6
                or np.max(np.abs(mesh.weights.sum(1)-1)) > 2e-5
                or np.any((mesh.indices == 255) & (mesh.weights > 1e-6))):
            raise ValueError(f"{mesh.name}: invalid skin weights")
        skin = np.empty(n, _SKIN)
        skin["weights"], skin["indices"] = mesh.weights[:, :3], mesh.indices
        result.append(skin.tobytes())
    result += [np.asarray(mesh.normals, dtype="<f4").tobytes(),
               np.asarray(mesh.uv, dtype="<f4").tobytes(), struct.pack("<II", 0, len(mesh.materials))]
    for mat in mesh.materials:
        faces = mat.faces
        if (faces.ndim != 2 or faces.shape[1] != 3 or not len(faces)
                or faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= n):
            raise ValueError(f"{mesh.name}: invalid face indices")
        first = int(faces.min())
        name = mat.name.encode("latin1")
        result.extend((struct.pack("<I", len(name)), name, struct.pack("<I", faces.size),
                       np.asarray(faces, dtype="<u2").tobytes(),
                       struct.pack("<HHI", first, int(faces.max()) - first + 1, 0)))
    result.append(bytes(12))
    return b"".join(result)


def _expanded(raw, lo, hi):
    if len(raw) != 61 or not raw[0]:
        return raw
    bounds = np.frombuffer(raw, "<f4", count=15, offset=1).astype("f8")
    if not np.allclose(bounds[6:], np.eye(3).ravel()):
        raise ValueError("Unsupported oriented WHM bounds")
    low, high = bounds[:3]-bounds[3:6], bounds[:3]+bounds[3:6]
    if np.all(lo >= low-2e-6) and np.all(hi <= high+2e-6):
        return raw
    low, high = np.minimum(low, lo), np.maximum(high, hi)
    return raw[:1] + struct.pack("<6f", *(0.5*(low+high)), *(0.5*(high-low)+2e-6)) + raw[25:]


def write(model):
    """Rebuild the vertex, material and index buffers of existing mesh slots.

    The slot order, parent bindings, skeleton, locators, visibility tracks,
    cameras and all animation payloads stay byte-identical to the source.
    """
    slots = iter(model.meshes)
    low = np.min([m.positions.min(0) for m in model.meshes], 0)
    high = np.max([m.positions.max(0) for m in model.meshes], 0)

    def convert(source, parent=b"", current=None):
        output = []
        grew = False
        for kind, version, name, raw in _chunks(source):
            if kind in (b"FOLDRSGM", b"FOLDMSGR"):
                raw, changed = convert(raw, kind)
                grew |= changed
            elif kind == b"FOLDMSLC":
                mesh = next(slots, None)
                if mesh is None or name.rstrip(b"\0").decode("latin1") != mesh.name:
                    raise ValueError("Changed WHM mesh order")
                raw, changed = convert(raw, kind, mesh)
                grew |= changed
            elif kind == b"DATADATA" and parent == b"FOLDMSLC":
                start = len(current._prefix)
                old = np.frombuffer(raw, "<f4", 3*_u32(raw, start), start+8).reshape(-1, 3)
                grew = bool(np.any(current.positions.min(0) < old.min(0)) or
                            np.any(current.positions.max(0) > old.max(0)))
                raw = _encode(current, raw)
            elif grew and kind == b"DATABVOL" and parent == b"FOLDMSLC":
                raw = _expanded(raw, current.positions.min(0), current.positions.max(0))
            elif grew and kind == b"DATABVOL" and parent == b"FOLDMSGR":
                raw = _expanded(raw, low, high)
            output.extend((_HEADER.pack(kind, version, len(raw), len(name)), name, raw))
        return b"".join(output), grew

    encoded = _FILE + convert(model._source[24:])[0]
    if next(slots, None) is not None:
        raise ValueError("Extra mesh has no animation or attachment slot")
    return encoded


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def _length(a):
    return np.sqrt(_dot(a, a))


def _unit(a):
    return a / np.maximum(_length(a), 1e-15)[:, None]


def _blend(mesh, a, b):
    """Interpolate sparse bone weights without discarding a fifth influence."""
    ids = np.hstack((mesh.indices[a], mesh.indices[b]))
    weights = np.hstack((mesh.weights[a], mesh.weights[b])).astype("f8")
    same = ids[:, :, None] == ids[:, None, :]
    both = (same * weights[:, None, :]).sum(2) * .5
    both[np.tril(same, -1).any(2)] = 0
    keep = (both > 0).sum(1) <= 4
    if mesh.palette:
        # A hard joint between differently rigid pieces must stay straight.
        overlap = np.minimum(weights[:, :4], (same[:, :4, 4:] * weights[:, None, 4:]).sum(2))
        keep &= overlap.sum(1) > .10
    ranked = np.argsort(-both, axis=1, kind="stable")[:, :4]
    new_ids = np.take_along_axis(ids, ranked, 1)
    new_weights = np.take_along_axis(both, ranked, 1)
    new_ids[new_weights == 0] = 255
    new_weights /= np.maximum(new_weights.sum(1), 1e-15)[:, None]
    return keep, new_ids, new_weights.astype("<f4")


def _triangulate(f, midpoints, xyz):
    """One, two or three refined edges per face, preserving original winding."""
    present = midpoints >= 0
    count = present.sum(1)
    output = np.empty((len(f), 4, 3), dtype=np.int32)
    output[:, 0] = f
    for splits in (1, 2, 3):
        rows = np.flatnonzero(count == splits)
        if not len(rows):
            continue
        # Rotate so that AB, then BC, then CA are the split edges.
        first = present[rows].argmax(1) if splits == 1 else (present[rows].argmin(1) + 1) % 3
        if splits == 3:
            first[:] = 0
        columns = (first[:, None] + np.arange(3)) % 3
        a, b, c = f[rows[:, None], columns].T
        x, y, z = midpoints[rows[:, None], columns].T
        if splits == 1:
            triangles = ((a, x, c), (x, b, c))
        elif splits == 2:
            # Use the shorter of the two diagonals of the remaining quad.
            ay, xc = xyz[a] - xyz[y], xyz[x] - xyz[c]
            use_ay = _dot(ay, ay) < _dot(xc, xc)
            triangles = ((x, b, y), (a, x, np.where(use_ay, y, c)), (np.where(use_ay, a, x), y, c))
        else:
            triangles = ((a, x, z), (x, b, y), (z, y, c), (x, y, z))
        for i, t in enumerate(triangles):
            output[rows, i] = np.column_stack(t)
    valid = np.arange(4)[None, :] <= count[:, None]
    return output[valid], np.nonzero(valid)[0]


def _refine(mesh, budget, min_curve=1e-5):
    """Refine a single draw range. Split matching UV chart edges in lockstep."""
    n = len(mesh.positions)
    material, = mesh.materials
    f = material.faces.astype(np.int32)
    if budget <= 0 or len(f) < 2 or not np.isfinite(mesh.uv).all():
        return mesh
    xyz = mesh.positions.astype("f8")
    normals = _unit(mesh.normals.astype("f8"))
    # Geometric adjacency includes UV chart twins. This never welds the actual
    # vertex records; isolated edges, other materials and nonmanifolds stay put.
    point = np.unique(np.round(xyz, 5), axis=0, return_inverse=True)[1].ravel()
    a, b = f.ravel(), f[:, (1, 2, 0)].ravel()
    reverse = point[a] > point[b]
    left, right = np.where(reverse, b, a), np.where(reverse, a, b)
    keys = point[left].astype(np.int64) * n + point[right]
    order = np.argsort(keys, kind="stable")
    _, first, incidence = np.unique(keys[order], return_index=True, return_counts=True)
    first = first[incidence == 2]
    if not len(first):
        return mesh
    i, j = order[first], order[first + 1]
    la, ra, lb, rb = left[i], right[i], left[j], right[j]
    seam = (la != lb) | (ra != rb)
    keep = (reverse[i] != reverse[j]) & (point[la] != point[ra])
    for u, v in ((la, lb), (ra, rb)):
        keep &= _dot(normals[u], normals[v]) > .997
        keep &= (mesh.indices[u] == mesh.indices[v]).all(1)
        keep &= (np.abs(mesh.weights[u] - mesh.weights[v]) < 1e-6).all(1)

    p = (xyz[la] + xyz[lb]) * .5
    q = (xyz[ra] + xyz[rb]) * .5
    n0, n1 = _unit(normals[la]+normals[lb]), _unit(normals[ra]+normals[rb])
    side, axis = q-p, _unit(q-p)
    length = _length(side)
    normal_cross = np.cross(xyz[f[:, 1]] - xyz[f[:, 0]], xyz[f[:, 2]] - xyz[f[:, 0]])
    area = _length(normal_cross)
    unit_face = _unit(normal_cross)
    # Preserve the cutting edges of talons and folded membranes.
    keep &= (_dot(unit_face[i//3], unit_face[j//3]) > .34) & (_dot(n0, n1) > -.35)
    # Midpoint of the cubic PN edge, projected off its chord to avoid texture
    # sliding. A flat edge acquires no extra polygons. Bound the curvature by
    # both incident triangle altitudes to keep thin spikes from folding over.
    shift = (_dot(side, n1)[:, None]*n1 - _dot(side, n0)[:, None]*n0) * .125
    shift -= axis * _dot(axis, shift)[:, None]
    extent = _length(shift)
    altitude = np.minimum(area[i//3], area[j//3]) / np.maximum(length, 1e-15)
    limit = np.minimum(.11*length, .16*altitude)
    magnitude = np.minimum(extent, limit)
    keep &= magnitude > np.maximum(.009*length, min_curve)
    midpoint = (p+q)*.5 + _unit(shift)*magnitude[:, None]
    midnormal = _unit(n0+n1-axis*_dot(n0+n1, axis)[:, None])
    keep &= _length(midnormal) > .99
    compatible, ids, weights = _blend(mesh, la, ra)
    candidates = np.flatnonzero(keep & compatible)
    if not len(candidates):
        return mesh
    # Each edge costs two extra triangles and one or two new vertices. Keep
    # the highest-curvature edges first if a legacy 16-bit range would overflow.
    if len(candidates) + seam[candidates].sum() > budget or len(f)+2*len(candidates) > 65535//3:
        candidates = candidates[np.argsort(-magnitude[candidates], kind="stable")]
        candidates = candidates[np.cumsum(1+seam[candidates].astype(int)) <= budget]
        candidates = candidates[:max(0, (65535//3-len(f))//2)]
    while len(candidates):
        twins = candidates[seam[candidates]]
        src = np.concatenate((candidates, twins))
        split = np.full(f.size, -1, dtype=np.int32)
        split[i[candidates]] = split[j[candidates]] = n+np.arange(len(candidates))
        split[j[twins]] = n+len(candidates)+np.arange(len(twins))
        positions = np.vstack((mesh.positions, midpoint[src].astype("<f4")))
        faces, parents = _triangulate(f, split.reshape(-1, 3), positions)
        x, y, z = positions[faces].astype("f8").transpose(1, 0, 2)
        alignment = _dot(np.cross(y-x, z-x), unit_face[parents])
        bad = np.unique(parents[(area[parents] > 1e-14) & (alignment < area[parents]*.02)])
        if len(bad):
            # Drop both sides of any offending edge, including its UV twin.
            reject = np.isin(i[candidates]//3, bad) | np.isin(j[candidates]//3, bad)
            if not reject.any():
                return mesh
            candidates = candidates[~reject]
            continue
        a = np.concatenate((la[candidates], lb[twins]))
        b = np.concatenate((ra[candidates], rb[twins]))
        uv = .5*(mesh.uv[a] + mesh.uv[b])
        return replace(mesh, positions=positions,
                       normals=np.vstack((mesh.normals, midnormal[src].astype("<f4"))),
                       uv=np.vstack((mesh.uv, uv)),
                       indices=np.vstack((mesh.indices, ids[src])),
                       weights=np.vstack((mesh.weights, weights[src])),
                       materials=[Material(material.name, faces.astype("<u2"))])
    return mesh


def _subdivide(mesh, min_curve=1e-5):
    budget = 65535 - len(mesh.positions)
    if len(mesh.materials) == 1:
        return _refine(mesh, budget, min_curve)
    # Some older exports store multiple textures as contiguous vertex ranges.
    # Work locally in each range, preserving material order and range isolation.
    fields = ("positions", "normals", "uv", "indices", "weights")
    cursor = output = 0
    blocks, materials = [], []
    for mat in mesh.materials:
        start, end = int(mat.faces.min()), int(mat.faces.max())+1
        if start != cursor:
            return mesh  # shared or out-of-order draw ranges cannot be split independently
        view = {key: getattr(mesh, key)[start:end] for key in fields}
        part = replace(mesh, materials=[Material(mat.name, mat.faces-start)], **view)
        block = _refine(part, budget, min_curve)
        blocks.append(block)
        materials.append(Material(mat.name, (block.faces.astype(np.int32)+output).astype("<u2")))
        budget -= len(block.positions) - (end-start)
        output += len(block.positions)
        cursor = end
    if cursor != len(mesh.positions):
        return mesh
    merged = {key: np.vstack([getattr(part, key) for part in blocks]) for key in fields}
    return replace(mesh, materials=materials, **merged)


def remesh(blob):
    """One adaptive subdivision pass. The original blob is never modified."""
    model = read(blob)
    model.meshes = [_subdivide(mesh) for mesh in model.meshes]
    return write(model)


def _totals(model):
    return sum(len(m.positions) for m in model.meshes), sum(len(m.faces) for m in model.meshes)


def _rig(blob):
    """Return original binary payloads, including visibility and camera keys."""
    for kind, version, name, data in _chunks(blob, 24):
        if kind != b"FOLDRSGM":
            yield kind, version, name, data
            continue
        for item in _chunks(data):
            if item[0] != b"FOLDMSGR":
                yield item
            else:
                for child in _chunks(item[-1]):
                    if child[0] == b"DATADATA":
                        yield child


def _boundary(mesh):
    """Count unmatched and non-manifold edges after temporarily joining charts."""
    points = np.unique(np.round(mesh.positions.astype("f8"), 5), axis=0, return_inverse=True)[1].ravel()
    a = points[mesh.faces]
    b = a[:, (1, 2, 0)]
    code = np.minimum(a, b).astype(np.int64)*len(points) + np.maximum(a, b)
    incidence = np.unique(code, return_counts=True)[1]
    return int((incidence == 1).sum()), int((incidence > 2).sum())


def _audit(before, after):
    if list(_rig(before._source)) != list(_rig(after._source)):
        raise ValueError("A non-geometry payload changed")
    if len(before.meshes) != len(after.meshes):
        raise ValueError("WHM attachment slots changed")
    for src, dst in zip(before.meshes, after.meshes):
        if (src.name, src.parent, src.palette) != (dst.name, dst.parent, dst.palette):
            raise ValueError(f"{src.name}: changed bone bindings")
        if [m.name for m in src.materials] != [m.name for m in dst.materials]:
            raise ValueError(f"{src.name}: changed texture bindings")
        n = len(src.positions)
        for attr in ("positions", "normals", "uv", "indices", "weights"):
            if not np.array_equal(getattr(src, attr), getattr(dst, attr)[:n]):
                raise ValueError(f"{src.name}: modified original {attr} buffer")
        if _boundary(src) != _boundary(dst):
            raise ValueError(f"{src.name}: opened or welded an edge")


def build(data):
    """Apply once after carapace7, before attaching any extra armour details."""
    ready = {}
    for relative in MODELS:
        path = Path(data) / relative
        source = path.read_bytes()
        before = read(source)
        n, triangles = _totals(before)
        if n >= 16000 and triangles >= 25000 and len(before.meshes) == 28:
            continue  # avoid subdividing the same staged asset twice
        if (n, triangles, len(before.meshes)) != (7444, 8858, 28):
            raise ValueError(f"{relative}: expected an original K5 Tyrant from carapace7")
        refined = remesh(source)
        after = read(refined)
        _audit(before, after)
        if write(after) != refined:
            raise ValueError(f"{relative}: mesh round trip failed")
        ready[path] = refined
    for path, refined in ready.items():
        path.write_bytes(refined)


def check(data):
    """Check all campaign Tyrants after the optional armour/detail pass."""
    for i, relative in enumerate(MODELS):
        raw = (Path(data) / relative).read_bytes()
        model = read(raw)
        n, triangles = _totals(model)
        assert write(model) == raw, relative
        layers = ("k5rage", "k5plate", "k5leap", "k5gland")
        extra = 4 if i != 1 and tuple(m.name for m in model.meshes[-4:]) == layers else 0
        assert len(model.bones) == (140 if i == 0 else 152) and len(model.meshes) == 28 + extra
        clips = {name.rstrip(b"\0").decode() for tag, _, name, _ in _rig(raw) if tag == b"FOLDANIM"}
        finisher = "k5_tail_hook" in clips
        talons = "k5_talon_cross" in clips
        assert not finisher or i == 0
        assert not talons or finisher
        assert len(clips) == (49 if i == 0 else 24) + extra + int(finisher) + int(talons)
        if extra:
            assert {"vis_" + k for k in layers} <= clips
        assert n >= 16000 and triangles >= 25000
        table = {m.name: m for m in model.meshes}
        assert len(table["basebody"].faces) >= 2800 and len(table["basehead"].faces) >= 1500
        assert len(table["baselegs"].faces) >= 2350
        for mesh in model.meshes:
            assert 0 < len(mesh.positions) <= 65535
            assert np.isfinite(mesh.uv).all() and np.isfinite(mesh.positions).all()
            assert np.allclose(np.linalg.norm(mesh.normals, axis=1), 1, atol=.0002), mesh.name
            if mesh.palette:
                assert np.allclose(mesh.weights.sum(1), 1, atol=2e-5), mesh.name
                assert all(model.bones[j].name.lower() == key.lower() for key, j in mesh.palette)
            for mat in mesh.materials:
                assert mat.faces.max() < len(mesh.positions)
                assert mat.faces.size <= 65535
                a, b, c = mesh.positions[mat.faces].transpose(1, 0, 2)
                assert np.all(_length(np.cross(b-a, c-a)) > 1e-10), mesh.name
        print(f"WHM PASS - {Path(relative).stem}: {n} vertices, {triangles} triangles, {len(model.bones)} bones")
