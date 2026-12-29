"""Signed preview channel for the existing K5 data installer."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
from urllib.request import Request, urlopen
import zipfile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(ROOT / 'installer'))
import setup_core as api
import bundle
import legacy16

REPO = "int3re/kaurava-v-heart-of-the-hive"
WEB = "https://github.com/" + REPO
FEED = "https://raw.githubusercontent.com/" + REPO + "/main/updates/preview.json"
PUBLIC = "cadc47d79d58e9e842ba5e7c91ac7ec418156731a0490b763d853fff8309c706"
LIMIT = 2_000_000
# Minimum signed public release supported by this launcher. An unreleased
# development build must not make the bundled offline feed unusable.
FLOOR = "0.18.8-preview.1"
KEY = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBLIC))


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')


def version(value):
    match = re.fullmatch(r'(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:-preview\.(\d{1,4})| preview)', value)
    if not match:
        raise ValueError("Неизвестный формат версии кампании")
    return tuple(int(item or 1) for item in match.groups())


def archive(ver):
    version(ver)
    return 'Kaurava-V-Heart-of-the-Hive-' + ver + '-Win64.zip'


def url(ver):
    return WEB + '/releases/download/v' + ver + '/' + archive(ver)


@contextlib.contextmanager
def target(data):
    # Installer globals are scoped to one verified operation on one worker.
    old = bundle.VERSION, api.VERSION, bundle.BUILD_MARKERS, legacy16.SOURCES
    try:
        bundle.VERSION = api.VERSION = data['index']['version']
        bundle.BUILD_MARKERS = {api.VERSION, data['marker']}
        legacy16.SOURCES = data['sources']
        yield
    finally:
        bundle.VERSION, api.VERSION, bundle.BUILD_MARKERS, legacy16.SOURCES = old


def authenticate(raw, floor=FLOOR):
    if len(raw) > LIMIT:
        raise ValueError("Слишком большой список обновлений")
    try:
        signed = json.loads(raw)
        data = signed['release']
        KEY.verify(bytes.fromhex(signed['signature']), canonical(data))
    except (InvalidSignature, ValueError, KeyError, TypeError) as err:
        raise ValueError("Подпись выпуска не подтверждена. Установка остановлена.") from err
    idx = data['index']
    ver = version(idx['version'])
    if (data['schema'] != 1 or data['channel'] != REPO or version(data['marker']) != ver
            or ver < version(floor) or not 0 < idx['bytes'] <= data['size'] <= 2_147_483_648
            or not all(re.fullmatch('[a-f0-9]{64}', value) for value in (idx['payload'], data['sha256']))):
        raise ValueError("Для этого выпуска нужна другая версия приложения")
    for marker, (number, index_hash, tree_hash) in data['sources'].items():
        if (version(marker) != version(number) or version(marker) >= ver
                or not all(re.fullmatch('[a-f0-9]{64}', s) for s in (index_hash, tree_hash))):
            raise ValueError("Ошибка списка поддерживаемых версий")
    with target(data):
        bundle.validate_index(idx)
    return data


def connection(link):
    req = Request(link, headers={'User-Agent': 'Kaurava-V/1.0', 'Cache-Control': 'no-cache'})
    response = urlopen(req, timeout=30)
    if response.status != 200 or not response.url.startswith('https://'):
        response.close()
        raise ValueError("Сервер не подтвердил загрузку")
    return response


def check():
    with connection(FEED) as response:
        return authenticate(response.read(LIMIT + 1))


LOCAL_FEED = 'K5-Preview.json'


def _regular(path):
    """Treat a missing file differently from a redirected or non-file path."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    if api.deps16._linked(path) or not path.is_file():
        raise ValueError(f'Нужен обычный файл {path.name}. Проверьте папку лаунчера.')
    return True


def prefer(local, online):
    """Both arguments have already passed authenticate. No downgrade on stale CDN data."""
    here = version(local['index']['version'])
    there = version(online['index']['version'])
    if here == there and local['sha256'] != online['sha256']:
        raise ValueError('У одного выпуска две разные контрольные суммы. Установка остановлена.')
    return local if here > there else online


def offline_release(current, base=None):
    """Return a signed candidate and whether its local ZIP is available.

    A descriptor alone cannot switch the installer to a new version. This
    check is intentionally cheap. fetch() still verifies all downloaded or
    local ZIP bytes and the embedded data before starting the installation.
    """
    base = api.DIST if base is None else Path(base)
    descriptor = base / LOCAL_FEED
    candidate = current
    if _regular(descriptor):
        with descriptor.open('rb') as stream:
            signed = authenticate(stream.read(LIMIT + 1))
        candidate = prefer(current, signed)
    archive_path = base / archive(candidate['index']['version'])
    if not _regular(archive_path):
        if candidate['index']['version'] != current['index']['version']:
            raise ValueError('Для локального обновления не хватает ' + archive_path.name)
        return current, False
    if archive_path.stat().st_size != candidate['size']:
        raise ValueError('Неверный размер локального ZIP. Замените ' + archive_path.name)
    return candidate, True


def installed(profile):
    folder = profile / 'Mods' / bundle.MOD
    api.guard(folder, profile)
    if not folder.exists():
        return ''
    path = folder / 'k5-build.txt'
    if path.is_file() and not api.deps16._linked(path) and path.stat().st_size <= 64:
        return path.read_bytes().strip().decode('ascii', 'replace') or '?'
    return '?'


