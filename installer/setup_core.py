"""Install the preview beside other Definitive Edition mods, per Windows user.
No writes to Steam, game binaries, settings or save directories.
"""
from pathlib import Path
import tempfile
import json
import re
import sys
import os
import shutil
import subprocess
import winreg
import zipfile

import deps16
import legacy16
import bundle
from bundle import VERSION, MOD, TITLE, PACK

HERE=Path(__file__).resolve().parent
DIST=Path(sys.executable).parent if getattr(sys,'frozen',False) else HERE
OLDER_TYRANIDS="44ecd688a966c1fbe985aa01a0d229935d3df3ec090a8171e22042e95701c97e"
OLDER_POINTS="1dd3938b0d160b1e21450aa85d2c622c9589b70f83e13f811f6aa390e6f877a6"
PROFILE=Path("Relic Entertainment")/"Dawn of War"

def valid(game):
    return bool(game and all((game/path).is_file() for path in
                       ("W40k.exe","DXP3/DXP3Data.sga","W40k/W40kData.sga",*bundle.ARCHIVES.values())))

def discover():
    libraries=[]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Valve\Steam") as key:
            libraries.append(Path(winreg.QueryValueEx(key,"SteamPath")[0]))
    except (OSError,ValueError,TypeError):
        pass
    for label in ('ProgramFiles(x86)','ProgramFiles'):
        if os.environ.get(label):
            libraries.append(Path(os.environ[label])/'Steam')
    for lib in libraries[:]:
        try:
            vdf=(lib/'steamapps/libraryfolders.vdf').read_text('utf8',errors='replace')
        except OSError:
            continue
        for match in re.finditer(r'(?im)^\s*"path"\s+"([^"]+)"',vdf):
            path=Path(match[1].replace('\\\\','\\'))
            if path.is_absolute() and not str(path).startswith('\\\\'):
                libraries.append(path)
    for lib in dict.fromkeys(libraries):
        path=lib/'steamapps/common/Dawn of War Definitive Edition'
        if valid(path):
            return path
    return None

def ensure_closed():
    tasklist=Path(os.environ['SystemRoot'])/'System32/tasklist.exe'
    proc=subprocess.run([tasklist,'/FI','IMAGENAME eq W40k.exe','/FO','CSV','/NH'],
                  creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=15)
    if proc.returncode:
        raise RuntimeError("Не удалось проверить, закрыта ли игра. Закройте её и попробуйте снова.")
    if b'w40k.exe' in proc.stdout.lower():
        raise RuntimeError("Перед изменениями закройте Dawn of War и повторите попытку.")

def read(index_path):
    index=json.loads(index_path.read_text('ascii'))
    bundle.validate_index(index)
    return index

def guard(path,root):
    if not root.is_absolute() or path!=root and root not in path.parents:
        raise ValueError("Недопустимый каталог профиля")
    here=path
    while True:
        if os.path.lexists(here) and (not here.is_dir() or deps16._linked(here)):
            raise ValueError("Вместо обычной папки обнаружена ссылка или файл  ·  "+here.name)
        if here==root:
            break
        here=here.parent
    if path.resolve()!=path:
        raise ValueError("Обнаружена перенаправленная папка  ·  "+path.name)
    return path

def verify_files(index,folder,report):
    if not folder.is_dir():
        raise FileNotFoundError("Кампания Kaurava V не установлена.")
    if deps16._linked(folder) or folder.resolve()!=folder:
        raise ValueError("Перенаправленная папка кампании")
    report("Проверка "+str(len(index['files']))+" файлов кампании")
    todo={rec['file'].lower():rec for rec in index['files']}
    for f in folder.rglob("*"):
        if deps16._linked(f):
            raise ValueError("В папке мода есть ссылка. Файлы оставлены без изменений.")
        if f.is_dir():
            continue
        rel=f.relative_to(folder).as_posix()
        rec=todo.pop(rel.lower(),None)
        if not rec or not f.is_file() or f.stat().st_size!=rec['size'] or deps16.checksum(f).lower()!=rec['sha']:
            raise ValueError("Лишний или изменённый файл кампании  ·  "+rel)
    if todo:
        raise ValueError("Не хватает файла кампании  ·  "+next(iter(todo.values()))['file'])
    return len(index['files'])

