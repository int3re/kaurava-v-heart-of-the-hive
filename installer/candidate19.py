"""Build the isolated campaign test ZIP. Never signs, publishes or runs an installer."""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import zipfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path[:0] = [str(HERE), str(REPO)]

import bundle
import child19
import deps16
import legacy16
import workspace19 as work

VERSION = '0.21.3-preview.1'
MARKER = '0.21.3 preview'
BASELINES = ('0.18.8', '0.19.0', '0.19.1', '0.19.2', '0.19.3', '0.19.4', '0.19.5', '0.19.6', '0.19.7', '0.20.0', '0.20.4', '0.20.5', '0.21.0', '0.21.2')
MOVIES = {'intro': 'mod/movies/k5_intro.webm', 'epilogue': 'mod/movies/k5_standard.webm'}
OBSOLETE_MOVIES = {
    '39e1f5cb661f5bf91fdc727be3e5df074712cf038e5a9cd1b2db24d6a3815e19',  # 0.19.5 epilogue
    '86e855667a16f95437a71e4822a0ebd149bb6217d43b649b063072aebf5e1540',  # 0.19.6 epilogue
    '9d759f031a881d93e4b23e94c273ccb86b4f244bafefa5d8a4e4e0bcd2593b06',  # 0.19.5–6 intro
}
NAME = f'Kaurava-V-Heart-of-the-Hive-{VERSION}-Win64.zip'
ENTRIES = ('K5-Setup.exe', bundle.PACK, 'START.html', 'READ-ME.txt')
MODULES = ('setup_core', 'setup_gui', 'deps16', 'bundle', 'legacy16', 'sga',
           'jobs19', 'rotation19', 'disabled19')
PICTURES = ('tervigon192.jpg', 'hierophant192.jpg')
JOB = 'candidate19'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    work._simple(path, directory=False)
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def scope(payload, output):
    """Both arguments must belong to the same live, independently locked outer job."""
    parent = work.root()
    require(os.name != 'nt' or parent.drive.upper() == 'D:', 'Use the project workspace on D')
    outer = work._absolute(payload).parent
    work._simple(payload)
    work._absolute(output)
    require(outer == output.parent and outer.name == 'files' and outer.parent.name != JOB,
            'Use sibling input and output directories in an outer workspace19.session')
    require(all(Path(os.environ.get(key, '')) == outer for key in work.TEMP_VARS),
            'Use the active outer workspace for TEMP, TMP and TMPDIR')
    work._verify(outer.parent, parent)
    try:
        with work._lock(parent, outer.parent.name):
            raise ValueError('The outer workspace is not active')
    except work.Busy:
        pass
    require(not os.path.lexists(output), 'Candidate output already exists')
    return parent, work._signature(outer)


