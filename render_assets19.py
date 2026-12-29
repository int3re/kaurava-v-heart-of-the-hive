"""Run one guarded Blender study. Only verified PNGs leave the working session."""
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import child19
import workspace19 as work

HERE = Path(__file__).absolute().parent
JOB = 'render-assets'
VIEWS = ('nest', 'colony', 'rift', 'mouth', 'node', 'court')
SOURCES = ('build', 'terrain', 'snapshot')
SCENES = {'colony': 'colony15.py', 'garrison': 'render-garrison15.py'}
STAMP = '.k5-stills'
SLOTS = {f'colony-{source}-{quality}': {name + '.png' for name in VIEWS}
         for source in SOURCES for quality in ('full', 'draft')}
SLOTS.update({'garrison-' + key: {str(i) + '.png' for i in range(1, count + 1)}
              for key, count in (('full', 5), ('draft', 5), ('angles', 20))})


def context(kind, script):
    """Called inside Blender before editing the scene or opening any output."""
    root = work.root()
    tmp = root / 'temp' / JOB / 'files'
    if (Path(script).name != SCENES[kind] or Path(script) != Path(os.environ.get('K5_RENDER_SCRIPT', ''))
            or any(Path(os.environ.get(k, '')) != tmp for k in ('K5_JOB_DIR', *work.TEMP_VARS))):
        raise ValueError('Use render_assets19.py with a dedicated work session')
    # Verify both the parent-approved bytes and the actual directory IDs.
    marker = work._verify(tmp.parent, root)
    raw = marker.read_bytes()
    if hashlib.sha256(raw).hexdigest() != os.environ.get('K5_RENDER_SCOPE'):
        raise ValueError('Render session marker changed')
    try:
        child19.ensure_idle(tmp)
    except child19.Busy:
        pass
    else:
        raise ValueError('No live Blender lease')
    out = work._absolute(tmp / 'images')
    if not out.is_dir() or any(out.iterdir()):
        raise ValueError('Expected empty render staging')
    return (work._absolute(os.environ['K5_SCENE_ROOT']),
            root / 'current/KauravaNative/Mod/Data', out)


def validate_png(path, size):
    from PIL import Image
    if not 32 < work._simple(path, directory=False).st_size <= 256 * 1024**2:
        raise ValueError('Unexpected still size')
    with path.open('rb') as f:
        f.seek(-12, os.SEEK_END)
        if f.read() != b'\0\0\0\0IEND\xaeB\x60\x82':
            raise ValueError('Incomplete PNG or unexpected trailing data')
    with Image.open(path) as image:
        if image.format != 'PNG' or image.size != size or getattr(image, 'n_frames', 1) != 1:
            raise ValueError('Unexpected image format or dimensions')
        image.verify()
    with Image.open(path) as image:
        image.load()
        extrema = image.getextrema()
        if (image.mode not in ('RGB', 'RGBA') or not any(a != b for a, b in extrema[:3])
                or (image.mode == 'RGBA' and not extrema[3][1])):
            raise ValueError('Empty Blender frame')


def _entry(path, *, stamp=False):
    st = work._simple(path, directory=False)
    identity = child19.identity(path, st)
    try:
        fd = child19._probe(path)
    except child19.Busy as exc:
        raise PermissionError(f'Render artifact is in use: {path.name}') from exc
    with os.fdopen(fd, 'rb') as f:
        if not os.path.samestat(st, os.fstat(f.fileno())):
            raise ValueError('Replaced render file')
        if stamp:
            if st.st_size > 8192:
                raise ValueError('Oversized render marker')
            raw = f.read()
            state = json.loads(raw)
            if raw != json.dumps(state, sort_keys=True).encode('ascii'):
                raise ValueError('Render marker changed')
            return state
        return [*identity, st.st_size, st.st_mtime_ns, hashlib.file_digest(f, 'sha256').hexdigest()]


