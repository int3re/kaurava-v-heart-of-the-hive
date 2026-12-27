"""Moloch's living standard. Reuse the point's cloth bones and animation,
but give the new race separate geometry, visibility and an explicit shader."""
from math import cos, sin, tau, hypot
from pathlib import Path
import struct
from artwork import relic_texture_data
from chunks import s
from world3d import header, chunk, string, integer, parts, pack, modelbounds, mesh

ARCHIVE = Path("W40k/W40kData-Whm-Definitive.sga")
MAT = "k5_moloch_standard"
TEXTURE = "art/ebps/races/tyranids/texture_share/" + MAT
RTX = Path(TEXTURE + ".rtx")
POLE = "k5_chitin_spire"
CLOTH = "k5_hive_membrane"
CLIP = "vis_k5_flag"
MOTION = "ref_k5"


def texture(dds):
    # Use the authored plaque's existing 512px mip, preserving BC3 colours.
    h, w, _, _, levels = struct.unpack_from("<5I", dds, 12)
    if (dds[:4], dds[84:88], w, h, levels) != (b"DDS ", b"DXT5", 1024, 1024, 11):
        raise ValueError("Unexpected K5 campaign emblem")
    offset = 128 + w*h
    buf = relic_texture_data(dds[:128] + dds[offset:offset+512**2], 512, 512)
    attrs = chunk("DATAATTR", 2, pack("4I", 11, 512, 512, 1))
    layers = chunk("FOLDIMAG", 1, attrs + chunk("DATADATA", 2, buf))
    return header + chunk("FOLDTXTR", 1, chunk("DATAHEAD", 1, pack("2I", 7, 1)) + layers, TEXTURE)


def shader(source):
    # Keep DE's channel layout. No team masks, inherited emblems or emissive
    # maps from other races. Both diffuse and alpha read the campaign emblem.
    disabled = next(b for k, _, _, b, _ in parts(source) if k == "DATACHAN" and b[:4] == integer(2))
    fields = []
    for k, n, v, b, _ in parts(source):
        if k == "DATACHAN":
            if b[:4] in (integer(0), integer(4)):
                _, end = s(b, 12)
                b = b[:12] + string(TEXTURE) + b[end:]
            else:
                b = b[:4] + disabled[4:]
        fields.append(chunk(k, v, b, n))
    return chunk("FOLDSHDR", 1, b"".join(fields), MAT)


def membrane(payload):
    # All three models use the same two-sided cloth topology. Preserve the
    # exact skin weights, skeleton indices, seams, normals and winding.
    (tag, _, ver, b, _), _ = parts(payload)
    assert tag == "DATADATA" and ver == 2 and b[13:17] == integer(3)
    p = 17
    for _ in range(3):
        _, end = s(b, p)
        p = end+4
    count, layout = struct.unpack_from("<2I", b, p)
    assert (count, layout) == (40, 39)
    xyz = p+8
    uv = xyz+count*40
    old, end = s(b, uv+8*count+8)
    assert old == "ig_strategicpflag"
    out = bytearray(b)
    points = []
    for i in range(count):
        u, t = struct.unpack_from("<2f", b, uv+8*i)
        # Remap the original atlas to the organic interior of our icon.
        u = (u-.28055)/.70812
        t = (t-.01085)/.98035
        assert -.001 < u < 1.001 and -.001 < t < 1.001
        struct.pack_into("<2f", out, uv+8*i, .116+.768*u, .087+.826*t)
        x, y, z = struct.unpack_from("<3f", b, xyz+12*i)
        # Scallop the two lower corners, on both sides of the membrane.
        y += .22 * max(0, 1.-t*3.) * (2.*u-1.)**2
        points.append((x, y, z))
        struct.pack_into("<3f", out, xyz+12*i, x, y, z)
    out = bytes(out[:uv+8*count+8])+string(MAT)+b[end:]
    cloth = chunk("FOLDMSLC", 1, chunk("DATADATA", 2, out)+modelbounds(points)[2], CLOTH)
    return cloth, max(x[1] for x in points)


