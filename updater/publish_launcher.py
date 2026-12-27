"""Publisher only. Bind the release to a versioned Win64 EXE on this repository."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import channel as c
import launcher as app


def generate(exe, output):
    if exe.name != 'Kaurava-V.exe' or not 0 < exe.stat().st_size <= app.MAX_EXE:
        raise ValueError('Expected the Windows launcher')
    if output.exists():
        previous = app.authenticate(output.read_bytes())
        if app.number(app.VERSION) <= app.number(previous.version):
            raise ValueError('Release numbers must increase')
    with exe.open('rb') as f:
        if f.read(2) != b'MZ':
            raise ValueError('Missing DOS header')
        f.seek(60)
        f.seek(struct.unpack('<I', f.read(4))[0])
        if f.read(6) != b'PE\0\0\x64\x86':
            raise ValueError('Expected an x64 executable')
        f.seek(0)
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    if exe.with_suffix('.exe.sha256').read_text('ascii').strip() != digest+'  '+exe.name:
        raise ValueError('Build digest differs')
    data = dict(app.IDENTITY, version=app.VERSION, size=exe.stat().st_size, sha256=digest)
    from keytool import private_key
    signature = private_key().sign(app.DOMAIN + c.canonical(data))
    raw = json.dumps(dict(release=data, signature=signature.hex()), indent=2).encode('ascii')+b'\n'
    release = app.authenticate(raw)
    temp = output.with_suffix('.tmp')
    temp.write_bytes(raw)
    temp.replace(output)
    print(release.url, release.size, release.sha256)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('exe', type=Path)
    generate(cli.parse_args().exe, c.ROOT / 'updates/launcher.json')
