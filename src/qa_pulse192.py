"""Verify independent aperture, continuity and skin weights in emitted WHMs."""
import numpy as np
import pose15
import remesh15 as whm
import terrain15
from pulse192 import PREFIX, regions, paths


def _examine(stem, model):
    bones = model.bones
    extra = {b.name:i for i,b in enumerate(bones) if b.name.startswith(PREFIX)}
    parts = list(regions(stem,model))
    assert 0 < len(extra) == 2*len(parts)
    head = len(bones)-len(extra)
    assert list(extra.values()) == list(range(head,len(bones)))
    assert all(0 <= b.parent < head and b.position == (0.,0.,0.) and
               b.rotation == (0.,0.,0.,1.) for b in bones[head:])
    active = set()
    for m in model.meshes:
        if not m.palette:
            continue
        if m.materials[-1].name.endswith("/k5_lacunae"):
            assert m.parent == -1
        assert len(m.palette) <= 64
        assert all(bones[i].name == name for name,i in m.palette)
        assert np.allclose(m.weights.sum(1),1.,atol=2.e-6)
        assert np.min(m.weights) >= 0
        assert not np.any((m.indices>=head) & (m.indices!=255) & (m.weights>0)
                          & (np.arange(len(m.indices))[:,None] <= m.materials[0].faces.max()))
    for m,a,b,i,kind,x,z,size in parts:
        indices, weights = m.indices[a:b],m.weights[a:b]
        mask = (indices>=head) & (indices!=255)
        ids = np.unique(indices[mask])
        assert len(ids)==2 and not active.intersection(ids)
        active.update(ids)
        assert (indices[:,0] == bones[ids[0]].parent).all()
        assert bones[ids[0]].parent == bones[ids[1]].parent
        assert not mask[0].any()
        assert np.max((weights*mask).sum(1)) > .40
    assert len(active)==len(extra)

    tests = 0
    opened = set()
    production = set()
    bind = pose15.world_matrices(bones)
    for clip in pose15.animations(model):
        tracks = pose15._tracks(model,clip)[0]
        if clip.startswith("vis_"):
            assert not set(extra).intersection(tracks)
            continue
        idle = clip.startswith("idle")
        producing = clip.startswith("production")
        assert set(extra).issubset(tracks)
        for key in extra:
            t,r = tracks[key]
            assert np.isfinite(t).all() and np.all(t[[0,-1],1:]==0)
            assert np.array_equal(r,[[0,0,0,0,1]])
            if idle or producing:
                assert t[0,0]==0 and t[-1,0]==1 and np.min(np.diff(t[:,0]))>0
                assert len(t)>5
            else:
                assert len(t)==1
        if not idle and not producing:
            continue

        # Inspect the relative translation of opposite lips in their actual
        # bind-space axes. Subtracting the shared parent excludes its motion.
        for m,a,b,i,kind,x,z,size in parts:
            ids = m.indices[a:b]
            left,right = np.unique(ids[(ids>=head) & (ids!=255)])
            axis = bind[bones[left].parent,:3,:3]
            l = tracks[bones[left].name][0][:,1:] @ axis.T
            r = tracks[bones[right].name][0][:,1:] @ axis.T
            widen = (r - l) @ x / size * m.weights[a,0]
            inflate = (l + r) @ z * .5 / size * m.weights[a,0]
            assert min(widen) >= -1e-6 and min(inflate) >= -1e-6
            assert .085 < max(widen) < .52, (stem,clip,kind,max(widen))
            assert .053 < max(inflate) < .17
            if kind == "sac" and producing:
                assert max(widen) > .47
                production.add(i)
            if idle:
                opened.add(i)
        # Compare actual posed vertices to the parent-only skin. A child
        # translation must move the tips but never unseat the buried pole.
        t = tracks[next(iter(extra))][0]
        time = float(t[np.argmax(np.linalg.norm(t[:,1:],axis=1)),0])
        pose = pose15.pose(model,clip,time)
        neutral = [*pose.bones[:head],*bones[head:]]
        matrices = pose15.world_matrices(neutral) @ np.linalg.inv(bind)
        actual = {m.name:m for m in pose.meshes}
        peak = 0.
        for m,a,b,i,kind,x,z,size in parts:
            ids = np.where(m.indices[a:b]==255,0,m.indices[a:b])
            weights = m.weights[a:b].astype(float)
            weights /= weights.sum(1,keepdims=True)
            transform = np.einsum("nk,nkij->nij",weights,matrices[ids,:3,:])
            neutral_pos = np.einsum("nij,nj->ni", transform, np.c_[m.positions[a:b],np.ones(b-a)])
            observed = actual[m.name].positions[a:b]
            distance = np.linalg.norm(neutral_pos - observed,axis=1) / size
            assert distance[0] < 2.e-5 and max(distance) < .30, (stem,clip,max(distance))
            faces = m.materials[-1].faces.astype(int)
            sub = faces[(faces[:,0]>=a) & (faces[:,0]<b)] - a
            def crosses(pos):
                u,v,w = pos[sub].transpose(1,0,2)
                return np.cross(v-u,w-u)
            before, after = crosses(neutral_pos), crosses(observed)
            assert np.all((before*after).sum(1)>0), (stem,clip,i)
            peak = max(peak,float(max(distance)))
        assert peak>.035, (stem,clip,peak)
        tests += 1
    assert len(opened)==len(parts)
    return tests,len(opened),len(production)