def dependencies(profile,report,partial=False):
    mods=profile/'Mods'
    expected=deps16.expected()
    missing=[]
    for name in deps16.NAMES:
        folder=guard(mods/name,profile)
        if not folder.exists():
            if partial:
                missing.append(name)
                continue
            raise ValueError("Не установлен модуль "+name+". Нажмите «Установить».")
        report("Проверка "+name)
        actual=deps16.tree_hash(folder)
        if actual==expected[name]:
            continue
        if name=="Tyranids" and actual==OLDER_TYRANIDS:
            # The existing 0.2 installation may already reference a local copy.
            ext=guard(mods/'objective_points_SS',profile)
            if ext.is_dir() and deps16.tree_hash(ext)==OLDER_POINTS:
                report("Сохранены прежние зависимости с Objective Points")
                continue
            raise ValueError("У вашей копии Tyranids отсутствует прежний комплект Objective Points. Сохраните старую папку Tyranids вне Mods и повторите установку.")
        raise ValueError(f"В Mods уже есть другая версия {name}. Сохраните эту папку вне Mods и повторите установку.")
    return missing

def archive(profile,index,folder,report,stop=ensure_closed):
    verify_files(index,folder,report)
    stop()
    dst=guard(profile/'KauravaV-Backups',profile)
    dst.mkdir(exist_ok=True)
    backup=Path(tempfile.mkdtemp(prefix='disabled-'+VERSION+'-',dir=dst))/MOD
    guard(backup,profile)
    folder.rename(backup)
    try:
        verify_files(index,backup,report)
    except Exception:
        if not folder.exists():
            backup.rename(folder)
        raise
    return "Мод убран в KauravaV-Backups / "+backup.parent.name+". Сохранения и общие модули остались на месте."

def publish(profile,pending,check):
    """Move only newly assembled directories. Never remove an existing install."""
    moved=[]
    try:
        for folder in pending:
            dest=guard(profile/'Mods'/folder.name,profile)
            if folder.name not in (*deps16.NAMES,MOD) or os.path.lexists(dest):
                raise FileExistsError("Папка уже занята  ·  "+folder.name)
            folder.rename(dest)
            moved.append((folder,dest))
        check()
    except Exception as exc:
        # Keep moved results OUTSIDE the temporary work directory on rollback.
        # This also preserves any file written between publication and failure.
        if moved:
            saved=Path(tempfile.mkdtemp(prefix='K5-rollback-',dir=profile))
            for folder,dest in reversed(moved):
                guard(dest,profile)
                dest.rename(saved/folder.name)
            raise RuntimeError(f"Изменения отменены. Копии в {saved.name}. "+str(exc)) from exc
        raise

def old_marker(folder):
    key = folder / 'k5-build.txt'
    if (not key.is_file() or deps16._linked(key) or key.stat().st_size > 64):
        return False
    return key.read_bytes().strip() == legacy16.VERSION.encode("ascii")


def upgrade(profile, fresh, index, report, stop):
    """Update an intact 0.16.0 only after staging a complete replacement.

    The archive sits outside the transient staging tree. If activation fails,
    publish keeps any new result and we put the old version back if possible.
    A concurrent third-party destination must never be overwritten.
    """
    folder = guard(profile / "Mods" / MOD, profile)
    root = guard(profile / "KauravaV-Backups", profile)
    verify_files(index, fresh, report)
    dependencies(profile, report)
    legacy16.verify(folder, report)
    stop()
    root.mkdir(exist_ok=True)
    backup = guard(Path(tempfile.mkdtemp(prefix="before-0.17.0-from-0.16.0-", dir=root)) / MOD, profile)
    if os.path.lexists(backup):
        raise FileExistsError("Папка резервной копии уже занята")
    report("Сохранение проверенной версии 0.16.0 в KauravaV-Backups")
    stop()
    folder.rename(backup)
    try:
        legacy16.verify(backup, report)
        stop()

        def final_check():
            dependencies(profile, report)
            verify_files(index, folder, report)

        publish(profile, [fresh], final_check)
    except Exception as exc:
        # Keep the known previous files, even if another program created a
        # directory in Mods during activation or interfered with recovery.
        try:
            if os.path.lexists(folder):
                raise FileExistsError(folder.name)
            guard(folder, profile)
            guard(backup, profile)
            backup.rename(folder)
        except Exception as recovery:
            raise RuntimeError("Замена прервана. Копия 0.16.0 сохранена в KauravaV-Backups / "
                               + backup.parent.name + ". " + str(exc)) from recovery
        raise RuntimeError("Замена прервана. Версия 0.16.0 возвращена в Mods. " + str(exc)) from exc
    return backup


