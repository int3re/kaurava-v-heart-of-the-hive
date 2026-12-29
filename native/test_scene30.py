"""Independent checks for the local guest presentation. No runtime game process."""
from dataclasses import dataclass
from pathlib import Path
import argparse
import math
import re
import struct
import subprocess
import tempfile

import numpy as np
from test_campaign27 import generate
from test_fields26 import FLAGS, SGA, parts, require, scenarios
import audit_models182
import battle_gear12 as rgd
import pose15
import remesh15

HERE = Path(__file__).resolve().parent
TROOPS = "art/ebps/races/tyranids/troops/"


@dataclass(frozen=True)
class Rig:
    stem: str
    rest: str
    walk: str
    rest_frames: int
    walk_frames: int
    layers: tuple


@dataclass(frozen=True)
class Actor:
    id: int
    kind: int
    instance: int
    hp: int
    maximum: int
    mine: int
    selected: int
    pending: int
    x: float
    y: float
    z: float
    yaw: float
    idle: float
    step: float
    weight: float


def local(data, mods, name):
    require(bool(re.fullmatch(r"[a-z0-9_/-]+\.(rgd|whm|rsh|sgb|tga)", name)) and
            not name.startswith("/") and "//" not in name, "Unsupported resource")
    for folder in (data, mods/"Tyranids/Tyranids/Data", mods/"Tyranids_Art/Tyranids_Art/Data"):
        path = folder / name
        if path.is_file():
            require(path.resolve().is_relative_to(folder.resolve()) and path.stat().st_size <= 48*1024*1024,
                    "Unexpected local asset")
            return path.read_bytes()
    raise ValueError(f"Missing material or blueprint {name}")


def catalog(data, mods, rigs):
    # Follow the structured loadout field. Searching raw strings can select a
    # prerequisite building instead of the trooper or an alternate weapon.
    src = (HERE / "K5Control20.scar").read_text("ascii")
    table, = re.findall(r"K5Control20_Types=\{([^}]+)}", src)
    entries = re.findall(r"(\w+)\s*=\s*(\d+)", table)
    require(len(entries) == len(dict(entries)) == 31 and
            {int(n) for _, n in entries} == set(rigs) == set(range(1,18)), "Squad list drift")
    for key, n in entries:
        blob = local(data,mods,"attrib/sbps/races/tyranids/"+key+".rgd")
        result = rgd._table(rgd._read(blob))
        for k in (0xE5E5A333, 0x885F1978):
            kind, raw = result[k]
            require(kind == 100, "Malformed loadout")
            result = rgd._table(raw)
        kind, raw = result[0x5ABB4D2B]
        require(kind == 3 and b"\0" in raw, "Missing trooper type")
        troop = raw.split(b"\0",1)[0].decode("ascii").lower().replace("\\","/")
        require(bool(re.fullmatch(r"ebps/races/tyranids/troops/tyranids_\w+\.lua", troop)), "Unknown entity")
        entity = local(data,mods,"attrib/"+troop[:-4]+".rgd")
        path, _ = audit_models182.blueprint(entity)
        require(path == TROOPS+rigs[int(n)].stem+".whm", f"Animator mismatch for {key}")
    models = {}
    for kind, rig in rigs.items():
        model = remesh15.read(local(data,mods,TROOPS+rig.stem+".whm"))
        require(set(rig.layers) <= set(pose15.animations(model)), "Missing visibility clip")
        positions = []
        for clip, frames in ((rig.rest,rig.rest_frames),(rig.walk,rig.walk_frames)):
            tracks, _, duration = pose15._tracks(model, clip)
            require(tracks and math.isclose(duration, frames/30, abs_tol=.00001), "Clip drift")
            names = pose15.visible(model, clip, .37, layers=rig.layers)
            pose = pose15.pose(model, clip, .37)
            vertices = {m.name:m.positions for m in pose.meshes if m.name in names and "-ctrl" not in m.name}
            require(vertices and all(np.isfinite(v).all() for v in vertices.values()), "Invalid skeleton")
            positions.append(vertices)
        a,b = positions
        require(any(np.max(np.abs(a[k]-b[k])) > .0001 for k in a.keys() & b.keys()), "Frozen walk")
        models[kind] = model
    return models


