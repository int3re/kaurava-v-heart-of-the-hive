"""Offline contact test for the five staged K5 campaign WHMs.

Run in Blender 4.5 with no scene or UI:
    blender --background --factory-startup --python-exit-code 1 --python audit_geometry15.py -- --data MOD/Data --report OUT
Compare another build with the audited files using ordinary Python:
    python audit_geometry15.py --data MOD/Data --verify OUT/geometry15.sha256

The test never writes to the input directory. Mesh positions are sampled
directly from the WHM bone tracks. All sweep indices in reports start at one
within a mesh, vertex indices start at zero. This is a geometric test, not a
test of engine visibility, material transparency or real-time performance.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
STRUCTURES = "art/ebps/races/tyranids/structures/"
FILES = (
    STRUCTURES + "k5nursery.whm", STRUCTURES + "k5synapse.whm",
    "art/ebps/races/tyranids/troops/k5titan_fe.whm",
    "art/ui/3d_models/k5_frontend.whm", "art/ui/3d_models/k5_wargear.whm",
)
# One continuous, closed sphere-topology sweep per call to Tissue.sweep.
NEST = {"body": 24, "spirel": 12, "spirer": 12, **{f"plate{i}": 5 for i in range(1, 6)}}
TOWER = {"objpolysurface10": 42}
TYRANT = {"basebody": 34, "basehead": 14}
CLIPS = (
    "idle_1", "idle_2", "idle1", "idle2", "idle_low", "production", "idle_3",
    "idle_4", "idle_5", "idle_6", "build", "build_placement", "move", "move_ranged",
    "melee_1", "melee_2", "melee_3", "melee_special", "melee_idle", "melee_block",
    "charge", "jump_goup", "jump_godown", "jumping", "fly_1",
)


def _ranges(mesh, count):
    """Recover closed append-only pieces from their ordered index ranges."""
    faces = mesh.faces
    p, n = len(faces), len(mesh.positions)
    parts = []
    for number in range(count, 0, -1):
        i, start = p, n-1
        while i:
            i -= 1
            start = min(start, int(faces[i].min()))
            if p-i == 2*(n-start-2) and faces[i, 0] == start:
                break
        local = faces[i:p]
        if (p-i != 2*(n-start-2) or local.max() != n-1 or local.min() != start
                or not i or faces[:i].max() >= start):
            raise ValueError(f"{mesh.name} #{number} does not match the closed sweep layout")
        parts.append((number, start, n, i, p))
        p, n = i, start
    return n, p, list(reversed(parts))


def _tree(vertices, faces):
    from mathutils.bvhtree import BVHTree
    return BVHTree.FromPolygons(vertices.tolist(), faces.tolist(), all_triangles=True, epsilon=0.)


def _contacts(model, ranges, pose_name):
    import numpy as np
    parent, additions, locations = {}, {}, {}
    vertices, triangles, names = [], [], []
    offset = 0
    for mesh in model.meshes:
        if mesh.name not in ranges:
            continue
        n, p, components = ranges[mesh.name]
        xyz, faces = mesh.positions, mesh.faces
        parent[mesh.name] = _tree(xyz[:n], faces[:p])
        vertices.append(xyz[:n])
        triangles.append(faces[:p].astype(np.int32) + offset)
        names.extend([mesh.name]*p)
        offset += n
        for number, low, high, first, end in components:
            key = f"{mesh.name}:{number:02d}"
            additions[key] = _tree(xyz[low:high], faces[first:end]-low)
            locations[key] = (mesh.name, low, xyz[low:high])
    foundation = _tree(np.vstack(vertices), np.vstack(triangles))
    own, anchored = set(), set()
    for key, tree in additions.items():
        if tree.overlap(parent[locations[key][0]]):
            own.add(key)
            anchored.add(key)
        elif tree.overlap(foundation):
            anchored.add(key)
    # A fang can be embedded in a spine, with only the spine attached to the
    # body. Follow the actual intersection chain back to original triangles.
    links = defaultdict(set)
    keys = list(additions)
    for i, key in enumerate(keys):
        for other in keys[i+1:]:
            if key in anchored and other in anchored:
                continue
            if additions[key].overlap(additions[other]):
                links[key].add(other)
                links[other].add(key)
    connected = set(anchored)
    queue = list(anchored)
    while queue:
        for other in links[queue.pop()]:
            if other not in connected:
                connected.add(other)
                queue.append(other)
    problems = []
    for key in sorted(set(keys)-connected):
        name, first, points = locations[key]
        hit, _, face, distance = foundation.find_nearest(points[0])
        problems.append({
            "pose": pose_name, "part": key, "root_vertex": first,
            "root_position": points[0].tolist(), "nearest_mesh": names[face],
            "nearest_to_root": list(hit), "root_gap": distance,
            "min_sampled_vertex_gap": min(foundation.find_nearest(p)[3] for p in points),
            "component_contacts": sorted(links[key]),
        })
    return {"pose": pose_name, "own_mesh": len(own), "direct": len(anchored),
            "connected": len(connected), "tested": len(keys)}, problems


def _evaluate(label, raw, samples):
    import pose15
    import remesh15
    model = remesh15.read(raw)
    if label == "k5nursery":
        expected = NEST
    elif label == "k5synapse":
        expected = TOWER
    else:
        expected = TYRANT
    # Exclude swappable weapons, carapaces and wings. A permanent addition
    # must stay attached even when all optional gear is hidden.
    ranges = {m.name: _ranges(m, expected.get(m.name, 0)) for m in model.meshes
              if expected is not TYRANT or m.name in ("baselegs", "basehead", "basebody")}
    if not expected.keys() <= ranges.keys():
        raise ValueError(f"{label}: missing mesh slots {expected.keys()-ranges.keys()}")
    curves = set(pose15.animations(model))
    clips = [k for k in CLIPS if k in curves]
    if not any(k.startswith("idle") for k in clips):
        raise ValueError(f"{label}: missing idle animation")
    rows, failures = [], []

    def sample(current, pose_name):
        row, missing = _contacts(current, ranges, pose_name)
        if row["tested"] != sum(expected.values()):
            raise ValueError(f"{label}: incorrect piece count")
        rows.append(row)
        failures.extend(missing)

    sample(model, "bind")
    for clip in clips:
        for i in range(samples):
            sample(pose15.pose(model, clip, i/(samples-1)), f"{clip}@{i}/{samples-1}")
    print(f"{label}: {len(rows)} poses, {sum(expected.values())} parts, {len(failures)} missed contacts", flush=True)
    return {"counts": expected, "clips": clips, "states": rows, "failures": failures}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Staged Mod/Data")
    parser.add_argument("--samples", type=int, default=25)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--report", type=Path, help="Output directory for JSON and SHA-256 manifest")
    group.add_argument("--verify", type=Path, help="Compare the staged files to this SHA-256 manifest")
    args = parser.parse_args(argv)
    if args.samples < 2:
        parser.error("Use at least two samples")
    source = args.data.resolve()
    blobs = {name: (source/name).read_bytes() for name in FILES}
    checksums = {name: sha256(value).hexdigest() for name, value in blobs.items()}
    if args.verify:
        expected = {name: digest for digest, name in (line.split("  ", 1) for line in
                    args.verify.read_text("ascii").splitlines() if line.strip())}
        if expected != checksums:
            changed = [p for p in set(checksums) | set(expected) if checksums.get(p) != expected.get(p)]
            raise ValueError("Geometry audit requires a new run for: " + ", ".join(sorted(changed)))
        print(f"WHM HASH PASS - {len(checksums)} files match the audit")
        return
    import bpy
    sys.path.insert(0, str(ROOT))
    dest = args.report.resolve()
    if dest == source or source in dest.parents:
        raise ValueError("Save the report outside the module data directory")
    dest.mkdir(parents=True, exist_ok=True)
    models, hashes, aliases = {}, {}, {}
    for path, data in blobs.items():
        label = Path(path).stem
        digest = checksums[path]
        if digest in hashes:
            aliases[label] = hashes[digest]
            continue
        models[label] = _evaluate(label, data, args.samples)
        hashes[digest] = label
    rows = [item for result in models.values() for item in result["states"]]
    misses = sum(len(a["failures"]) for a in models.values())
    report = {"blender": bpy.app.version_string, "samples_per_clip": args.samples,
              "unique_model_poses": len(rows), "component_tests": sum(q["tested"] for q in rows),
              "missed_contacts": misses, "same_geometry": aliases, "models": models}
    (dest/"geometry15.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf8")
    (dest/"geometry15.sha256").write_text(
        "".join(f"{digest}  {name}\n" for name, digest in sorted(checksums.items())), encoding="ascii")
    if misses:
        raise RuntimeError(f"{misses} detached components. See geometry15.json")
    print(f'BVH PASS - {len(rows)} poses, {report["component_tests"]} component checks, {len(aliases)} identical variants')


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
