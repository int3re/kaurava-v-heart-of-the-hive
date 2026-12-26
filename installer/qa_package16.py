"""Regression checks for the packaged campaign without launching DE.
Creates an isolated profile in a new scratch directory. Never reads a save.
"""
from pathlib import Path
import tempfile
import json
import hashlib
import sys
import os
import random

import setup_core as api
import deps16
import bundle
import make_payload

def failure(fn,types=(ValueError,RuntimeError,FileNotFoundError,FileExistsError)):
    try:fn()
    except types:return
    raise AssertionError('unexpected success')

def test_codec():
    r=random.Random(1616)
    count=0
    for n in (1,5,24,32,49,288,2341,42451):
        base=r.randbytes(n)
        for out in (base,base[::-1],base[:n//2]+b'K5'+base[n//2:],base*2,b'\0'*n,r.randbytes(210)):
            delta=make_payload.delta(base,out)
            assert bundle.rebuild(base,delta,len(out))==out
            failure(lambda:bundle.rebuild(base,delta,len(out)+1))
            count+=1
    for path in ('../save.txt','C:'+'/data.fda','Mod/../file.dds','/Mod/data.dds','Mods/a.exe','Mod/Data/./a.rgd','a/. /test.ai'):
        failure(lambda:bundle.validate_path(path))
    print("Codec PASS",count,"pairs, 7 rejected paths")

def test_live(index,payload,game,offline,profile,report):
    def call(action,stop=lambda:None,source=payload,offline=offline):
        return api.operate(action,game,offline,report,profile,index,source,stop=stop)
    def running():
        raise RuntimeError("game running")
    def snap():
        return deps16.tree_hash(profile)
    def nochange(fn):
        first=snap()
        failure(fn)
        assert snap()==first
    mods=profile/'Mods'
    dest=mods/bundle.MOD
    fake=profile/'Profiles'/'Test'/'Singleplayer'/'SaveGames'/'sentinel.dat'
    fake.parent.mkdir(parents=True)
    fake.write_bytes(b'local sample')
    nochange(lambda:call("verify"))
    nochange(lambda:call("install",stop=running))
    broken=profile/'truncated.k5'
    broken.write_bytes(b'broken')
    nochange(lambda:call("install",source=broken))
    other=mods/'OtherMod'
    other.mkdir(parents=True)
    (other/'marker.txt').write_text('never change')
    print("Clean",call('install'))
    before=snap()
    print("Existing",call('install'))
    assert snap()==before
    assert "690" in call("verify")
    nochange(lambda:call("remove",stop=running))
    key=dest/'k5-build.txt'
    orig=key.read_bytes()
    key.write_bytes(b"edited")
    for action in ('verify','remove','install'):
        nochange(lambda:call(action))
    key.write_bytes(orig)
    free=mods/'FreeUI/FreeUI.module'
    orig=free.read_bytes()
    free.write_bytes(b"custom")
    nochange(lambda:call('install'))
    nochange(lambda:call('verify'))
    free.write_bytes(orig)
    print("Archive",call('remove'))
    assert not dest.exists() and all((mods/n).is_dir() for n in deps16.NAMES)
    dirs=list((profile/'KauravaV-Backups').glob('*/KauravaNative'))
    assert len(dirs)==1 and api.verify_files(index,dirs[0],report)==690
    nochange(lambda:call('remove'))
    print("Restore after removal",call('install',offline=None))
    assert snap() and fake.read_bytes()==b'local sample' and (other/'marker.txt').read_text()=='never change'
    assert api.verify_files(index,dest,report)==690
    print("Profile PASS. Installed, repeated, blocked 10 changes, removed, restored. Control files preserved.")
    twin=profile/'scratch'
    twin.mkdir()
    folder=twin/bundle.MOD
    folder.mkdir()
    (folder/'flag.txt').write_bytes(b"new")
    nochange(lambda:api.publish(profile,[folder],lambda:None))
    (mods/bundle.MOD).rename(twin/'validated')
    failure(lambda:api.publish(profile,[folder],running))
    assert not dest.exists()
    assert len(list(profile.glob('K5-rollback-*/KauravaNative/flag.txt')))==1
    assert fake.read_bytes()==b'local sample'
    print("Partial publish rollback PASS")

def main(build,cache):
    test_codec()
    game=api.discover()
    index=api.read(build/'build.json')
    root=api.long_path(Path(tempfile.gettempdir()).resolve())
    assert api.valid(game)
    with tempfile.TemporaryDirectory(prefix='Тест мода 16 ',dir=root) as tmp:
        profile=Path(tmp)/'Проверка длинного имени с пробелами и кириллицей'/api.PROFILE
        profile.mkdir(parents=True)
        assert profile.resolve()==profile
        test_live(index,build/bundle.PACK,game,cache,profile,lambda s:None)
if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
