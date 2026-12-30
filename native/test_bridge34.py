"""Build the offline campaign checks with PUC Lua 5.0.3. Never start Steam or the game."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).absolute().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "src")]
import child19
import campaign_build18 as fingerprint
import runtime19
import workspace19 as work

# https://www.lua.org/ftp/lua-5.0.3.tar.gz
REFERENCE = "1193a61b0e08acaa6eee0eecf29709179ee49c71baebc59b682a25c3b5a45671"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def tool(lab, *cmd, input_data=None, timeout=240):
    env = dict(os.environ, TEMP=str(lab), TMP=str(lab), TMPDIR=str(lab))
    proc = child19.run(lab, cmd, cwd=lab, capture_output=True, timeout=timeout,
                       creationflags=subprocess.CREATE_NO_WINDOW, env=env, input=input_data)
    if proc.returncode:
        msg = proc.stdout + proc.stderr
        raise RuntimeError(f"{Path(cmd[0]).name} exit {proc.returncode}\n" +
                           msg[:5300].decode("utf-8", "replace"))
    return proc.stdout


def reference(lab, archive):
    need(work._simple(archive, directory=False).st_size == 191384, "Unexpected Lua archive")
    raw = archive.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == REFERENCE, "Lua archive mismatch")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        for member in tar:
            checked = re.fullmatch(r"lua-5\.0\.3/((?:include|src|src/lib)/[a-z0-9_]+\.[ch])", member.name)
            if checked and member.isfile():
                path = lab / checked[1]
                path.parent.mkdir(exist_ok=True, parents=True)
                with path.open("xb") as dst:
                    dst.write(tar.extractfile(member).read())
    sources = sorted(p for p in (lab/"src").glob("*.c") if p.stem != "ltests")
    sources.extend(lab/"src/lib"/(n+".c") for n in ("lauxlib","lbaselib","lmathlib","ltablib","lstrlib"))
    tool(lab,"cl.exe","/nologo","/TC","/Od","/c","/MP2","/D_CRT_SECURE_NO_WARNINGS",
         "/Iinclude","/Isrc",*sources)
    tool(lab,"lib.exe","/nologo","/machine:x64","/out:ref50.lib",*(f.stem+".obj" for f in sources))


def link_client(lab, args, options):
    # Compile a real Win64 provider boundary. Examine only the published
    # import/export tables, without loading the game, Steam, or this DLL.
    exports = tool(lab,"dumpbin.exe","/nologo","/exports",args.game/"LuaConfig.dll")
    available = set(re.findall(rb"(?m)^\s*\d+\s+[a-fA-F0-9]+\s+[a-fA-F0-9]+\s+(lua_[a-z0-9_]+)\b", exports))
    allowed = {("lua_"+suffix).encode("ascii") for suffix in (
        "gettop", "settop", "pushstring", "pushlstring", "pushnil", "pushnumber",
        "type", "toboolean", "tonumber", "next", "pcall", "rawget", "rawgeti",
        "rawequal", "checkstack")}
    need(allowed<=available,f"Missing public Lua functions: {sorted(allowed-available)}")
    (lab/"game50.def").write_bytes(b"LIBRARY LuaConfig.dll\nEXPORTS\n"+b"\n".join(sorted(allowed))+b"\n")
    tool(lab,"lib.exe","/nologo","/def:game50.def","/machine:x64","/out:game50.lib")
    tool(lab,"cl.exe",*options,"/c","/MP2","/DK5_BUILD_CLIENT34",HERE/"steam33.cpp",HERE/"runtime33.cpp",
         HERE/"scene30.cpp",HERE/"bridge34.cpp")
    objects=["steam33.obj","runtime33.obj","scene30.obj","ownership.obj"]
    tool(lab,"link.exe","/nologo","/dll","/machine:x64","/opt:ref","/out:K5Client34.dll",
         *objects,"bridge34.obj","game50.lib")
    client=lab/"K5Client34.dll"
    imports=tool(lab,"dumpbin.exe","/nologo","/imports",client)
    outgoing=tool(lab,"dumpbin.exe","/nologo","/exports",client)
    symbols=set(re.findall(rb"\b(lua_[a-z0-9_]+)\b",imports))
    need({b"lua_rawget",b"lua_next",b"lua_pcall",b"lua_tonumber"}<=symbols<=allowed and
         b"luaconfig.dll" in imports.lower() and b"lua51" not in imports.lower() and
         b"steam_api" not in imports.lower(), "Bad game client imports")
    names=set(re.findall(rb"K5_API34\s+[^;\n(]*\b(K5[A-Za-z]+(?:34|38))\(", (HERE/"bridge34.hpp").read_bytes()))
    published=set(re.findall(rb"(?m)^\s*\d+\s+[\da-fA-F]+\s+[\da-fA-F]+\s+(\S+)",outgoing))
    need(names==published and {b"K5Open34",b"K5AttachMap38"}<=names and b"K5Offline34" not in published,
         f"Unexpected host contract: {published^names}")
    print(f"CLIENT34 LINK OK Win64 exports={len(names)} LuaConfig={len(symbols)} test_entries=0 hard_steam_imports=0")
    return objects


def play_batches(lab, game, data, marker):
    """Exercise all 36 tactical fixtures via the public client contract.

    The route deliberately mixes stock and custom maps. Each client pair gets
    a fresh strategy snapshot, not a purported legal campaign playthrough.
    """
    from test_campaign27 import generate
    order = [34, 35, 3, 23, 30, 19, 31, 32, 33]
    order += [site for site in range(36) if site not in order]
    covered = {"sync": set(), "deferred": set(), "map": set()}
    batches = 0
    for offset in range(0, len(order), 6):
        sites = order[offset:offset+6]
        # Generate once. Release the entire hex payload before constructing
        # the next one so two six-map batches never coexist in memory.
        payload = generate(game, data, sites)
        for mode in ("sync", "checkpoint" if batches % 2 else "deferred", "map"):
            immediate = mode == "sync"
            group = covered["deferred" if mode == "checkpoint" else mode]
            n = len(sites)
            route = ",".join(map(str, sites))
            need(1 <= n <= 6 and len(set(sites)) == n and group.isdisjoint(sites),
                 f"Duplicate or oversized client batch {route}")
            print(f"PLAY34 checking mode={mode} provinces={route}", flush=True)
            report = tool(lab, lab/"client34check.exe", marker, mode,
                          input_data=payload).decode("utf-8").strip()
            expected = (f"PLAY34 OK sites={n} synchronous={int(immediate)} captures={n} saves={n} "
                        f"invitations=1 seats=2 commands={2*n+(255 if 34 in sites else 0)} mode={mode} "
                        f"retries={int(not immediate)} provinces={route}")
            need(report == expected, f"Unexpected client report {report!r}, expected {expected!r}")
            group.update(sites)
            print(report, flush=True)
        del payload
        batches += 1
    need(all(sites == set(range(36)) for sites in covered.values()), "Incomplete client coverage")
    print(f"PLAY34 COVERAGE OK unique=36 batches={batches} sync=36 deferred=36 "
          f"map=36 captures=108 saves=108 retries={2*batches}", flush=True)


def verify(lab, args):
    reference(lab,args.lua)
    options = ["/nologo", "/std:c++17", "/W4", "/WX", "/utf-8", "/EHsc", "/permissive-", "/O2",
               f"/I{args.owners}/include", f"/I{HERE}", f"/external:I{args.sdk}/public",
               f"/external:I{lab}/include", "/external:W0"]
    for path in (HERE/"test_world20.lua",HERE/"test_points23.lua",HERE/"test_intel35.lua",
                 HERE.parent/"src/K5Brood.scar"):
        (lab/path.name).write_bytes(path.read_bytes())
    packed = lab/"K5Coop19.scar"
    packed.write_bytes(runtime19.script())
    scripts = [packed]
    if not args.source_only:
        runtime19.check(args.data)
        if not args.build:
            deps = args.mods or work.root()/"resources/Mods"
            args.build = fingerprint.label(fingerprint.with_campaign(
                fingerprint.fixed(args.game, deps), args.data.parent.parent))
        scripts = [args.data/runtime19.PATH,args.data/"scar/winconditions/K5Brood.scar",
                   *sorted((args.data/"scenarios/sp").glob("stronghold_*.scar"))]
    tool(lab,"cl.exe",*options,HERE/"test_bridge34.cpp","ref50.lib","/Fe:scar34.exe")
    print(tool(lab,lab/"scar34.exe",*scripts).decode().strip())
    tool(lab,"cl.exe",*options,"/c",args.owners/"src/ownership.cpp")
    objects=link_client(lab,args,options)
    tool(lab,"cl.exe",*options,"/DK5_TEST_CLIENT34",HERE/"bridge34.cpp",HERE/"test_client34.cpp",
         *objects,"ref50.lib","/Fe:client34check.exe")
    if args.source_only and not (args.data/"scenarios/sp/kaurava.map").is_file():
        print("PLAY34 SKIPPED source-only without kaurava.map", flush=True)
    else:
        play_batches(lab, args.game, args.data, args.build or hashlib.sha256(packed.read_bytes()).hexdigest())
    tool(lab,"cl.exe",*options,"/DK5_WITH_LUA","/DK5_PACKED_SCAR34",HERE/"loop19.cpp",
         "ownership.obj","ref50.lib","ws2_32.lib","/Fe:loop50.exe")
    command = [sys.executable,"-B",HERE/"test-network19.py",lab/"loop50.exe","--rounds","50"]
    optional = ["--corpus",args.corpus] if args.corpus else []
    command.extend(optional)
    if args.recorded:
        command.extend(["--recorded",args.recorded])
    if args.build:
        need(re.fullmatch("[0-9a-f]{64}",args.build),"Invalid build id")
        command.extend(["--build",args.build])
    if not args.source_only:
        command.extend(["--data",args.data,"--maps",args.data/"scenarios/sp"])
    print(tool(lab,*command).decode().strip())
    if not args.source_only:
        # Two processes with fresh virtual machines, all five new sites,
        # ordinary provinces, the nine original fortress layouts and reloads.
        for test,inputs in (("fields26",[args.game,args.data,args.build,*optional]),
                            ("campaign27",[args.game,args.data,args.build]),
                            ("duet27",[args.data,args.build,*optional])):
            print(tool(lab,sys.executable,"-B",HERE/("test_"+test+".py"),lab/"loop50.exe",
                       *inputs,timeout=420).decode().strip())


def path(value):
    return Path(value).resolve(strict=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "owners", "sdk", "lua", "data","corpus","mods","recorded"):
        cli.add_argument("--"+name, type=path, required=name not in ("corpus","mods","recorded"))
    cli.add_argument("--source-only",action="store_true")
    cli.add_argument("--build")
    opts = cli.parse_args()
    with work.session("lua50-check") as directory:
        verify(directory, opts)
