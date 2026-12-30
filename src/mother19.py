"""A solo campaign Tervigon. Build only in a staged Kaurava Mod/Data.

All stock geometry, motion tracks and attributes are resolved locally. The
additional brood sac, shell and portrait are generated at build time.
"""
from pathlib import Path
import struct

BASE = 16289000
UNIT = "zz_k5_tervigon"
GROUP = UNIT + "_squad"
TECH = ("zz_k5_mother_access", "zz_k5_mother_first", "zz_k5_mother_empty")
DONOR = "carnifex_skiller"
EBPS = Path("attrib/ebps/races/tyranids/troops")
SBPS = Path("attrib/sbps/races/tyranids")
HIVE = EBPS.parent / "structures/tyranids_carnifex_hive.rgd"
EBP = EBPS / (UNIT + ".rgd")
SBP = SBPS / (GROUP + ".rgd")
MODELS = Path("art/ebps/races/tyranids/troops")
SKIN = "art/ebps/races/tyranids/texture_share/k5broodbag"
HATCHLING = "art/ebps/races/tyranids/texture_share/spinegaunt"
ICON = "tyranids_icons/i_k5_tervigon"
ICONS = tuple(Path("art/ui") / folder / (ICON + ".tga")
              for folder in ("ingame", "ingame_disabled"))
COST, SECONDS, SUPPORT, LIFE, SPEED = 520, 60, 3, 2400, 12
HINT, ABILITY = 0x13CB3140, 0xD3339A8E
INFO, HELP = 0x092474F8, 0x4E5C158E
LABELS = (0x277F7F59, 0x17CDF3BF, 0x015BA553, 0x0EF8BC15,
          0xDD0B0900, 0x4DDDB6B3, 0x545EB0A0, 0x3AC03B8B)
REQ = (0xEC225C7D, 0x2668C126, 0x781F4E8B, 0x7C3E5A5E, 0x94126C55, 0x512F5E5E)
SPAWN, TABLE, FIFTH = 0x0CC3C867, 0x0BC7DE3C, 0x4F5B9D41
COST_EXT, TIME, PRICE = 0xE3506FDF, 0x8A6E8012, 0xE7056DB7


def script():
    return Path(__file__).with_name("K5Mother19.scar").read_text("ascii")


def strings(lang):
    labels = {
        "Russian": (
            "Тервигон",
            "— Синаптическая биоформа. Прикрывает термагантов в ближнем бою.",
            "— Через 75 с созревает отряд из 6 термагантов.",
            "— Для вывода остановите Тервигона вне боя. Нужны 2 места пехоты.",
            "— За бой доступно два выводка, даже при повторном найме.",
            "— Один Тервигон на армию. После второго выводка найм закрывается.",
            "Выводковая сумка",
            "Созрел первый выводок",
            "Оба выводка истрачены",
        ),
        "English": (
            "Tervigon",
            "– A Synapse beast that screens Termagants in melee.",
            "– A brood of 6 Termagants matures every 75 seconds.",
            "– Stop the Tervigon out of combat to spawn them. Needs 2 free infantry cap.",
            "– Two broods per battle, shared across replacements.",
            "– One Tervigon at a time. Recruitment ends after the second brood.",
            "Brood sac",
            "First brood released",
            "Both broods spent",
        ),
    }
    return dict(enumerate(labels[lang], BASE))


def _nested(table, *keys):
    import battle_gear12 as g
    for key in keys:
        tag, value = table[key]
        if tag != 100:
            raise ValueError(f"Expected nested RGD table at {key:08X}")
        table = g._table(value)
    return table


def _patch(table, changes):
    """Update an existing table, retaining alignment of every later field."""
    import battle_gear12 as g
    result = dict(table)
    for k, v in changes.items():
        kind, old = table[k]
        if kind == 100:
            new = g._pack(_patch(g._table(old), v))
        elif kind == 0:
            new = struct.pack("<f", v) + old[4:]
        elif kind == 2:
            new = bytes([int(v)]) + old[1:]
        elif kind in (3, 4):
            new = (v + "\0").encode("ascii" if kind == 3 else "utf-16le")
            new += bytes((len(old) - len(new)) % 4)
        else:
            raise ValueError(f"Unsupported field type {kind}")
        if (len(new) - len(old)) % 4:
            raise ValueError(f"Changed alignment at {k:08X}")
        result[k] = kind, new
    return result


def _info(table, title=0, lines=(1, 2, 3, 4, 5)):
    refs = {k: ("$" + str(BASE + lines[i]) if i < len(lines) else "$0")
            for i, k in enumerate(LABELS) if k in _nested(table, HELP)}
    return {0xF3E31B6E: "$" + str(BASE + title), 0x931D540E: ICON, HELP: refs}


def _attr(data, path):
    import battle_gear12 as g
    source = data / path
    raw = (source if source.is_file() else g.DEP / path).read_bytes()
    return raw, g._table(g._read(raw))


