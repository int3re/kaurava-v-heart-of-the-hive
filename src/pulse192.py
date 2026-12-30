"""Animate the paired lips on the player's structures and the hive scenery.

A pair of local child joints widens the soft organ. The buried end stays
on the original skin. Bind, construction, tier masks, death and the movement
of every original vertex are preserved. No polling, new controllers or timers.
"""
from collections import defaultdict
from dataclasses import dataclass
import struct

import numpy as np
from audit_geometry15 import _ranges
import living191 as colony
from living15 import norm
import pose15
import remesh15 as whm
from world3d import chunk, header, integer, pack, parts, string

PREFIX = "k5_pulse_"
PARTS = {"gill": 6, "sac": 9, "bud": 2}


@dataclass
class Lip:
    name: str
    parent: int
    organ: str
    index: int
    opening: np.ndarray
    lift: np.ndarray


def regions(stem, model):
    """Match the appended, connected components to their own parent surface."""
    groups = defaultdict(list)
    for i, (name, pos, front, scale, kind, axis) in enumerate(colony.sites(stem)):
        groups[name].append((i, front, scale, kind, axis))
    for mesh in model.meshes:
        if mesh.name not in groups:
            continue
        if mesh.materials[-1].name != colony.MAT:
            raise ValueError(f"{stem} requires living191")
        count = sum(PARTS[kind] for _, _, _, kind, _ in groups[mesh.name])
        first, _, parts = _ranges(mesh, count)
        if mesh.materials[-1].faces.min() != first:
            raise ValueError(f"{stem} unexpected organ indices")
        j = 0
        for i, front, scale, kind, axis in groups[mesh.name]:
            start = parts[j][1]
            j += PARTS[kind]
            end = parts[j-1][2]
            z = norm(np.array(front, dtype="f8"))
            x = norm(np.cross(axis, z))
            yield mesh, start, end, i, kind, x, z, scale


def _skin(stem, model):
    bind = pose15.world_matrices(model.bones)
    extra = defaultdict(list)
    lips = []
    for m, start, end, i, kind, x, z, size in regions(stem, model):
        indices, weights = m.indices[start:end], m.weights[start:end]
        if not (indices == indices[0]).all() or not (weights == weights[0]).all():
            raise ValueError("Expected a single attachment on each organ")
        # In a two-bone blend retain the second joint unchanged. Allocate
        # only a fraction of the dominant influence to the new pair.
        n = int((indices[0] != 255).sum())
        if not 1 <= n <= 2 or weights[0, 0] < .49:
            raise ValueError(f"{m.name} has an unexpected skin")
        parent = int(indices[0, 0])
        base = len(model.bones) + len(lips)
        for side in (-1, 1):
            ident = len(model.bones) + len(lips)
            name = PREFIX + str(ident)
            to_parent = bind[parent, :3, :3].T * (size / weights[0, 0])
            lips.append(Lip(name, parent, kind, i, to_parent @ (side*x), to_parent @ z))
            extra[m.name].append((name, ident))

        # The first vertex of the core is its pole. Recover the local
        # opening plane from the pole depth in living191.sculpt.
        points = m.positions[start:end].astype("f8") / size
        origin = points[0] + (.13 if kind == "gill" else .19) * z
        across = (points - origin) @ x
        height = (points - origin) @ z
        falloff = np.clip((height - .012) / (.49 if kind == "gill" else .73), 0., 1.)
        ramp = .92 * falloff**2 * (3 - 2*falloff)
        split = np.clip(.5 + across * (1.55 if kind == "gill" else 1.15), .02, .98)
        amount = weights[:, 0].astype("f8") * ramp
        indices[:, n:n+2] = [base, base + 1]
        weights[:, 0] -= amount
        weights[:, n:n+2] = np.column_stack((amount * (1-split), amount * split))
        # Retain exact original bone indices on the buried ends.
        indices[amount == 0, n:n+2] = 255

    if len(model.bones) + len(lips) >= 255 or len(lips) != 2 * len(list(colony.sites(stem))):
        raise ValueError(f"{stem}: invalid number of breathing joints")
    for m in model.meshes:
        if m.name not in extra:
            continue
        if not m.palette:
            # Three original spore towers are rigid. Record the very same
            # parent and weight one for each pre-existing vertex.
            if m.parent < 0:
                raise ValueError("Unattached spore tower")
            m.palette = ((model.bones[m.parent].name, m.parent),)
        m.palette += tuple(extra[m.name])
        if len(m.palette) > 64:
            raise ValueError("Unexpected building palette size")
        m._prefix = (m._prefix[:13] + integer(len(m.palette)) +
                     b"".join(string(label)+integer(index) for label,index in m.palette))
    return lips


