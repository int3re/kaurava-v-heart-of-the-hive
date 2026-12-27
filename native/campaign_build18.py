"""Read-only comparison of local game and mod content before a lab invitation.

A label is a compatibility check, not an account identifier or proof of trust.
No registry discovery, profile enumeration, remote paths or networking.
"""
from pathlib import Path
import hashlib
import os
import re
import stat

CORE=("W40k.exe","SimEngine.dll","Engine/Engine.sga")+tuple(
    item for module in ("DXP3","DXP2","WXP","W40k")
    for item in (module+".module",module+"Mod.dll",module+"/"+module+"Data.sga"))
DEPS=("FreeUI","Tyranids_Art","Tyranids")
FORMAT=b"K5-campaign-content-v1\0"


def io_root(path):
    """Use the Windows extended file API without changing relative content keys."""
    path=Path(path)
    if os.name!="nt" or str(path).startswith("\\\\?\\"):
        return path
    # Steam library folders and test roots can exceed MAX_PATH when combined
    # with the original sound bank filenames. Never resolve a module symlink.
    full=os.path.abspath(path)
    if not re.match(r"^[A-Za-z]:\\",full):
        return path
    return Path("\\\\?\\"+full)


def regular(path):
    info=path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:
        raise ValueError("unexpected link in module")
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValueError("unexpected file type")
    return info


def digest(path):
    before=regular(path)
    with path.open("rb") as stream:
        result=hashlib.file_digest(stream,"sha256").hexdigest()
    after=regular(path)
    if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):
        raise ValueError("content changed while reading")
    return result


def combine(rows):
    h=hashlib.sha256(FORMAT)
    seen=set()
    for path,sha in sorted(rows):
        if not path or path in seen or "\0" in path or not re.fullmatch("[0-9a-f]{64}",sha):
            raise ValueError("invalid or duplicate content key")
        seen.add(path)
        h.update(path.encode("utf8")+b"\0"+bytes.fromhex(sha))
    if not seen:
        raise ValueError("no content")
    return h.hexdigest()


def folder(directory,mod):
    directory=io_root(directory)
    regular(directory)
    pending=[directory]
    entries=[]
    while pending:
        for path in pending.pop().iterdir():
            if stat.S_ISDIR(regular(path).st_mode):
                pending.append(path)
            else:
                entries.append((path.relative_to(directory).as_posix().casefold(),digest(path)))
    if mod.casefold()+".module" not in {k for k,_ in entries} or len(entries)<2:
        raise ValueError("missing module or data: "+mod)
    return combine(entries)


def fixed(game,mods):
    game,mods=io_root(game),io_root(mods)
    regular(game)
    regular(mods)
    for name in ("Engine","DXP3","DXP2","WXP","W40k"):
        regular(game/name)
    groups={"DE":combine((name.casefold(),digest(game/name)) for name in CORE)}
    for name in DEPS:
        groups[name]=folder(mods/name,name)
    module=(mods/"Tyranids"/"Tyranids.module").read_bytes()
    if re.search(rb"(?im)^[ \t]*RequiredMod\.\d+\s*=\s*objective_points_ss\s*$",module):
        groups["objective_points_SS"]=folder(mods/"objective_points_SS","objective_points_SS")
    return groups


def with_campaign(groups,stage):
    stage=io_root(stage)
    if not (stage/"k5-build.txt").is_file() or not (stage/"Mod/Data/scar/winconditions/K5Brood.scar").is_file():
        raise ValueError("not a campaign stage")
    return dict(groups,KauravaNative=folder(stage,"KauravaNative"))


def differences(left,right):
    return sorted(k for k in set(left)|set(right) if left.get(k)!=right.get(k))


def label(groups):
    if not {*DEPS,"KauravaNative","DE"}<=set(groups):
        raise ValueError("incomplete campaign comparison")
    return combine(groups.items())
