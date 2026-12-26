"""Declare a campaign-only target derived from the installed Guard field station."""
from pathlib import Path
import struct
import zlib

path = Path('attrib/ebps/races/guard/structures')
relay = path/'k5_guard_relay.rgd'
def build(source,data):
    template = source.read((path/'guard_tactica.rgd').as_posix())
    assert template[24:32] == b'DATAAEGD'
    assert zlib.crc32(template[52:]) == struct.unpack_from('<I',template,44)[0]
    replacements = {('$69130'+str(k)).encode('utf-16le'):('$1814535'+str(k)).encode('utf-16le') for k in (0,1,3)}
    replacements['$4450160'.encode('utf-16le')]='$18145352'.encode('utf-16le')
    changed = set()
    def patch(raw):
        n = struct.unpack_from('<I',raw)[0]
        origin = 4+12*n
        entries = [struct.unpack_from('<III',raw,4+12*i) for i in range(n)]
        offsets = [e[2] for e in entries]+[len(raw)-origin]
        assert offsets[0]==0 and offsets==sorted(offsets)
        header = bytearray(raw[:4])
        blob = bytearray()
        for i,(tag,kind,start) in enumerate(entries):
            value = raw[origin+start:origin+offsets[i+1]]
            if kind in (100,101) and any(k in value for k in replacements):
                value=patch(value)
            elif kind == 4:
                for original,new in replacements.items():
                    if value.startswith(original + b"\x00\x00"):
                        changed.add(original)
                        value = new + value[len(original):] + bytes((len(original)-len(new))%4)
                        break
            header.extend(struct.pack('<III',tag,kind,len(blob)))
            blob.extend(value)
        return bytes(header+blob)
    payload=patch(template[52:])
    assert len(changed)==4 and len(payload)==len(template)-52+16
    b = bytearray(template[:52])
    struct.pack_into('<I',b,36,len(payload)+8)
    struct.pack_into('<II',b,44,zlib.crc32(payload),len(payload))
    dest=data/relay
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(b+payload)

def install(t):
    t.update({
      320:'Дозор. Город пал! На дороге раненые. Прикройте отход!',
      321:'Дозор. Слышу гусеницы. Ждём колонну из города.',
      322:'Медиков в укрытие! Расчётам занять траншеи!',
      323:'Обе мачты на связи. Батарея, огонь по гребню!',
      324:'Вижу стаю! Они уже в траншеях!',
      325:'Потеряли одну мачту!',
      326:'Обе мачты сбиты! Батарея, вы меня слышите?',
      327:'Нет поправок! Прекратить огонь! К орудиям идут твари!',
      328:'Прямое попадание! Орудие разбито!',
      329:'Последний рубеж у ворот. Держать до конца!',
      330:'Оборвите связь с батареей',
      331:'Уничтожьте два ретранслятора Гвардии у траншей.',
      332:'Каждая мачта передаёт координаты наводчикам. Разрушьте обе, чтобы прекратить обстрел. Для захвата провинции уничтожьте базу.',
      333:'Западный ретранслятор',
      334:'Южный ретранслятор',
      335:'Гвардия потеряла связь с батареей.',
      336:'Уничтожьте отмеченные ретрансляторы у траншей.',
      350:'— Передаёт координаты роя расчёту «Василиска».',
      351:'— Уничтожьте оба ретранслятора, чтобы прекратить обстрел.',
      352:'— Когда база падёт, уцелевшие мачты замолчат.',
      353:'Полевой ретранслятор Гвардии',
    })



def strings(lang):
    if lang == "Russian":
        return {}
    # Do not let the Guard tech-tree string leak into mission equipment.
    voice = (
        "Watch, the city has fallen! Wounded on the road! Cover our retreat!",
        "Watch here. I hear tracks. Waiting for the convoy from the city.",
        "Get the medics under cover! Riflemen to the trenches!",
        "Both relays online. Battery, fire on the ridge!",
        "Brood in sight! They are in the trenches!",
        "We lost a relay!",
        "Both masts are down! Battery, do you read me?",
        "No corrections! Cease fire! They're coming for the guns!",
        "Direct hit! The gun is gone!",
        "Last line at the gate. Hold to the end!",
        "Cut the battery's signal",
        "Destroy both Guard relays by the trenches.",
        "Each relay directs the battery. Destroy both to silence it. Eliminate the base to take the province.",
        "Western relay", "Southern relay", "The Guard lost contact with the battery.",
        "Destroy the marked relays by the trenches.",
    )
    help_text = (
        "– Relays the swarm's position to the Basilisk crew.",
        "– Destroy both relays to silence the gun.",
        "– The masts fall silent when the base falls.",
        "Guard field relay",
    )
    return {**dict(enumerate(voice,18145320)), **dict(enumerate(help_text,18145350))}


def check(data):
    import battle_gear12 as rgd
    data=Path(data)
    blob=(data/relay).read_bytes()
    doc=rgd._read(blob)
    ui=rgd._table(rgd._table(rgd._table(doc)[0xA279183E][1])[0x92474F8][1])
    table=rgd._table(ui[0x4E5C158E][1])
    def num(value):
        assert value[0]==4
        return int(value[1].decode("utf-16le").rstrip("\x00").lstrip("$"))
    ids=[num(table[k]) for k in (0x277F7F59,0x17CDF3BF,0x015BA553)]+[num(ui[0xF3E31B6E])]
    assert ids==list(range(18145350,18145354)) and "$4450160".encode("utf-16le") not in doc
    for lang in ("Russian","English"):
        raw=(data.parent/"Locale"/lang/"K5.ucs").read_text("utf-16")
        texts={int(k):v for k,v in (line.split("\t",1) for line in raw.splitlines())}
        assert all(texts[n] for n in ids)
        assert not any("Боевой штаб" in texts[n] or "Battle Command" in texts[n] for n in ids)
    print("RELAYS PASS - three mission hints and a dedicated title in both languages")
