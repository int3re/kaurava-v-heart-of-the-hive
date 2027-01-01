"""Data-only Kaurava V payload. Restore local game and mod patches without
including a full retail archive or a third-party mod in the test package.
"""
from pathlib import Path
from hashlib import sha256
import hashlib
import re
import struct
import zipfile

from sga import SGA

PACK = "Heart-of-the-Hive.k5"
MOD = "KauravaNative"
TITLE = "Kaurava V - Heart of the Hive"
VERSION = "0.21.2-preview.1"
BUILD_MARKERS = {VERSION, "0.21.2 preview"}
KINDS = {".rgd",".dds",".tga",".whm",".fda",".rat",".ter",".lua",".whe",".scar",
         ".race",".events",".sgb",".gfx",".rtx",".rsh",".webm",".ucs",".txt",".module",
         ".map",".mmcamp",".screen",".teamcolour",".ai"}
DEPS = {"T":"Tyranids","A":"Tyranids_Art","F":"FreeUI"}
MAGIC = b"K5D1"
MAX_BYTES = 250 * 1024**2
def digest(b):
    return sha256(b).hexdigest()

def validate_path(rel):
    if (not re.fullmatch(r"[a-zA-Z0-9._ ()/-]{1,204}",rel) or
        any(not p or p.strip(" .")!=p for p in rel.split("/")) or
        Path(rel).suffix.lower() not in KINDS):
        raise ValueError("Недопустимый путь в списке файлов")
    return rel

def rebuild(source,delta,size):
    if not delta.startswith(MAGIC) or size<0 or size>MAX_BYTES:
        raise ValueError("Неверное описание разницы файлов")
    out=bytearray()
    cursor=4
    while cursor < len(delta):
        start,length=struct.unpack_from("<II",delta,cursor)
        cursor+=8
        if not length or len(out)+length>size:
            raise ValueError("Неверная длина участка")
        if start==0xffffffff:
            piece=delta[cursor:cursor+length]
            cursor+=length
        else:
            piece=source[start:start+length]
        if len(piece)!=length:
            raise ValueError("Неполный участок файла")
        out.extend(piece)
    if len(out)!=size:
        raise ValueError("Неполный результат сборки")
    return bytes(out)

MENU = "art/ui/screens/mainmenu.screen"
REINFORCE = "art/ui/swf/reinforcescreen.gfx"
AUTORESOLVE = "art/ui/swf/autoresolve.gfx"
CAMPAIGN_PAGES = ("art/ui/screens/metamapcampaignnugget.screen", "art/ui/swf/campaignnugget.gfx",
                  "art/ui/screens/metamapmaphistory.screen", "art/ui/swf/history.gfx")
POINT_WHE = frozenset("art/ebps/environment/gameplay/" + name + ".whe"
                      for name in ("strategic_point", "strategic_objective", "relic"))
NPC = {"attrib/ebps/races/npc/structures/k5_queen_nest.rgd":
       "attrib/ebps/races/tyranids/structures/tyranids_xeno_hive.rgd",
       "attrib/ebps/races/npc/structures/k5_synapse_node.rgd":
       "attrib/ebps/races/tyranids/structures/tyranids_capillary_tower.rgd"}
POINT_WHM = frozenset(path[:-4]+".whm" for path in POINT_WHE)
POINT_OP = "art/ebps/environment/gameplay/strategic_point_op.whe"
# Both the playable structure and its scenery variant must reconstruct
# from the same verified Tyranids_Art file. Never fall back to a raw WHM.
STRUCTURES = "art/ebps/races/tyranids/structures/"
LIVING_ART = {
    STRUCTURES + prefix + stem + ".whm": ("A", STRUCTURES + stem + ".whm")
    for stem in ("hq", "capillarytower", "magmavent", "sporechimney", "reclamationpool",
                 "heavyhive", "elitehive", "relichive", "troophive", "warriorhive")
    for prefix in ("", "k5c_")
}
LIVING_RSH = "art/ebps/races/tyranids/texture_share/k5_lacunae.rsh"
SPECIAL = {MENU: ("Engine", MENU), REINFORCE: ("DXP3", REINFORCE),
           "art/ui/screens/gameloadscreen.screen": ("DXP2", "art/ui/screens/gameloadscreen.screen"),
           "art/ui/swf/loadingscreen.gfx": ("DXP3", "art/ui/swf/loadingscreen.gfx"),
           **{name: ("DXP3", name) for name in CAMPAIGN_PAGES},
           **LIVING_ART,
           AUTORESOLVE: ("DXP3", AUTORESOLVE),
           **{name: ("DXP3WHM", name) for name in POINT_WHE},
           **{name: ("W40KWHM", name) for name in POINT_WHM},
           **{name: ("T", src) for name, src in NPC.items()}}
ARCHIVES = {"Engine": "Engine/Engine.sga",
            "W40KWHM": "W40k/W40kData-Whm-Definitive.sga",
            "DXP3WHM": "DXP3/DXP3Data-Whm-Definitive.sga"}


