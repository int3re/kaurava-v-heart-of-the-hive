"""Localize the seven in-battle controls defined by the standalone Tyranids script.

Only patch UCS identifiers on the original buttons. Preserve all code, line
endings, hotkeys and loaded race behavior in the source installation.
"""
from collections import Counter
import re
from locale7 import original, remap

BUTTONS = {
    b'Influence_FG': (16025447, 16025448),
    b'Influence_Percent': (16025447, 16025448),
    b'Brain_Button': (16028501, 16028502, 16028503, 16028504, 16028505),
}
EXPECTED = Counter({16025447:4,16025448:4,16028501:6,16028502:2,16028503:2,16028504:1,16028505:1})
TOKEN = re.compile(rb'\$(\d{8})\b')
LABEL = re.compile(rb'(?m)^[ \t]*Button_SetTooltip\([ \t]*(\w+)[ \t]*,[^\r\n]*\)')

def _map(b):
    counts=Counter()
    def button(row):
        control=row[1]
        if control not in BUTTONS:
            return row[0]
        def translate(key):
            n=int(key[1])
            if n not in BUTTONS[control]:
                raise ValueError(f'Unrecognized {control} reference {n}')
            counts[n]+=1
            return b'$'+str(remap(n)).encode('ascii')
        return TOKEN.sub(translate,row[0])
    out=LABEL.sub(button,b)
    if counts!=EXPECTED or len(b)!=len(out):
        raise ValueError(f'Incompatible Tyranids tooltips {counts}')
    return out

def build(mods,data,ru,private):
    base=mods/'Tyranids/Tyranids'
    en=original(base/'Locale/English/Tyranids.ucs')
    script=_map((base/'Data/scar/Tyranids.scar').read_bytes())
    for lang,labels in [('Russian',ru),('English',en)]:
        for i in EXPECTED:
            key=remap(i)
            val=labels[i]
            if not val or private[lang].get(key,val)!=val:
                raise ValueError(f'Conflicting {lang} tooltip {key}')
            private[lang][key]=val
    dest=data/'scar/Tyranids.scar'
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(script)

def check(mods,data):
    base=mods/'Tyranids/Tyranids'
    src=(base/'Data/scar/Tyranids.scar').read_bytes()
    b=(data/'scar/Tyranids.scar').read_bytes()
    for lang in ('Russian','English'):
        labels=original(data.parent/'Locale'/lang/'K5.ucs')
        for n in EXPECTED:
            assert labels[remap(n)]
        if lang=='Russian':
            assert all(re.search('[а-яА-Я]',labels[remap(n)]) for n in EXPECTED)
        else:
            en=original(base/'Locale/English/Tyranids.ucs')
            assert all(en[n]==labels[remap(n)] for n in EXPECTED)
    for n,count in EXPECTED.items():
        new=b'$'+str(remap(n)).encode('ascii')
        old=b'$'+str(n).encode('ascii')
        assert b.count(new)==count and old not in b
        b=b.replace(new,old)
    assert b==src
    print('K5 FLEET PASS -',sum(EXPECTED.values()),'tooltip references, 2 languages, byte-perfect code')
