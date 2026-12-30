"""Reproducible CPU workload for a mixed swarm. Not a game frame time."""
from pathlib import Path
from statistics import median
from time import perf_counter
import numpy as np
import pose15
import remesh15 as whm

# 256 instances. Sample one loadout, never count hidden weapon options.
ARMY = (
    (100,"hormagaunt","idle_1",()),
    (80,"rangedgaunt","idle_1",("vis_vis_fleshborer",)),
    (40,"genestealer","idle_1",("vis_rendingclaws",)),
    (24,"warrior","idle_all_1",("vis_crest_1","vis_rendingclaws")),
    (6,"carnifex","idle_all_1",("vis_stfr","vis_stbk")),
    (3,"trygon","idle_1",()),
    (2,"zz_k5_tervigon","idle_all_1",("vis_stfr","vis_stbk")),
    (1,"k5hierophant","idle4",()),
)


def scene(data):
    counts=np.zeros(4,dtype=np.int64)
    batches=[]
    for number,name,clip,layers in ARMY:
        path=Path(data)/"art/ebps/races/tyranids/troops"/(name+".whm")
        model=whm.read(path.read_bytes())
        active=set(pose15.visible(model,clip,.23,layers))
        visible=[m for m in model.meshes if m.name in active]
        assert visible and all(key in pose15.animations(model) for key in layers)
        xyz=np.concatenate([m.positions for m in visible])
        assert np.isfinite(xyz).all()
        counts+=np.array((number,len(xyz)*number,sum(len(m.faces) for m in visible)*number,
                          sum(len(m.materials) for m in visible)*number))
        batches.append((model,clip,number,active))
    return counts,batches


def check(data):
    counts,batches=scene(data)
    n,vertices,triangles,sections=counts
    assert n==256 and 1100000<triangles<1360000 and sections<2200
    print("SWARM PASS | %d bodies, %d vertices, %d visible triangles, %d sections"%tuple(counts))
    return batches


def benchmark(data,repeats=3):
    """Pose every instance independently. Includes clip decoding and hidden-mesh work."""
    batches=check(data)
    samples=[]
    sums=[]
    for r in range(repeats+1):
        start=perf_counter()
        total=0.
        for model,clip,n,active in batches:
            for i in range(n):
                posed=pose15.pose(model,clip,((i*97+11)%257)/257.)
                total+=sum(float(m.positions[:,1].sum()) for m in posed.meshes if m.name in active)
        samples.append(perf_counter()-start)
        sums.append(total)
    assert np.isfinite(sums).all() and len(set(sums))==1
    print("CPU pose of 256 models | median %.3f s after warm-up |"%median(samples[1:]),
          ", ".join("%.3f"%d for d in samples[1:]))