def state(data, marker):
    if not marker:
        return 'new'
    if marker == data['marker'] or marker == data['index']['version']:
        return 'current'
    if marker in data['sources']:
        return 'update'
    return 'unknown'


def fetch(data, folder, report, get=connection, *, local=False):
    dest = folder / 'release.zip'
    h = hashlib.sha256()
    size = data['size']
    received = 0
    with get(url(data['index']['version'])) as stream, dest.open('xb') as out:
        while block := stream.read(1024 * 512):
            received += len(block)
            if received > size:
                raise ValueError("Размер загрузки отличается от указанного в выпуске")
            h.update(block)
            out.write(block)
            verb = 'Сверка ZIP' if local else 'Загрузка'
            report(f'{verb}  ·  {received / 1e6:.1f} из {size / 1e6:.1f} МБ', int(received * 75 / size))
    if received != size or h.hexdigest() != data['sha256']:
        raise ValueError("Не совпала контрольная сумма ZIP. Повторите загрузку.")
    # Never extract or execute setup programs from the downloaded archive.
    report('Проверка данных кампании', 76)
    pack = folder / bundle.PACK
    with zipfile.ZipFile(dest) as z:
        entries = [i for i in z.infolist() if i.filename == bundle.PACK]
        if len(entries) != 1 or entries[0].file_size != data['index']['bytes']:
            raise ValueError("Ошибка комплекта кампании")
        with z.open(entries[0]) as src, pack.open('xb') as out:
            shutil.copyfileobj(src, out, 1024 * 1024)
    if api.deps16.checksum(pack).lower() != data['index']['payload']:
        raise ValueError("Повреждён пакет данных кампании")
    dest.unlink()
    return pack


def cache_for(missing, temp, base, extra, report):
    """Use a checked local copy when available, otherwise ask the origin."""
    if not missing:
        return None
    d = api.deps16
    out = temp / "sources"
    out.mkdir()
    wanted = ['7zr.exe', '7z2606-x64.exe']
    if set(missing) & {'Tyranids', 'Tyranids_Art'}:
        wanted.append('tyr.bin')
    if 'FreeUI' in missing:
        wanted.append('freeui.bin')
    candidates = [p for p in (extra, base / 'K5-Cache', base) if p]
    for name in wanted:
        label = d.ORIGINAL.get(name, name)
        local = next((p for p in candidates if (p/name).is_file() or (p/label).is_file()), None)
        report('Проверка компонента  ·  ' + label, -1)
        if not local and (base / 'K5-Cache.zip').is_file():
            with zipfile.ZipFile(base / 'K5-Cache.zip') as archive_file:
                entry = archive_file.getinfo(name)
                if entry.file_size != d._SIZES[name]:
                    raise ValueError('Неверный размер в K5-Cache.zip  ·  ' + label)
                with archive_file.open(entry) as src, (out/name).open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                if d.checksum(out/name) != d.PACK[name][1]:
                    raise ValueError('Неверная контрольная сумма в K5-Cache.zip  ·  ' + label)
            continue
        try:
            d._source(name, out, local)
        except RuntimeError as err:
            if name in d.PAGES:
                raise RuntimeError('ModDB не выдал ' + label + '. Откройте «Настройки» и выберите '
                                   'папку с загруженными файлами Tyranid Mod и FreeUI. '
                                   'Или положите K5-Cache.zip рядом с приложением.\n' + str(err)) from err
            raise
    return out


def run(data, action, game, profile, expected, report, stop=api.ensure_closed, get=connection,
        base=api.DIST, extra=None):
    current = installed(profile)
    status = state(data, current)
    if current != expected or status == 'unknown':
        raise ValueError("Версия изменилась или не поддерживается. Проверьте обновления ещё раз.")
    if action not in ('verify', 'install') or (action == 'verify' and not current):
        raise ValueError("Сначала установите кампанию")
    idx = data['index']
    with target(data):
        if action == 'verify' or status == 'current':
            return api.operate('verify', game, None, lambda t: report(t, -1), profile, idx, None, stop)
        if not api.valid(game):
            raise ValueError("Укажите папку Definitive Edition с W40k.exe")
        if not profile.is_dir():
            raise ValueError("Запустите игру из Steam один раз и выйдите из неё.")
        stop()
        missing = []
        if current:
            api.operate('verify', game, None, lambda t: report(t, -1), profile, idx, None, stop)
        else:
            missing = api.dependencies(api.long_path(profile), lambda t: report(t, -1), partial=True)
        work = api.work_root(profile)
        cache_bytes = sum(api.deps16._SIZES.values()) if missing else 0
        download = data['size'] + idx['bytes'] + cache_bytes + 32*1024**2
        api.check_space(profile, work, idx, missing, download=download)
        api.jobs19.protect(work, 'Download', base, extra, game, profile)
        with api.jobs19.session(work, 'Download') as tmp:
            folder = api.guard(Path(tmp), work)
            cache = cache_for(missing, folder, base, extra, report)
            local_zip = base / archive(idx['version'])
            local = _regular(local_zip)
            if local:
                report('Сверка локального архива', -1)
                get = lambda _: local_zip.open('rb')
            package = fetch(data, folder, report, get, local=local)
            stop()
            if installed(profile) != current:
                raise ValueError("Установка изменилась во время загрузки.")
            def step(line):
                part = re.search(r'(\d+) из (\d+)', line)
                progress = 80 + int(17 * int(part[1]) / int(part[2])) if part else -1
                report(line, progress)
            return api.operate('install', game, cache, step, profile, idx, package, stop)
