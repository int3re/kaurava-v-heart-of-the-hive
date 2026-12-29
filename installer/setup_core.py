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
import jobs19
import disabled19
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

def _unused_wrapper(wrapper, created):
    """Release only this call's empty, unchanged wrapper after recovery."""
    import rotation19 as files
    try:
        files.directory(wrapper)
        stamp = files._stamp(wrapper)
        if stamp[1:3] != (created.st_dev, created.st_ino):
            return
        pin = files._Pin(wrapper, stamp, True)
        try:
            files._plain_stream(wrapper, True)
            pin.retire()  # Windows refuses removal if any entry remains.
        finally:
            pin.close()
    except (OSError, RuntimeError, ValueError):
        pass


def archive(profile,index,folder,report,stop=ensure_closed):
    verify_files(index,folder,report)
    original = folder.lstat()
    stop()
    dst=guard(profile/'KauravaV-Backups',profile)
    dst.mkdir(exist_ok=True)
    backup=Path(tempfile.mkdtemp(prefix='disabled-'+VERSION+'-',dir=dst))/MOD
    guard(backup,profile)
    created = backup.parent.lstat()
    try:
        if not os.path.samestat(original, folder.lstat()):
            raise RuntimeError("Папка мода изменилась перед переносом.")
        folder.rename(backup)
        verify_files(index,backup,report)
        disabled19.mark(backup, VERSION, index)
    except BaseException:
        if (not os.path.lexists(folder) and os.path.lexists(backup)
                and os.path.samestat(original, backup.lstat())):
            guard(folder, profile)
            guard(backup, profile)
            backup.rename(folder)
        _unused_wrapper(backup.parent, created)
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
            proof = jobs19.prepared(folder, profile)
            moved.append((folder, dest, folder.lstat(), proof))
            folder.rename(dest)
        check()
    except BaseException as exc:
        # Retract identical staged bytes only. Unknown or modified data goes
        # outside temporary storage, including writes during activation.
        saved = None
        for folder, dest, identity, proof in reversed(moved):
            if not os.path.lexists(dest) or not os.path.samestat(dest.lstat(), identity):
                continue  # Failed rename or unrelated replacement.
            guard(dest,profile)
            if proof is not None and not os.path.lexists(folder):
                try:
                    guard(folder.parent, profile)
                    if jobs19.signature(dest) == proof:
                        dest.rename(folder)
                        dest = folder
                        if jobs19.signature(folder) == proof:
                            continue
                except (OSError, ValueError):
                    pass
            if saved is None:
                saved=Path(tempfile.mkdtemp(prefix='K5-rollback-',dir=profile))
            dest.rename(saved/folder.name)
        if saved is not None and isinstance(exc, Exception):
            raise RuntimeError(f"Изменения отменены. Копии в {saved.name}. "+str(exc)) from exc
        raise

def upgrade(profile, fresh, index, report, stop, marker):
    """Update a verified preview only after staging a complete replacement.

    The archive sits outside the transient staging tree. If activation fails,
    publish keeps any new result and we put the old version back if possible.
    A concurrent third-party destination must never be overwritten.
    """
    folder = guard(profile / "Mods" / MOD, profile)
    original = folder.lstat()
    root = guard(profile / "KauravaV-Backups", profile)
    verify_files(index, fresh, report)
    dependencies(profile, report)
    legacy16.verify(folder, report, marker)
    source = marker.split()[0]
    stop()
    root.mkdir(exist_ok=True)
    backup = guard(Path(tempfile.mkdtemp(prefix=f"before-{VERSION.split('-')[0]}-from-{source}-", dir=root)) / MOD, profile)
    if os.path.lexists(backup):
        raise FileExistsError("Папка резервной копии уже занята")
    created = backup.parent.lstat()
    try:
        report(f"Сохранение проверенной версии {source} в KauravaV-Backups")
        stop()
        if not os.path.samestat(original, folder.lstat()):
            raise RuntimeError("Папка мода изменилась перед обновлением.")
        folder.rename(backup)
        legacy16.verify(backup, report, marker)
        stop()

        def final_check():
            dependencies(profile, report)
            verify_files(index, folder, report)

        publish(profile, [fresh], final_check)
    except BaseException as exc:
        # Keep the known previous files, even if another program created a
        # directory in Mods during activation or interfered with recovery.
        if not os.path.lexists(backup):
            _unused_wrapper(backup.parent, created)
            raise
        try:
            if os.path.lexists(folder) or not os.path.samestat(original, backup.lstat()):
                raise FileExistsError(folder.name)
            guard(folder, profile)
            guard(backup, profile)
            backup.rename(folder)
        except Exception as recovery:
            raise RuntimeError(f"Замена прервана. Копия {source} сохранена в KauravaV-Backups / "
                               + backup.parent.name + ". " + str(exc)) from recovery
        _unused_wrapper(backup.parent, created)
        if not isinstance(exc, Exception):
            raise
        raise RuntimeError(f"Замена прервана. Версия {source} возвращена в Mods. " + str(exc)) from exc
    # Cleanup is never part of publication or rollback. The backup created
    # above must still pass the full previous-release check before any pruning.
    try:
        rotate_backups(profile, report, keep=backup, dry_run=False, stop=stop)
    except Exception:
        report("Обновление завершено. Старые резервные копии требуют отдельной проверки.")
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