def _curve(name, frames, duration, lip):
    # Different chambers expand in succession. A slow inhale, secondary
    # contraction and tapered exhale. Return to the bind pose at both ends
    # so a different idle, production cycle or collapse can take over.
    active = name.startswith(("idle", "production"))
    if not active:
        return np.zeros((1, 4), dtype="<f4")
    cycles = max(1, round(duration / (3.3 if lip.organ == "sac" else 2.64)))
    t = np.linspace(0, 1, min(frames, cycles * 18 + 1))
    u = t * cycles
    delay = ((lip.index * 5 + len(name)) % 11) / 11.
    phase = u - np.floor(u)
    phase = phase + (.113 - delay*.226) * np.sin(np.pi * phase)**2
    lift = np.sin(np.pi * phase)**2
    breath = lift * (.83 + .17 * np.sin(4*np.pi*phase))
    open_width = (.08 if lip.organ == "gill" else .117)
    if name.startswith("production") and lip.organ == "sac":
        # The two chitin ribs separate as the chamber fills, then close.
        breath = 1.27 * lift
        open_width = .255
    if name == "idle_low":
        breath *= .61
        open_width *= .63
    spread = open_width * lift**1.45
    offset = np.outer(spread,lip.opening) + np.outer(.126*breath,lip.lift)
    offset[[0,-1]] = 0.
    return np.column_stack((t,offset)).astype("<f4")


def _animate(raw, name, lips):
    frames, duration, count = struct.unpack_from("<IfI",raw)
    # Preserve the original joint records, visibility and camera channels.
    p = 12
    for _ in range(count):
        for size in (1, 16, 20):
            p += 4 + size * whm._u32(raw, p)
        p += 1
    result = [raw[:8], integer(count+len(lips)), raw[12:p]]
    for lip in lips:
        rows = _curve(name, frames, duration, lip)
        # Do not let a visibility-only layer overwrite the idle action.
        active = int(not name.startswith("vis_"))
        result += [string(lip.name), integer(len(rows)), rows.tobytes(),
                   pack("I5fB",1, 0.,0.,0.,0.,1., active)]
    return b"".join(result) + raw[p:]


def _rigid(raw, tower_names):
    records = bytearray(raw)
    p = 4
    for _ in range(whm._u32(raw, 0)):
        name, p = whm._text(raw,p)
        if name.lower() in tower_names:
            struct.pack_into("<i", records, p+4, -1)
        p += 8
    return bytes(records)


def animate(stem, raw):
    model = whm.read(raw)
    if any(b.name.startswith(PREFIX) for b in model.bones):
        raise ValueError("Building already animated")
    lips = _skin(stem, model)
    slots = {m.name:m for m in model.meshes if m.materials[-1].name == colony.MAT}
    rigid = {k for k,m in slots.items() if m.parent >= 0}
    skeleton = b"".join(string(l.name)+pack("i7f",l.parent,0.,0.,0.,0.,0.,0.,1.) for l in lips)
    low = np.min([m.positions.min(0) for m in model.meshes], 0) - .55
    high = np.max([m.positions.max(0) for m in model.meshes], 0) + .55

    def rewrite(contents, parent="", label=""):
        rows = []
        for tag,name,version,b,_ in parts(contents):
            if tag in ("FOLDRSGM","FOLDMSGR","FOLDMSLC","FOLDANIM"):
                b = rewrite(b,tag,name.rstrip(b"\0").decode("latin1"))
            elif tag == "DATASKEL":
                b = integer(len(model.bones)+len(lips)) + b[4:] + skeleton
            elif tag == "DATADATA" and parent == "FOLDMSGR" and rigid:
                b = _rigid(b,rigid)
            elif tag == "DATADATA" and parent == "FOLDMSLC" and label in slots:
                b = whm._encode(slots[label],b)
            elif tag == "DATADATA" and parent == "FOLDANIM":
                b = _animate(b,label,lips)
            elif tag == "DATAANBV" and any(b):
                # Visibility overlays sometimes supply their own bounds.
                # Preserve an all-zero bound: that is an engine sentinel.
                box = np.frombuffer(b,dtype="<f4").reshape(2,3)
                b = pack("6f",*np.minimum(box[0],low),*np.maximum(box[1],high))
            elif tag == "DATABVOL":
                if parent == "FOLDMSGR":
                    b = whm._expanded(b,low,high)
                elif parent == "FOLDMSLC" and label in slots:
                    pos = slots[label].positions
                    b = whm._expanded(b,pos.min(0)-.55,pos.max(0)+.55)
            rows.append(chunk(tag,version,b,name))
        return b"".join(rows)
    return header + rewrite(raw[len(header):])


def paths():
    for stem in colony.BUILDINGS:
        for prefix in ("","k5c_"):
            yield stem, colony.ART / (prefix + stem + ".whm")


def build(data):
    for stem, rel in paths():
        path = data/rel
        path.write_bytes(animate(stem,path.read_bytes()))
