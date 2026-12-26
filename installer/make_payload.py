"""Build a test payload against the exact local game and its installed data.
No downloads. The index is included in the setup program, not read from the ZIP.
"""
from pathlib import Path
import re, json, os, sys, struct, zipfile, hashlib
from collections import Counter
import bundle
from bundle import digest, validate_path
from sga import SGA
import deps16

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

def build(mod,dest,game,mods):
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
                if rel.endswith('.scar') and 'K5Brood.scar' not in rel:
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
    (dest/'build.json').write_text(json.dumps(index,sort_keys=True,ensure_ascii=True,indent=1)+'\n','ascii')
if __name__=='__main__':
    build(Path(sys.argv[1]).absolute(),Path(sys.argv[2]).absolute(),Path(os.environ['GAME']),
          Path(os.environ['APPDATA'])/'Relic Entertainment/Dawn of War/Mods')
