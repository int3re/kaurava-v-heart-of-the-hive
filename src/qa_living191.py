"""Read back the ten live buildings and their ten colony counterparts offline."""
import argparse
from pathlib import Path
import struct
import numpy as np

import audit_geometry15
import audit_models182
import living191 as colony
import pose15
import remesh15 as whm
from world3d import walk


def _material(blob):
    fields = list(walk(blob))
    key = colony.MAT.encode("ascii")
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


def _inside(point, triangles):
    """Signed solid angle of a closed mesh around a proposed anchor."""
    a, b, c = (triangles.astype("f8") - point).transpose(1, 0, 2)
    na, nb, nc = (np.linalg.norm(v, axis=1) for v in (a, b, c))

    def dot(u, v):
        return (u*v).sum(axis=1)

    omega = np.arctan2(dot(a, np.cross(b, c)),
                       na*nb*nc + dot(a, b)*nc + dot(b, c)*na + dot(a, c)*nb)
    return abs(abs(omega.sum()) - 2*np.pi) < 1.e-6


def _attachments(stem, mesh, anchors):
    # The first closed part of each growth contains an actual host vertex.
    # Every smaller part penetrates this core. Check that the entire growth
    # uses that vertex's transform for every possible pose, including build.
    count = sum({"gill": 6, "sac": 9, "bud": 2}[kind]
                for slot, _, _, _, kind, _ in colony.sites(stem) if slot == mesh.name)
    first, _, components = audit_geometry15._ranges(mesh, count)
    assert first == anchors[0][1]
    for anchor, start, end in anchors:
        assert anchor < first and (mesh.materials[0].faces == anchor).any()
        assert (mesh.indices[start:end] == mesh.indices[anchor]).all()
        assert (mesh.weights[start:end] == mesh.weights[anchor]).all()
        parts = [piece for piece in components if start <= piece[1] < end]
        assert parts[0][1] == start and parts[-1][2] == end
        _, _, _, left, right = parts[0]
        core = mesh.positions[mesh.faces[left:right]]
        assert _inside(mesh.positions[anchor], core), (stem, mesh.name, anchor)
        for _, u, v, _, _ in parts[1:]:
            assert any(_inside(point, core) for point in mesh.positions[u:v]), (stem, mesh.name, u)
    return count


def _geometry(stem, raw, original, anchors):
    source, model = whm.read(original), whm.read(raw)
    assert whm.write(model) == raw and source.bones == model.bones
    assert list(whm._rig(raw)) == list(whm._rig(colony.register(original)))
    keys = [b[4:].decode("ascii") for tag, _, _, b, _ in walk(raw) if tag == "DATASSHR"]
    assert keys[-1] == colony.MAT and keys.count(colony.MAT) == 1
    assert len(model.meshes) == len(source.meshes)
    pieces = 0
    for src, dst in zip(source.meshes, model.meshes):
        assert (src.name, src.parent, src.palette) == (dst.name, dst.parent, dst.palette)
        assert whm._boundary(src) == whm._boundary(dst)
        for attr in ("positions", "normals", "uv", "indices", "weights"):
            assert np.array_equal(getattr(src, attr), getattr(dst, attr)[:len(src.positions)])
        assert dst.faces.size <= 65535 and dst.faces.max() < len(dst.positions)
        assert len(dst.materials) == len(src.materials) + int(src.name in anchors)
        assert all(m.name in keys for m in dst.materials)
        for a, b in zip(src.materials, dst.materials):
            assert a.name == b.name and np.array_equal(a.faces, b.faces)
        if dst.name in anchors:
            added = dst.materials[-1]
            assert added.name == colony.MAT and added.faces.min() == len(src.positions)
            assert np.unique(added.faces).size == len(dst.positions) - len(src.positions)
            assert np.allclose(np.linalg.norm(dst.normals[len(src.positions):], axis=1), 1., atol=3.e-5)
            uv = dst.uv[len(src.positions):]
            assert ((uv > 0) & (uv < 1)).all()
            pieces += _attachments(stem, dst, anchors[dst.name])
    return model, pieces


