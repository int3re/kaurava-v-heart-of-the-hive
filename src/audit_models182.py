"""Read the actual .module declarations and local SGA indices for troop models.

Do not infer a runtime selector from Local.ini. Archive ordering here is the
direct parent list, not a reconstruction of Relic's transitive mount logic.
No extraction, rewrites, login or process access.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re
from sga import SGA


def manifest(path):
    raw = path.read_text('utf-8-sig',errors='replace')
    pairs = re.findall(r'(?im)^\s*([a-z0-9_.]+)\s*=\s*([^;\r\n]+)',raw)
    return {k.lower():v.strip() for k,v in pairs}


def sequence(data, key):
    slots = [(int(k[len(key)+1:]),v) for k,v in data.items()
             if k.startswith(key+'.') and k[len(key)+1:].isdigit()]
    return [v for i,v in sorted(slots)]


def local(directory, relative):
    pieces = relative.replace('\\','/').split('/')
    if not all(re.fullmatch(r'[\w -]+',p) for p in pieces):
        raise ValueError('Unsafe module path')
    path = directory.joinpath(*pieces)
    if not path.resolve().is_relative_to(directory.resolve()):
        raise ValueError('Linked folder outside module')
    return path


def audit(game, mods, race, module='KauravaNative'):
    if not re.fullmatch('[a-z0-9_]+',race):
        raise ValueError('Expected race directory such as necrons')
    prefix = 'art/ebps/races/'+race+'/troops/'
    variants = defaultdict(list)
    missing = []
    secondary = {}
    base = local(mods,module)
    declared = manifest(base/(module+'.module'))
    direct = [module,*sequence(declared,'requiredmod')]
    for name in direct:
        root = local(mods,name)
        if not (root/(name+'.module')).is_file():
            root = game
        if not re.fullmatch(r'[\w -]+',name):
            raise ValueError('Invalid module')
        config = manifest(root/(name+'.module'))
        src = local(root,config['modfolder'])
        children = [q for q in sequence(config,'requiredmod')
                    if q.lower() not in {x.lower() for x in direct}]
        if children:
            secondary[name] = children
        for path in sequence(config,'datafolder'):
            if '%' in path:
                continue
            folder = local(src,path)
            if not (folder/prefix).is_dir():
                continue
            for f in (folder/prefix).rglob('*.whm'):
                if f.resolve().is_relative_to(folder.resolve()):
                    variants[f.relative_to(folder).as_posix().lower()].append(
                        (name+'/'+path,'loose',f.stat().st_size))
        for archive in sequence(config,'archivefile'):
            if '%' in archive or re.search('music|sound|texture|speech',archive,re.I):
                continue
            file = local(src,archive).with_suffix('.sga')
            if not file.is_file():
                missing.append(file.name)
                continue
            sga = SGA(file)
            tier = 'DE' if archive.lower().endswith('-definitive') else (
                'High' if archive.lower().endswith('-high') else 'data')
            for n,raw in sga.files.items():
                if n.startswith(prefix) and n.endswith('.whm'):
                    variants[n].append((archive,tier,raw[-1]))
    return dict(models=dict(sorted(variants.items())),direct=direct,
                missing=missing,indirect=secondary)


def compare_lord(game):
    # Compare model and animation graph separately, without writing either.
    override = SGA(game/'DoWDE/DoWDE.sga')
    parent = SGA(game/'DXP2/DXP2Data-Whm-Definitive.sga')
    out = {}
    for ext in ('.whm','.whe'):
        n = 'art/ebps/races/necrons/troops/necron_lord'+ext
        if n in override.files and n in parent.files:
            out[ext] = sha256(override.read(n)).digest() == sha256(parent.read(n)).digest()
    return out


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('game',type=Path)
    cli.add_argument('mods',type=Path)
    cli.add_argument('--race',default='necrons')
    args = cli.parse_args()
    view = audit(args.game,args.mods,args.race)
    print('Direct modules:', ', '.join(view['direct']))
    print('Additional dependencies (not ranked):', view['indirect'])
    print('Missing archives:',view['missing'])
    for n,hits in view['models'].items():
        print(Path(n).name,' | '.join(k+' ('+str(size)+')' for k,_,size in hits))
    print(sum(v[0][1]=='DE' for v in view['models'].values()),'of',len(view['models']),
          'DE first in direct archive order only')
    if args.race=='necrons':
        print('Lord matches DoWDE and DXP2 Definitive:',compare_lord(args.game))
