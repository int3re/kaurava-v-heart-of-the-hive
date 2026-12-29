"""Package the GUI. Only the verified EXE and digest outlive the build."""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import os
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTALLER = REPO / 'installer'
sys.path.insert(0, str(REPO))
import workspace19
import child19


def check_archive(exe):
    """Check the one-file archive without extracting or running the application."""
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(exe))
    if {'child19.pyc', 'workspace19.pyc'}.intersection(archive.toc):
        raise ValueError('Development-only workspace module in launcher')
    for module in ('setup_core', 'deps16', 'legacy16', 'rotation19', 'jobs19', 'disabled19', 'bundle', 'channel'):
        item = module + '.pyc'
        if item not in archive.toc or not archive.extract(item).startswith(importlib.util.MAGIC_NUMBER):
            raise ValueError(f'Launcher missing or invalid module {item}')


def _pair(folder):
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
    check_archive(exe)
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
    fresh = _pair(dist)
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
                           (REPO/'updates/preview.json', '.'), (HERE/'NOTICE.txt', 'licenses'),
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