def _unit(data):
    import battle_gear12 as g
    src, root = _attr(data, EBPS / ("tyranids_" + DONOR + ".rgd"))
    if ABILITY in root or g._string(_nested(root, 0x794AAAA1)[0x92B8C01E]).lower() != "races/tyranids/troops/" + DONOR:
        raise ValueError("Unexpected Carnifex rig or ability set")
    _, warrior = _attr(data, EBPS / "tyranids_warrior.rgd")
    aura = _nested(warrior, ABILITY)
    slots = _nested(aura, 0x35EF6EC4)
    if {g._string(v) for k, v in slots.items() if k != g.TYPE and g._string(v)} != {
            r"abilities\tyranids_bioplasma.lua", r"abilities\tyranids_synapse_aura.lua",
            r"abilities\tyranids_synapse_aura_showoff.lua"}:
        raise ValueError("Unexpected Synapse source")
    aura = _patch(aura, {0x35EF6EC4: {0x38817152: ""}})
    root[ABILITY] = 100, g._pack(aura)
    root = _patch(root, {
        0x794AAAA1: {0x92B8C01E: "Races/tyranids/Troops/" + UNIT,
                     0x1C1F3205: 1.8, 0x3551F036: 1.8, 0xA8DA5AF3: 1.8},
        0xA279183E: {HINT: 5, 0xCD51558C: "", INFO: _info(_nested(root, 0xA279183E, INFO))},
        COST_EXT: {TIME: {0x0338164A: SECONDS, PRICE: {0xE330DA1C: COST}}},
        0x90255BA9: {0xF0A351FD: LIFE},
        0x4B94C56B: {0xFF8E60C4: SPEED},
        # Native single-player gate, with no transfer of the player's brood budget.
        0x105C0436: {0xE3352D9E: True, 0x865274F1: False, 0x850503E5: False},
    })
    return src, dict(sorted(root.items()))


def _squad(data):
    import battle_gear12 as g
    import gfx
    req = 0x0D7E048C, g.REQUIREMENTS
    src, root = _attr(data, SBPS / ("tyranids_squad_" + DONOR + ".rgd"))
    _, relic = _attr(data, SBPS / "tyranids_squad_trygon.rgd")
    _, gaunt = _attr(data, SBPS / "tyranids_squad_gaunt_won.rgd")
    prince = g._table(g._read(gfx.a.read("attrib/sbps/races/chaos/chaos_squad_daemon_prince_advance_sp.rgd")))
    rules = _nested(root, *req)
    high = _nested(relic, *req)
    game = _nested(prince, *req, REQ[2])
    research = _nested(gaunt, *req, REQ[1])
    if (g._name(game) != "required_human_player_metamap_game" or game[0x93D89AF4][1][0] != 1
            or g._name(research) != "required_research"
            or g._name(_nested(high, REQ[1])) != "required_squad_cap"
            or g._string(_nested(high, REQ[0])[0x6A93C8E9]) != r"addons\tyranids_hq_addon_2.lua"):
        raise ValueError("Unexpected Soulstorm recruitment schema")

    def prerequisite(name, hidden=False, inverse=False):
        row = _patch(research, {0x3580CCC4: "research\\" + name + ".lua",
                                0x97956297: hidden, 0x1FE65FA9: hidden, 0x064F6A16: inverse})
        return 100, g._pack(row)

    # Keep the existing required Carnifex Hive display check in slot 10.
    # A separate gate enforces unlock even when a client ignores UI filters.
    items = (high[REQ[0]], high[REQ[1]], (100, g._pack(game)),
             prerequisite(TECH[0], hidden=True), prerequisite(TECH[0]),
             prerequisite(TECH[2], inverse=True))
    for k, entry in zip(REQ, items, strict=True):
        if (len(rules[k][1]) - len(entry[1])) % 4:
            raise ValueError("Incompatible Soulstorm requirement alignment")
        rules[k] = entry
    group = _nested(root, req[0])
    group[req[1]] = 100, g._pack(rules)
    root[req[0]] = 100, g._pack(group)
    root = _patch(root, {
        0x0F0E2BE3: {0x0688D643: SUPPORT},
        0xBC66A3B7: {INFO: _info(_nested(root, 0xBC66A3B7, INFO))},
        0xE5E5A333: {0x885F1978: {0x5ABB4D2B: "ebps\\races\\tyranids\\troops\\" + UNIT + ".lua"}},
    })
    return src, root


