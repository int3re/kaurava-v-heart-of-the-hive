"""Build a test payload against the exact local game and its installed data.
No downloads. The index is included in the setup program, not read from the ZIP.
"""
from pathlib import Path
import argparse
import re, json, os, sys, struct, zipfile, hashlib
from collections import Counter
import bundle
from bundle import digest, validate_path
from sga import SGA
import deps16

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import workspace19

def delta(base,data,*,compact=False):
    if base==data:
        return bundle.MAGIC+struct.pack("<II",0,len(data))
    # Match common stretches at any shift. The comparison below is exact.
    stride=5 if compact else (24 if len(base)<1000000 else 48)
    ix={}
    for offset in range(0,len(base)-stride+1,1 if compact else stride):
        ix.setdefault(base[offset:offset+stride],offset)
    pos=start=0
    patch=bytearray(bundle.MAGIC)
    def literal(left,right):
        if left<right:
            patch.extend(struct.pack('<II',0xffffffff,right-left))
            patch.extend(data[left:right])
    while pos+stride<=len(data):
        at=ix.get(data[pos:pos+stride])
        if at is None:
            pos+=1
            continue
        lead=0
        while lead<at and pos-lead>start and base[at-lead-1]==data[pos-lead-1]:
            lead+=1
        length=stride
        maxlen=min(len(data)-pos,len(base)-at)
        for step in (8192,512,32,1):
            while length+step<=maxlen and base[at+length:at+length+step]==data[pos+length:pos+length+step]:
                length+=step
        literal(start,pos-lead)
        patch.extend(struct.pack('<II',at-lead,length+lead))
        pos+=length
        start=pos
    literal(start,len(data))
    return bytes(patch)

def aliases(name):
    yield name
    # Keep local donor dependencies explicit for both additions. In
    # particular never ship the original Carnifex motion tree as a raw file.
    if name.startswith("attrib/research/zz_k5_"):
        yield "attrib/research/tyranids_hivetyrant_carapace_research.rgd"
    if name.startswith("art/ebps/races/tyranids/troops/"):
        for variant,donor in (("zz_k5_tervigon","carnifex_skiller"),("k5hierophant","biovore")):
            if "/"+variant+"." in name:
                yield name.replace("/"+variant+".","/"+donor+".")
    if name.startswith("attrib/") and name.endswith(".rgd"):
        parent,stem=name.rsplit("/",1)
        change={"zz_k5_hierophant.rgd":"tyranids_biovores.rgd",
                "zz_k5_hierophant_squad.rgd":"tyranids_squad_biovores.rgd",
                "zz_k5_hierophant_gun_l.rgd":"tyranids_venom_canon_carnifex.rgd",
                "zz_k5_hierophant_gun_r.rgd":"tyranids_venom_canon_carnifex.rgd",
                "zz_k5_hierophant_talons.rgd":"tyranids_sct_talons_high_hivetyrant.rgd",
                "zz_k5_tervigon.rgd":"tyranids_carnifex_skiller.rgd",
                "zz_k5_tervigon_squad.rgd":"tyranids_squad_carnifex_skiller.rgd"}
        if stem in change:
            yield parent+"/"+change[stem]
    for old,new in (('/k5c_','/'),('/k5synapse.','/capillarytower.'),('/k5nursery.','/elitehive.'),
            ('/k5titan_fe','/hivetyrant'),('/k5_frontend.','/tyranids_frontend.'),
            ('/k5_wargear.','/tyranids_frontend.'),('/k5_aux_tyranids_','/tyranids_'),
            ('/tyranids_squad_k5nis_lord.','/tyranids_squad_hive_tyrant_hg_dxp3.'),
            ('/tyranids_squad_k5nis_','/tyranids_squad_'),('/k5_','/')):
        if old in name:
            yield name.replace(old,new)
    if name.startswith('attrib/ebps/environment/k5/'):
        yield 'attrib/ebps/environment/paradise/tropical_fern01.rgd'
    if name.startswith('scenarios/sp/4p_k5_') and name.endswith('.sgb'):
        yield 'scenarios/sp/4p_gurmuns_pass.sgb'
    if name.endswith('/k5nursery.rsh'):
        yield 'art/ebps/races/tyranids/texture_share/elitehive.rsh'

