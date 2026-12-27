"""Verify an apex18 Data directory against its unmodified living15 input."""
import argparse
from pathlib import Path

import numpy as np

import apex18
import pose15
import remesh15


def compare(original, staged):
    apex18.check(staged)
    remesh15.check(staged)
    total = 0
    for path in remesh15.MODELS:
        old, new = (remesh15.read((d / path).read_bytes()) for d in (original, staged))
        assert old.bones == new.bones
        assert len(old.meshes) == 28
        for a, b in zip(old.meshes, new.meshes):
            assert a.name == b.name and a.palette == b.palette and a.parent == b.parent
            for attr in ("positions", "normals", "indices", "weights", "faces"):
                base = getattr(a, attr)
                np.testing.assert_array_equal(base, getattr(b, attr)[:len(base)])
            if a.name != "basehead":
                np.testing.assert_array_equal(a.uv, b.uv[:len(a.uv)])
        before = dict(pose15._clips(old))
        after = dict(pose15._clips(new))
        for key, raw in before.items():
            if path == remesh15.MODELS[1]:
                assert raw == after[key]
            else:
                # Only mesh count + the four visibility tracks may change.
                assert apex18.tracks(raw, None) == after[key]
            total += 1
        for clip in ("idle_1", "melee_1", "jumping", "fire_top", "move", "die"):
            if clip not in before:
                continue
            posed = pose15.pose(new, clip, .53)
            for mesh in posed.meshes:
                assert np.isfinite(mesh.positions).all(), (path, clip, mesh.name)
    print(f"APEX regression PASS - {total} original clips and three skeletons preserved")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("staged", type=Path)
    args = parser.parse_args()
    compare(args.original, args.staged)
