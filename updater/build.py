"""Package the GUI and only its public verification inputs."""
from pathlib import Path
import argparse
import hashlib
import sys
import subprocess

cli = argparse.ArgumentParser()
cli.add_argument('art', type=Path)
cli.add_argument('icon', type=Path)
cli.add_argument('out', type=Path)
args = cli.parse_args()
out = args.out.resolve()
here = Path(__file__).resolve().parent
repo = here.parent
installer = repo / 'installer'
# Extract bytecode into the one-file runtime directory. A PYZ archive
# would reopen the old path for late imports during an in-place update.
flags = ['--onefile', '--windowed', '--debug=noarchive', '--name', 'Kaurava-V', '--noconfirm',
         '--log-level', 'WARN', '--paths', str(installer), '--paths', str(repo/'native'), '--paths', str(repo/'src'), '--noupx',
         '--icon', str(args.icon.resolve()), '--distpath', str(out),
         '--specpath', str(out / 'spec'), '--workpath', str(out / 'obj')]
for path, root in ((installer/'config', 'config'), (installer/'manifest.txt', '.'),
                   (args.art/'sigil.png', '.'), (args.art/'portrait_full.png', '.'),
                   (repo/'updates/preview.json', '.'), (here/'NOTICE.txt', 'licenses'),
                   (here/'LGPL-3.0-only.txt', 'licenses'), (here/'GPL-3.0-only.txt', 'licenses'),
                   (Path(sys.base_prefix)/'LICENSE.txt','licenses')):
    flags.extend(['--add-data', str(path.resolve()) + ':' + root])
subprocess.run([sys.executable, '-m', 'PyInstaller', *flags, str(here/'dashboard.py')],check=True)
exe = out / 'Kaurava-V.exe'
digest = hashlib.sha256(exe.read_bytes()).hexdigest()
(out / (exe.name+'.sha256')).write_text(digest + '  '+exe.name+'\n',encoding='ascii')
print(digest, exe.stat().st_size)