def check_payload(folder):
    """Check all blocks as well as the exact index that will be frozen into setup."""
    manifest, pack = folder / 'build.json', folder / bundle.PACK
    require(work._simple(manifest, directory=False).st_size <= 2_000_000, 'Oversized index')
    raw = manifest.read_bytes()
    index = json.loads(raw)
    require(bundle.VERSION == VERSION and MARKER in bundle.BUILD_MARKERS,
            'Use the '+VERSION+' installer')
    rows = bundle.validate_index(index)
    require(all(legacy16.SOURCES.get(v+' preview', (None,))[0] == v+'-preview.1'
                for v in BASELINES)
            and deps16.expected() == legacy16.DEPS, 'Missing baseline or dependency mismatch')
    require(0 < index['bytes'] == work._simple(pack, directory=False).st_size < 2**31
            and digest(pack) == index['payload'], 'Payload digest or size mismatch')
    expected = {r['item'] for r in rows}
    by_name = {r['file']: r for r in rows}
    # Keep these checks release-specific. The launcher must still accept
    # intact earlier signed manifests with four-planet UI overlays.
    indexed = {name.casefold(): row for name, row in by_name.items()}
    patches = []
    for template in (bundle.REINFORCE, bundle.AUTORESOLVE,
                     'art/ui/swf/metamap.gfx', 'art/ui/swf/metamap_mainmenu.gfx',
                     'art/ui/swf/loadingscreen.gfx', *bundle.CAMPAIGN_PAGES):
        rec = indexed.get('mod/data/' + template)
        require(rec and tuple(rec.get('input', [])[:2]) == ('DXP3', template),
                'Missing DXP3 campaign screen ' + template)
        if template in bundle.CAMPAIGN_PAGES:
            require(rec['item'] != rec['sha'] and rec['input'][2] != rec['sha'],
                    'Unmodified DXP3 campaign screen ' + template)
            patches.append(rec['item'])
    screen = 'art/ui/screens/gameloadscreen.screen'
    rec = indexed.get('mod/data/' + screen)
    require(rec and tuple(rec.get('input', [])[:2]) == ('DXP2', screen),
            'Missing DXP2 loading widget')
    movies = {}
    for role, name in MOVIES.items():
        rec = indexed.get(name)
        require(rec and 'input' not in rec and rec['sha'] not in OBSOLETE_MOVIES,
                'Missing or obsolete Tyranid ' + role)
        movies[role] = rec['item']
    require(len(set(movies.values())) == len(movies), 'Duplicate Tyranid movies')
    coop = indexed.get('mod/data/scar/k5coop19.scar')
    require(coop is not None and 'input' not in coop, 'Missing passive campaign module')
    # Scope the extra presence checks to this ZIP. Older signed campaigns
    # have only the scenery versions and must remain readable by the client.
    material = indexed.get('mod/data/' + bundle.LIVING_RSH)
    require(material and 'input' not in material, 'Missing living structure material')
    donors = {}
    for path, (_, source) in bundle.LIVING_ART.items():
        rec = indexed.get('mod/data/' + path)
        require(rec and rec['item'] != rec['sha'] and rec['input'][2] != rec['sha'],
                'Missing living structure patch ' + path)
        source_hash = rec['input'][2]
        require(donors.setdefault(source, source_hash) == source_hash,
                'Different art sources for playable and scenery versions of ' + source)
        patches.append(rec['item'])
    with zipfile.ZipFile(pack) as z:
        require(len(expected) == len(z.infolist()) and set(z.namelist()) == expected,
                'Unexpected or duplicate data blocks')
        for info in z.infolist():
            require(0 < info.file_size <= bundle.MAX_BYTES, 'Bad block size')
            with z.open(info) as stream:
                require(hashlib.file_digest(stream, 'sha256').hexdigest() == info.filename,
                        'Damaged campaign block')
        for item in patches:
            with z.open(item) as stream:
                require(stream.read(len(bundle.MAGIC)) == bundle.MAGIC, 'Invalid campaign patch')
        with z.open(material['item']) as stream:
            require(stream.read(12) == b'Relic Chunky', 'Invalid living structure material')
        for role, item in movies.items():
            with z.open(item) as stream:
                require(stream.read(4) == b'\x1aE\xdf\xa3', f'Invalid Tyranid {role} container')
        for row in rows:
            if 'input' not in row:
                require(row['item'] == row['sha'] and z.getinfo(row['item']).file_size == row['size'],
                        'Raw campaign file does not match the index')
        def text(name):
            item = by_name[name]
            require('input' not in item and item['size'] < 65536, 'Malformed ' + name)
            return z.read(item['item']).decode('ascii').strip()
        require(text('k5-build.txt') == MARKER, 'Wrong installed marker')
        module = text(bundle.MOD + '.module').splitlines()
        require('ModVersion = '+VERSION.split('-')[0] in module and 'UIName = ' + bundle.TITLE in module
                and [line for line in module if line.lower().startswith('dllname')] == ['DllName = DXP3Mod'],
                'Wrong module version or title')
    return hashlib.sha256(raw).hexdigest(), index['payload'], len(rows)


def resources(payload, assets):
    return {'build.json': payload / 'build.json', 'setup.ico': assets / 'setup.ico',
            'manifest.txt': HERE / 'manifest.txt',
            **{'config/' + m + '.module': HERE / 'config' / (m + '.module') for m in deps16.NAMES}}


