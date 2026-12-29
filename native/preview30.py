"""Assemble a private WHM/SGB render stream in RAM, with no asset export.

The board is an independent QA rasterizer, not a game screenshot. Its poses
are sampled from the installed mod at the exact times emitted by Scene30.
"""
from io import BytesIO
import struct
import subprocess
import zlib

import numpy as np
from test_scene30 import FLAGS, heightfield, local, parts, pose15, require
from world3d import walk

SITE = 34
MAP = "scenarios/sp/4p_k5_breakwater.tga"


def diffuse(blob):
    # Local RSH diffuse endpoints and selectors. Preview materials are opaque.
    attrs, data = [v for k,_,_,v,_ in walk(blob) if k in ("DATAATTR","DATADATA")]
    kind,w,h,_ = struct.unpack("<4I",attrs)
    require(kind in (10,11) and 0<w==h<=2048 and w%4==0, "Unsupported RSH")
    blocks=np.frombuffer(data,"<u4",count=w*h//4).reshape(-1,4)
    def rgb(color):
        return np.c_[(color>>11)&31,(color>>5)&63,color&31]*[255/31,255/63,255/31]
    a,b=rgb(blocks[:,2]),rgb(blocks[:,2]>>16)
    palette=np.stack((a,b,(2*a+b)/3,(a+2*b)/3),axis=1)
    selector=(blocks[:,3:4]>>(2*np.arange(16)))&3
    pixels=palette[np.arange(len(blocks))[:,None],selector]
    colors=pixels.reshape(h//4,w//4,4,4,3).transpose(0,2,1,3,4).reshape(h,w,3)
    bgra=np.full((h,w,4),255,dtype="u1")
    bgra[:,:,:3]=colors[:,:,::-1]
    return w,bgra.tobytes()


def terrain(blob):
    # Read the authored diffuse map in its native lower-left coordinate order.
    header=struct.unpack_from("<BBB9xHHBB",blob)
    _,_,_,w,h,_,flags=header
    require(header[:3]==(0,0,2) and w==h and w in (512,1024) and header[5]==32 and
            flags in (0,8) and len(blob)==18+4*w*h, "Unexpected terrain bitmap")
    return w,blob[18:]


def decals(sgb):
    scene=parts(sgb[24:],"FOLDSCEN","FOLDWSTC","FOLDTERR","FOLDDECL")
    names=parts(scene,"DATASMAP")
    count,=struct.unpack_from("<I",names)
    files={}
    p=4
    for _ in range(count):
        size,=struct.unpack_from("<I",names,p)
        name=names[p+4:p+4+size].decode("ascii").lower()
        key,=struct.unpack_from("<I",names,p+4+size)
        p+=8+size
        if name.startswith("art/decals/k5/"):
            files[key]=name+".tga"
    require(p==len(names),"Unexpected decal table")
    rows=parts(scene,"DATAENTY")
    require(struct.unpack_from("<I",rows)[0]*24+4==len(rows),"Unexpected decal rows")
    for _,key,x,z,scale,angle in struct.iter_unpack("<II4f",rows[4:]):
        if key in files and max(abs(x),abs(z)) < 36+512*scale and 0<scale<1:
            yield files[key],x,z,512*scale,angle


def geometry(model,rig,unit):
    # Pose15 evaluates original bone tracks (including slerp and skin weights).
    # The final 80 ms crossfade affects only the two posed copies of this mesh.
    idle=pose15.pose(model,rig.rest,unit.idle)
    travel=pose15.pose(model,rig.walk,unit.step) if unit.weight>0 else idle
    clip,time=(rig.walk,unit.step) if unit.weight>=.5 else (rig.rest,unit.idle)
    shown=set(pose15.visible(model,clip,time,layers=rig.layers))
    if "vis_oldeye" in rig.layers:
        shown.discard("model_head")
    for first,second in zip(idle.meshes,travel.meshes,strict=True):
        if first.name not in shown or "-ctrl" in first.name:
            continue
        def blend(a,b):
            return a+unit.weight*(b-a)
        vertices=np.column_stack((blend(first.positions,second.positions),
                                  blend(first.normals,second.normals),first.uv)).astype("<f4")
        require(np.isfinite(vertices).all(),"Non-finite model")
        for group in first.materials:
            require(group.name.startswith("art/ebps/races/tyranids/texture_share/"),
                    "Non-Tyranid surface")
            yield group.name+".rsh",vertices,group.faces.astype("<u2")


def stream(data,mods,rigs,view,sgb,models,cache):
    # Only small fixed schemas, local indices and geometry. No resource path
    # crosses the pipe, no peer-provided text and no saved scene cache.
    textures={}
    def index(path):
        if path not in cache:
            raw=local(data,mods,path)
            cache[path]=terrain(raw) if path.endswith(".tga") else diffuse(raw)
        return textures.setdefault(path,len(textures))
    require(index(MAP)==0,"Terrain slot")
    layers=[(index(name),*row) for name,*row in decals(sgb)]
    hp,maximum,actors=view
    groups=[[(index(path),v,tri) for path,v,tri in geometry(models[u.kind],rigs[u.kind],u)] for u in actors]
    heights=heightfield(sgb)
    require(heights.shape==(257,257),"Unknown test map size")
    packet=BytesIO()
    def write(fmt,*args):
        packet.write(struct.pack("<"+fmt,*args))
    write("4s4I",b"K5V3",SITE,hp,maximum,len(textures))
    for path in textures:
        width,pixels=cache[path]
        write("I",width)
        packet.write(pixels)
    packet.write(heights.astype("<f4").tobytes())
    write("I",len(layers))
    for row in layers:
        write("I4f",*row)
    write("I",len(actors))
    for actor,parts30 in zip(actors,groups,strict=True):
        write("5I4fI",actor.id,actor.kind,actor.hp,actor.maximum,actor.mine,
              actor.x,actor.y,actor.z,actor.yaw,len(parts30))
        require(parts30,"Invisible actor")
        for texture,vertices,faces in parts30:
            write("3I",texture,len(vertices),len(faces))
            packet.write(vertices.tobytes())
            packet.write(faces.tobytes())
    return packet.getvalue()


def check_png(frame):
    """Validate all chunks and complete scanlines, not just the signature."""
    require(frame[:8]==b"\x89PNG\r\n\x1a\n","Missing preview")
    offset=8
    content=bytearray()
    while True:
        require(offset+12<=len(frame),"Missing PNG end")
        n,key=struct.unpack_from(">I4s",frame,offset)
        end=offset+8+n
        require(end+4<=len(frame) and
                zlib.crc32(frame[offset+4:end])==struct.unpack_from(">I",frame,end)[0],"Damaged PNG")
        if offset==8:
            require(key==b"IHDR" and n==13 and
                    struct.unpack_from(">2I5B",frame,16)==(1600,960,8,6,0,0,0),"Unexpected preview format")
        if key==b"IDAT":
            content+=frame[offset+8:end]
        offset=end+4
        if key==b"IEND":
            require(n==0 and offset==len(frame),"Unexpected PNG data")
            break
    scan=zlib.decompressobj()
    rows=scan.decompress(content,960*6401+1)
    require(scan.eof and not scan.unused_data and len(rows)==960*6401 and max(rows[::6401])<=4,
            "Incomplete preview")
    return zlib.crc32(rows)


def draw(raster,out,data,mods,rigs,views,files,models):
    cache={}
    frames=set()
    def run(packet):
        return subprocess.run([raster],input=packet,cwd=out,capture_output=True,timeout=60,creationflags=FLAGS)
    for label in ("idle","moving","settled"):
        packet=stream(data,mods,rigs,views[SITE,label],files[SITE],models,cache)
        if label=="idle":
            # Try truncation, an invalid atlas size, a non-finite terrain
            # sample and unwanted trailing data. Keep inputs in memory.
            textures_end=20+sum(4+len(body) for _,body in cache.values())
            for bad in (packet[:20],packet[:20]+struct.pack("<I",0xffffffff),
                        packet[:textures_end]+struct.pack("<f",float("nan"))+packet[textures_end+4:],
                        packet+b"!"):
                result=run(bad)
                require(result.returncode==2 and not result.stdout,"Bad preview input accepted")
        result=run(packet)
        require(result.returncode==0,f"{label} failed {result.stderr!r}")
        checksum=check_png(result.stdout)
        require(checksum not in frames,"Repeated pose")
        frames.add(checksum)
        if label=="moving":
            selected=result.stdout
    # Only the single moving frame is eligible for an explicit local export.
    with (out/"scene30-moving.png").open("xb") as target:
        target.write(selected)
    print(f"PREVIEW OK WHM_SGB_frames={len(frames)} local_materials={len(cache)} site={SITE} reject=4")
