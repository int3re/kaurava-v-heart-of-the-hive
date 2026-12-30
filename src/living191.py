"""Moloch's branchial slits and brood sacs on playable and scenery buildings.

The base of each organ belongs to a specific moving vertex of its host.
Every vertex in that growth inherits the same skin, mesh and visibility
layer. No extra animator, SCAR timer, locator or construction stage.
"""
from collections import defaultdict
from pathlib import Path
import struct

import numpy as np

import chitin18
import living15
import remesh15 as whm
from world3d import chunk, header, pack, parts, string, walk


ART = Path("art/ebps/races/tyranids/structures")
DONOR = Path("Tyranids_Art/Tyranids_Art/Data")
ATTR = Path("attrib/ebps/races/tyranids/structures")
BUILDINGS = {
    "hq": "hq",
    "capillarytower": "capillary_tower",
    "magmavent": "adv_magma_vent",
    "sporechimney": "spore_chimney",
    "reclamationpool": "digest_pool",
    "heavyhive": "carnifex_hive",
    "elitehive": "xeno_hive",
    "relichive": "relic_hive",
    "troophive": "gaunt_hive",
    "warriorhive": "warrior_hive",
}
MAT = chitin18.SHARE + "k5_lacunae"
RSH = Path(MAT + ".rsh")


def pigment():
    """Four continuous charts. U crosses the organ, V follows its long axis."""
    y, x = (np.indices((512, 128), dtype="f8") + .5)
    v, u = y / 512., (x - 64.) / 64.
    sin = np.sin

    def line(z, width):
        return np.exp(-np.square(z / width))

    def colour(base, delta, t):
        return np.array(base) + t[..., None] * np.array(delta)

    # A forked capillary runs towards the thinner, brighter crown of each sac.
    a = u + .027 * sin(33 * v + .72 * sin(u * 18)) + .014 * sin(55 * v + 3 * u)
    threads = sin(98 * a + 1.8 * sin(15 * v + 2.3 * u)) + sin(148 * u + 16 * v)
    vein = np.abs(a) - .42 + .17 * sin(v * 7.3 + .8 * u)
    forks = sin(12 * v + 3 * np.abs(a) + 1.6 * u)
    vessel = line(vein, .038) + .62 * line(forks, .105) * line(vein - .18, .24)
    soft = line(a, .74) * line(v - .49, .43)
    flesh = colour((54, 7, 17), (160, 51, 28), soft + .047 * threads - .42 * vessel)
    flesh += colour((0, 0, 0), (40, 35, 18), line(vein - .055, .024) * soft)

    # The slit stays readable at distance. The red folds lead to an almost
    # black throat, with a warmer, narrow inner edge on either side.
    lip = np.abs(a) - .32 * line(v - .5, .37)
    folds = sin(77 * v + 5.2 * np.abs(u)) + .5 * sin(142 * v + a)
    light = line(lip, .22) * line(v - .5, .42)
    gill = colour((29, 4, 10), (200, 30, 15), light * (.95 + .13 * folds))
    gill += colour((0, 0, 0), (49, 74, 31), line(lip, .069) * line(v - .54, .23))

    # Laminated, dark keratin along the edges. Horn ends bleach to old ivory.
    arc = v + .095 * a * a
    grain = .033 * threads + .078 * sin(82 * arc) - .13 * line(sin(29 * arc), .17)
    edge = line(np.abs(u) - .68, .15)
    shell = colour((17, 10, 20), (68, 51, 56),
                   .25 * v + .44 * edge + .35 * line(a, .11) + grain)
    shell += colour((0, 0, 0), (91, 23, 9), line(arc - .83, .067))
    bone = colour((31, 14, 21), (210, 183, 142),
                  np.clip((v - .32) * 1.8 + .57 * grain - .22 * edge, 0., 1.))
    return np.hstack((flesh, gill, shell, bone)).clip(3., 250.)