def _hive(data):
    import battle_gear12 as g
    src, root = _attr(data, HIVE)
    entry = "sbps\\races\\tyranids\\" + GROUP + ".lua"
    squads = _nested(root, SPAWN, TABLE)
    if g._string(squads[FIFTH]) not in ("", entry):
        raise ValueError("The fifth Carnifex Hive recruitment slot is occupied")
    for slot, path in squads.items():
        if slot in (FIFTH, g.TYPE) or not g._string(path):
            continue
        rel = g._string(path).replace("\\", "/").removesuffix(".lua")
        _, sbp = _attr(data, "attrib/" + rel + ".rgd")
        unit = g._string(_nested(sbp, 0xE5E5A333, 0x885F1978)[0x5ABB4D2B])
        _, ebp = _attr(data, "attrib/" + unit.replace("\\", "/").removesuffix(".lua") + ".rgd")
        if _nested(ebp, 0xA279183E)[HINT][1] == struct.pack("<f", 5):
            raise ValueError("Tervigon UI conflicts with " + unit)
    for k, item in _nested(root, 0x18E0BF57, 0x0375502D).items():
        if k != g.TYPE and g._string(item):
            rel = g._string(item).replace("\\", "/").removesuffix(".lua")
            _, tech = _attr(data, "attrib/" + rel + ".rgd")
            if tech[HINT][1] == struct.pack("<f", 5):
                raise ValueError("Tervigon UI conflicts with " + rel)
    return src, _patch(root, {SPAWN: {TABLE: {FIFTH: entry}}})


def _markers(data):
    import adapt19
    import battle_gear12 as g
    raw, root, slots = adapt19._campaign_root(data)
    if list(g._modifier_rows(slots)):
        raise ValueError("A brood marker must not modify the army")
    root[g.MODIFIERS] = 100, g._pack(slots)
    return {Path("attrib/research") / (name + ".rgd"):
            (raw, _patch(root, {INFO: _info(_nested(root, INFO), i + 6, (2, 4))}))
            for i, name in enumerate(TECH)}


# The custom shader uses a vertical atlas. Each sweep follows the longitudinal
# colour gradient and samples both sides of the narrow transverse ribs.
SAC = (83, 37, 422, 118, 47)
EGG = (78, 162, 421, 228, 39)
CABLE = (55, 267, 450, 301, 28)
HORN = (54, 343, 461, 383, 20)
SHELL = (60, 419, 454, 489, 29)
JOINT = "k5_gestation"


def _pigment():
    import numpy as np
    z, x = np.indices((512, 512), dtype=float)
    u, v = x / 512, z / 512
    ripple = np.sin(u * 64 + np.sin(v * 38) * 2.1) + .42 * np.sin(v * 122 + u * 75)
    capillary = abs(np.sin(u * 31 + np.sin(v * 46 + u * 19) * 1.8 + ripple * .35))
    grain = np.random.default_rng(1909).normal(0, 3.8, z.shape)
    colour = np.zeros((512, 512, 3))
    for lo, hi, shade, mid, light in (
        (0, 138, (61, 8, 24), (178, 52, 48), (247, 151, 110)),
        (138, 248, (112, 22, 38), (219, 118, 77), (255, 195, 125)),
        (248, 320, (36, 5, 14), (151, 15, 23), (230, 72, 39)),
        (320, 400, (67, 25, 30), (189, 142, 106), (255, 243, 208)),
        (400, 512, (12, 7, 13), (51, 22, 31), (164, 54, 44)),
    ):
        t = np.clip((z - lo) / (hi - lo), 0, 1)
        coverage = (z >= lo) & (z < hi)
        phase = .5 - .5 * np.cos(2 * np.pi * t)
        if lo == 320:
            phase = np.clip(t + .22, 0, 1)
        rgb = np.array(shade) + phase[..., None] * (np.array(mid) - shade)
        # A wider edge on the dorsal shell keeps the chevrons legible when
        # the RTS camera selects the 128 or 64 pixel mip.
        width = .20 if lo == 400 else .16
        stripe = (.9 + .1 * ripple) * np.exp(-((t - .62 - .015 * ripple) / width)**2)
        rgb += stripe[..., None] * (np.array(light) - mid)
        if lo < 320:
            rgb *= (1 - .46 * np.exp(-80 * capillary**2))[..., None]
        else:
            rgb *= (1 + .1 * np.sin(150 * u + 2.5 * np.sin(34 * v)))[..., None]
        colour[coverage] = rgb[coverage]
    import colossi192
    zones=np.searchsorted([138,248,320,400],z,side="right")
    # Subsurface veins branch around the individual incubator chambers.
    fork = np.sin(27*u+3.1*np.sin(19*v+8*u)+.62*ripple)
    net = np.exp(-46*fork**2) + .61*np.exp(-73*(fork-.46*np.sin(57*v+13*u))**2)
    colour -= np.where(zones<=1,net,0)[...,None]*[46.,58.,39.]
    return colossi192.enamel(colour + (grain + 7*ripple)[...,None],zones,u,v,4,3,2)