def spire(top):
    # Swept, segmented chitin. Use the same mast socket for raising and
    # lowering the standard. A relic's socket sits lower than the other two.
    points, normals, coords, triangles = [], [], [], []
    def sweep(path, tint, sides=8):
        for i, (y, z, r) in enumerate(path):
            a, b = path[max(i-1, 0)], path[min(i+1, len(path)-1)]
            dy, dz = b[0]-a[0], b[1]-a[1]
            scale = hypot(dy, dz)
            dy, dz = dy/scale, dz/scale
            start = len(points)
            for j in range(sides):
                angle = tau*j/sides
                x, q = cos(angle), sin(angle)
                normal = (x, -dz*q, dy*q)
                points.append((r*x, top+y+r*normal[1], z+r*normal[2]))
                normals.append(normal)
                u, v = tint[min(i, len(tint)-1)]
                coords.append((u+.014*x, v+.012*q))
            if i:
                for j in range(sides):
                    now, nxt = start+j, start+(j+1)%sides
                    triangles.extend((now-sides, now, nxt, nxt, nxt-sides, now-sides))
        # Cover the end of each spike and the embedded root.
        for j in range(1, sides-1):
            root = start-(len(path)-1)*sides
            triangles.extend((root,root+j,root+j+1, start,start+j+1,start+j))
    red, bone, shell = (.83,.77), (.493,.847), (.51,.592)
    sweep([(-3.41,0,.082),(-3.12,0,.125),(-2.44,0,.071),(-.28,0,.067),
           (-.05,0,.156),(.11,0,.115),(.32,0,.046),(.50,0,.005)],
          [shell,red,shell,shell,red,shell,bone,bone])
    for side in (-1, 1):
        sweep([(-.046,0,.12),(-.043,side*.37,.086),(-.054,side*.79,.083),
               (.029,side*.91,.06),(.21,side*.99,.03),(.31,side*.96,.004)],
              [red,shell,red,shell,bone,bone])
        sweep([(.026,side*.10,.11),(.14,side*.28,.076),(.31,side*.38,.053),
               (.43,side*.35,.02),(.51,side*.29,.004)], [red,red,shell,bone,bone])
        for j in range(3):
            y = -3.1+j*.21
            sweep([(y,side*.04,.082),(y+.095,side*.17,.052),
                   (y+.23,side*.228,.007)], [shell,red,bone], 6)
    return mesh(POLE, points, normals, coords, triangles, MAT)


def group(source):
    records = list(parts(source))
    cloth, y = membrane(next(b for k,n,_,b,_ in records if k=="FOLDMSLC" and n==b"guard_banner\0"))
    count = sum(k=="FOLDMSLC" for k,*_ in records)
    out = []
    for tag,n,ver,b,_ in records:
        if tag=="DATADATA":
            assert b[:4] == integer(count)
            pos = b.index(string("guard_banner_rod")) + len(string("guard_banner_rod"))
            assert b[pos:pos+4] == bytes(4)
            out.extend((spire(y),cloth))
            b = integer(count+2)+b[4:]+string(POLE)+b[pos:pos+8]+string(CLOTH)+pack("Ii",0,-1)
        out.append(chunk(tag,ver,b,n))
    return b"".join(out),count


def alpha(raw, count, activate):
    # Preserve all bone curves. Mesh tracks are a separate table after them.
    p = 12
    def number(): return struct.unpack_from("<I",raw,p)[0]
    for _ in range(struct.unpack_from("<I",raw,8)[0]):
        _,p = s(raw,p)
        p += 4+number()*16
        p += 4+number()*20+1
    assert number()==count
    out = bytearray(raw)
    out[p:p+4] = integer(count+2)
    p += 4
    hidden = set()
    for _ in range(count):
        name,p = s(raw,p)
        mode,a,b,keys = struct.unpack_from("<4I",raw,p)
        assert (mode,a,b)==(2,0,0)
        if activate and name in ("guard_banner", "guard_banner_rod"):
            assert keys==1 and raw[p+16:p+24]==pack("ff",0,1)
            out[p+20:p+24] = bytes(4)
            hidden.add(name)
        p += 16+8*keys
    assert raw[p:]==bytes(4) and len(hidden)==(2 if activate else 0)
    track = pack("IIIIff",2,0,0,1,0,float(activate))
    return bytes(out[:p])+string(POLE)+track+string(CLOTH)+track+raw[p:]


def animation(payload,count,activate):
    out = []
    for k,n,v,b,_ in parts(payload):
        if k=="DATADATA":
            b=alpha(b,count,activate)
        out.append(chunk(k,v,b,CLIP if activate else n))
    return b"".join(out)


def model(raw):
    (tag,model_name,version,payload,_), = parts(raw,24)
    assert raw[:24]==header and tag=="FOLDRSGM" and version==4
    out = []
    seen = set()
    for k,n,v,b,_ in parts(payload):
        if k=="FOLDSHDR" and "texture" not in seen:
            out.append(chunk("FOLDSTXT",1,b"",TEXTURE))
            seen.add("texture")
        if k=="FOLDSHDR" and n==b"ig_strategicpflag\0":
            out.append(shader(b))
            seen.add("shader")
        if k=="FOLDMSGR":
            b,count = group(b)
            seen.add("group")
        elif k=="FOLDANIM":
            if n==b"vis_guard_flag\0":
                own = chunk(k,v,animation(b,count,True),CLIP)
                seen.add("animation")
            b=animation(b,count,False)
        out.append(chunk(k,v,b,n))
    assert seen=={"texture","shader","group","animation"}
    return header+chunk(tag,version,b"".join(out)+own,model_name)