def heightfield(sgb):
    h = parts(sgb[24:],"FOLDSCEN","FOLDWSTC","FOLDTERR","FOLDTFAC","FOLDCHAN","DATAHMAP")
    w,d = struct.unpack_from("<II",h)
    return np.frombuffer(h,"u1",offset=8).reshape((d,w)).astype(np.float64)*.25


def elevation(h, x, z):
    d,w = h.shape
    u,v = (w-1+x)*.5,(d-1+z)*.5
    i,j = math.floor(u),math.floor(v)
    # Independent bilinear interpolation against the original SGB samples.
    return np.array([1+j-v,v-j]) @ h[j:j+2,i:i+2] @ np.array([1+i-u,u-i])


def inspect(raw, sgb_by_site):
    rigs, views = {}, {}
    relief, actors, marks = 0,0,0
    fields = {i:heightfield(sgb) for i,sgb in sgb_by_site.items()}
    lines = iter(raw.decode("ascii").splitlines())
    for line in lines:
        cols = line.split()
        if cols[0] == "RIG":
            _, kind, name, idle, move, a, b, *layers = cols
            require(int(kind) not in rigs, "Duplicate rig")
            rigs[int(kind)] = Rig(name,idle,move,int(a),int(b),tuple(layers))
        elif cols[0] == "RELIEF":
            _, site, x,z,y = cols
            require(abs(elevation(fields[int(site)],float(x),float(z))-float(y)) < 1e-7, "Wrong SGB height")
            relief += 1
        elif cols[0] == "VIEW":
            site,hp,maximum,count,points = map(int,cols[2:])
            h = fields[site]
            require((hp,maximum,count,points) == (4275,5000,7,1), "Unexpected observer roster")
            units = []
            for _ in range(count):
                fields30 = next(lines).split()
                require(fields30[0] == "UNIT", "Missing actor")
                row = Actor(*map(int,fields30[1:9]),*map(float,fields30[9:]))
                require(abs(elevation(h,row.x,row.z)-row.y) < 1e-7, "Wrong actor elevation")
                require(0 <= row.idle < 1 and 0 <= row.step < 1 and
                        0 <= row.weight <= 1 and abs(row.yaw) <= math.pi+1e-12, "Invalid local pose")
                units.append(row)
                actors += 1
            require([u.kind for u in units] == [3,4,8,12,6,10,14] and
                    [u.id for u in units if u.mine] == [1,3,5,7], "Wrong guest assignments")
            require((site,cols[1]) not in views, "Repeated observation")
            views[site,cols[1]] = (hp, maximum, units)
            for _ in range(points):
                tag, i,j, x,y,z = next(lines).split()
                span = (max(h.shape)-1)/2-2
                require(tag == "MARK" and abs((int(i)-127)*span/127-float(x)) < 1e-7 and
                        abs((int(j)-127)*span/127-float(z)) < 1e-7 and
                        abs(elevation(h,float(x),float(z))-float(y)) < 1e-7, "Wrong objective transform")
                marks += 1
        else:
            require(line == f"SCENE OK sites={len(fields)} reconnects={2*len(fields)} commands=0"
                    and next(lines,None) is None, "Incomplete campaign run")
            break
    else:
        raise ValueError("Missing completion")
    require((relief,actors,marks) == (81*len(fields),21*len(fields),3*len(fields)), "Coverage gap")
    for site in fields:
        still, moving, done = (views[site,k][2] for k in ("idle","moving","settled"))
        for a,b,c in zip(still,moving,done,strict=True):
            require(a.instance == b.instance == c.instance and a.weight == 0 == c.weight and
                    abs(b.x-(a.x+c.x)*.5) < 1e-7 and abs(b.z-(a.z+c.z)*.5) < 1e-7, "Interpolation drift")
            if (a.x,a.z) != (c.x,c.z):
                require(.6 < b.weight < 1, "Missing crossfade")
    return rigs,views


def run(exe, packet):
    return subprocess.run([exe], cwd=exe.parent, input=packet, capture_output=True,
                          timeout=120, creationflags=FLAGS)


