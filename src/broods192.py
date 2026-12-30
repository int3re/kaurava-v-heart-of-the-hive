"""Moloch's mobile broods. Geometry is in the WHMs' original bind spaces.

Each scute is a closed two-sided shell, on a moving body segment of the
host. Mounting a scute on an existing mesh also preserves the visibility
tracks for the three interchangeable Warrior crests. All ten models use one
new 512px atlas. No replacement guns, skeletons or combat attributes.
"""
from pathlib import Path
import math
import struct
import numpy as np

import crown191
import chitin18
import pose15
import remesh15 as whm
from world3d import chunk, parts, header, pack, string, walk


TROOPS = Path("art/ebps/races/tyranids/troops")
GAUNTS = ("hormagaunt", "rangedgaunt", "spinegaunt")
PACKED = (*GAUNTS, "genestealer")
VERTEX = ("positions", "normals", "uv", "indices", "weights")
HEAVIES = ("carnifex", "carnifex_khazi", "carnifex_skiller", "oldoneeye")
NAMES = (*GAUNTS, "genestealer", "warrior", *HEAVIES, "trygon")
MAT = chitin18.SHARE + "k5_elytron"
RSH = MAT + ".rsh"
# Include every weapon and crest, even mutually exclusive display states.
BUDGET = dict(zip(NAMES, (350, 425, 480, 315, 1080, 3400, 3400, 3400, 3400, 3950)))
ZONES = {"chitin": (.018, .607), "sinew": (.647, .815), "tusk": (.852, .986)}


def pigment():
    """Graphite shell, crimson elastic ribs and horn tips on one UV sheet."""
    y, u = (np.indices((512, 512), dtype=float) + .5) / 512
    def band(x, width):
        return np.exp(-np.square(x / width))
    def uv(zone):
        lo, hi = ZONES[zone]
        return 2 * (y - lo) / (hi - lo) - 1
    v = uv("chitin")
    # Fibres fan out from the central ridge, bending around the terminal notch.
    s = v*(1.17-.34*u) + .018*np.sin(10*v-6*u) + .005*np.sin(40*v+3*u)
    dust = np.sin(412*u+54*v)*np.sin(235*s-52*u)
    stria = np.sin(183*s+7*np.sin(24*s+4*u))+np.sin(89*s+3*u)
    notch = .019*stria*(.15+.85*band(u-.9,.2))
    age = u-.11*abs(v)+.048*np.cos(8*v)+notch
    lamella = 3*np.sin(33*age+4*s)-10*band(np.sin(11*age+2*s),.16)
    slate = (15+34*u+lamella+4*dust+stria*(4+6*u)
             +22*band(s,.08)+26*band(age-.86,.085)+42*band(u-.956+notch,.046))
    slate *= .88+.16*np.cos(5*s)
    edge = band(u-.922,.121)
    rgb = np.stack((slate+20*edge, slate*.985+1, slate*1.03+3-6*edge), axis=2)
    v = uv("sinew")
    flow = 40*u + 3*np.cos(5*v-3*u)+.56*dust
    pores = band(np.sin(flow),.35)
    tissue = (76+53*band(v,.8)+47*pores+12*dust+12*np.cos(24*v))
    rgb[y>=.63] = np.stack((tissue, tissue*.235-8, tissue*.228+5),axis=2)[y>=.63]
    v = uv("tusk")
    streak = 13*np.sin(102*v+4*u) + 10*np.sin(49*v+8*u)
    tips = 34 + 181*(.5+.5*np.tanh(9*u-6.1)) + streak + 5*dust
    rgb[y>=.834] = np.stack((tips+21, tips*(.56+.4*u), tips*(.41+.38*u)),axis=2)[y>=.834]
    return np.clip(rgb, 6, 245)