def _material(template):
    import chitin18
    from world3d import chunk, header, pack, walk
    source = chitin18.TEMPLATE[:-4].encode("ascii")
    if len(SKIN) != len(source) or template.count(source) != 4:
        raise ValueError("Unexpected local material bindings")
    attr, = [b for k, _, _, b, _ in walk(template) if k == "DATAATTR"]
    shader, = [b for k, _, _, b, _ in walk(template) if k == "FOLDSHDR"]
    if struct.unpack("<4I", attr) != (10, 512, 512, 10):
        raise ValueError("Expected a complete 512 BC2 pyramid")
    rgb = _pigment()
    mips = []
    for i in range(10):
        mips.append(chitin18._bc2(rgb))
        if i < 9:
            half = len(rgb) // 2
            rgb = rgb.reshape(half, 2, half, 2, 3).mean((1, 3))
    atlas = chunk("FOLDIMAG", 1, chunk("DATAATTR", 2, attr) + chunk("DATADATA", 2, b"".join(mips)))
    texture = chunk("FOLDTXTR", 1, chunk("DATAHEAD", 1, pack("2I", 6, 1)) + atlas, SKIN)
    shader = chunk("FOLDSHDR", 1, shader.replace(source, SKIN.encode("ascii")), SKIN)
    return header + chunk("FOLDSHRF", 1, texture + shader, SKIN)


def _track(raw, clip, model, rotation):
    """Append one local translation track. No existing weapon or root keys change."""
    import numpy as np
    from world3d import string, integer
    import remesh15 as whm
    frames, duration, count = struct.unpack_from("<IfI", raw)
    if count != len(model.bones) or frames < 2 or duration <= 0:
        raise ValueError("Unexpected motion header")
    pos = 12
    for bone in model.bones:
        key, pos = whm._text(raw, pos)
        if key.lower() != bone.name.lower():
            raise ValueError("Unexpected Carnifex motion binding")
        for width in (16, 20):
            pos += 4 + width * whm._u32(raw, pos)
        pos += 1
    if whm._u32(raw, pos) != len(model.meshes):
        raise ValueError("Expected original visibility layers")
    track = string(JOINT)
    if clip.startswith(("idle_all_", "melee_attack_", "move_all_", "capture_all_", "die_normal_")):
        # A soft, double contraction at rest and a slower lateral lag behind
        # each stride. Both velocity and displacement are zero at loop joins.
        n = min(frames, max(17, int(duration * 12) + 1))
        t = np.linspace(0, 1, n)
        pulse = np.sin(np.pi * t)**2
        if clip.startswith("idle_all_"):
            phases = 3 + int(clip[-1]) % 2
            load = np.sin(np.pi * phases * t)**2
            xyz = np.c_[.041 * load * np.cos(2 * np.pi * t), -.113 * load, .051 * load**2]
        elif clip.startswith("move_all_"):
            wave = 2 * np.pi * t
            xyz = np.c_[.145 * np.sin(wave) * pulse, -.082 * np.sin(wave)**2, -.08 * pulse]
        elif clip.startswith("die_normal_"):
            xyz = np.c_[.045 * pulse, .285 * t**2 * (3 - 2*t), .025 * pulse]
        else:
            xyz = np.c_[.039 * pulse, .105 * pulse, -.115 * pulse]
        track += integer(n) + np.c_[t, xyz @ rotation].astype("<f4").tobytes() + integer(0) + b"\x01"
    else:
        track += bytes(9)
    return raw[:8] + integer(count + 1) + raw[12:pos] + track + raw[pos:]


def _rig(model):
    import pose15
    from world3d import chunk, header, integer, pack, parts, string
    if len(model.bones) != 113 or model.bones[13].name != "carnifexspine2":
        raise ValueError("Expected original Screamer-Killer skeleton")
    rotation = pose15.world_matrices(model.bones)[13, :3, :3]
    thorax, = [mesh for mesh in model.meshes if mesh.name == "model_body"]
    if thorax.palette != (("carnifexspine2", 13),):
        raise ValueError("The belly requires a single thorax anchor")

    def attach(payload):
        fields = []
        for key, name, ver, body, _ in parts(payload):
            if key == "FOLDMSLC" and name == b"model_body\x00":
                body = attach(body)
            elif key == "DATADATA" and body.startswith(thorax._prefix):
                p = len(thorax._prefix)
                body = body[:13] + integer(2) + body[17:p] + string(JOINT) + integer(113) + body[p:]
            fields.append(chunk(key, ver, body, name))
        return b"".join(fields)

    top = []
    icon_count = 0
    for key, name, ver, payload, _ in parts(model._source, len(header)):
        if key == "FOLDRSGM":
            records = []
            shaders = 0
            for kind, label, version, raw, _ in parts(payload):
                if kind == "DATASKEL":
                    raw = integer(len(model.bones) + 1) + raw[4:]
                    raw += string(JOINT) + pack("i7f", 13, 0, 0, 0, 0, 0, 0, 1)
                elif kind == "DATAMARK":
                    # Preserve all weapon and footprint sockets. The old
                    # root-space icon was inside the new breastplate. The
                    # dorsal vents rise to 8.26 in the tallest idle pose.
                    tag = string("marker_icon") + integer(0)
                    offset = raw.index(tag) + len(tag)
                    if (raw.count(tag) != 1 or offset + 48 != len(raw)
                            or abs(struct.unpack_from("<f", raw, offset + 40)[0] - 3.65063) > .0001):
                        raise ValueError("Unexpected Carnifex icon marker")
                    raw = raw[:offset+36] + pack("3f", 0., 8.55, 0.)
                    icon_count += 1
                elif kind == "FOLDMSGR":
                    raw = attach(raw)
                elif kind == "FOLDANIM":
                    clip = label.rstrip(b"\0").decode("ascii")
                    raw = b"".join(chunk(k, v, _track(b, clip, model, rotation)
                                         if k == "DATADATA" else b, n)
                                   for k, n, v, b, _ in parts(raw))
                records.append(chunk(kind, version, raw, label))
                if kind == "DATASSHR":
                    shaders += 1
                    if shaders == 2:
                        records.append(chunk("DATASSHR", 2, string(SKIN), SKIN))
                        records.append(chunk("DATASSHR", 2, string(HATCHLING), HATCHLING))
            if shaders != 2:
                raise ValueError("Unexpected Screamer-Killer shader table")
            payload = b"".join(records)
        top.append(chunk(key, ver, payload, name))
    if icon_count != 1:
        raise ValueError("Missing or repeated Tervigon icon marker")
    return header + b"".join(top)