def trials(exe, game, data, mods):
    report = run(exe,generate(game,data))
    require(report.returncode == 0, f"Native scene QA failed {report.returncode} {report.stderr!r}")
    archive = SGA(game/"DXP3/DXP3Data.sga")
    files = {}
    for i,stem in scenarios(data/"scenarios/sp"):
        name = f"scenarios/sp/{stem.lower()}.sgb"
        files[i] = (data/name).read_bytes() if (data/name).is_file() else archive.read(name)
    rigs,views = inspect(report.stdout,files)
    models = catalog(data,mods,rigs)
    print("OBSERVE OK sites=36 reconnections=72 heights=2916 actors=756 points=108 commands=0")
    print("MODELS OK squad_aliases=31 allowed_types=17 WHMs=16 sampled_clips=34")
    return rigs,views,files,models


MUTATIONS = (
    ("warped origin", "const double u=w+x*.5,v=d+z*.5;", "const double u=w+z*.5,v=d+x*.5;", "Wrong SGB height"),
    ("snapped facing", "std::remainder(a-a0,turn)", "(a-a0)", "turned through long arc"),
    ("late detach", "if(busy || !stream || stream!=key.id)", "if(busy || !stream)", "delayed departure"),
    ("actor lifetime", "paths.swap(visible);", "paths.insert(visible.begin(),visible.end());", "wrong halfway pose"),
    ("interpolation timeout", "distance>18. || !fresh", "distance>18. && !fresh", "invented long run"),
    ("stale echo", "if(!frame.token) return Draw30::Ignored;", "if(!frame.token) return Draw30::Visible;",
     "replay restored expired picture"),
    ("ownership", "contains(f.mine,f.chosen)", "contains(observed,f.chosen)", "host actor selected"),
    ("map change", "if(next.battle!=lastBattle) hide();", "", "reused battle actor"),
    ("wrong model", '"genestealer",      "idle_1"', '"spinegaunt",      "idle_1"', "Animator mismatch"),
)


def faults(exe,owners,game,data,mods):
    source=(HERE/"scene30.cpp").read_text("utf8")
    packet=generate(game,data,[34])
    sgb=(data/"scenarios/sp/4p_k5_breakwater.sgb").read_bytes()
    with tempfile.TemporaryDirectory(prefix="scene30-",dir=exe.parent) as tmp:
        tmp=Path(tmp)
        for label,old,new,expected in MUTATIONS:
            require(source.count(old)==1, "Review fault location "+label)
            target=tmp/"scene30.cpp"
            target.write_text(source.replace(old,new),"utf8")
            mutant=tmp/"fault.exe"
            built=subprocess.run(["cl.exe","/nologo","/std:c++17","/EHsc","/utf-8","/Od",
                "/I"+str(HERE),"/I"+str(owners/"include"),target,
                *[exe.parent/name for name in ("test_scene30.obj","ownership.obj","lua51.lib")],
                "ws2_32.lib","/Fe:"+str(mutant)],cwd=tmp,capture_output=True,timeout=60,creationflags=FLAGS)
            require(built.returncode==0, f"Could not compile {label} {built.stdout!r} {built.stderr!r}")
            # Runtime Lua fixtures are in the private lab, never in the repo.
            out=subprocess.run([mutant],cwd=exe.parent,input=packet,capture_output=True,
                               timeout=25,creationflags=FLAGS)
            why=out.stderr.decode("utf8",errors="replace")
            if out.returncode==0:
                try:
                    rigs,_=inspect(out.stdout,{34:sgb})
                    catalog(data,mods,rigs)
                except ValueError as e:
                    why=str(e)
            require(expected in why, f"Undetected or unrelated failure for {label}: {why}")
    print(f"FAULTS OK detected={len(MUTATIONS)}")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("executable","game","data","mods"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--mutations",type=Path,metavar="OWNERSHIP_ROOT")
    parser.add_argument("--render",type=Path,metavar="RASTER_EXE")
    args=parser.parse_args()
    exe,game,data,mods=(p.resolve(strict=True) for p in (args.executable,args.game,args.data,args.mods))
    require(all(not exe.parent.is_relative_to(p) for p in (game,data,mods,HERE)), "Use a separate lab")
    rigs,views,files,models=trials(exe,game,data,mods)
    if args.render:
        from preview30 import draw
        draw(args.render.resolve(strict=True),exe.parent,data,mods,rigs,views,files,models)
    if args.mutations:
        faults(exe,args.mutations.resolve(strict=True),game,data,mods)