def material(template):
    # Only the K5 shader layout is shared, all ten mip levels are generated.
    old, key = chitin18.MAT.encode(), MAT.encode()
    settings, = [v for k, _, _, v, _ in walk(template) if k == "FOLDSHDR"]
    attr, = [v for k, _, _, v, _ in walk(template) if k == "DATAATTR"]
    if len(old) != len(key) or settings.count(old) != 1 or struct.unpack("<4I",attr) != (10,512,512,10):
        raise ValueError("Unexpected shell shader")
    image = pigment()
    levels = []
    for j in range(10):
        levels.append(chitin18._bc2(image))
        if j != 9:
            n = len(image)//2
            image = image.reshape(n,2,n,2,3).mean(axis=(1,3))
    mip = chunk("FOLDIMAG", 1, chunk("DATAATTR", 2, attr) +
                chunk("DATADATA", 2, b"".join(levels)))
    texture = chunk("FOLDTXTR", 1, chunk("DATAHEAD", 1, pack("2I",6,1)) + mip, MAT)
    shader = chunk("FOLDSHDR", 1, settings.replace(old,key), MAT)
    return header + chunk("FOLDSHRF", 1, texture + shader, MAT)


def _register(blob):
    if MAT.encode() in blob:
        raise ValueError("Brood plates already attached")
    output = []
    for tag, name, ver, body, _ in parts(blob, len(header)):
        if tag == "FOLDRSGM":
            rows = list(parts(body))
            end = max(i for i, row in enumerate(rows) if row[0] == "DATASSHR")
            rows.insert(end+1, ("DATASSHR", MAT, 2, string(MAT), None))
            body = b"".join(chunk(k, v, b, n) for k,n,v,b,_ in rows)
        output.append(chunk(tag, ver, body, name))
    return header + b"".join(output)


def plate(center, radius, length, fall, height, pitch=0, yaw=0, *,
          zone="chitin", hooks=.25, keel=.44, taper=0., resolution=(6,2)):
    """Fold a crested two-sided scute around the tangent of a real joint.

    The buried front edge flares to a swept lip with two lateral hooks.
    Positive pitch climbs toward the rear, negative follows a diving tail.
    """
    sp,cp = math.sin(pitch),math.cos(pitch)
    sy,cy = math.sin(yaw),math.cos(yaw)
    axis = np.array(((cy,0,sy), (sy*sp,cp,-sp*cy), (-sy*cp,sp,cy*cp)))
    def face(s,t,inside):
        a = abs(s)
        ridge = (1-a)**6
        scallop = .5-.5*math.cos(2*t*math.pi)
        wide = (.69+.31*t+.075*scallop)*(1-taper*t*t)
        x = radius*s*wide*(1-.09*inside)
        z = length*(.50-t + .11*a*(1-t) - hooks*t*a**3 - .13*t*ridge)
        arch = .55*math.sin(math.pi*t)+.71*t-.16
        y = height*(arch + keel*ridge*t) - fall*(.49*a+.51*a**3)*wide
        y -= inside*height*(.45+.70*(1-t)+.18*scallop)
        if zone == 'tusk':
            root = 1-.97*t**3
            x *= root
            y = y*root + height*1.4*t**3
            z = length*(.49-1.42*t+.07*a*(1-t))
        return center + np.array((x,y,z)) @ axis.T
    points, uv, faces = crown191._scale(face,*resolution)
    uv = np.asarray(uv)
    lo, hi = ZONES[zone]
    uv[:,1] = lo+(hi-lo)*uv[:,1]
    return points, uv, faces


def _gaunt(name):
    if name == "hormagaunt":
        # Fast runner, pointed paired occipital vanes swept back between
        # the raised claws. Leave jaw, tongue and adrenal sac entirely free.
        for z,y,width,pitch in ((1.124,1.655,.156,.52),(.947,1.699,.195,.16)):
            yield "head", "bip01 head", plate((-.006,y,z),width,.301,.115,.056,pitch,
                                              hooks=.23,keel=.58)
        for key,z,y,r,pitch in (("bip01 spine2",.698,1.422,.226,.03),
                                ("bip01 spine1",.472,1.355,.191,-.63)):
            yield "body",key,plate((-.007,y,z),r,.318,.118,.089,pitch,hooks=.23,keel=.69)
    else:
        # The Hive Guard uses the Spinegaunt rig, with higher dorsal keels.
        guard = name == "spinegaunt"
        for z,y,r,pitch in ((.93,1.34,.138,.58),(.753,1.395,.169,.13)):
            yield "head","p_s_head01",plate((-.003,y,z),r,.262,.111,.056,pitch,
                                           hooks=.17,keel=.57 if guard else .24)
        for key,z,y,r,pitch in (("p_s_spine03",.517,1.179,.227,.28),
                                ("p_s_spine02",.325,1.21,.172,-.36),
                                ("p_s_spine01",.169,1.094,.144,-.52)):
            yield "body",key,plate((-.004,y,z),r,.283,.116,.103 if guard else .077,pitch,
                                   hooks=.21,keel=.64 if guard else .18)