def _manifest(folder, slot, previous):
    work._absolute(folder)
    names = {p.name for p in folder.iterdir()} - {STAMP}
    if not names or not names <= SLOTS[slot]:
        raise ValueError('Unrecognized render assets')
    marker = work._simple(folder / STAMP, directory=False)
    return dict(schema='k5-stills-v1', slot=slot, root=work._signature(work.root()),
                directory=work._signature(folder), marker=child19.identity(folder / STAMP, marker),
                previous=previous, files={name: _entry(folder / name) for name in names})


def _verify(folder, slot):
    work._absolute(folder)
    data = _entry(folder / STAMP, stamp=True)
    if not isinstance(data, dict) or data != _manifest(folder, slot, data.get('previous')):
        raise ValueError(f'Protected modified render output: {folder.name}')
    return data


def _settle(tmp, parent, slot):
    dest, prior = parent / slot, parent / ('.replacing-' + slot)
    if not os.path.lexists(prior):
        return
    old = _verify(prior, slot)
    if not os.path.lexists(dest):
        prior.rename(dest)
        return
    if _verify(dest, slot)['previous'] != old['directory'] or _verify(prior, slot) != old:
        raise ValueError('Unrelated or modified render outputs')
    prior.rename(tmp / ('retired-' + str(old['directory'][1])))


