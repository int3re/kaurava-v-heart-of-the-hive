"""Kaurava-only render overrides for active Tyranid combat squads.

Resolve each model through its squad and entity blueprints. Keep their game
identities, controllers, prices, weapons and texture references unchanged.
"""
import os
from pathlib import Path

import numpy as np

import battle_gear12 as rgd
import pose15
import remesh15
import distance194
from sga import SGA
from world3d import walk

from inputs19 import mod_inputs
MODS = mod_inputs()
NIDS = MODS / "Tyranids/Tyranids/Data"
ART = MODS / "Tyranids_Art/Tyranids_Art/Data"
SQUAD = Path("attrib/sbps/races/tyranids")
ENTITY = Path("attrib/ebps/races/tyranids/troops")
MODELS = Path("art/ebps/races/tyranids/troops")

# Squad suffix -> expected animator. The actual hive guard shares Spinegaunt's
# rig. Old One Eye is the active fourth Carnifex, not an archived variant.
ACTIVE = {
    "carnifex": "carnifex", "carnifex_khazi": "carnifex_khazi",
    "carnifex_skiller": "carnifex_skiller", "carnifex_uber": "oldoneeye",
    "ravener": "ravener", "hive_guard": "spinegaunt", "lictor": "lictor",
    "trygon": "trygon", "zoanthropes": "zoanthrope", "biovores": "biovore",
    "broodlord": "broodlord", "warrior": "warrior", "genestealer": "genestealer",
    "gargoyle": "gargoyle", "hormagaunt": "hormagaunt", "termagant": "rangedgaunt",
}
# Prioritize the silhouettes and faces of common units. Do not quadruple the
# cost of drawing entire swarms or the Warrior's alternative weapon sets.
DETAIL = {
    "spinegaunt": {"head", "body"},
    "warrior": {"head", "crest1", "torso", "legs", "tail"},
    "genestealer": {"head", "neck", "body"},
    "gargoyle": {"head"}, "hormagaunt": {"head"}, "rangedgaunt": {"head"},
}
# Tiny bends on the most numerous silhouettes cost two triangles for
# every extra edge. Apply one threshold to each opposed edge pair, also
# across UV seams. This never removes a vertex from the source skin.
MIN_CURVE = {name: .004 for name in
             ("hormagaunt", "rangedgaunt", "spinegaunt", "genestealer", "warrior")}
SIEGE = ("carnifex", "ravener", "hive_guard")
LOADOUT, TROOPER, UNIT = 0xE5E5A333, 0x885F1978, 0x5ABB4D2B
BLUEPRINT, ANIMATOR = 0x794AAAA1, 0x92B8C01E
COST, SQUAD_RESOURCES = 0xE3506FDF, 0x1BCD1698


def _attributes(path):
    return rgd._table(rgd._read(path.read_bytes()))


def _effective(data, rel):
    return _attributes(data / rel if (data / rel).is_file() else NIDS / rel)


def _resolve(data, name):
    squad = SQUAD / ("tyranids_squad_" + name + ".rgd")
    template = _effective(data, squad)[LOADOUT]
    loadout = rgd._table(template[1])
    assert loadout[SQUAD_RESOURCES] == rgd._table(_attributes(NIDS / squad)[LOADOUT][1])[SQUAD_RESOURCES]
    if name in SIEGE:
        issued = data / SQUAD / ("k5_" + squad.name)
        if issued.is_file():
            assert _attributes(issued)[LOADOUT] == template
    unit = rgd._string(rgd._table(loadout[TROOPER][1])[UNIT]).replace("\\", "/").lower()
    entity = Path("attrib") / Path(unit).with_suffix(".rgd")
    assert entity.parent == ENTITY, entity
    fields = _effective(data, entity)
    assert fields[COST] == _attributes(NIDS / entity)[COST], entity
    animator = rgd._string(rgd._table(fields[BLUEPRINT][1])[ANIMATOR]).replace("\\", "/").lower()
    model = Path("art/ebps") / (animator + ".whm")
    if model != MODELS / (ACTIVE[name] + ".whm"):
        raise ValueError(f"{squad.stem}: unexpected combat model {model}")
    return model


def _upgrade(raw, name, *, ordered=True):
    if name not in DETAIL and (not ordered or name not in distance194.TARGETS):
        return remesh15.remesh(raw)
    original = remesh15.read(raw)
    keep = DETAIL.get(name, {mesh.name for mesh in original.meshes})
    assert keep <= {mesh.name for mesh in original.meshes}
    original.meshes = [
        remesh15._subdivide(old, MIN_CURVE.get(name, 1e-5)) if old.name in keep else old
        for old in original.meshes
    ]
    if ordered:
        distance194.optimize(name, original, ART)
    return remesh15.write(original)