def _append(tissue, soft=False):
    import numpy as np
    import remesh15 as whm
    mesh = tissue.m
    faces = mesh.faces.copy()
    start = len(mesh.positions)
    tissue.commit()
    extra = mesh.faces[len(faces):]
    mesh.materials[0].faces = faces
    mesh.materials.append(whm.Material(SKIN, extra))
    if soft:
        if mesh.palette != (("carnifexspine2", 13), (JOINT, 113)):
            raise ValueError("Gestation joint is not attached")
        # The upper tissue is sewn to the shell. Lower lobes carry progressively
        # more of the extra joint so the top seam never floats when it pulses.
        y = mesh.positions[start:, 1]
        amount = np.clip((2.83 - y) / 1.74, 0, 1)
        weight = amount * amount * (3 - 2 * amount)
        live = np.flatnonzero(weight > .001)
        mesh.indices[live + start, 1] = 113
        mesh.weights[live + start, 1] = weight[live]
        mesh.weights[live + start, 0] = 1 - weight[live]


def _abdomen(model):
    import numpy as np
    from living15 import Tissue
    from chitin18 import islands
    belly = Tissue(model, "model_body")
    mesh = belly.m
    # The donor has six open dorsal vents. Lift the actual vent rims so the
    # mouths, cutouts, etched UVs and undersides remain intact in side view.
    parts = [ids for ids in islands(mesh) if mesh.positions[ids, 1].min() >= 4.35
             and mesh.positions[ids, 1].max() >= 5.2]
    shafts = [ids for ids in parts if len(ids) >= 80]
    rims = [ids for ids in parts if len(ids) < 80]
    if len(shafts) != 6 or len(rims) != 6:
        raise ValueError("Unrecognised dorsal crown")
    for shaft in shafts:
        # UV seams split each vent into a shaft and a separate lip. Use one
        # affine map for both so the seam cannot detach under animation.
        center = mesh.positions[shaft].mean(0)
        rim = min(rims, key=lambda ids: np.linalg.norm(mesh.positions[ids].mean(0) - center))
        rims.remove(rim)
        ids = np.r_[shaft, rim]
        p = mesh.positions[ids].copy()
        reach = .65 + .49 * np.exp(-((p[:, 2].mean() + .04) / .59)**2)
        gradients = np.array([.11 * np.sign(center[0] - .13), reach, -.26]) / np.ptp(p[:, 1])
        # Widen the top of each tube around its tilted axis. All duplicated
        # seam positions share the same deformation gradient.
        axial = p[:, 1:2] - p[:, 1].mean()
        slope = (axial * (p - p.mean(0))).sum(0) / (axial * axial).sum()
        outward = p - p.mean(0) - axial * slope
        flare = (p[:, 1:2] - p[:, 1].min()) / np.ptp(p[:, 1])
        mesh.positions[ids] = p + (p[:, 1:2] - p[:, 1].min()) * gradients + .44 * flare**2 * outward
        affine = np.eye(3)
        affine[:, 1] += gradients
        radial = np.eye(3)
        radial[:, 1] -= slope
        transform = affine + .44 * flare[:, :, None]**2 * radial
        transform[:, :, 1] += .88 * flare * outward / np.ptp(p[:, 1])
        norms = np.einsum("ni,nij->nj", mesh.normals[ids], np.linalg.inv(transform))
        mesh.normals[ids] = norms / np.linalg.norm(norms, axis=1, keepdims=True)

    def q(x, y, z):
        return (.115 + x - .126 * z, y, z)

    def sweep(a, b, c, radii, chart, aspect=.9, n=10, guide=(0, 0, 1)):
        belly.sweep([q(*v) for v in (a, b, c)], radii, chart, aspect, n,
                    "carnifexspine2", guide=guide, flutes=.039)

    # Suspended longitudinal chamber and the folded membrane at its opening.
    sweep((0, 2.56, -1.38), (0, 1.63, .4), (0, 1.69, 2.47),
          [.48, .82, 1.13, 1.36, 1.5, 1.58, 1.6, 1.58, 1.52, 1.4, 1.23, .95, .63],
          SAC, .75, 26, (0, 1, 0))
    sweep((0, 1.72, 1.95), (0, 1.56, 2.33), (0, 1.28, 2.54),
          [.23, .36, .44, .42, .39, .31, .23, .14], CABLE, .96, 14, (0, 1, 0))
    for side in (-1, 1):
        def g(x, y, z):
            return (side * x, y, z)
        # Twin rows of swollen ova, flanked by red sutures and rib guards.
        for j, (x, y, z, width) in enumerate(((1.04, 1.9, -.52, .34), (1.38, 1.83, .11, .38),
                                             (1.41, 1.83, .77, .39), (1.26, 1.83, 1.44, .36),
                                             (.89, 1.77, 1.99, .33), (.5, 1.73, 2.29, .28))):
            sweep(g(x - .12, y + .48, z - .12), g(x + .22, y, z), g(x - .09, y - .42, z + .11),
                  width * np.array([.59, .82, .96, 1, .95, .82, .55]), EGG, .85, 12)
            sweep(g(x - .08, y - .04, z - .08), g(x + .1, y - .31, z), g(x - .29, y - .78, z),
                  width * np.array([.55, .81, .86, .8, .68, .47]), SAC)
            if j < 5:
                sweep(g(x * .75, 3.02, z - .45), g(x + .73, 2.15, z - .45),
                      g(x + .04, 1.21, z - .18), [.145, .19, .2, .19, .15, .12, .09, .06], SHELL, .86)
                sweep(g(x * .81, 2.84, z - .32), g(x + .82, 2.1, z - .34),
                      g(x + .05, 1.02, z - .19), [.06, .084, .072, .07, .065, .054, .041], CABLE)
        # Lower crescent protecting the emerging offspring.
        sweep(g(1.13, 2.41, 1.52), g(1.56, 1.38, 2.11), g(.86, 1.05, 2.52),
              [.19, .28, .34, .31, .26, .23, .18, .13, .075], SHELL, .86, 13)
        # A visible series of interlocking chevrons runs down the broad
        # forehead. The tips curve around the paired rows of dorsal nodules.
        for j, (z, y, width) in enumerate(((.86, 5.29, 1.31), (1.19, 5.22, 1.34),
                                           (1.56, 5.04, 1.22), (1.91, 4.81, .94))):
            sweep(g(.01, y-.08, z+.19), g(width*.59, y+.28, z-.12),
                  g(width, y-.65, z-.34), [.086, .124, .148, .155, .152, .124, .103, .061],
                  SHELL, 1.48, 10)
            sweep(g(.07, y-.01, z+.22), g(width*.57, y+.21, z+.02),
                  g(width*.96, y-.57, z-.2), [.035, .043, .048, .052, .043, .036, .031],
                  CABLE, .82, 8)
        for j in range(4):
            z = .8 + .35 * j
            sweep(g(.54, 4.42 - .14*j, z), g(.68, 5.1 - .2*j, z),
                  g(.48, 5.64 - .23*j, z - .31), [.14, .2, .23, .21, .15, .084], SHELL)
            sweep(g(.52, 4.96 - .19*j, z + .09), g(.63, 5.09 - .21*j, z + .12),
                  g(.53, 5.29 - .22*j, z + .02), [.056, .085, .092, .074], EGG, .98, 8)
    import colossi192
    colossi192.carina(belly,shafts,CABLE,HORN,SHELL)
    _append(belly, True)