def _publish(tmp, parent, slot):
    """Preserve other views of the same subject when rendering just one angle."""
    stage, dest = tmp / 'images', parent / slot
    old = _verify(dest, slot) if os.path.lexists(dest) else None
    if old:
        for name, signature in old['files'].items():
            if not (stage / name).exists():
                shutil.copyfile(dest / name, stage / name)
                if _entry(stage / name)[-1] != signature[-1]:
                    raise ValueError('Previous still changed during copy')
    with (stage / STAMP).open('x', encoding='ascii') as f:
        json.dump(_manifest(stage, slot, old and old['directory']), f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    _verify(stage, slot)
    if old:
        if _verify(dest, slot) != old:
            raise ValueError('Changed render output')
        dest.rename(parent / ('.replacing-' + slot))
    try:
        stage.rename(dest)
        _verify(dest, slot)
    finally:
        _settle(tmp, parent, slot)
    return dest


def plan(args, root):
    if args.kind == 'garrison':
        mode = 'angles' if args.angles else ('draft' if args.draft else 'full')
        size = {'angles': 272, 'draft': 384, 'full': 1024}[mode]
        slot = 'garrison-' + mode
        names = {str(n) + '.png' for n in args.plates} or SLOTS[slot]
        if not names <= SLOTS[slot]:
            raise ValueError('Unknown garrison plate')
        return slot, names, (size, size), [mode, *map(str, args.plates)]
    if args.angles or args.plates:
        raise ValueError('Plate selection is only valid for a garrison render')
    source = args.source
    if source == 'auto':
        source = 'build' if (root / 'current/KauravaNative').is_dir() else 'snapshot'
    width = args.width if args.width is not None else (880 if args.draft else 1920)
    height = args.height if args.height is not None else round(width * 1061 / 1920)
    samples = args.samples if args.samples is not None else (5 if args.draft else 18)
    if not (16 <= width <= 7680 and 8 <= height <= 4320 and 1 <= args.threads <= 64
            and 1 <= samples <= 1024):
        raise ValueError('Invalid render settings')
    mode = 'draft' if args.draft else 'full'
    argv = ['--source', source, '--view', *dict.fromkeys(args.view), '--width', str(width),
            '--height', str(height), '--threads', str(args.threads), '--device', args.device,
            '--samples', str(samples)]
    if args.draft:
        argv.append('--draft')
    return f'colony-{source}-{mode}', {n + '.png' for n in args.view}, (width, height), argv


def _command(executable, script, options):
    return [str(executable), '--background', '--factory-startup', '--disable-autoexec',
            '--python-exit-code', '1', '--python', str(script), '--', *options]


def render(args):
    import build19
    root = work.root()
    scenes = work._absolute(args.scene_root)
    script = work._absolute(args.scripts) / SCENES[args.kind]
    for path in (script, args.blender):
        if not path.is_absolute():
            raise ValueError('Use absolute input paths')
        work._simple(path, directory=False)
    if not scenes.is_dir() or any(p.is_relative_to(root / 'temp' / JOB) for p in (scenes, script)):
        raise ValueError('Keep inputs outside render scratch')
    # Snapshot studies and the fifth portrait (the standalone orbital ship)
    # read only the scene archive. Other views also read the current build.
    independent = ((args.kind == 'colony' and args.source == 'snapshot') or
                   (args.kind == 'garrison' and args.plates and all(i % 5 == 0 for i in args.plates)))
    lock = nullcontext() if independent else work._lock(root, 'build')
    with lock, work.session(JOB) as tmp:
        slot, names, size, options = plan(args, root)
        if not independent:
            build19.verify(root / 'current')
        if not args.check_only:
            parent = work._folder(root / 'renders')
            for key in SLOTS:
                _settle(tmp, parent, key)
            if os.path.lexists(parent / slot):
                _verify(parent / slot, slot)
        images = work._folder(tmp / 'images')
        session = work._verify(tmp.parent, root)
        env = dict(os.environ, K5_JOB_DIR=str(tmp), K5_RENDER_SCRIPT=str(script),
                   K5_RENDER_SCOPE=hashlib.sha256(session.read_bytes()).hexdigest(),
                   K5_SCENE_ROOT=str(scenes), PYTHONDONTWRITEBYTECODE='1')
        for key in ('BLENDER_USER_CONFIG', 'BLENDER_USER_DATAFILES', 'BLENDER_USER_SCRIPTS',
                    'BLENDER_USER_EXTENSIONS', 'BLENDER_USER_RESOURCES', 'CUDA_CACHE_PATH',
                    'OPTIX_CACHE_PATH', 'XDG_CACHE_HOME', 'APPDATA', 'LOCALAPPDATA', 'USERPROFILE'):
            env[key] = str(work._folder(tmp / key))
        env['HOME'] = env['USERPROFILE']
        log = tmp / 'blender.log'
        with log.open('xb') as stream:
            result = child19.run(tmp, _command(args.blender, script, options), cwd=tmp, env=env,
                                 creationflags=(getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                                                | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)),
                                 stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
        if result.returncode:
            with log.open('rb') as stream:
                stream.seek(max(0, log.stat().st_size - 4096))
                print(stream.read().decode('utf8', errors='replace'), file=sys.stderr)
            raise subprocess.CalledProcessError(result.returncode, result.args)
        work._verify(tmp.parent, root)
        work._absolute(images)
        if {p.name for p in images.iterdir()} != names:
            raise ValueError('Incomplete or unexpected Blender output')
        for path in images.iterdir():
            validate_png(path, size)
        if args.check_only:
            print('Verified without publishing:', slot, size, sorted(names))
            return None
        return _publish(tmp, parent, slot)


def parse(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('kind', choices=SCENES)
    cli.add_argument('--blender', type=Path, required=True)
    cli.add_argument('--scene-root', type=Path, required=True)
    cli.add_argument('--scripts', type=Path, default=HERE / 'src')
    cli.add_argument('--source', choices=('auto', *SOURCES), default='auto')
    cli.add_argument('--view', nargs='+', choices=VIEWS, default=['nest', 'colony'])
    cli.add_argument('--plates', nargs='+', type=int, default=[])
    cli.add_argument('--angles', action='store_true')
    cli.add_argument('--draft', action='store_true')
    cli.add_argument('--check-only', action='store_true')
    cli.add_argument('--width', type=int)
    cli.add_argument('--height', type=int)
    cli.add_argument('--samples', type=int)
    cli.add_argument('--threads', type=int, default=8)
    cli.add_argument('--device', choices=('CPU', 'CUDA', 'OPTIX'), default='CPU')
    return cli.parse_args(argv)


if __name__ == '__main__':
    try:
        result = render(parse())
    except work.Busy as exc:
        raise SystemExit(f'Build or render busy. Retry when it finishes. {exc}') from exc
    if result:
        print('Verified Blender output:', result)
