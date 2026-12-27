"""Read the actual .module declarations and local SGA indices for troop models.

With --references, also inspect buildings and the animator fields of unit
and building blueprints. Do not mount any assets or change game settings.

Do not infer a runtime selector from Local.ini. Archive ordering here is the
direct parent list, not a reconstruction of Relic's transitive mount logic.
No extraction, rewrites, login or process access.
"""
from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re
import struct
import zlib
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


def blueprint(blob):
    """Read the specific entity_blueprint_ext/animator field, not arbitrary strings."""
    if len(blob) < 56 or blob[:16] != b'Relic Chunky\r\n\x1a\0' or blob[24:32] != b'DATAAEGD':
        raise ValueError('Invalid blueprint')
    version, block, offset, crc, length = struct.unpack_from('<5I',blob,32)
    content = memoryview(blob)[52:]
    if (version != 1 or offset != 0 or block != length+8 or length != len(content)
            or zlib.crc32(content) != crc):
        raise ValueError('Invalid blueprint body')

    def field(parent, key, kind):
        if len(parent) < 4:
            raise ValueError('Missing field table')
        count, = struct.unpack_from('<I',parent)
        size = 4+12*count
        if size > len(parent):
            raise ValueError('Invalid field count')
        rows = list(struct.iter_unpack('<III',parent[4:size]))
        for i,(tag,typ,at) in enumerate(rows):
            if tag != key:
                continue
            end = rows[i+1][2] if i+1 < count else len(parent)-size
            if typ != kind or not 0 <= at < end <= len(parent)-size:
                raise ValueError('Invalid field')
            return parent[size+at:size+end]
        return None

    # Optional UI label. Some actors have no screen-name entry.
    costring = None
    ui = field(content,0xA279183E,100)
    if ui is not None:
        info = field(ui,0x092474F8,100)
        if info is not None:
            value = field(info,0xF3E31B6E,4)
            if value is not None:
                label = bytes(value[:32]).decode('utf-16-le',errors='ignore').split('\0',1)[0]
                if re.fullmatch(r'\$[1-9][0-9]{0,9}',label):
                    costring = label[1:]
    ext = field(content,0x794AAAA1,100)
    if ext is None:
        return None
    raw = field(ext,0x92B8C01E,3)
    if raw is None:
        return None
    before, end, _ = bytes(raw).partition(b'\0')
    if not end:
        raise ValueError('Invalid animator')
    name = before.decode('ascii').lower().replace('\\','/')
    # For in-memory string lookups only. Never open a path from the blueprint.
    if not re.fullmatch(r'races/[\w -]+/(troops|structures)/[\w /-]+',name):
        return None
    return 'art/ebps/'+name+'.whm', costring


def names(game, mod, keys):
    """Display short localized labels from local files, with no asset export."""
    titles = {}
    if not keys:
        return titles
    for root,filename in ((mod,'Mod/Locale/Russian/K5.ucs'),(game,'Engine/Locale/Russian/Engine.ucs')):
        path = root/filename
        if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            continue
        try:
            if path.stat().st_size > 16*1024**2:
                continue
            with path.open(encoding='utf-16') as strings:
                for line in strings:
                    key,_,label = line.partition('\t')
                    if key not in keys or key in titles:
                        continue
                    label = label.strip()
                    if label.isprintable() and 1 <= len(label) <= 64 and not set('<>$') & set(label):
                        titles[key] = label
        except (OSError, UnicodeError):
            continue
    return titles


def audit(game, mods, race, module='KauravaNative', *, references=False):
    if not re.fullmatch('[a-z0-9_]+',race):
        raise ValueError('Expected race directory such as necrons')
    asset = 'art/ebps/races/'+race+'/'
    prefixes = (asset+'troops/',asset+'structures/') if references else (asset+'troops/',)
    key = 'guard' if race == 'imperial_guard' else race
    attr = 'attrib/ebps/races/'+key+'/'
    variants = defaultdict(list)
    evidence = defaultdict(list)
    read, unsupported, labels = set(), [], {}

    def record(path, owner, size, load):
        # Keep the first definition per RGD name in the direct list. A damaged
        # definition must not make a lower-priority source appear authoritative.
        if path in read:
            return
        read.add(path)
        try:
            if not 0 < size <= 8*1024**2:
                raise ValueError('Unsupported size')
            result = blueprint(load())
        except (ValueError, KeyError, OSError, struct.error, zlib.error):
            unsupported.append(path)
            return
        if result and result[0].startswith(prefixes):
            link, label = result
            evidence[link].append((owner,path))
            if label:
                labels[path] = label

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
            for prefix in (*prefixes,attr) if references else prefixes:
                area = folder/prefix
                if not area.is_dir() or not area.resolve().is_relative_to(folder.resolve()):
                    continue
                for f in sorted(area.rglob('*.rgd' if prefix == attr else '*.whm')):
                    if not f.is_file() or not f.resolve().is_relative_to(folder.resolve()):
                        continue
                    ident = f.relative_to(folder).as_posix().lower()
                    size = f.stat().st_size
                    if prefix == attr:
                        record(ident,name+'/'+path,size,f.read_bytes)
                    else:
                        variants[ident].append((name+'/'+path,'loose',size))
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
                if references and n.startswith(attr) and n.endswith('.rgd'):
                    record(n,archive,raw[-1],lambda: sga.read(n))
                if n.startswith(prefixes) and n.endswith('.whm'):
                    variants[n].append((archive,tier,raw[-1]))
    view = dict(models=dict(sorted(variants.items())),direct=direct,
                missing=missing,indirect=secondary)
    if references:
        words = names(game,base,set(labels.values()))
        # Prefer the base unit over alternate campaign, prisoner or honour variants.
        links = {k:sorted(items,key=lambda pair:(len(pair[1]),pair[1])) for k,items in evidence.items()}
        titles = {}
        for link,items in links.items():
            for _,path in items:
                label = labels.get(path)
                if label in words:
                    titles[link] = words[label]
                    break
        view.update(links=links,titles=titles,unchecked=sorted(unsupported),blueprints=len(read))
    return view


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
    cli.add_argument('--references',action='store_true',
                     help='show buildings and RGD links, including unreferenced troop files')
    args = cli.parse_args()
    view = audit(args.game,args.mods,args.race,references=args.references)
    print('Direct modules:', ', '.join(view['direct']))
    print('Additional dependencies (not ranked):', view['indirect'])
    print('Missing archives:',view['missing'])
    if args.references:
        print('Blueprints checked:',view['blueprints']-len(view['unchecked']),
              'unsupported:',len(view['unchecked']))
    for n,hits in view['models'].items():
        info = ' | '.join(k+' ('+str(size)+')' for k,_,size in hits)
        if args.references:
            refs = view['links'].get(n,[])
            print(n.split('/',4)[4],len(refs),'references',info)
        else:
            print(Path(n).name,info)
    print(sum(v[0][1]=='DE' for v in view['models'].values()),'of',len(view['models']),
          'DE first in direct archive order only')
    if args.race=='necrons':
        print('Lord matches DoWDE and DXP2 Definitive:',compare_lord(args.game))