def _stealer():
    # Keep the characteristic round head. A low smooth cap over the skull,
    # ribbed rear musculature and a wider shoulder mantle over the four arms.
    yield "head","skull_bone",plate((-.071,2.118,.515),.215,.309,.139,.084,.085,
                                   hooks=-.08,keel=-.05,resolution=(6,3))
    yield "body","spine4",plate((-.009,1.946,.176),.384,.323,.119,.099,-.02,
                               hooks=.09,keel=.24)
    for i in range(2):
        yield "body","spine3",plate((.048+.025*i,1.842-.043*i,-.039-.15*i),.27-.024*i,
                                   .202,.127,.074,-.31,-.17,zone="sinew",
                                   hooks=.06,keel=.17,resolution=(4,2))


def _warrior():
    # vis_crest_3 turns on BOTH the second crest and the supplemental horns.
    # The third layer therefore gets only two side vanes, never a second
    # copy of the central ridge (which would flicker during motion).
    for i,(width,length) in enumerate(((.319,.422),(.265,.385)),1):
        for z,y,r,l,h in ((.909,2.622,.171,.29,.097),(.699,2.719,.237,.32,.115),
                          (.463,2.884,width,length,.122)):
            yield "crest"+str(i),"warrior_head",plate((-.062,y,z),r,1.12*l,.157,.89*h,.531,
                                                     hooks=.22,keel=.62)
    for side in (-1,1):
        yield "crest3","warrior_head",plate(
            (-.057+side*.299,2.789,.419),.151,.46,.101,.142,.40,-side*.571,
            hooks=.082,keel=.3,taper=.54,resolution=(6,3))
    for z,y,r,pitch in ((.465,2.537,.636,.24),(.22,2.562,.499,-.23),
                        (.009,2.406,.374,-.85)):
        yield "torso","warrior_spine 02",plate((-.043,y,z),r,.465,.215,.156,pitch,
                                              hooks=.165,keel=.36,resolution=(6,3))


def _collar(point, radius, length, tilt, side, band):
    """Annular collars knead the soft neck without capping the open vents."""
    v,uv,faces = [],[],[]
    n = 16
    lo,hi = ZONES[band]
    # The smooth return surface is recessed into the existing chimney.
    profile = ((.74,-.136,.16),(1.05,-.088,.32),(1.18,.013,.73),
               (1.13,.061,.92),(.96,.078,.97),(.70,.001,.12))
    for j,(r,h,u) in enumerate(profile):
        for i in range(n):
            angle = i*math.tau/n
            a,b = math.cos(angle),math.sin(angle)
            z = length*r*b
            y = h - tilt*z - .025*a*side + .014*math.cos(4*angle)
            x = radius*r*a + .28*h*side
            v.append(np.array((x,y,z))+point)
            uv.append((u,(lo+hi)*.5+(hi-lo)*.43*a))
            p,q = n*j+i,n*j+(i+1)%n
            prev = n*((j+1)%len(profile))
            faces.extend(((p,q,prev+i),(q,prev+(i+1)%n,prev+i)))
    return np.array(v),np.array(uv),np.array(faces)