def build(data):
    (data / MODELS).mkdir(parents=True, exist_ok=True)
    ready = {}
    for squad in ACTIVE:
        model = _resolve(data, squad)
        src = (ART / model).read_bytes()
        # Three live variants use identical meshes but separate controllers.
        key = src, frozenset(DETAIL.get(model.stem, ()))
        if key not in ready:
            ready[key] = _upgrade(src, model.stem)
        (data / model).write_bytes(ready[key])


def _verify(src, dst, label, archives, cache=None):
    import qa_broods192
    staged = dst
    dst = qa_broods192.reference(label, src, staged, ordered=cache is not None)
    if cache is not None and label in distance194.TARGETS:
        # Audit original topology against the source and verify the optimized
        # order separately. Stripping the latter must be lossless.
        original = _upgrade(src, label, ordered=False)
        cache += distance194.audit(original, dst)
        dst = original
    old, new = remesh15.read(src), remesh15.read(dst)
    # Check every unchanged animation, attachment, material name, source
    # vertex and UV. Also verify the edge count across seams and hard edges.
    remesh15._audit(old, new)
    assert remesh15.write(new) == dst, label
    local = {n.rstrip(b"\0").decode("latin1").lower() for k,n,_,_,_ in walk(src) if k == "FOLDSHDR"}
    for a, b in zip(old.meshes, new.meshes, strict=True):
        for material in b.materials:
            name = material.name.lower()
            assert name in local or (ART / (name+".rsh")).is_file() or name+".rsh" in archives, name
            assert material.faces.size <= 65535
        assert len(a.positions) <= len(b.positions) <= 65535
        assert b.faces.min() >= 0 and b.faces.max() < len(b.positions)
        assert np.isfinite(b.uv).all() and np.isfinite(b.positions).all()
        if label in DETAIL and a.name not in DETAIL[label]:
            assert np.array_equal(a.faces, b.faces) and len(a.positions) == len(b.positions)
        elif b.palette:
            assert np.allclose(b.weights.sum(1), 1, atol=2e-5), b.name
            assert all(new.bones[j].name.lower() == key.lower() for key, j in b.palette), b.name
    if staged != dst:
        # Charge new shells and clips to the same full combat model budget.
        new = remesh15.read(staged)
        assert remesh15.write(new) == staged, label
    animations = pose15.animations(new)
    idle = next(n for n in animations if n.startswith("idle") and "aim" not in n)
    # Sample actual transforms, including attachments and blended skin weights.
    pose15.pose(new, idle, .33)
    before = sum(len(mesh.faces) for mesh in old.meshes)
    after = sum(len(mesh.faces) for mesh in new.meshes)
    assert before < after <= 4 * before
    if label in ("hormagaunt", "gargoyle", "rangedgaunt", "warrior", "genestealer"):
        assert after < 1.4 * before
    return before, after, len(animations)


def check(data):
    # The Ravener's dirt mound references a stock Tau material. The Trygon's
    # invisible control mesh has a material embedded in the WHM itself.
    shared = Path(os.environ["GAME"]) / "DXP3/DXP3Data-SharedTextures-Full.sga"
    archives = SGA(shared).files
    stats = {}
    cache = np.zeros((2, len(distance194.SIZES)), dtype=np.int64) if distance194.enabled(data) else None
    for name in ACTIVE:
        model = _resolve(data, name)
        assert (ART / model.with_suffix(".whe")).is_file()
        stats[name] = _verify((ART / model).read_bytes(), (data / model).read_bytes(), model.stem, archives, cache)
    if cache is not None:
        assert (cache[1] < cache[0]).all()
        print("INDEX PASS - changed opaque ranges only, FIFO 8/16/32 misses", cache[0], "->", cache[1])
        distance194.check_swarm(data)
    for name in SIEGE:
        old, new, anim = stats[name]
        print("SIEGE MODEL", name, old, "->", new, "triangles incl. variants,", anim, "clips")
    old, new, anim = map(sum, zip(*stats.values()))
    print("ARMY PASS -", len(stats), "combat WHMs,", old, "->", new, "triangles incl. variants,",
          anim, "clips, source geometry and squad costs verified")
    return stats