def rotate_backups(profile, report=print, *, keep=None, dry_run=True, stop=ensure_closed):
    """Audit by default. keep is the complete path to before-*/KauravaNative."""
    import rotation19
    profile=Path(profile)
    if not profile.is_absolute() or ".." in profile.parts or profile.parts[-2:]!=PROFILE.parts:
        raise ValueError("Нужен абсолютный путь к профилю Dawn of War.")
    if keep is not None:
        keep=Path(keep)
        if not keep.is_absolute() or ".." in keep.parts:
            raise ValueError("Нужен абсолютный путь к проверенной копии.")
        keep=long_path(keep)
    return rotation19.rotate(long_path(profile), VERSION, report, keep, dry_run, stop)

def work_root(profile):
    """Existing local scratch parent. Reuse an exclusive, verified slot per purpose."""
    import rotation19
    profile=long_path(Path(profile))
    explicit=os.environ.get("K5_WORK_ROOT")
    values=[explicit] if explicit else [os.environ.get(k) for k in ("TEMP","TMP","TMPDIR")]
    for raw in values:
        if not raw:
            continue
        try:
            target=Path(raw)
            if not target.is_absolute() or ".." in target.parts or target.parent==target:
                raise ValueError("Недопустимый рабочий каталог.")
            path=long_path(target)
            if path==profile or profile in path.parents:
                raise ValueError("Каталог загрузок должен находиться вне профиля.")
            rotation19.directory(path)
            return path
        except (ValueError,OSError,RuntimeError) as err:
            if explicit:
                raise ValueError("K5_WORK_ROOT должен указывать на существующую обычную папку "
                                 "вне профиля на локальном диске.") from err
    return guard(profile,profile)

def same_volume(a,b):
    return a.stat().st_dev==b.stat().st_dev

def check_space(profile,work,index,missing,*,assemble=True,download=0):
    """Provision final modules on the Mods volume and unpack space on scratch."""
    mib=1024**2
    # Upper bounds for the pinned 0.5b3 and 2.78 dependency trees, including
    # filesystem overhead. Tyranid unpacking also needs the nested archive.
    sizes={"Tyranids":32,"Tyranids_Art":464,"FreeUI":4}
    modules=sum(sizes[name] for name in missing)*mib
    extra=0 if not missing else 320*mib if set(missing)-{"FreeUI"} else 32*mib
    ready=96*mib+modules+(sum(row["size"] for row in index["files"]) if assemble else 0)
    scratch=extra+download
    if same_volume(profile,work):
        ready+=scratch
    else:
        # Across volumes deps16 copies a verified tree and hashes it again.
        # Both copies coexist until the temporary extraction is released.
        needed=scratch+modules
        if needed and shutil.disk_usage(work).free<needed:
            raise OSError(f"Недостаточно места для временных данных. Нужно {(needed+mib-1)//mib} МиБ.")
    if shutil.disk_usage(profile).free<ready:
        raise OSError(f"Недостаточно места на диске профиля. Нужно {(ready+mib-1)//mib} МиБ.")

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
    marker = legacy16.installed_marker(dest) if present else None
    upgrading = marker is not None
    if upgrading:
        legacy16.verify(dest,report,marker)
        source = marker.split()[0]
        # Every old dependency must be present already. In particular, never
        # repair or fetch missing pieces in the middle of an update.
        dependencies(profile,report)
        if action=='verify':
            return f"Проверена установленная версия {source}. Для обновления до {VERSION} нажмите «Установить»."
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
    paused = disabled19.find(profile, dest, VERSION, index) if not present else None
    def restore_paused():
        if not disabled19.resume(profile, dest, VERSION, index,
                                 lambda path: verify_files(index, path, report), stop, chosen=paused):
            raise RuntimeError("Отключённая копия изменилась во время восстановления.")
    if paused and not missing:
        restore_paused()
        return (f"Установлено из проверенной отключённой копии. "
                f"Совпали все файлы кампании ({len(index['files'])}).")
    if missing and cache is not None and not cache.is_dir():
        raise ValueError("Выберите существующую папку кэша или вернитесь к установке через интернет.")
    work=work_root(profile) if missing else profile
    jobs19.protect(profile, 'stage', cache, game, payload)
    if missing:
        jobs19.protect(work, 'Unpack', cache, game, payload)
    check_space(profile,work,index,missing,assemble=(not present and not paused) or upgrading)
    with jobs19.session(profile, 'stage', index=index) as tmp:
        base=guard(Path(tmp),profile)
        stage=base/'modules'
        stage.mkdir()
        if missing:
            with jobs19.session(work, 'Unpack') as extracted:
                # The dependency loader requires a completely empty directory.
                # Keep its input separate from the ownership receipt.
                source = guard(extracted / 'de-sources', work)
                source.mkdir()
                deps16.prepare(missing, stage, source, cache, report)
        trees={name:(stage if name in missing else mods)/name for name in deps16.NAMES}
        fresh=stage/MOD
        if paused:
            count = len(index['files'])
        elif not present or upgrading:
            bundle.restore(index,payload,game,trees,fresh,report)
            count=verify_files(index,fresh,report)
        if upgrading:
            backup = upgrade(profile, fresh, index, report, stop, marker)
            return ("Установлена "+VERSION+". Проверено файлов — "+str(count)+
                    f".\nКопия {source} в KauravaV-Backups / "+backup.parent.name+
                    ". Сохранения остались на месте. Для новой кампании выберите отдельный слот.")
        stop()
        guard(mods,profile)
        mods.mkdir(exist_ok=True)
        def final_check():
            dependencies(profile,report)
            if paused:
                restore_paused()
            else:
                verify_files(index,dest,report)
        entries=[stage/n for n in missing]
        if not present and not paused:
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