def _carnifex(name):
    # All four beasts share the hunched combat rig. Old One Eye keeps its
    # asymmetric scarred head. The heads of the other variants have a brow.
    if name != "oldoneeye":
        for z,y,width,pitch in ((2.647,3.717,.345,.33),(2.32,3.796,.449,.047),
                                 (2.032,3.786,.46,-.12)):
            yield "model_head","carnifexneckhead",plate(
                (-.28+.09*(z-2.21),y,z),width,.519,.212,.142,pitch,.095,
                hooks=.25,keel=.56,resolution=(8,4))
    # Layered shield flares around the anterior chimneys.
    for j,(z,y,r,pitch) in enumerate(((1.981,4.683,.809,.848),(1.626,4.952,1.235,.34),
                                     (1.265,5.114,1.207,.25),(.922,5.255,.91,.233),
                                     (.546,5.376,.528,.065))):
        spine = {"carnifex_skiller":1.27,"oldoneeye":1.01,"carnifex_khazi":.82}.get(name,.41)
        yield "model_carapace","carnifexspine2",plate(
            (-.114+.148*(1.4-z),y,z),r,.592,.537 if j < 3 else .397,
            .224,pitch,-.13,hooks=.19,keel=spine,resolution=(12,5))
    # Each lip has its own pitch, following the unequal vent openings.
    for x,y,z,r,l,h in ((-.968,5.876,.748,.153,.291,.32),(1.275,5.684,.946,.165,.235,.42),
                       (-.431,5.515,-.219,.125,.186,-.4),(.936,5.392,-.044,.133,.216,-.39)):
        band = "sinew" if name in ("carnifex_skiller","carnifex_khazi") else "chitin"
        yield "model_body","carnifexspine2",_collar((x,y,z),r,l,h,math.copysign(1,x),band)


def _trygon():
    # The blade-like forehead extends forward over the hinged lower jaw.
    for z,y,r,pitch in ((7.826,10.228,.341,.57),(7.439,10.39,.437,.145),
                         (7.077,10.476,.511,.083),(6.75,10.503,.547,-.175)):
        yield "head","trygon_head",plate((.012,y,z),r,.676,.29,.187,pitch,
                                         hooks=.36,keel=.71,resolution=(10,4))
    for z,y,r,pitch in ((5.928,10.87,1.09,.446),(5.456,11.02,1.138,.061),
                         (4.943,10.925,.582,-.416),(4.431,10.59,.474,-.423),
                         (3.988,10.233,.455,-.851)):
        yield "body","trygon_spine 04",plate((-.004,y,z),r,.799,.601 if r>1 else .29,
                                            .255,pitch,hooks=.181,keel=.51,resolution=(12,5))
    # Narrowing conductive barbs follow individual segments along the coil.
    # The final spike at the ground remains untouched.
    for i,(y,z,pitch) in enumerate(((3.939,3.041,-.817),(3.245,2.273,-.591),(2.377,.983,-.448),
                                    (1.577,-.898,-.296),(1.069,-2.83,-.195),
                                    (.773,-4.55,-.094),(.672,-6.122,-.04)),2):
        f = 1.17-.093*i
        yield "tail",f"trygon_tail {i:02}",plate(
            (-.013,y,z),.361*f,.951*f,.326*f,.334*f,pitch,
            zone="tusk",hooks=.11,keel=.235,taper=.54,resolution=(6,4))


def sites(name):
    if name in GAUNTS:
        yield from _gaunt(name)
    elif name == "genestealer":
        yield from _stealer()
    elif name == "warrior":
        yield from _warrior()
    elif name in HEAVIES:
        yield from _carnifex(name)
    elif name == "trygon":
        yield from _trygon()
    else:
        raise ValueError(f"No anatomy for {name}")


def _check_visibility(model):
    """Compare the complete visibility records, including blend flags and key times."""
    seen = 0
    for clip, raw in pose15._clips(model):
        cursor = 12
        for _ in range(whm._u32(raw, 8)):
            _, cursor = whm._text(raw, cursor)
            for stride in (16, 20):  # timed translation and quaternion
                cursor += 4 + stride * whm._u32(raw, cursor)
            cursor += 1
        count = whm._u32(raw, cursor)
        cursor += 4
        pair = {}
        for _ in range(count):
            part, cursor = whm._text(raw, cursor)
            start = cursor
            cursor += 12
            cursor += 4 + 8 * whm._u32(raw, cursor)
            if part in ("body", "head"):
                if part in pair or cursor > len(raw):
                    raise ValueError(f"{clip}: invalid visibility record for {part}")
                pair[part] = raw[start:cursor]
        if len(pair) != 2 or pair["body"] != pair["head"]:
            raise ValueError(f"{clip}: head and body have independent visibility")
        seen += 1
    if not seen:
        raise ValueError("No visibility tracks for brood skin")


