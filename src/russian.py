from pathlib import Path
import re
def translated(path):
    orig={}
    for line in path.read_text('utf16').splitlines():
        if line[:8].isdigit() and line[9:].strip():
            i=int(line[:8])-16020000
            v=line[9:].strip()
            if 5000<=i<9999 and '*' not in v and not 5500<=i<=6000:
                orig[i]=v
    result={}
    for file in ('race-ru.txt','combat-ru.txt'):
        from inputs19 import PRIVATE
        for line in (PRIVATE/file).read_text('utf8').splitlines():
            if not line: continue
            start,content=line.split(' ',1)
            for i,v in enumerate(content.split('|'),int(start)):
                assert i not in result and v and not '\t' in v,i
                result[i]=v
    assert orig.keys()==result.keys(),(orig.keys()-result.keys(),result.keys()-orig.keys())
    for i,src in orig.items():
        fmt=lambda v:re.findall(r'%\d+[A-Z]+%',v)
        assert fmt(src)==fmt(result[i]),i
        if src.startswith('- ') and not result[i].startswith('-'):result[i]='- '+result[i]
    return {16020000+i:v for i,v in sorted(result.items())}
