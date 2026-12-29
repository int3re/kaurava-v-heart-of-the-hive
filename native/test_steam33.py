"""Build the actual x64 runtime and link its public entry points into an offline test."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import argparse
import hashlib
import os
import re
import subprocess
import sys

from test_fields26 import battle, fixture, require, FLAGS, SGA
import runtime19

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import child19
import workspace19


def tape(corpus):
    rows = [(fixture["strategy"](0xffffffff), fixture["strategy"](32, supply=590))]
    fingerprints = {}
    if corpus is not None:
        # Only an explicitly provided offline QA archive, never search profiles.
        names = ("savegame0.cmp", "savegame3.cmp", "savegame6.cmp")
        runs = [p for p in corpus.glob("*/inspect") if p.is_dir() and
                all((p / filename).is_file() for filename in names)]
        require(len(runs) == 1, "expected one archived two-battle run")
        for name in names:
            path = runs[0] / name
            require(not path.is_symlink() and path.resolve().is_relative_to(corpus) and
                    0 < path.stat().st_size < 1048576, "invalid checkpoint")
            data = path.read_bytes()
            fingerprints[path] = hashlib.sha256(data).digest()
            rows.append((data.hex(), ""))
    return [str(len(rows)), *(item for pair in rows for item in pair)], fingerprints


def duet(exe, game):
    """Cross two anonymous pipes. The other process receives EOF after _Exit."""
    tmp = exe.parent
    host, guest = tmp/"host", tmp/"guest"
    host.mkdir()
    guest.mkdir()
    stem = "8P_Jalaganda_Lowlands"
    grid = SGA(game/"DXP3/DXP3Data.sga").read("scenarios/sp/" + stem.lower() + ".sgb")
    (tmp/"ground.sgb").write_bytes(grid)
    (host/"attack.cmp").write_bytes(bytes.fromhex(fixture["strategy"](3, supply=590)))
    (host/"battle.sav").write_bytes(bytes.fromhex(battle(3, stem)))
    (host/"world.lua").write_bytes((HERE/"test_world20.lua").read_bytes())
    (host/"points.lua").write_bytes((HERE/"test_points23.lua").read_bytes())
    (host/"brood.scar").write_bytes((HERE.parent/"src/K5Brood.scar").read_bytes())
    (host/"coop.scar").write_bytes(runtime19.script())

    def run(folder, stop, reader, writer):
        # Close our duplicate handles immediately after the child returns,
        # otherwise its partner cannot observe the end of the stream.
        with reader, writer:
            p = child19.run(folder, [exe, folder.name, stop.name], cwd=folder,
                            stdin=reader, stdout=writer, stderr=subprocess.PIPE,
                            close_fds=True, timeout=30, creationflags=FLAGS)
            return p.returncode, p.stderr.strip().decode("utf-8", "replace")

    for stop in (guest, host):
        with ExitStack() as stack:
            def channel():
                r, w = os.pipe()
                return stack.enter_context(os.fdopen(r, "rb")), stack.enter_context(os.fdopen(w, "wb"))
            host_read, guest_write = channel()
            guest_read, host_write = channel()
            with ThreadPoolExecutor(max_workers=2) as pool:
                lead = pool.submit(run, host, stop, host_read, host_write)
                other = pool.submit(run, guest, stop, guest_read, guest_write)
                left, right = lead.result(), other.result()
                abrupt = (33, "ABRUPT33")
                require(left == (abrupt if stop == host else (0, "HOST33 SOLO 7")) and
                        right == (abrupt if stop == guest else (0, "GUEST33 MENU")),
                        f"Loss of {stop.name}: host={left}, guest={right}")
    print("DUET33 OK pairs=2 processes=4 friends=2 recipients=1 deaths=2 timeout_ms=15000 "
          "guest_orders=2 host_orders=2 host_solo_squads=7 guest_menu=1")


def verify(tmp, args):
    def tool(*cmd, payload=None):
        proc = child19.run(tmp, cmd, cwd=tmp, capture_output=True, input=payload, timeout=180, creationflags=FLAGS)
        if proc.returncode:
            out = proc.stdout + proc.stderr
            raise RuntimeError(f"{Path(cmd[0]).name} failed ({proc.returncode})\n"
                               + out.decode("utf-8", "replace")[:3200])
        return proc.stdout

    platform = args.game / "steam_api64.dll"
    exports = tool("dumpbin.exe", "/nologo", "/exports", platform)
    symbols = sorted(set(re.findall(rb"\bSteamAPI_[A-Za-z0-9_]+", exports)))
    require(symbols, "no Steam flat API in local installation")
    lua, owners, sdk = args.lua, args.owners, args.sdk
    lua50 = lua.is_file()
    if lua50:
        from test_bridge34 import reference
        reference(tmp, lua)
        lua = tmp / "include"
    require(all(p.is_file() for p in (lua / "lua.h", sdk / "public/steam/steam_api.h",
                                      owners / "src/ownership.cpp")), "missing build dependency")
    options = ["/nologo", "/std:c++17", "/W4", "/WX", "/utf-8", "/EHsc", "/permissive-", "/O2",
               f"/I{owners}/include", f"/I{HERE}", f"/external:I{sdk}/public", f"/external:I{lua}", "/external:W0"]
    tool("cl.exe", *options, "/c", "/MP2", HERE/"steam33.cpp", HERE/"runtime33.cpp")
    tool("lib.exe", "/nologo", "/machine:x64", "steam33.obj", "runtime33.obj", "/out:K5Steam33.lib")
    if not lua50:
        sources = sorted(f for f in lua.glob("*.c") if f.name not in ("lua.c", "luac.c", "print.c"))
        tool("cl.exe", "/nologo", "/c", "/TC", "/O2", "/MP2", "/D_CRT_SECURE_NO_WARNINGS", *sources)
        tool("lib.exe", "/nologo", *(f.stem+".obj" for f in sources), "/out:lua51.lib")
    tool("cl.exe", *options, HERE/"test_steam33.cpp", owners/"src/ownership.cpp",
         "K5Steam33.lib", "ref50.lib" if lua50 else "lua51.lib", "/Fe:steam33check.exe")
    exe = tmp/"steam33check.exe"
    imports = tool("dumpbin.exe", "/nologo", "/imports", exe).lower()
    require(b"steam_api" not in imports and b"steamapi_" not in imports, "hard dependency on Steam")
    require(b"getmodulehandlew" in imports and b"getprocaddress" in imports, "missing platform bridge")
    rows, prior = tape(args.corpus)
    payload = b" ".join(symbols) + b"\n" + ("\n".join(rows)+"\n").encode("ascii")
    output = tool(exe, payload=payload)
    require(output.startswith(b"STEAM33 OK "), "unexpected runtime result")
    require(all(hashlib.sha256(path.read_bytes()).digest()==value for path, value in prior.items()),
            "input checkpoint changed")
    print(output.decode("ascii").strip())
    duet(exe, args.game)
    print("STATIC33 OK x64=1 hard_steam_imports=0 lib_bytes=" + str((tmp/"K5Steam33.lib").stat().st_size))


def path(value):
    return Path(value).resolve(strict=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "owners", "sdk", "lua", "corpus"):
        cli.add_argument("--"+name, type=path, required=name!="corpus")
    args = cli.parse_args()
    if not os.environ.get("K5_WORK_ROOT"):
        raise ValueError("K5_WORK_ROOT required")
    with workspace19.session("steam33") as files:
        verify(files, args)