class Local(bundle.Inputs):
    def __init__(self,game,trees):
        super().__init__(game,trees)
        self.db['DXP3']=SGA(game/'DXP3/DXP3Data.sga')
    def find(self,name):
        if not name.startswith("Mod/Data/"):
            return None
        name=name[len("Mod/Data/"):].lower()
        if name == bundle.POINT_OP:
            raise ValueError("Personal Objective Points overlay present. Build with include_op=False.")
        if name == bundle.LIVING_RSH:
            # Generated material. The generic /k5_ alias must not attach an
            # unrelated local lacunae.rsh as a new installation dependency.
            return None
        if name in bundle.SPECIAL:
            return bundle.SPECIAL[name]
        for candidate in aliases(name):
            for key,tree in bundle.DEPS.items():
                if (self.trees[tree]/tree/'Data'/candidate).is_file():
                    return key,candidate
            if candidate in self.db['DXP3'].files:
                return 'DXP3',candidate
        return None

def add(pack,ident,b):
    if ident in pack.NameToInfo:
        return
    info=zipfile.ZipInfo(ident,(2026,12,26,0,0,0))
    info.compress_type=zipfile.ZIP_STORED if b[:4]==b"\x1aE\xdf\xa3" else zipfile.ZIP_DEFLATED
    info.external_attr=0o600<<16
    pack.writestr(info,b)

def _assemble(mod,dest,game,mods):
    if not ((mod/'k5-build.txt').read_text('ascii').strip() in bundle.BUILD_MARKERS and
          ('UIName = '+bundle.TITLE) in (mod/'KauravaNative.module').read_text('ascii')):
        raise RuntimeError("wrong release")
    if mod.name!=bundle.MOD or dest.resolve().is_relative_to(mod.resolve()):
        raise RuntimeError('invalid root')
    dest.mkdir(parents=True,exist_ok=True)
    inputs=Local(game,{n:mods/n for n in deps16.NAMES})
    destpack=dest/bundle.PACK
    if destpack.exists() or (dest/'build.json').exists():
        raise FileExistsError('use a new empty release directory')
    rows=[]
    seen=Counter()
    forbid=[os.environ['USERPROFILE'],str(Path.cwd()),"\\AppData\\","K5Hive15_","K5FortQA",
            "K5FortProbe_","K5Push15","K5Drive16","K5LabContext","K5GateQA","qa15.marker"]
    with zipfile.ZipFile(destpack,'x') as out:
        for path in sorted(mod.rglob('*')):
            if path.resolve()!=path.absolute() or deps16._linked(path):
                raise ValueError('link')
            if not path.is_file():
                continue
            rel=validate_path(path.relative_to(mod).as_posix())
            if rel.lower() in ("mod/data/attrib/ebps/races/tyranids/structures/k5_queen_nest.rgd",
                               "mod/data/attrib/ebps/races/tyranids/structures/k5_synapse_node.rgd"):
                raise ValueError("Old Tyranid build-menu entry in release tree")
            b=path.read_bytes()
            if any(w.encode('utf8') in b or w.encode('utf-16le') in b for w in forbid):
                raise ValueError('unsafe payload '+rel)
            rec={'file':rel,'size':len(b),'sha':digest(b)}
            src=inputs.find(rel)
            if src:
                srcb=inputs.read(*src)
                rec['input']=[*src,digest(srcb)]
                srcb=bundle.patch_base(src[0],srcb)
                diff=delta(srcb,b,compact=src[0]=="Engine")
                if bundle.rebuild(srcb,diff,len(b))!=b:
                    raise ValueError('diff failed '+rel)
                b=diff
                seen[src[0]]+=1
            else:
                if rel.lower().endswith('.scar'):
                    if rel == 'Mod/Data/scar/K5Coop19.scar':
                        from src import runtime19
                        if b != runtime19.script():
                            raise ValueError('unexpected battle API data')
                    elif rel != 'Mod/Data/scar/winconditions/K5Brood.scar':
                        raise ValueError('raw scenario '+rel)
                seen["new"]+=1
            rec['item']=digest(b)
            add(out,rec['item'],b)
            del b
            rows.append(rec)
            if len(rows)%150==0:print("packed",len(rows),flush=True)
    index={'version':bundle.VERSION,'format':1,'name':bundle.MOD,'bytes':destpack.stat().st_size,
           'payload':deps16.checksum(destpack).lower(),'files':rows}
    bundle.validate_index(index)
    print("files",len(rows),seen,"blocks",len({q['item'] for q in rows}),index['bytes'],index['payload'],flush=True)
    if not all(seen[k] for k in ("DXP3","T","A","F","Engine")):
        raise ValueError('missing originals')
    with (dest/'build.json').open('x',encoding='ascii') as marker:
        marker.write(json.dumps(index,sort_keys=True,ensure_ascii=True,indent=1)+'\n')