def _controller(mods, ref, stem):
    """Resolve the actual WHE action names, including layered visibility."""
    def unchanged(suffix):
        rel = colony.ART / (stem + suffix)
        original = (mods / colony.DONOR / rel).read_bytes()
        assert (ref / colony.ART / ("k5c_" + stem + suffix)).read_bytes() == original
        if (ref / rel).is_file():
            assert (ref / rel).read_bytes() == original
        return original

    unchanged(".lua")
    names = set()
    for tag, _, _, raw, _ in walk(unchanged(".whe")):
        if tag == "DATAMTON":
            offset = 4
            for _ in range(whm._u32(raw, 0)):
                clip, offset = whm._text(raw, offset)
                names.add(clip)
    return names


def _movement(stem, model, anchors, controller):
    # The two tiered buildings use a visibility clip over the idle action.
    required = {clip for clip in pose15.animations(model) if clip.startswith(("idle", "vis_"))}
    assert required and required <= controller, (stem, required - controller)
    layers = ()
    if stem in ("hq", "sporechimney"):
        idle = "idle" if stem == "hq" else "idle_1"
        prefix = "vis_vis_" if stem == "hq" else "vis_stage_"
        counts = []
        for tier in range(1, 4):
            layers = (prefix + str(tier),)
            names = pose15.visible(model, idle, .5, layers)
            counts.append(sum(len(anchors.get(name, [])) for name in names))
        assert counts == ([4, 6, 10] if stem == "hq" else [2, 4, 6]), counts
    active = {(m.name, start): 0. for m in model.meshes for _, start, _ in anchors.get(m.name, [])}
    frames = 0
    for clip in pose15.animations(model):
        if clip.startswith("vis_"):
            continue
        idle = clip.startswith("idle") and "low" not in clip
        names = pose15.visible(model, clip, .5, layers) if idle else ()
        initial = {}
        for t in (0., .14, .29, .45, .60, .75, .91, 1.):
            frame = pose15.pose(model, clip, t)
            frames += 1
            for m in frame.meshes:
                if m.name not in names:
                    continue
                for _, start, end in anchors.get(m.name, []):
                    key = (m.name, start)
                    points = m.positions[start:end]
                    displacement = points - initial.setdefault(key, points)
                    travel = np.linalg.norm(displacement, axis=1).max()
                    active[key] = max(active[key], float(travel))
    assert min(active.values()) > .001, (stem, active)
    return frames, len(active)


def check(mods, data, reference=None):
    """For a dry-run overlay pass the original staged Data tree as reference."""
    if not __debug__:
        raise RuntimeError("Enable assertions for building checks")
    ref = data if reference is None else reference
    skin = (data / colony.RSH).read_bytes()
    _material(skin)
    assert skin == colony.material((ref / colony.chitin18.RSH).read_bytes())
    models = poses = parts = moving = clips = 0
    for stem, ebp in colony.BUILDINGS.items():
        entity = ref / colony.ATTR / ("tyranids_" + ebp + ".rgd")
        key, _ = audit_models182.blueprint(entity.read_bytes())
        assert key == (colony.ART / (stem + ".whm")).as_posix()
        controller = _controller(mods, ref, stem)
        for rel, base, donor in colony.variants(mods, stem):
            blob = (data / rel).read_bytes()
            expected, anchors = colony.graft(stem, base, donor)
            # Validate the original attachment before the breathing rig
            # redistributes its outer weights. Sample the shipped poses.
            if b"k5_pulse_" in blob:
                import pulse192
                assert pulse192.animate(stem,expected) == blob, rel
                _, pieces = _geometry(stem, expected, base, anchors)
                model = whm.read(blob)
            else:
                assert expected == blob, rel
                model, pieces = _geometry(stem, blob, base, anchors)
            samples, count = _movement(stem, model, anchors, controller)
            clips += len(pose15.animations(model))
            models += 1
            poses += samples
            moving += count
            parts += pieces
    print("LIVING STRUCTURES PASS |", models, "models,", clips, "clips,", poses, "poses,",
          moving, "moving growths,", parts, "anchored pieces")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mods", type=Path)
    cli.add_argument("data", type=Path)
    cli.add_argument("--reference", type=Path)
    args = cli.parse_args()
    check(args.mods, args.data, args.reference)
