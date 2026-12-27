"""Read-only pairing code and explicit, reversible Objective Points selection."""
import os
from pathlib import Path
import tempfile
import sys
import hashlib

import channel as c
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(c.ROOT / 'native'))
import campaign_build18 as build

d = c.api.deps16
MODULE = 'Tyranids.module'
OLD = 'c47cb92eb3384534dfd7ae665efb819fa3a45d6d0edc018aed48e9e7d3ec5665'
NEW = '5d0a3e54e9a146c1ebf02e72ffd3148bdee12c06d6e84f966d4baa6cb98afeae'
BACKUP = 'ObjectivePoints-v1'


def paths(profile):
    mods = c.api.guard(profile / 'Mods', profile)
    folder = c.api.guard(mods / 'Tyranids', profile)
    archive = c.api.guard(profile / 'KauravaV-Backups' / BACKUP, profile)
    return mods, folder / MODULE, archive / MODULE


def read(path):
    if (not path.is_file() or d._linked(path) or path.stat().st_nlink != 1
            or path.stat().st_size > 16_384):
        raise ValueError('Нужен обычный файл Tyranids.module без ссылок.')
    return path.read_bytes()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inspect(game, profile, report):
    if not c.api.valid(game):
        raise ValueError('Выберите папку Definitive Edition в настройках.')
    mods, module, backup = paths(c.api.long_path(profile))
    report('Сверяем игру и компоненты. Это может занять минуту.', -1)
    groups = build.fixed(game, mods)
    report('Сверяем кампанию и подключённые модули', -1)
    groups = build.with_campaign(groups, mods / c.bundle.MOD)
    old = 'objective_points_SS' in groups
    known = sha(read(module)) == (OLD if old else NEW)
    can_undo = (not old and known and backup.is_file() and sha(read(backup)) == OLD)
    return dict(code=build.label(groups), groups=groups, old=old, known=known,
                action=('normalize' if old and known else 'undo' if can_undo else ''))


def replace(path, source, value, stop):
    # Write on the same volume, outside Mods. Keep a verified original first.
    with tempfile.TemporaryDirectory(dir=source.parent, prefix='change-') as name:
        temp = Path(name) / MODULE
        with temp.open('xb') as f:
            f.write(value)
            f.flush()
            os.fsync(f.fileno())
        if read(temp) != value:
            raise OSError('Не удалось подготовить копию конфигурации.')
        stop()
        original = OLD if sha(value) == NEW else NEW
        if sha(read(path)) != original or sha(read(source)) != OLD:
            raise ValueError('Настройки изменились. Повторите проверку.')
        os.replace(temp, path)


def change(profile, action, report, stop=c.api.ensure_closed):
    if action not in ('normalize','undo'):
        raise ValueError('Неизвестный режим совместимости')
    stop()
    profile = c.api.long_path(profile)
    mods, module, backup = paths(profile)
    src = read(module)
    standard = action == 'normalize'
    target = d.expected()['Tyranids']
    if sha(src) != (OLD if standard else NEW):
        raise ValueError('Неизвестная или изменённая конфигурация. Файлы не заменены.')
    report('Проверка Tyranid Mod и Objective Points', -1)
    points = c.api.guard(mods/'objective_points_SS',profile)
    if (d.tree_hash(module.parent) != (c.api.OLDER_TYRANIDS if standard else target)
            or not points.is_dir() or d.tree_hash(points) != c.api.OLDER_POINTS):
        raise ValueError('Компоненты отличаются от поддерживаемой сборки.')
    if standard:
        result = d.without_objective(src)
        if sha(result) != NEW:
            raise ValueError('Неподдерживаемый формат конфигурации.')
        if not os.path.lexists(backup):
            stop()
            backup.parent.mkdir(parents=True,exist_ok=True)
            c.api.guard(backup.parent,profile)
            with backup.open('xb') as f:
                f.write(src)
                f.flush()
                os.fsync(f.fileno())
    else:
        result = read(backup)
    if sha(read(backup)) != OLD:
        raise ValueError('Сохранённая копия отличается от исходной конфигурации.')
    report('Сохранение конфигурации', -1)
    replace(module, backup, result, stop)
    try:
        if read(module) != result or d.tree_hash(module.parent) != (target if standard else c.api.OLDER_TYRANIDS):
            raise ValueError('Ошибка проверки новой конфигурации.')
    except Exception as err:
        if read(module) == result:
            replace(module, backup, src, stop)
            raise ValueError('Проверка не прошла. Предыдущий режим восстановлен.') from err
        raise ValueError('Файл изменился извне. Исходная копия находится в KauravaV-Backups.') from err