def _publish(stage, dest):
    """Prefer one rename. Retain the old CLI's existing delivery-directory case."""
    manifest = stage / 'build.json'
    package = stage / bundle.PACK
    workspace19._simple(manifest, directory=False)
    workspace19._simple(package, directory=False)
    idx = json.loads(manifest.read_text('ascii'))
    bundle.validate_index(idx)
    if (set(stage.iterdir()) != {manifest, package} or package.stat().st_size != idx['bytes']
            or deps16.checksum(package).lower() != idx['payload']):
        raise ValueError('Package changed before publication')
    workspace19._absolute(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    workspace19._absolute(dest)
    if not os.path.lexists(dest):
        stage.rename(dest)
        return
    original = dest.lstat()
    files = [(package, package.lstat(), idx['payload']),
             (manifest, manifest.lstat(), deps16.checksum(manifest).lower())]
    try:
        for src, _, digest in files:
            target = dest / src.name
            workspace19._absolute(dest)
            if not os.path.samestat(original, dest.lstat()):
                raise FileExistsError('Delivery directory changed')
            if os.path.lexists(target):
                # A hard stop after the first rename can leave a single file.
                # Resume only if the rebuilt output matches it byte for byte.
                current = workspace19._simple(target, directory=False)
                if (current.st_size != src.stat().st_size
                        or deps16.checksum(target).lower() != digest
                        or not os.path.samestat(current, target.lstat())):
                    raise FileExistsError('Existing delivery file differs')
                continue
            src.rename(target)  # On Windows this refuses to overwrite a competing file.
    except BaseException:
        for src, identity, digest in reversed(files):
            target = dest / src.name
            if not os.path.lexists(src) and os.path.lexists(target):
                workspace19._absolute(dest)
                item = workspace19._simple(target, directory=False)
                if (os.path.samestat(original, dest.lstat()) and os.path.samestat(identity, item)
                        and deps16.checksum(target).lower() == digest):
                    target.rename(src)
        raise


def build(mod, dest, game, mods=None, *, work=None):
    """Assemble privately. A rejected or interrupted candidate is disposable."""
    mod, game = Path(mod).absolute(), Path(game).absolute()
    dest = workspace19._absolute(Path(dest).absolute())
    parent = workspace19.root(Path(work).absolute() if work is not None else None)
    if mods is None:
        mods = os.environ.get('K5_MODS_ROOT', parent / 'resources/Mods')
    mods = Path(mods).absolute()
    sources = (mod, game, mods)
    if (dest.drive != parent.drive or dest == parent
            or any(dest.is_relative_to(parent / path) for path in
                   ('current', 'resources', 'verified-before-publish', 'temp/payload'))
            or any(dest.is_relative_to(p.resolve()) or parent.is_relative_to(p.resolve())
                   or p.resolve().is_relative_to(parent / 'temp/payload') for p in sources)):
        raise ValueError('Use a separate delivery directory on the K5 work volume')
    if all(os.path.lexists(dest / name) for name in (bundle.PACK, 'build.json')):
        raise FileExistsError('Use a new delivery directory')
    if not all((mods / name).is_dir() for name in deps16.NAMES):
        raise ValueError('Provide the read-only dependency modules with --mods')
    with workspace19.session('payload', base=parent) as scratch:
        staged = scratch / 'candidate'
        _assemble(mod, staged, game, mods)
        _publish(staged, dest)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mod', type=Path)
    cli.add_argument('dest', type=Path)
    cli.add_argument('--game', type=Path, default=os.environ.get('GAME'), required=not os.environ.get('GAME'))
    cli.add_argument('--mods', type=Path, help='defaults to K5_MODS_ROOT or K5_WORK_ROOT/resources/Mods')
    cli.add_argument('--work', '-work', type=Path)
    build(**vars(cli.parse_args()))