def material(template):
    """Keep the tested opaque material layout. Generate all ten BC2 mips."""
    old = chitin18.MAT.encode("ascii")
    key = MAT.encode("ascii")
    settings, = [b for k, _, _, b, _ in walk(template) if k == "FOLDSHDR"]
    attr, = [b for k, _, _, b, _ in walk(template) if k == "DATAATTR"]
    if (len(old) != len(key) or settings.count(old) != 1
            or struct.unpack("<4I", attr) != (10, 512, 512, 10)):
        raise ValueError("Unexpected K5 chitin shader layout")
    pixels = pigment()
    layers = []
    for level in range(10):
        layers.append(chitin18._bc2(pixels))
        if level != 9:
            k = len(pixels) // 2
            pixels = pixels.reshape(k, 2, k, 2, 3).mean(axis=(1, 3))
    image = chunk("FOLDIMAG", 1, chunk("DATAATTR", 2, attr) +
                  chunk("DATADATA", 2, b"".join(layers)))
    texture = chunk("FOLDTXTR", 1, chunk("DATAHEAD", 1, pack("2I", 6, 1)) + image, MAT)
    shader = chunk("FOLDSHDR", 1, settings.replace(old, key), MAT)
    return header + chunk("FOLDSHRF", 1, texture + shader, MAT)


def register(blob):
    """Add a single external shader before the skeleton and mesh groups."""
    out = []
    if MAT.encode("ascii") in blob:
        raise ValueError("The building already has a gill layer")
    for tag, name, ver, body, _ in parts(blob, len(header)):
        if tag == "FOLDRSGM":
            fields = list(parts(body))
            last = max(i for i, row in enumerate(fields) if row[0] == "DATASSHR")
            fields.insert(last + 1, ("DATASSHR", MAT, 2, string(MAT), None))
            body = b"".join(chunk(k, v, b, n) for k, n, v, b, _ in fields)
        out.append(chunk(tag, ver, body, name))
    return header + b"".join(out)


