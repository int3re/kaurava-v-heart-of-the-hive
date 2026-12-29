"""Package the GUI. Only the verified EXE and digest outlive the build."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import marshal
import os
import re
import sys
from types import CodeType

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTALLER = REPO / 'installer'
sys.path.insert(0, str(REPO))
import workspace19
import child19


PREVIEW = REPO / 'updates/preview.json'
MODULES = {
    **{m: INSTALLER / (m+'.py') for m in ('setup_core', 'deps16', 'legacy16', 'rotation19',
                                           'jobs19', 'disabled19', 'bundle', 'sga')},
    **{m: HERE / (m+'.py') for m in ('channel', 'launcher', 'compat19', 'model_view')},
    'campaign_build18': REPO / 'native/campaign_build18.py',
    'audit_models182': REPO / 'src/audit_models182.py',
}
RESOURCES = {
    'manifest.txt': INSTALLER / 'manifest.txt',
    **{'config/'+name+'.module': INSTALLER / 'config' / (name+'.module')
       for name in ('FreeUI', 'Tyranids', 'Tyranids_Art')},
}
_PYC = importlib.util.MAGIC_NUMBER + b'\x01' + bytes(11)
_CODE = marshal.dumps(compile('pass','check.py','exec'))[0] & 127
_CLIENT = {m+'.pyc' for m in MODULES}
_ASSETS = {*RESOURCES, 'preview.json', 'portrait_full.png', 'sigil.png',
           'licenses/NOTICE.txt', 'licenses/LICENSE.txt', 'licenses/GPL-3.0-only.txt',
           'licenses/LGPL-3.0-only.txt'}


def _compiled(path, cached):
    """Recreate PyInstaller's short filenames without loading code from the EXE.

    The build may keep the original code object in its analysis cache. This
    affects marshal reference flags even when the source bytes are identical.
    """
    name = path.stem + '.py'
    def shorten(code):
        return code.replace(co_filename=name, co_consts=tuple(
            shorten(value) if isinstance(value, CodeType) else value for value in code.co_consts))
    code = compile(path.read_bytes(), str(path), 'exec', dont_inherit=True, optimize=0)
    if cached:
        return marshal.dumps(shorten(code))
    code = shorten(code)
    return marshal.dumps(code)


def _feed(raw, current):
    # This imports only the public channel verifier. Never import keytool,
    # the publisher or the Qt entry point into the build check.
    from updater import channel
    if current and raw != PREVIEW.read_bytes():
        raise ValueError('Embedded preview.json differs from the release channel')
    signed = json.loads(raw)
    if not isinstance(signed,dict) or set(signed) != {'release','signature'}:
        raise ValueError('Unexpected fields in preview.json')
    if current:
        channel.authenticate(raw)
    else:
        # A previous delivery may predate the current install floor. This is
        # only for recognising the old output, never for installing its mod.
        channel.authenticate(raw, floor='0.0.0 preview')


def _library(parts):
    """Known runtime families, independent of installed patch and ABI numbers."""
    root, leaf = parts[0], parts[-1]
    if leaf.endswith('.dll'):
        system = re.fullmatch(
            r'(?:(?:api|ext)-ms-win-[a-z0-9_-]+|ucrtbase[d]?|python3\d*t?(?:_d)?|'
            r'(?:msvcp|msvcr|vcruntime|concrt|vcomp)\d+(?:_\d+|_atomic_wait|_codecvt_ids|_threads|_coroutine)?d?|'
            r'lib(?:ssl|crypto|ffi|lzma|bz2|zstd)(?:-\d+(?:\.\d+)*)?(?:-x64)?|sqlite\d+|zlib\d*)\.dll',
            leaf)
        if system and (len(parts) == 1 or root in ('pyside6','shiboken6','cryptography')):
            return True
        if root == 'pyside6':
            return bool(re.fullmatch(r'(?:qt\d+[a-z0-9_]+|pyside\d+\.abi\d+|opengl32sw|libegl|'
                                     r'libglesv2|d3dcompiler_\d+|dxcompiler|dxil)\.dll',leaf)
                        or ('plugins' in parts and leaf.startswith('q')))
        return root == 'shiboken6' and bool(re.fullmatch(r'shiboken\d+\.abi\d+\.dll',leaf))
    if leaf.endswith('.pyd'):
        name = leaf.split('.')[0]
        if len(parts) == 1:
            return name in sys.stdlib_module_names or name == '_cffi_backend'
        return ((root == 'pyside6' and name.startswith('qt')) or
                (root == 'shiboken6' and name == 'shiboken') or
                (root == 'cryptography' and name in ('_rust','_openssl')))
    return False


def _members(archive):
    names = {}
    seen = set()
    private = {'child19', 'workspace19', 'keytool', 'publish', 'publish_launcher', 'candidate19',
               'make_payload', 'build19', 'setup_app', 'setup_gui', 'kauravav-publisher',
               'diagnostics', 'diagnostic', '__pycache__'}
    for key in archive.toc:
        name = key.replace('\\','/')
        parts = name.casefold().split('/')
        if (':' in name or any(not part or part in ('.','..') or part.endswith((' ','.'))
                               for part in parts) or name.casefold() in seen):
            raise ValueError('Ambiguous launcher archive path')
        seen.add(name.casefold())
        leaf = parts[-1]
        if (any(p.split('.')[0] in private for p in parts)
                or leaf.startswith(('qa_', 'test_', 'diagnostic', 'k5-debug'))):
            raise ValueError('Publisher, private or development file in launcher: '+name)
        root = name.split('/')[0]
        # Restrict application data as well as modules. Diagnostic exports,
        # private key files, side-loaded ZIPs, and native lab programs are
        # never launcher resources, under any spelling or subdirectory.
        runtime = root in ('PySide6','shiboken6','cryptography','_pyi_rth_utils')
        metadata = root.startswith('cryptography-') and root.endswith('.dist-info')
        kind = archive.toc[key][-1]
        if not (
            name in _CLIENT or name in _ASSETS or name in ('dashboard','PYZ.pyz')
            or (kind == 's' and name.startswith(('pyi_rth_', 'pyiboot')) and '/' not in name)
            or (kind == 'm' and (name == 'struct' or name.startswith('pyimod')) and '/' not in name)
            or (leaf.endswith('.pyc') and (root.removesuffix('.pyc') in sys.stdlib_module_names or runtime))
            or _library(parts)
            or (root == 'PySide6' and leaf.endswith('.qm'))
            or (metadata and (leaf in {'installer','metadata','record','requested','wheel',
                                      'license','license.apache','license.bsd'} or
                              (len(parts) == 3 and parts[1] == 'sboms' and leaf.endswith('.json'))))
        ):
            raise ValueError('Unexpected launcher archive member '+name)
        names[name] = key
    return names


def check_archive(exe, *, current=True):
    """Inspect onefile data in memory. Never execute or unmarshal archived code."""
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(exe))
    names = _members(archive)
    def read(name, kind='b', limit=2_000_000):
        if name not in names:
            raise ValueError('Launcher missing '+name)
        key = names[name]
        _, _, size, _, actual = archive.toc[key]
        if actual != kind or not 0 < size <= limit:
            raise ValueError('Invalid type or size for '+name)
        data = archive.extract(key)
        if len(data) != size:
            raise ValueError('Invalid data for '+name)
        return data
    _feed(read('preview.json'), current)
    for name, path in RESOURCES.items():
        data = read(name)
        if current and data != path.read_bytes():
            raise ValueError('Stale launcher resource '+name)
    required = _CLIENT if current else _CLIENT - {'rotation19.pyc','jobs19.pyc','disabled19.pyc'}
    missing = required - names.keys()
    if missing:
        raise ValueError('Launcher missing '+min(missing))
    # Inspect the header of runtime dependencies too. Compare only project
    # code against local sources. The old delivery has its own receipt.
    for name in ['dashboard', *(key for key in names if key.casefold().endswith('.pyc'))]:
        script = name == 'dashboard'
        data = read(name, 's' if script else 'b', 8_000_000)
        prefix = b'' if script else _PYC
        if (len(data) < len(prefix)+32 or not data.startswith(prefix)
                or (data[len(prefix)] & 127) != _CODE):
            raise ValueError('Invalid launcher bytecode '+name)
        if not current or (not script and name not in _CLIENT):
            continue
        path = HERE/'dashboard.py' if script else MODULES[name[:-4]]
        if not any(data == prefix+_compiled(path,cached) for cached in (True,False)):
            raise ValueError('Stale or changed launcher code '+name)
    # --debug=noarchive leaves a header and an empty marshal list. Extra
    # modules here would escape the checks on individually packaged pycs.
    if read('PYZ.pyz','z',64) != (b'PYZ\0'+importlib.util.MAGIC_NUMBER+
                                    (17).to_bytes(4,'big')+bytes(5)+marshal.dumps([])):
        raise ValueError('Launcher must use an empty PYZ')


def _pair(folder, *, current=False):
    """Only a dedicated folder with our two certified files is replaceable."""
    workspace19._absolute(folder)
    exe = folder / 'Kaurava-V.exe'
    checksum = folder / (exe.name + '.sha256')
    if set(folder.iterdir()) != {exe, checksum}:
        raise FileExistsError('Launcher output contains other or incomplete files')
    workspace19._simple(exe, directory=False)
    if workspace19._simple(checksum, directory=False).st_size > 128:
        raise ValueError('Unexpected launcher receipt')
    with exe.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if checksum.read_text('ascii') != digest + '  ' + exe.name + '\n':
        raise ValueError('Launcher output has been modified')
    check_archive(exe, current=current)
    return digest


def _pending(out):
    # Bind the journal to the requested parent and directory name. Never
    # discover candidate outputs by enumerating a drive or the project.
    prefix = os.path.normcase(str(out))
    owner = repr(workspace19._signature(out.parent))
    key = hashlib.sha256((prefix + '\n' + owner).encode('utf-8')).hexdigest()[:32]
    return out.with_name('.k5-launcher-' + key + '.previous')


def _recover(out, tmp):
    old = _pending(out)
    if os.path.lexists(old):
        _pair(old)
        if not os.path.lexists(out):
            old.rename(out)
        else:
            _pair(out)
            old.rename(tmp / 'retired')


def _publish(dist, out, tmp, target):
    """Move the directory in one operation. Keep a verified old pair until success."""
    workspace19._absolute(out)
    fresh = _pair(dist, current=True)
    old = _pending(out)
    if os.path.lexists(old):
        raise FileExistsError('An earlier launcher switch is still pending')
    if target is not None:
        if not os.path.samestat(target, out.lstat()):
            raise ValueError('Launcher delivery directory changed')
        if any(out.iterdir()):
            if _pair(out) == fresh:
                return
            out.rename(old)
        else:
            out.rmdir()
    elif os.path.lexists(out):
        raise FileExistsError(out)
    try:
        dist.rename(out)
        if _pair(out) != fresh:
            raise ValueError('Launcher changed during publication')
    except BaseException:
        if os.path.lexists(old) and not os.path.lexists(out):
            _pair(old)
            old.rename(out)
        raise
    if os.path.lexists(old):
        _pair(old)
        old.rename(tmp / 'prior')


def build(art, icon, out):
    parent = workspace19.root()
    out = workspace19._absolute(Path(out).absolute())
    if out.drive != parent.drive or parent.is_relative_to(out) or any(
            out.is_relative_to(parent / name) for name in
            ('current', 'resources', 'locks', 'verified-before-publish', 'temp')):
        raise ValueError('Use a separate launcher delivery directory')
    out.parent.mkdir(parents=True, exist_ok=True)
    workspace19._absolute(out)
    with workspace19.session('launcher', base=parent) as tmp:
        _recover(out, tmp)
        target = out.lstat() if os.path.lexists(out) else None
        dist = tmp / 'dist'
        env = os.environ.copy()
        env.update(TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
                   PYINSTALLER_CONFIG_DIR=str(tmp / 'cache'), PYTHONDONTWRITEBYTECODE='1')
        # A PYZ archive would reopen the old path for late imports during
        # an in-place update. Keep the existing extracted-bytecode layout.
        flags = ['--onefile', '--windowed', '--debug=noarchive', '--name', 'Kaurava-V',
                 '--noconfirm', '--log-level', 'WARN', '--paths', str(INSTALLER),
                 '--paths', str(REPO/'native'), '--paths', str(REPO/'src'), '--noupx',
                 '--hidden-import', 'rotation19', '--hidden-import', 'jobs19', '--icon', str(icon.resolve()),
                 '--distpath', str(dist), '--specpath', str(tmp / 'spec'),
                 '--workpath', str(tmp / 'obj')]
        for path, root in ((INSTALLER/'config', 'config'), (INSTALLER/'manifest.txt', '.'),
                           (art/'sigil.png', '.'), (art/'portrait_full.png', '.'),
                           (PREVIEW, '.'), (HERE/'NOTICE.txt', 'licenses'),
                           (HERE/'LGPL-3.0-only.txt', 'licenses'), (HERE/'GPL-3.0-only.txt', 'licenses'),
                           (Path(sys.base_prefix)/'LICENSE.txt', 'licenses')):
            flags.extend(['--add-data', str(path.resolve()) + ':' + root])
        child19.run(tmp, [sys.executable, '-m', 'PyInstaller', *flags, str(HERE/'dashboard.py')],
                    check=True, env=env)
        exe = dist / 'Kaurava-V.exe'
        check_archive(exe)
        with exe.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        checksum = dist / (exe.name + '.sha256')
        checksum.write_text(digest + '  ' + exe.name + '\n', encoding='ascii')
        size = exe.stat().st_size
        _publish(dist, out, tmp, target)
    print(digest, size)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('art', type=Path)
    cli.add_argument('icon', type=Path)
    cli.add_argument('out', type=Path)
    args = cli.parse_args()
    build(args.art, args.icon, args.out)
