"""Sample a WHM pose for offline renders. No game, Blender or filesystem writes.

    model = remesh15.read(blob)
    names = pose15.visible(model, "idle_1", .25)
    posed = pose15.pose(model, "idle_1", .25)
    for mesh in posed.meshes:
        if mesh.name in names: ...

Time is normalized to the clip duration. Vertices remain in WHM model space.
The posed copy is a rendering snapshot, not an animation asset to install.
"""
from dataclasses import replace
import struct
import numpy as np

from remesh15 import _chunks, _text, _u32, _unit


def _clips(model):
    for tag, _, _, top in _chunks(model._source, 24):
        if tag != b"FOLDRSGM":
            continue
        for kind, _, title, body in _chunks(top):
            if kind == b"FOLDANIM":
                for child, version, _, raw in _chunks(body):
                    if child == b"DATADATA" and version == 2:
                        yield title.rstrip(b"\0").decode("latin1"), raw


def animations(model):
    return [name for name, _ in _clips(model)]


def _tracks(model, name):
    data = next((raw for key, raw in _clips(model) if key.lower() == name.lower()), None)
    if data is None:
        raise ValueError(f"No WHM clip {name!r}. Available: {', '.join(animations(model))}")
    frames, duration, count = struct.unpack_from("<IfI", data)
    p = 12

    def keys(width):
        nonlocal p
        n = _u32(data, p)
        p += 4
        k = np.frombuffer(data, "<f4", n*width, p).reshape(n, width)
        p += 4*n*width
        return k

    tracks = {}
    for _ in range(count):
        joint, p = _text(data, p)
        translation, rotation = keys(4), keys(5)
        enabled = data[p]
        p += 1
        if enabled:
            tracks[joint.lower()] = (translation, rotation)
    visibility = {}
    parts = _u32(data, p)
    p += 4
    for _ in range(parts):
        mesh, p = _text(data, p)
        p += 12  # track type and flags
        visibility[mesh.lower()] = keys(2)
    # Camera tracks that follow do not affect the skinned mesh.
    return tracks, visibility, duration


def _sample(keys, time, default, rotation=False):
    if not len(keys):
        return np.asarray(default, dtype="f8")
    i = int(np.searchsorted(keys[:, 0], time, side="right"))
    if i == 0 or i == len(keys):
        return keys[0 if i == 0 else -1, 1:].astype("f8")
    left, right = keys[i-1:i+1].astype("f8")
    k = (time-left[0]) / (right[0]-left[0])
    a, b = left[1:], right[1:]
    if rotation:
        a /= np.linalg.norm(a)
        b /= np.linalg.norm(b)
        cosine = np.dot(a, b)
        if cosine < 0:
            b, cosine = -b, -cosine
        if cosine < .9995:
            angle = np.arccos(cosine)
            return (np.sin((1-k)*angle)*a + np.sin(k*angle)*b) / np.sin(angle)
    return (1-k)*a + k*b


def visible(model, name="idle_1", t=.25, layers=None):
    """Return visible mesh names in original order.

    For the Tyrant, default to the frontend WHE's vis_default or the campaign
    starting weapons. Set layers=() for bare idle or pass explicit vis_* clips
    for a particular loadout. This samples visibility, not arbitrary WHE logic.
    """
    available = set(animations(model))
    if layers is None:
        layers = ()
        if not name.startswith("vis_") and {"vis_sth", "vis_dvl"} <= available:
            layers = ("vis_sth", "vis_dvl")
            if len(model.bones) == 152 and "vis_spikestail" in available:
                layers += ("vis_spikestail",)
    active = set()
    for key in (name, *layers):
        _, tracks, _ = _tracks(model, key)
        if not tracks and key == name:
            active.update(m.name.lower() for m in model.meshes)
        for mesh, samples in tracks.items():
            if _sample(samples, t, [1.0])[0] > .001:
                active.add(mesh)
    return [m.name for m in model.meshes if m.name.lower() in active]


def _matrix(q):
    x, y, z, w = q / np.linalg.norm(q)
    return ((1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)),
            (2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)),
            (2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)))


def world_matrices(bones):
    """Column-vector transforms. Parent order need not match the stored order."""
    data = np.empty((len(bones), 4, 4), dtype="f8")
    state = bytearray(len(bones))

    def resolve(i):
        if state[i] == 2:
            return data[i]
        if state[i] == 1:
            raise ValueError("Cycle in WHM skeleton")
        state[i] = 1
        bone = bones[i]
        local = np.eye(4)
        local[:3, :3] = _matrix(np.asarray(bone.rotation, dtype="f8"))
        local[:3, 3] = bone.position
        data[i] = local if bone.parent < 0 else resolve(bone.parent) @ local
        state[i] = 2
        return data[i]

    for i in range(len(bones)):
        resolve(i)
    return data


def pose(model, name="idle_1", t=.25):
    """Apply local translation keys, shortest-arc SLERP and linear blend skinning."""
    if not 0 <= t <= 1:
        raise ValueError("Expected normalized clip time 0..1")
    tracks, _, _ = _tracks(model, name)
    bones = []
    for bone in model.bones:
        tr, rot = tracks.get(bone.name.lower(), ((), ()))
        xyz = _sample(tr, t, bone.position)
        q = _sample(rot, t, bone.rotation, True)
        bones.append(replace(bone, position=tuple(xyz), rotation=tuple(q / np.linalg.norm(q))))
    bind = world_matrices(model.bones)
    moved = world_matrices(bones)
    skin = moved @ np.linalg.inv(bind)
    result = []
    for mesh in model.meshes:
        if not mesh.palette and mesh.parent < 0:
            result.append(replace(mesh, positions=mesh.positions.copy(), normals=mesh.normals.copy()))
            continue
        if mesh.palette:
            ids = np.where(mesh.indices == 255, 0, mesh.indices)
            weights = mesh.weights.astype("f8")
            weights /= weights.sum(1, keepdims=True)
            matrices = np.einsum("nk,nkij->nij", weights, skin[ids, :3])
        else:
            matrices = np.broadcast_to(skin[mesh.parent, :3], (len(mesh.positions), 3, 4))
        linear = matrices[:, :, :3]
        positions = np.einsum("nij,nj->ni", linear, mesh.positions) + matrices[:, :, 3]
        normals = _unit(np.einsum("nij,nj->ni", linear, mesh.normals))
        if not np.isfinite(positions).all() or not np.isfinite(normals).all():
            raise ValueError(f"Invalid sampled transforms for {mesh.name}")
        result.append(replace(mesh, positions=positions.astype("<f4"), normals=normals.astype("<f4")))
    return replace(model, bones=bones, meshes=result)