def check_archive(archive, files):
    """Inspect a one-file program without executing it."""
    names = {name.replace('\\', '/'): name for name in archive.toc}
    require('setup_app' in names and '_tcl_data/init.tcl' in names and '_tk_data/tk.tcl' in names,
            'Setup entry point or Tk runtime is missing')
    forbidden = {'workspace19.pyc', 'child19.pyc', 'candidate19.pyc', 'keytool.pyc',
                 'channel.pyc', 'preview.json', 'launcher.json', bundle.PACK}
    require(not forbidden.intersection(names), 'Development or update assets found in setup')
    for name in MODULES:
        item = name + '.pyc'
        require(item in names and archive.extract(names[item]).startswith(importlib.util.MAGIC_NUMBER),
                'Missing or invalid setup module ' + item)
    for name, path in files.items():
        require(name in names and archive.extract(names[name]) == path.read_bytes(),
                'Setup resource mismatch for ' + name)


def check_windows_x64(exe):
    """Refuse a console, 32-bit or non-Windows build before accepting the Win64 name."""
    with exe.open('rb') as stream:
        dos = stream.read(64)
        require(len(dos) == 64 and dos[:2] == b'MZ', 'Missing Windows executable header')
        stream.seek(int.from_bytes(dos[60:64], 'little'))
        header = stream.read(94)
    require(len(header) == 94 and header[:6] == b'PE\x00\x00\x64\x86'
            and header[24:26] == b'\x0b\x02' and header[92:94] == b'\x02\x00',
            'Expected the Windows x64 GUI installer')


def inspect_exe(exe, payload, assets):
    # Run in the selected build Python so the bytecode magic matches that interpreter.
    from PyInstaller.archive.readers import CArchiveReader
    check_windows_x64(exe)
    check_archive(CArchiveReader(str(exe)), resources(payload, assets))


def freeze(tmp, python, payload, assets):
    dist = tmp / 'dist'
    exe = dist / ENTRIES[0]
    env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
               PYINSTALLER_CONFIG_DIR=str(tmp / 'cache'), PYTHONDONTWRITEBYTECODE='1')
    env.pop('PYTHONPATH', None)
    flags = ['--onefile', '--windowed', '--debug=noarchive', '--name', 'K5-Setup',
             '--noupx', '--log-level', 'WARN', '--paths', str(HERE),
             '--icon', str(assets / 'setup.ico'), '--distpath', str(dist),
             '--specpath', str(tmp / 'spec'), '--workpath', str(tmp / 'obj')]
    for module in ('jobs19', 'disabled19', 'rotation19'):
        flags.extend(['--hidden-import', module])
    for name, source in resources(payload, assets).items():
        work._simple(source, directory=False)
        flags.extend(['--add-data', str(source) + ':' + str(Path(name).parent)])
    args = [str(python), '-B', '-I']
    child19.run(tmp, [*args, '-m', 'PyInstaller', *flags, str(HERE / 'setup_app.py')],
                cwd=tmp, check=True, env=env)
    work._absolute(dist)
    work._simple(exe, directory=False)
    # This interpreter reads the archive. The packaged setup is never executed.
    inspect = ('import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); '
               'from candidate19 import inspect_exe; inspect_exe(*map(Path,sys.argv[2:]))')
    child19.run(tmp, [*args, '-c', inspect, str(HERE), str(exe), str(payload), str(assets)],
                cwd=tmp, check=True, env=env)
    return exe


