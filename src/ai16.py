"""Resolve one old AI unit name from the installed Definitive Edition SBP."""
from pathlib import Path
import re
import os

REL = Path("ai/races/necron_race/info/necronunitstats.ai")
SQUAD = 'necron_restored_monolith_illusion_squad'
LEGACY = 'necron_restored_monolith_grand_illusion'
CURRENT = 'necron_restored_monolith_gi'

def _patched(mods):
    import gfx
    roster = gfx.a.read('attrib/sbps/races/necrons/'+SQUAD+'.rgd')
    path='ebps/races/necrons/troops/'+CURRENT
    if not (path.replace('/','\\')+'.lua').encode('ascii') in roster or 'attrib/'+path+'.rgd' not in gfx.a.files:
        raise ValueError('Monolith illusion blueprint changed in this edition')
    src=(mods/'Tyranids/Tyranids/Data'/REL).read_bytes()
    target = b'sbp_name = "'+SQUAD.encode()+b'"'
    old = b'ebp_name = "'+LEGACY.encode()+b'"'
    new = b'ebp_name = "'+CURRENT.encode()+b'"'
    hit = re.search(re.escape(target)+rb'\s*,\s*('+re.escape(old)+b'|'+re.escape(new)+b')',src)
    if src.count(target)!=1 or not hit:
        raise ValueError('Unexpected Monolith AI declaration')
    return src[:hit.start(1)] + new + src[hit.end(1):]

def build(mods,data):
    dest=data/REL
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(_patched(mods))

def check(mods,data):
    from sga import SGA
    import gfx
    assert (data/REL).read_bytes()==_patched(mods)
    game=Path(os.environ['GAME'])
    base=mods/'Tyranids/Tyranids/Data'
    # SBPs and EBPs are distinct namespaces. Do not mask a missing actor
    # because similarly named weapons, FX or squads happen to exist.
    names={x:set() for x in ('ebp','sbp')}
    for code in ('DXP3','DXP2','WXP','W40k'):
        db=gfx.a if code=='DXP3' else SGA(game/code/(code+'Data.sga'))
        for key in db.files:
            if key.startswith(('attrib/ebps/','attrib/sbps/')) and key.endswith('.rgd'):
                names[key[7:10]].add(key.rsplit('/',1)[1][:-4])
    tables={}
    for layer in (base,data):
        for kind,pool in names.items():
            pool.update(p.stem.lower() for p in (layer/'attrib'/(kind+'s')).rglob('*.rgd'))
        for p in (layer/'ai/races').rglob('*stats.ai'):
            tables[p.relative_to(layer).as_posix().lower()]=p
    count=0
    for p in tables.values():
        text=re.sub(r'--\[\[.*?\]\]|--[^\n]*','',p.read_text('latin1'),flags=re.S)
        for kind,name in re.findall(r'(ebp|sbp)_name\s*=\s*"([^"]+)"',text):
            assert name.lower() in names[kind],(p.name,kind,name)
            count+=1
    assert count>100 and len(tables)>=10 and tables[REL.as_posix()]==data/REL
    print('K5 AI PASS -',len(tables),'faction tables,',count,'unit references, DE illusion EBP')