def _head(model):
    from living15 import Tissue
    head = Tissue(model, "model_head")
    for side in (-1, 1):
        def pt(x, y, z):
            return (-.29 + x * side, y, z)
        for j in range(3):
            z = 2.34 + j * .21
            head.sweep([pt(.26, 3.16, z), pt(.65, 3.34, z - .06), pt(.34, 3.69 - j*.085, z - .16)],
                       [.10, .135, .12, .096, .075, .052], SHELL, .95, 10, "carnifexneckhead")
        head.sweep([pt(.27, 2.83, 2.64), pt(.67, 2.56, 3.23), pt(.31, 2.26, 3.46)],
                   [.081, .112, .124, .11, .094, .073, .046, .021], HORN, .93, 10, "carnifexjaw")
    _append(head)


def _hatchling(model, gaunt):
    """Seat the visible head and forelimbs of a local unarmed gaunt inside the sac."""
    import numpy as np
    import remesh15 as whm
    body, = [mesh for mesh in model.meshes if mesh.name == "model_body"]
    faces = []
    for label in ("head", "arms"):
        part, = [mesh for mesh in gaunt.meshes if mesh.name == label]
        if [m.name for m in part.materials] != [HATCHLING]:
            raise ValueError("Unexpected local gaunt skin")
        # The two simvis files differ in scale. Set the emerging head to the
        # size of an infantry head and let the soft joint carry the forelimbs.
        folded = label == "arms"
        scale = np.array([1.37, .98 if folded else 1.13, 1.29])
        offset = [-.192, .792, 1.374] if folded else [-.192, .262, 1.514]
        xyz = part.positions * scale + np.array(offset)
        norm = part.normals / scale
        norm /= np.maximum(1e-6, np.linalg.norm(norm, axis=1, keepdims=True))
        idx = np.tile([13, 113, 255, 255], (len(xyz), 1))
        weight = np.tile([.17, .83, 0., 0.], (len(xyz), 1))
        faces.append(part.faces + len(body.positions))
        for field, a in zip(("positions", "normals", "uv", "indices", "weights"),
                            (xyz, norm, part.uv, idx, weight), strict=True):
            old = getattr(body, field)
            setattr(body, field, np.vstack((old, a)).astype(old.dtype))
    body.materials.append(whm.Material(HATCHLING, np.vstack(faces).astype("<u2")))


