"""Regression checks for the packaged campaign without launching DE.
Creates an isolated profile in a new scratch directory. Never reads a save.
"""
from pathlib import Path
from unittest.mock import patch
import argparse
import sys
import os
import random

import setup_core as api
import deps16
import bundle
import make_payload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workspace19
import child19

LONG = 'Проверка длинного имени с пробелами и кириллицей'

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
    scratch = Path(os.environ["K5_WORK_ROOT"])
    if (profile != api.long_path(scratch / LONG / api.PROFILE)
            or profile.resolve() != profile or any(profile.iterdir())):
        raise ValueError('Use a new private package test profile')
    expected = len(index['files'])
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
    assert str(expected) in call("verify")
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
    assert len(dirs)==1 and api.verify_files(index,dirs[0],report)==expected
    nochange(lambda:call('remove'))
    before_resume = dirs[0].lstat()
    print("Restore after removal",call('install'))
    assert os.path.samestat(before_resume,dest.lstat()) and not dirs[0].parent.exists()
    assert snap() and fake.read_bytes()==b'local sample' and (other/'marker.txt').read_text()=='never change'
    assert api.verify_files(index,dest,report)==expected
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

def main(build,cache,game=None,work=None):
    if not __debug__:
        raise RuntimeError('Run with Python assertions enabled')
    base = work.absolute() if work is not None else workspace19.root()
    game = game or (Path(os.environ['GAME']) if os.environ.get('GAME') else api.discover())
    if not api.valid(game) or not cache.is_dir():
        raise ValueError('Provide the DE directory and an offline dependency cache')
    if any(base.resolve().is_relative_to(p.resolve()) for p in (game, build, cache)):
        raise ValueError('Keep package scratch outside the source trees')
    test_codec()
    index=api.read(build/'build.json')
    with workspace19.session('package-clean', base=base) as tmp, \
            patch.dict(os.environ, {'K5_WORK_ROOT': str(tmp)}), \
            patch.object(deps16, 'subprocess', child19.Proxy(tmp)), \
            patch.object(deps16, '_fetch', side_effect=AssertionError('unexpected network request')):
        profile=api.long_path(tmp / LONG / api.PROFILE)
        profile.mkdir(parents=True)
        assert profile.resolve()==profile
        test_live(index,build/bundle.PACK,game,cache,profile,lambda s:None)
if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('build', type=Path)
    cli.add_argument('cache', type=Path)
    cli.add_argument('--game', type=Path)
    cli.add_argument('--work', '-work', type=Path)
    main(**vars(cli.parse_args()))
