"""Place Russian strings in a separate, mod-local UCS range.

The dependency's Russian UCS contains English entries. References in RGD are
UTF-16LE and have fixed width. Do not edit the dependency or replace strings
in unrelated models, actions or AI data.
"""
import re,struct,zlib
from pathlib import Path
ID=re.compile(rb'\$\x00((?:[0-9]\x00){8})(?=\x00\x00)')
OFFSET=2400000
def remap(num):
    return num+OFFSET
def original(source):
    raw=source.read_text('utf16')
    return {int(line[:8]):line[9:].strip() for line in raw.splitlines() if line[:8].isdigit()}
def override(mods,data,ru):
    root=mods/'Tyranids/Tyranids'
    en=original(root/'Locale/English/Tyranids.ucs')
    seen=set()
    files=0
    def patch(m):
        key=int(m[1][::2])
        if key not in ru:return m[0]
        seen.add(key)
        return ('$'+str(remap(key))).encode('utf-16-le')
    for f in (root/'Data/attrib').rglob('*.rgd'):
        b=f.read_bytes()
        new=ID.sub(patch,b)
        if new==b:continue
        assert b[24:32]==b'DATAAEGD' and len(new)==len(b)
        prev,length=struct.unpack_from('<II',b,44)
        assert length==len(b)-52 and prev==zlib.crc32(b[52:]),f
        dest=data/f.relative_to(root/'Data')
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(new[:44]+struct.pack('<I',zlib.crc32(new[52:]))+new[48:])
        files+=1
    assert {16026140,16025435}<=seen
    print('K5 UCS',len(seen),'unique references,',files,'localized blueprints')
    return {'Russian':{remap(n):ru[n] for n in seen},
            'English':{remap(n):en.get(n) or original(root/'Locale/Russian/Tyranids.ucs')[n] for n in seen}}
