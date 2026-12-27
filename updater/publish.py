"""Build the signed feed locally after validating the exact release archive."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import zipfile

from channel import (ROOT, REPO, archive, authenticate, bundle, canonical,
                     legacy16, target, version)
from keytool import private_key


def digest(stream):
    h = sha256()
    while block := stream.read(1024 * 1024):
        h.update(block)
    return h.hexdigest()


def generate(build, package, title, notes, output):
    index = json.loads(build.read_bytes())
    number = index['version']
    if package.name != archive(number):
        raise ValueError("Unexpected ZIP name")
    sources = dict(legacy16.SOURCES)
    if output.exists():
        last = authenticate(output.read_bytes(), floor="0.18.1-preview.1")
        old = last['index']
        if version(number) <= version(old['version']):
            raise ValueError("Publish a higher version with a new installed marker")
        sources.update(last['sources'])
        tree = legacy16.fingerprint((r['file'].lower(), r['size'], r['sha']) for r in old['files'])
        sources[last['marker']] = [old['version'], last['index_sha'], tree]
    marker = number.split('-')[0] + ' preview'
    data = dict(channel=REPO, schema=1, marker=marker, sources=sources, index=index,
                index_sha=sha256(build.read_bytes()).hexdigest(), title=title, notes=notes,
                size=package.stat().st_size)
    with target(data):
        bundle.validate_index(index)
    with package.open('rb') as f:
        data['sha256'] = digest(f)
    with zipfile.ZipFile(package) as z:
        with z.open(bundle.PACK) as pack:
            if digest(pack) != index['payload'] or z.getinfo(bundle.PACK).file_size != index['bytes']:
                raise ValueError("The ZIP does not match the release index")
    key = next(x for x in index['files'] if x['file'] == 'k5-build.txt')
    if not any(sha256((marker + ending).encode()).hexdigest() == key['sha'] for ending in ('', '\n','\r\n')):
        raise ValueError("The build marker does not match")
    sig = private_key().sign(canonical(data))
    raw = json.dumps(dict(release=data, signature=sig.hex()), ensure_ascii=False, indent=1).encode('utf-8') + b'\n'
    authenticate(raw)
    output.parent.mkdir(exist_ok=True, parents=True)
    temp = output.with_suffix('.tmp')
    temp.write_bytes(raw)
    temp.replace(output)
    print(number, data['sha256'], len(index['files']), 'files')


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument('index', type=Path)
    cli.add_argument('zip', type=Path)
    cli.add_argument('title')
    cli.add_argument('changes', nargs=3)
    args = cli.parse_args()
    generate(args.index, args.zip, args.title, args.changes, ROOT / 'updates/preview.json')