def sites(stem):
    """Host slot, bind-space landmark, outward axis, scale, growth, long axis.

    Deliberately separate each tier or claw. The three spore towers, for
    instance, appear independently as the strategic point is reinforced.
    """
    for sign in (-1, 1):
        s = sign
        if stem == "hq":
            # The first crest remains visible at all three evolution stages.
            yield "tier1_plate4", (-3.62, 6.85, s * 1.1 - .2), (0, .38, s), 1.16, "gill", (-.6, 1, 0)
            yield "tier1_plate3", (-1.1, 4.86, s * 1.9 - .2), (.22, .58, s), 1.05, "sac", (-.75, 1, 0)
            yield "tier2", (-8.2, 9.2, s * .69 - .2), (0, .19, s), 1.39, "gill", (-.55, 1, 0)
            yield "tier3_leg" + ("l" if s > 0 else "r"), (-10.5, 6.16, 6.43 * s), (.2, .4, s), 1.18, "gill", (-.7, 1, 0)
            yield "tier3_plate3", (1.7, 5.8, s * 2.4 - .1), (0, .55, s), 1.38, "sac", (1, .2, 0)
        elif stem == "capillarytower":
            for h, w, size in [(5.2, 3.1, 1.97), (9.1, 2.35, 1.64), (12.6, 1.68, 1.26), (15.5, 1.21, .94)]:
                yield "objpolysurface10", (s*w, h, -.63), (s, .12, -.18), size, "gill", (-.1*s, 1, -.14)
        elif stem == "magmavent":
            yield "objpcylinder1", (1.62*s, 9., -.31), (s, .08, 0), 2., "gill", (0, 1, .13)
            yield "objpcylinder1", (0, 5., 1.92*s), (0, .33, s), 1.74, "gill", (0, 1, 0)
        elif stem == "sporechimney":
            for j, (x, z) in enumerate(((2.36, .55), (-.68, -2.37), (-1.54, 1.76)), 1):
                dx, dz = x - .67*s*z, z + .67*s*x
                yield "tower" + str(j), (x+.24*dx, 3.89+1.14*s, z+.24*dz), (dx, .4, dz), .91-.12*s, "gill", (0, 1, 0)
        elif stem == "reclamationpool":
            # The feeding palps lift in sequence out of the fluid.
            for name in (("object29", "object34") if s < 0 else ("object02",)):
                p = (0, 1.49, -1.7) if name == "object34" else (s*1.67, 1.49, 0)
                yield name, p, (0, 1, 0), .54, "bud", p
            yield ("object27" if s < 0 else "object22"), (s*2.35, 2.78, 0), (s, .32, .25), .99, "gill", (0, 1, 0)
        elif stem == "heavyhive":
            yield "objdefault", (s*1.77, 4.56, 1.22), (s, 1, -.45), 1.14, "sac", (0, 0, 1)
            yield "objdefault", (s*2.35, 4.69, 3.63), (s, .15, .41), .88, "gill", (0, 1, 0)
        elif stem == "elitehive":
            yield ("spirel" if s > 0 else "spirer"), (s*2.92, 5.6, -2.72), (s, .1, -.27), 1.17, "gill", (0, 1, 0)
            yield "plate2", (s*1.64, 3.66, .72), (s, 1, .31), 1.06, "sac", (0, 0, 1)
        elif stem == "relichive":
            yield "body2", (s*1.3, 3.1, -1.7), (s*.59, 1, -.28), 1.2, "sac", (0, 0, 1)
            yield ("backltower1" if s > 0 else "backrtower1"), (s*4.77, 5.33, 1.71), (s, .2, .17), .98, "gill", (0, 1, 0)
            yield ("lfronttower" if s > 0 else "rfronttower"), (s*3.1, 4.73, -4.13), (s, .27, -.46), .81, "gill", (0, 1, 0)
        elif stem == "troophive":
            yield "main", (s*.88, 2.62, -.71), (s*.48, 1, 0), 1.06, "sac", (0, 0, 1)
            yield "funnel", (s*.54, 3.6, 2.33), (s, .24, .33), .78, "gill", (0, 1, 0)
        elif stem == "warriorhive":
            yield "body", (s*.77, 2.58, .77), (s*.54, 1, .15), .97, "sac", (0, 0, 1)
            yield ("lscithe" if s < 0 else "rscithe"), (s*3.52, 4.06, -.89), (s, .67, 0), .87, "gill", (0, .4, -1)
        else:
            raise ValueError(stem)
    if stem == "reclamationpool":
        yield "object32", (0, 2.78, -2.35), (.27, .32, -1), .99, "gill", (0, 1, 0)


def _sides(layer, scale, radii, width, original):
    # Preserve the main aperture and broad sacs. Use a smaller radial loop
    # on thin ribs and vessels only. The Bezier path, both poles, every
    # longitudinal ring and the inherited host weights are unchanged.
    if original >= 10:
        return original
    radius = 1.06 * scale * max(radii) * max(width, 1.)
    if layer == 0 and radius <= .16:
        return min(original, 5)
    if radius <= .26:
        return min(original, 6)
    return original