def prepare_guides(folder, tmp):
    """Inline the two local previews, with no external image, script or network dependency."""
    for name in ENTRIES[2:]:
        src = folder / name
        require(work._simple(src, directory=False).st_size < 256_000, 'Oversized guide')
        text = src.read_text('utf-8-sig')
        for phrase in (VERSION, *BASELINES, '2 500', '2 000', 'патруль', '45 секунд', 'во вступлении', 'эпилог', 'красное тело', 'чёрный панцирь',
                       '«Далее»', '10 построек', 'Кооператив пока недоступен',
                       'лаунчер 1.6', 'K5-Setup.exe'):
            require(phrase.casefold() in text.casefold(), 'Incomplete candidate guide ' + name)
        require(not re.search(r'(?i)https?://|file:|[a-z]:[/\\]|\\AppData\\|\.sav\b|\.cmp\b', text),
                'External link, save or local path in ' + name)
        if name == 'START.html':
            require(not re.search(r'(?i)<(?:script|iframe|object|embed|link|form)\b|\bon\w+\s*=|url\(', text),
                    'Active or external content in START.html')
            for image in PICTURES:
                src = REPO / 'docs' / 'images' / image
                link = '../../docs/images/' + image
                require(text.count(link) == 1 and work._simple(src, directory=False).st_size < 3_000_000,
                        'Check offline guide preview ' + image)
                encoded = base64.b64encode(src.read_bytes()).decode('ascii')
                text = text.replace(link, 'data:image/jpeg;base64,' + encoded)
        with (tmp / name).open('x', encoding='utf-8-sig', newline='\r\n') as target:
            target.write(text)


def write_zip(path, sources):
    with zipfile.ZipFile(path, 'x') as out:
        for name, source in zip(ENTRIES, sources, strict=True):
            info = zipfile.ZipInfo(name, (2026, 12, 29, 0, 0, 0))
            info.external_attr = 0o600 << 16
            info.compress_type = zipfile.ZIP_DEFLATED if name in ENTRIES[2:] else zipfile.ZIP_STORED
            with source.open('rb') as stream, out.open(info, 'w') as dst:
                shutil.copyfileobj(stream, dst, 1024**2)


def verify_zip(path, expected):
    require(path.name == NAME and work._simple(path, directory=False).st_size <= 2**31,
            'Invalid test ZIP name or size')
    with zipfile.ZipFile(path) as z:
        require(z.namelist() == list(ENTRIES), 'Unexpected or duplicate ZIP members')
        for info, wanted in zip(z.infolist(), expected, strict=True):
            require(info.file_size == wanted[0], 'ZIP member size mismatch ' + info.filename)
            with z.open(info) as stream:
                require(hashlib.file_digest(stream, 'sha256').hexdigest() == wanted[1],
                        'ZIP member digest mismatch ' + info.filename)
    return digest(path)


def build(payload, assets, output, guides=HERE / 'candidate19', python=Path(sys.executable)):
    payload, assets, output, guides = (work._absolute(Path(p).absolute())
                                       for p in (payload, assets, output, guides))
    parent, outer = scope(payload, output)
    python = Path(python).absolute()
    work._simple(python, directory=False)
    with work.session(JOB, base=parent) as tmp:
        index_hash, pack_hash, count = check_payload(payload)
        prepare_guides(guides, tmp)
        exe = freeze(tmp, python, payload, assets)
        require(digest(payload / 'build.json') == index_hash, 'Build index changed during packaging')
        sources = (exe, payload / bundle.PACK, *(tmp / n for n in ENTRIES[2:]))
        expected = [(p.stat().st_size, pack_hash if i == 1 else digest(p))
                    for i, p in enumerate(sources)]
        delivery = tmp / 'delivery'
        delivery.mkdir()
        archive = delivery / NAME
        write_zip(archive, sources)
        checksum = verify_zip(archive, expected)
        with (delivery / (NAME + '.sha256')).open('x', encoding='ascii', newline='\n') as receipt:
            receipt.write(checksum + '  ' + NAME + '\n')
        size = archive.stat().st_size
        work._verify(payload.parent.parent, parent)
        require(work._signature(payload.parent) == outer and not os.path.lexists(output),
                'Outer session or target changed')
        work._absolute(output)
        delivery.rename(output)
    print(f'PASS isolated ZIP {NAME} | {count} campaign files | {size} bytes | SHA-256 {checksum}')
    return output / NAME


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--payload', type=Path, required=True)
    cli.add_argument('--assets', type=Path, required=True)
    cli.add_argument('--guides', type=Path, default=HERE / 'candidate19')
    cli.add_argument('--output', type=Path, required=True)
    cli.add_argument('--python', type=Path, default=Path(sys.executable))
    build(**vars(cli.parse_args()))
