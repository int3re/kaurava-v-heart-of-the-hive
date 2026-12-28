"""Independent failure cases on one real rectangular stronghold.

Run in the offline test folder via check-network19.ps1 -GameDirectory ... -Mutations.
A variant only counts if the unchanged harness reaches its exact expected error.
The control is built from the same private source copies as the variants.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from test_fields26 import FLAGS, HERE, SGA, exercise, require, scenarios, stage

NATIVE = (
    ("reflected-path", "terrain20.hpp", "cells[cell(z,halfZ())", "cells[cell(254-z,halfZ())", "grid"),
    ("margin-order", "board25.hpp", " || !grid->inside(dest->x,dest->z)", "", "margin action"),
    ("scene-press", "panel25.hpp", " && !board.view().held", "", "cutscene gesture"),
    ("margin-press", "panel25.hpp", " && !margin(pt)", "", "margin gesture"),
    ("missed-lock", "controls25.hpp", "s.starts,p->gateNumber()", "s.starts,0", "missed cutscene selection"),
    ("prior-click", "session19.hpp", "issued!=gate || ", "", "forbidden order"),
    ("missing-lock", "battle20.hpp", "next.held=lua_toboolean(L,-1)!=0", "next.held=false",
     "incorrect cutscene state"),
    ("host-lock", "session19.hpp", "if(held) return false;", "", "host input in cutscene"),
    ("resend", "session19.hpp", "if(it!=pending.end()) return it->second.wire;",
     'if(it!=pending.end()) return it->second.wire+" 0";', "retry lost issue time"),
)
SCAR = (
    ("camera", "K5Control20.scar", "Camera_GetInputEnabled()~=true", "false", "cutscene actor granted"),
    ("tracking", "K5Control20.scar", "CPath_IsPlaying()~=false", "false", "forbidden order"),
    ("event", "K5Control20.scar", "Event_IsRunning(fn)~=false", "false", "forbidden order"),
    ("actor-axis", "K5Control20.scar", "point.z)),s.axisZ", "point.z)),s.z", "squad projection"),
    ("flag-axis", "K5Points23.scar", "pos.z,s.axisZ", "pos.z,s.z", "point projection"),
    ("bad-unit", "K5Control20.scar", " and K5Control26_Position(point)", "", "corrupt unit coordinates"),
    ("bad-flag", "K5Points23.scar", " and K5Control26_Position(pos)", "", "corrupt marker coordinates"),
    ("leak", "K5Control20.scar", "return {0,0,held=true}",
     "return {9,20,held=true}", "invalid SCAR sample"),
)


def verify(sdk, owners, lua, exe, game, data, build):
    site = 30
    stem = dict(scenarios(data / "scenarios/sp"))[site]
    payload = SGA(game / "DXP3/DXP3Data.sga").read("scenarios/sp/" + stem.lower() + ".sgb")
    dimensions = stage(payload)
    require(dimensions[:2] == (512, 256), "Need rectangular fixture")
    packet = exercise(site, stem, payload, dimensions)
    expected = f"FIELD26 OK {site} {len(dimensions[4])} 0"
    probes(sdk, owners, lua, exe, game, data, build, "field26", packet, expected, SCAR, NATIVE)
    print(f"FIELD FAULTS OK baseline=1 native={len(NATIVE)} scar={len(SCAR)}", flush=True)


def probes(sdk, owners, lua, exe, game, data, build, mode, packet, expected, scripts, headers):
    lab = exe.parent
    require(not lab.is_relative_to(game) and not lab.is_relative_to(data), "Need an isolated output directory")
    with tempfile.TemporaryDirectory(prefix="fields-", dir=lab) as folder:
        work = Path(folder)
        for path in [*HERE.glob("*.hpp"), HERE/"loop19.cpp"]:
            shutil.copyfile(path, work/path.name)
        for name in ("K5Control20.scar", "K5Points23.scar", "K5Brood.scar", "test_points23.lua", "test_world20.lua"):
            shutil.copyfile(lab/name, work/name)

        def compile_local():
            cmd = ["cl.exe", "/nologo", "/std:c++17", "/EHsc", "/utf-8", "/Od", "/permissive-",
                   f"/I{owners/'include'}", f"/external:I{sdk/'public'}", f"/external:I{lua}",
                   "/external:W0", "/DK5_WITH_LUA", "loop19.cpp", str(lab/"ownership.obj"), "ws2_32.lib",
                   str(lab/"lua51.lib"), "/Fe:probe.exe"]
            subprocess.run(cmd, check=True, cwd=work, creationflags=FLAGS, timeout=100)

        for key, name, old, new, error in (("base", None, "", "", ""), *scripts, *headers):
            if name:
                path = work / name
                original = path.read_text("utf8")
                require(old != new and original.count(old) == 1, f"{key} lost its target")
                path.write_bytes(original.replace(old, new).encode("utf-8"))
            if not name or name.endswith(".hpp"):
                compile_local()
            result = subprocess.run([work/"probe.exe", mode, build], input=packet, cwd=work,
                                    capture_output=True, creationflags=FLAGS, timeout=45)
            if (result.returncode != int(bool(name)) or result.stderr.decode("utf8").strip() != error
                    or result.stdout.decode("utf8").strip() != ("" if name else expected)):
                raise RuntimeError(f"{key} expected {error!r}, got {result.returncode} "
                                   f"{result.stdout!r} {result.stderr!r}")
            if name:
                path.write_bytes(original.encode("utf-8"))
            print(mode, "PROBE OK", key, flush=True)


if __name__ == "__main__":
    verify(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:7]), sys.argv[7])