def _colony_budget(data, scenery, playable):
    # Use both halves of Heart of the Hive, including the unmodified
    # controller of the stealer den. This is a geometry ceiling, including
    # all tier meshes, not a count of the triangles visible in one frame.
    for stem, alias in terrain15.MODELS.items():
        if stem not in scenery:
            assert stem == "stealerhive"
            raw = (data/terrain15.ART/(alias+".whm")).read_bytes()
            scenery[stem] = whm._totals(whm.read(raw))
    slots = [stem for side in (-1, 1) for _, stem, *_ in terrain15.structures(side)]
    assert len(slots) == 46 and set(slots) == set(scenery)
    vertices, triangles = np.sum([scenery[k] for k in slots], axis=0)
    live_v, live_t = np.sum(list(playable.values()), axis=0)
    # 0.19.3 used 331878 vertices and 595665 triangles in the same 46 lots.
    assert 0 < vertices <= 253000 and 0 < triangles <= 441000, (vertices, triangles)
    assert 0 < live_v <= 35400 and 0 < live_t <= 59700, (live_v, live_t)
    print(f"COLONY BUDGET PASS | 46 lots {vertices} vertices, {triangles} triangles | "
          f"10 playable {live_v} vertices, {live_t} triangles")


def check(data):
    if not __debug__:
        raise RuntimeError("Enable assertions for building checks")
    clips = organs = births = variants = 0
    scenery, playable = {}, {}
    reference = None
    for stem,rel in paths():
        raw = (data/rel).read_bytes()
        model = whm.read(raw)
        assert whm.write(model)==raw
        # The decorative version uses different tessellation, but the
        # animation controller must still have exactly the same channels.
        motion = (stem, model.bones, list(pose15._clips(model)))
        if rel.stem == stem:
            reference = motion
            playable[stem] = whm._totals(model)
        else:
            assert motion == reference, rel
            scenery[stem] = whm._totals(model)
        n,o,b = _examine(stem,model)
        clips += n
        organs += o
        births += b
        variants += 1
    assert variants == 20 and organs == 112 and births == 28
    stamp = data.parents[1]/"k5-build.txt"
    if not stamp.is_file() or stamp.read_text("ascii").strip() not in ("0.19.2 preview", "0.19.3 preview"):
        _colony_budget(data, scenery, playable)
    print("PULSE PASS |",variants,"models,",clips,"animated clips,",organs,
          "breathing growths,",births,"production sacs, fixed roots and intact faces")
