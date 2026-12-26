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
            elif kind == 4 and value[:14] in replacements:
                changed.add(value[:14])
                value=replacements[value[:14]]+value[14:]
            header.extend(struct.pack('<III',tag,kind,len(blob)))
            blob.extend(value)
        return bytes(header+blob)
    payload=patch(template[52:])
    assert len(changed)==3 and len(payload)==len(template)-52+12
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
      353:'Полевой ретранслятор Гвардии',
    })