def patch_base(kind, data):
    if kind != "Engine":
        return data
    # The stage reorders Lua table fields and compacts indentation.
    # Provide an equivalent text dictionary in addition to the unmodified
    # bytes. The index authenticates the actual installed screen first.
    lines = re.sub(rb"\r\n[\t ]*", b"\r\n", data)
    lines = re.sub(rb"=\s+\{", b"= {", lines)
    return data + b"\n" + lines.replace(b"{\r\n", b"{")


class Inputs:
    def __init__(self,game,trees):
        self.game=game
        self.trees=trees
        self.db={}
    def read(self,kind,name):
        validate_path(name)
        if kind in DEPS:
            mod=DEPS[kind]
            base=self.trees[mod]/mod/"Data"
            return (base/name).read_bytes()
        if kind in ARCHIVES:
            if SPECIAL.get(name) != (kind, name):
                raise ValueError("Недопустимый источник интерфейса")
            if kind not in self.db:
                self.db[kind] = SGA(self.game/ARCHIVES[kind])
            return self.db[kind].read(name)
        if kind not in ("DXP3","DXP2","WXP","W40k"):
            raise ValueError("Неизвестный источник")
        if kind not in self.db:
            self.db[kind]=SGA(self.game/kind/(kind+"Data.sga"))
        return self.db[kind].read(name)

def validate_index(index):
    if index.get('version')!=VERSION or index.get('name')!=MOD or index.get('format')!=1:
        raise ValueError("Данные другой версии. Распакуйте весь архив заново.")
    files=index['files']
    unique=set()
    for rec in files:
        name=validate_path(rec['file'])
        if name.split('/')[0] not in ('k5-build.txt','KauravaNative.module','Mod') or name.lower() in unique:
            raise ValueError("Повтор или посторонний файл")
        unique.add(name.lower())
        if not (0<rec['size']<=MAX_BYTES and re.fullmatch('[a-f0-9]{64}',rec['sha'])):
            raise ValueError("Неверная запись контрольных сумм")
        relative = name.lower().removeprefix("mod/data/")
        if relative == POINT_OP:
            raise ValueError("Набор для чистой установки не должен содержать Objective Points")
        if relative == LIVING_RSH and "input" in rec:
            raise ValueError("Материал дыхалец должен входить в пакет целиком")
        if relative in SPECIAL and tuple(rec.get("input", [])[:2]) != SPECIAL[relative]:
            raise ValueError("Нужны изменения проверенного исходного файла интерфейса или постройки")
        if 'input' in rec:
            _kind,src,source_hash=rec['input']
            validate_path(src)
            if not re.fullmatch('[a-f0-9]{64}',source_hash):
                raise ValueError("Неверная запись исходного файла")
        if not re.fullmatch('[a-f0-9]{64}',rec['item']):
            raise ValueError("Ошибка блока данных")
    required = {"k5-build.txt","kauravanative.module","mod/data/scenarios/sp/kaurava.map",
                "mod/data/scar/winconditions/k5brood.scar", "mod/data/" + MENU,
                *("mod/data/" + k for k in NPC)}
    if not required.issubset(unique):
        raise ValueError("Неполный список файлов")
    return files

def restore(index,payload,game,trees,target,report):
    records=validate_index(index)
    inputs=Inputs(game,trees)
    if target.exists() or target.resolve()!=target.absolute():
        raise ValueError("Требуется новая обычная папка подготовки")
    if not payload.is_file() or payload.stat().st_size!=index['bytes']:
        raise ValueError("Нужен целый файл "+PACK+" рядом с установщиком. Распакуйте весь ZIP.")
    with payload.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=index['payload']:
            raise ValueError("Контрольная сумма "+PACK+" не совпала. Распакуйте весь ZIP заново.")
        stream.seek(0)
        with zipfile.ZipFile(stream,mode="r") as pack:
            blocks={r['item'] for r in records}
            if set(pack.namelist())!=blocks or len(blocks)!=len(pack.namelist()):
                raise ValueError("Неверный список блоков кампании")
            target.mkdir()
            for i,rec in enumerate(records,1):
                if i%80==0 or i in (1,len(records)):
                    report("Сборка кампании  ·  "+str(i)+" из "+str(len(records)))
                if pack.getinfo(rec['item']).file_size>MAX_BYTES:
                    raise ValueError("Слишком большой блок")
                data=pack.read(rec['item'])
                if digest(data)!=rec['item']:
                    raise ValueError("Не удалось прочитать данные сборки")
                if 'input' in rec:
                    kind,src,expected=rec['input']
                    try:
                        base=inputs.read(kind,src)
                    except (KeyError,ValueError,OSError) as exc:
                        raise ValueError(f"Нет нужного исходного файла в {kind}  ·  {src}") from exc
                    if digest(base)!=expected:
                        raise ValueError(f"Исходный файл отличается от проверенного. Сравните версию DE и модов  ·  {kind}/{src}")
                    data=rebuild(patch_base(kind,base),data,rec['size'])
                if len(data)!=rec['size'] or digest(data)!=rec['sha']:
                    raise ValueError("Ошибка сборки  ·  "+rec['file'])
                path=target/rec['file']
                if path.resolve()!=path:
                    raise ValueError("Перенаправленная папка назначения")
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as f:
                    f.write(data)
                del data
    return len(records)