def long_path(folder):
    # The longest original speech name adds 171 characters under Mods.
    # Only the installer uses extended paths. The engine is given plain names.
    folder=folder.absolute()
    value=str(folder)
    if os.name!="nt" or value.startswith("\\\\?\\"):
        return folder
    if value.startswith("\\\\"):
        return Path("\\\\?\\UNC\\"+value[2:])
    return Path("\\\\?\\"+value)

def operate(action,game,cache,report,profile,index,payload,stop=ensure_closed):
    profile=long_path(profile)
    if action not in ('install','verify','remove'):
        raise ValueError("Неизвестный режим")
    if not profile.is_dir():
        raise FileNotFoundError("Сначала запустите Definitive Edition один раз через Steam и закройте игру.")
    mods=guard(profile/'Mods',profile)
    dest=guard(mods/MOD,profile)
    if action=='remove':
        stop()
        return archive(profile,index,dest,report,stop)
    present=dest.exists()
    upgrading = present and old_marker(dest)
    if upgrading:
        legacy16.verify(dest,report)
        # Every old dependency must be present already. In particular, never
        # repair or fetch missing pieces in the middle of an update.
        dependencies(profile,report)
        if action=='verify':
            return "Проверена установленная 0.16.0. Для обновления до "+VERSION+" нажмите «Установить»."
    elif present or action=='verify':
        try:
            count=verify_files(index,dest,report)
        except ValueError as e:
            raise ValueError(str(e)+". Сохраните прежнюю KauravaNative вне Mods. Установщик её не изменял.") from e
    missing=[] if upgrading else dependencies(profile,report,partial=action=='install')
    if present and not upgrading and not missing:
        return f"Готово. Совпали {count} файлов и все зависимости. Запустите игру через Steam и включите «{TITLE}»."
    stop()
    if not present or upgrading:
        if game and game.name.lower()=="w40k.exe":
            game=game.parent
        if not valid(game):
            raise ValueError("Выберите папку Definitive Edition с W40k.exe, Engine, W40k и DXP3.")
        if not payload.is_file() or payload.stat().st_size!=index['bytes']:
            raise ValueError("Поместите рядом с установщиком полный "+PACK+". Распакуйте весь ZIP.")
        report("Проверка источника кампании")
        if deps16.checksum(payload).lower()!=index['payload']:
            raise ValueError("Повреждён "+PACK+". Распакуйте ZIP заново.")
    if missing and cache is not None and not cache.is_dir():
        raise ValueError("Выберите существующую папку кэша или вернитесь к установке через интернет.")
    need=(0 if present and not upgrading else sum(r['size'] for r in index['files'])) + (820*1024**2 if missing else 0)+96*1024**2
    if shutil.disk_usage(profile).free<need:
        raise OSError("Освободите 2 ГБ на диске профиля Windows и повторите попытку.")
    with tempfile.TemporaryDirectory(prefix='K5-stage-',dir=profile) as tmp:
        base=guard(Path(tmp),profile)
        stage=base/'modules'
        stage.mkdir()
        if missing:
            deps16.prepare(missing,stage,base/'work',cache,report)
        trees={name:(stage if name in missing else mods)/name for name in deps16.NAMES}
        fresh=stage/MOD
        if not present or upgrading:
            bundle.restore(index,payload,game,trees,fresh,report)
            count=verify_files(index,fresh,report)
        if upgrading:
            backup = upgrade(profile, fresh, index, report, stop)
            return ("Установлена "+VERSION+". Проверено файлов — "+str(count)+
                    ".\nКопия 0.16.0 в KauravaV-Backups / "+backup.parent.name+
                    ". Сохранения остались на месте. Для новой кампании выберите отдельный слот.")
        stop()
        guard(mods,profile)
        mods.mkdir(exist_ok=True)
        def final_check():
            dependencies(profile,report)
            verify_files(index,dest,report)
        entries=[stage/n for n in missing]
        if not present:
            entries.append(fresh)
        report("Установка в профиль игры")
        publish(profile,entries,final_check)
    return f"Установлено и проверено {count} файлов. Через Steam откройте игру, включите «{TITLE}» и начните кампанию Soulstorm."

def run(action,game,cache,report):
    home=Path(os.environ['APPDATA']).resolve()
    profile=guard(home/PROFILE,home)
    try:
        return operate(action,Path(game) if game else None,Path(cache) if cache else None,report,
                       profile,read(HERE/'build.json'),DIST/PACK)
    except (PermissionError,subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Нет доступа к файлам. Закройте игру, распакуйте весь ZIP в отдельную папку и повторите попытку.") from exc
    except zipfile.BadZipFile as exc:
        raise RuntimeError("Нарушена целостность пакета. Распакуйте весь ZIP заново.") from exc