def _model(source, gaunt):
    import remesh15 as whm
    model = whm.read(source)
    extended = whm.read(_rig(model))
    _abdomen(extended)
    _head(extended)
    _hatchling(extended, whm.read(gaunt))
    blob = whm.write(extended)
    if whm.write(whm.read(blob)) != blob:
        raise ValueError("Tervigon mesh does not survive reserialization")
    return blob


def _surface(raw):
    """Sample the opaque local BC2 diffuse colour for an orthographic unit portrait."""
    import numpy as np
    from world3d import walk
    attr, pixels = [v for k, _, _, v, _ in walk(raw) if k in ("DATAATTR", "DATADATA")]
    if struct.unpack("<4I", attr) != (10, 512, 512, 10):
        raise ValueError("Unexpected Carnifex material format")
    block = np.frombuffer(pixels, "<u4", count=512*512//4).reshape(-1, 4)

    def endpoint(q):
        return np.c_[(q >> 11) & 31, (q >> 5) & 63, q & 31] * np.array([255/31, 255/63, 255/31])

    a, b = endpoint(block[:, 2]), endpoint(block[:, 2] >> 16)
    ramp = np.stack([a, b, (2*a + b) / 3, (a + 2*b) / 3], 1)
    indices = (block[:, 3:4] >> (2*np.arange(16))) & 3
    colour = ramp[np.arange(len(ramp))[:, None], indices]
    return colour.reshape(128, 128, 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(512, 512, 3)


def _portrait(model, textures, n=256, target=(-.14, 2.71, 1.65), span=5.1,
              yaw=-.65, angle=.13, clip="idle_all_1", t=.27, layers=("vis_stfr", "vis_stbk")):
    """Local geometry only. Keep the model's projected colours in both HUD states."""
    import numpy as np
    import pose15
    visible = pose15.visible(model, clip, t, layers=layers)
    camera = np.array([np.sin(yaw) * np.cos(angle), np.sin(angle), np.cos(yaw) * np.cos(angle)])
    right = np.array([np.cos(yaw), 0, -np.sin(yaw)])
    up = np.cross(camera, right)
    axes = np.stack((right, up, camera), axis=1)
    depth = np.full((n, n), -np.inf)
    rgb = np.zeros((n, n, 3))
    for mesh in pose15.pose(model, clip, t).meshes:
        if mesh.name not in visible:
            continue
        screen = (mesh.positions - target) @ axes
        screen[:, :2] = n*(screen[:, :2] / span + .5)
        normals = mesh.normals @ axes
        for mat in mesh.materials:
            tex = textures[mat.name]
            pts = screen[mat.faces]
            low = np.maximum(0, np.floor(pts[:, :, :2].min(1)).astype(int))
            high = np.minimum(n-1, np.ceil(pts[:, :, :2].max(1)).astype(int))
            aa, bb, cc = pts.transpose(1, 0, 2)
            den = np.cross(bb - aa, cc - aa)[:, 2]
            for f in np.flatnonzero((den > 1e-5) & (low <= high).all(1)):
                x0, y0 = low[f]
                x1, y1 = high[f] + 1
                y, x = np.ogrid[y0:y1, x0:x1]
                a, b, c = pts[f]
                dx, dy = x + .5 - a[0], y + .5 - a[1]
                wb = (dx * (c[1] - a[1]) - dy * (c[0] - a[0])) / den[f]
                wc = (dy * (b[0] - a[0]) - dx * (b[1] - a[1])) / den[f]
                wa = 1 - wb - wc
                zz = wa * a[2] + wb * b[2] + wc * c[2]
                z = depth[y0:y1, x0:x1]
                take = (wa >= 0) & (wb >= 0) & (wc >= 0) & (zz > z)
                if not take.any():
                    continue
                z[take] = zz[take]
                weights = np.c_[wa[take], wb[take], wc[take]]
                uv = (weights @ mesh.uv[mat.faces[f]] * 512).astype(int) % 512
                diffuse = tex[uv[:, 1], uv[:, 0]]
                normal = weights @ normals[mat.faces[f]]
                normal /= np.maximum(1e-6, np.linalg.norm(normal, axis=1, keepdims=True))
                light = (.48 + .86 * np.maximum(0, normal @ [-.54, .58, .61]))[:, None]
                rim = np.maximum(0, normal @ [.79, .37, -.32])[:, None]**2 * [195, 86, 39]
                sheen = np.maximum(0, normal @ [-.32, .33, .886])[:, None]**10 * [72, 61, 58]
                rgb[y0:y1, x0:x1][take] = light * diffuse + rim + sheen
    return rgb, np.isfinite(depth)


def _icons(model, skin, shell, brood):
    n = 256
    colours = {SKIN: _surface(skin), SKIN.rsplit("/", 1)[0] + "/carnifex": _surface(shell),
               HATCHLING: _surface(brood)}
    pixels, alive = _portrait(model, colours, n)
    if not .25 < alive.mean() < .99:
        raise ValueError("Tervigon is outside the portrait frame")
    return framed(pixels, alive)


def framed(pixels, alive):
    """Package one 256px RGB render as a matched pair of 128px HUD TGAs."""
    import numpy as np
    n = 256
    if pixels.shape != (n, n, 3) or alive.shape != (n, n):
        raise ValueError("Expected 256px portrait and visibility mask")
    # Frame the actual head and brood organ. Both command states use precisely
    # the same crop and alpha silhouette, including the bevel and corner radii.
    y, x = np.indices((n, n), dtype=float) / n * 2 - 1
    light = np.clip(.98 - .77 * (x*x + y*y) - .21*x + .18*y, 0, 1)
    bg = np.array([53, 24, 21]) + light[..., None] * [177, 142, 78]
    pixels = np.where(alive[..., None], pixels, bg)
    depth = np.hypot(np.maximum(abs(y) - .82, 0), np.maximum(abs(x) - .82, 0))
    mask = depth <= .17
    for r, col in ((.09, (48, 25, 16)), (.11, (230, 202, 145)), (.128, (134, 101, 75)),
                   (.151, (238, 216, 165)), (.164, (66, 47, 33))):
        pixels[depth > r] = col
    dark = pixels * [.62, .21, .19] + [15, 3, 1]
    header = struct.pack("<BBB5xHHHHBB", 0, 0, 2, 0, 0, 128, 128, 32, 8)

    def encode(rgb):
        rgba = np.dstack((rgb[:, :, ::-1], 255 * mask))
        antialiased = np.clip(rgba, 0, 255).reshape(128, 2, 128, 2, 4).mean((1, 3))
        return header + np.rint(antialiased).astype("u1").tobytes()
    return encode(pixels), encode(dark)


def build(data):
    """Generate the private staging overlay. Do not write into either dependency."""
    import battle_gear12 as g
    import chitin18
    import remesh15 as whm
    from troops15 import ART
    data = Path(data).resolve()
    if data in (ART.resolve(), g.DEP.resolve()) or not (data / MODELS / (DONOR + ".whm")).is_file():
        raise ValueError("Expected the remeshed Kaurava staging tree after troops15")
    attrs = {HIVE: _hive(data), EBP: _unit(data), SBP: _squad(data), **_markers(data)}
    skin = _material((data / chitin18.TEMPLATE).read_bytes())
    mesh = _model((data / MODELS / (DONOR + ".whm")).read_bytes(),
                  (data / MODELS / "rangedgaunt.whm").read_bytes())
    motion = (ART / MODELS / (DONOR + ".whe")).read_bytes()
    simvis = (ART / MODELS / (DONOR + ".lua")).read_bytes()
    if simvis.count(b"0.65") != 2 or b"vis_stst" not in motion or b"move_all_1" not in motion:
        raise ValueError("Unexpected local Carnifex controller")
    shell = (ART / MODELS.parent / "texture_share/carnifex.rsh").read_bytes()
    portrait = _icons(whm.read(mesh), skin, shell, (ART / (HATCHLING + ".rsh")).read_bytes())
    assets = {
        MODELS / (UNIT + ".whm"): mesh,
        MODELS / (UNIT + ".whe"): motion,
        MODELS / (UNIT + ".lua"): simvis.replace(b"0.65", b"0.78"),
        Path(SKIN + ".rsh"): skin,
        **dict(zip(ICONS, portrait, strict=True))
    }
    for path, raw in assets.items():
        (data / path).parent.mkdir(parents=True, exist_ok=True)
        (data / path).write_bytes(raw)
    for path, (raw, fields) in attrs.items():
        g._write(data / path, raw, g._pack(fields))
    return tuple(attrs) + tuple(assets)