def _group_skin(model, groups):
    """One skin and one shell section, keeping both WHM slots and all bone IDs."""
    _check_visibility(model)
    if set(groups) != {"head", "body"}:
        raise ValueError("Unexpected brood slots")
    body, = [m for m in model.meshes if m.name == "body"]
    head, = [m for m in model.meshes if m.name == "head"]
    pair = (body, head)
    if (any(m.parent != -1 or not m.palette or len(m.materials) != 1 for m in pair)
            or body.materials[0].name != head.materials[0].name):
        raise ValueError("Expected a single shared skin on two animated slots")
    # Rangedgaunt has legacy arm labels. Preserve those name/index pairs
    # verbatim and require an exact rig match for all shell attachments.
    palette = tuple(dict.fromkeys(body.palette + head.palette))
    shells = groups["head"] + groups["body"]
    joints = {k for k, _ in shells}
    if (len(palette) > 32 or len(dict(palette)) != len(palette)
            or len({j for _, j in palette}) != len(palette)
            or any(model.bones[dict(palette)[k]].name.lower() != k for k in joints)):
        raise ValueError("Unexpected brood joint palette")
    cut = len(body.positions)
    merged = np.vstack((body.faces, head.faces.astype(np.int32) + cut))
    if cut + len(head.positions) >= 65536 or merged.size > 65535:
        raise ValueError("Brood skin exceeds WHM limits")
    for field in VERTEX:
        setattr(body, field, np.vstack([getattr(m, field) for m in pair]))
        setattr(head, field, getattr(head, field)[:0])
    body.materials[0].faces = merged.astype("<u2")
    body.palette = palette
    head.materials = []
    head.palette = tuple(joint for joint in palette if joint[0] in joints)
    return {"head": shells}


def _attach(mesh, pieces):
    additions = []
    cells = []
    start = len(mesh.positions)
    for bone,(vertices,uv,faces) in pieces:
        index = dict(mesh.palette)[bone]
        n = len(vertices)
        a,b,c = vertices[faces].transpose(1,0,2)
        normal = np.cross(b-a,c-a)
        if whm._length(normal).min() < 1.e-9 or start+n >= 65536:
            raise ValueError(f"Collapsed plate on {mesh.name}")
        if np.sum((a-vertices.mean(0))*normal) < 0:
            faces = faces[:,[0,2,1]]
            normal = -normal
        normals = np.zeros_like(vertices)
        for indices in faces.T:
            np.add.at(normals,indices,whm._unit(normal))
        additions.append((vertices,whm._unit(normals),uv,
                          np.tile([index,255,255,255],(n,1)),
                          np.tile([1,0,0,0],(n,1))))
        cells.append(start+faces)
        start += n
    for attr,values in zip(VERTEX,zip(*additions)):
        old = getattr(mesh,attr)
        setattr(mesh,attr,np.vstack((old,*values)).astype(old.dtype))
    mesh.materials.append(whm.Material(MAT,np.vstack(cells).astype("<u2")))
    if mesh.faces.size > 65535:
        raise ValueError("Too many indices")


def patch(name, blob):
    model = whm.read(_register(blob))
    groups = {}
    for part,bone,geometry in sites(name):
        groups.setdefault(part,[]).append((bone,geometry))
    before = whm._totals(model)[1]
    if name in PACKED:
        groups = _group_skin(model, groups)
    for part,pieces in groups.items():
        mesh, = [m for m in model.meshes if m.name == part]
        _attach(mesh,pieces)
    if not 0 < whm._totals(model)[1] - before <= BUDGET[name]:
        raise ValueError(f"Exceeded brood geometry limit on {name}")
    return whm.write(model)


def build(data):
    data = Path(data)
    for name in NAMES:
        path = data / TROOPS / (name+".whm")
        path.write_bytes(patch(name,path.read_bytes()))
    (data / RSH).write_bytes(material((data / chitin18.RSH).read_bytes()))