def sculpt(tissue, vertex, facing, scale, kind, axis):
    m = tissue.m
    z = living15.norm(np.array(facing, dtype="f8"))
    x = living15.norm(np.cross(axis, z))
    y = np.cross(z, x)
    if np.linalg.norm(y) < .99:
        raise ValueError("Degenerate organ axes")
    tissue.space = np.vstack([scale*x, scale*y, scale*z, m.positions[vertex]])

    def tube(layer, a, b, c, radii, width, sides=7):
        u = 64 + 128*layer
        sides = _sides(layer, scale, radii, width, sides)
        tissue.sweep([a, b, c], radii, (u, 32, u, 480, 53), width, sides)
        # Each entire cluster follows its own anchor, including during
        # construction and collapse. No borrowing skin from a nearby plate.
        _, _, _, indices, weights, _ = tissue.pieces[-1]
        indices[:] = m.indices[vertex]
        weights[:] = m.weights[vertex]

    if kind == "gill":
        tube(1, (0, -.85, -.13), (0, .02, .38), (0, .85, .01),
             [.13, .26, .36, .39, .36, .27, .16], .76, 10)
        for s in (-1, 1):
            tube(2, (s*.06, -.65, .02), (s*.61, -.11, .26), (s*.19, .87, .43),
                 [.054, .115, .151, .164, .14, .094, .046], 1.32)
        tube(3, (0, .16, -.09), (0, .89, .14), (0, 1.36, .8),
             [.19, .33, .3, .205, .143, .075, .029], .69, 8)
    else:
        tube(0, (0, -.95, -.19), (0, -.06, .53), (0, .96, .01),
             [.29, .47, .61, .65, .62, .57, .41, .18], .83, 10)
        tube(2, (0, -.78, .02), (0, -.15, 1.58), (0, .91, .04),
             [.074, .1, .123, .113, .096, .074, .051, .027], 1.25)
        if kind == "sac":
            for s in (-1, 1):
                for d in (-.22, .26):
                    tube(2, (s*.024, d, .59), (s*.73, d+.05, .91), (s*.68, d+.32, -.05),
                         [.066, .097, .103, .077, .042], 1.16, 6)
            tube(3, (0, .45, .19), (0, .79, .53), (0, 1.21, .71),
                 [.16, .21, .166, .102, .058, .026], .8)
    if kind != "bud":
        # Two short vessels bend back under the parent surface, giving the
        # slimmer vents a broad foot even when seen from high above the map.
        for s in (-1, 1):
            tube(0, (s*.12, -.3, .11), (s*.44, -.72, .29), (s*.66, -1.22, -.41),
                 [.084, .123, .104, .068, .034], .83, 6)


def graft(stem, base, donor):
    """Append closed growths. All original vertex and triangle records stay first."""
    model = whm.read(register(base))
    templates = {m.name: m for m in donor.meshes}
    layers = {}
    anchors = defaultdict(list)
    for slot, target, facing, scale, kind, axis in sites(stem):
        if slot not in layers:
            layers[slot] = living15.Tissue(model, slot)
        tissue = layers[slot]
        original = templates[slot]
        vertex = int(np.argmin(np.sum((original.positions - target)**2, axis=1)))
        first = tissue.n
        sculpt(tissue, vertex, facing, scale, kind, axis)
        anchors[slot].append((vertex, first, tissue.n))
    for tissue in layers.values():
        host, = tissue.m.materials
        original = host.faces
        tissue.commit()
        tissue.m.materials.append(whm.Material(MAT, host.faces[len(original):]))
        host.faces = original
    return whm.write(model), dict(anchors)


def variants(mods, stem):
    raw = (mods / DONOR / ART / (stem + ".whm")).read_bytes()
    donor = whm.read(raw)
    yield ART / (stem + ".whm"), raw, donor
    alias = "k5c_" + stem
    scenery = living15.colony_surface(living15.label(raw, alias))
    yield ART / (alias + ".whm"), scenery, donor


def build(mods, data, overlay=None):
    """Run after living15 and chitin18. An optional dry-run overlay is self-contained."""
    target = data if overlay is None else overlay
    outputs = {RSH: material((data / chitin18.RSH).read_bytes())}
    for stem in BUILDINGS:
        for rel, base, donor in variants(mods, stem):
            result, _ = graft(stem, base, donor)
            staged = data / rel
            if staged.exists() and staged.read_bytes() not in (base, result):
                raise ValueError(f"Unrecognised building in staging: {rel}")
            outputs[rel] = result
    for rel, blob in outputs.items():
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
    return tuple(outputs)
