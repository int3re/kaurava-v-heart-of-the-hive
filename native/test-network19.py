"""Run the localhost Steam adapter double with disposable strategy fixtures."""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test(executable, rounds, corpus=None, build=None, maps=None):
    if not 1 <= rounds <= 1000:
        raise ValueError("use 1..1000 rounds")
    if not build:
        build = hashlib.sha256(executable.read_bytes()).hexdigest()
    generate = runpy.run_path(str(HERE / 'test-host17.py'))
    strategy, battle = generate['strategy'], generate['battle']
    first, second = strategy(34), strategy(35, 650, True)
    source = [first, second]
    if corpus:
        sources = sorted(corpus.glob('**/*.cmp'))
        if not sources:
            raise ValueError("empty campaign corpus")
        for path in sources:
            if path.stat().st_size > 1024 * 1024:
                raise ValueError("map fixture too large")
            source.append(path.read_bytes().hex())
    result = subprocess.run([executable,'audit',build], input='\n'.join(source)+'\n',
                            text=True,capture_output=True,timeout=60,creationflags=FLAGS)
    if result.returncode or result.stdout.strip() != f"MAPS OK {len(source)}":
        raise RuntimeError("Strategy check failed: "+result.stderr)
    print(result.stdout.strip(),flush=True)
    with tempfile.TemporaryDirectory(prefix='campaign19-') as tmp:
        folder = Path(tmp)
        for name, blob in [('first.cmp', first),('second.cmp',second),
                           ('city.sav',battle(34)),('masts.sav',battle(35))]:
            (folder/name).write_bytes(bytes.fromhex(blob))
        menu = subprocess.run([executable,'menu',build,folder],capture_output=True,
                              text=True,timeout=20,creationflags=FLAGS)
        if menu.returncode or not menu.stdout.startswith('MENU OK launchers=3 guards=6 '):
            raise RuntimeError('Campaign frontend failed: '+menu.stderr)
        print(menu.stdout.strip(),flush=True)
        if maps:
            terrain = subprocess.run([executable,'terrain',build,folder,maps],capture_output=True,
                                     text=True,timeout=30,creationflags=FLAGS)
            if terrain.returncode or not terrain.stdout.startswith('TERRAIN OK maps=5 cells=325125 '):
                raise RuntimeError('Terrain test failed: '+terrain.stderr)
            print(terrain.stdout.strip(),flush=True)
        trial = subprocess.run([executable,'soak',build,folder], capture_output=True,
                               text=True,timeout=60,creationflags=FLAGS)
        if trial.returncode or not trial.stdout.startswith("SOAK OK seed=20261227 attempts=4096 "):
            raise RuntimeError("Order stress test failed: "+trial.stderr)
        print(trial.stdout.strip(),flush=True)
        with subprocess.Popen([executable,'host',build,folder,str(rounds)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True,creationflags=FLAGS) as host:
            try:
                port = host.stdout.readline().strip()
                if not port.isdecimal() or not 1 <= int(port) <= 65535:
                    raise RuntimeError('No loopback port')
                guest = subprocess.run([executable,'guest',build,port,str(rounds)],
                                       capture_output=True,text=True,timeout=75,creationflags=FLAGS)
                if guest.returncode and host.poll() is None:
                    try:
                        host.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        host.kill()
                output, err = host.communicate(timeout=10)
                if (host.returncode or guest.returncode or
                        not output.startswith(f"HOST OK starts=2 moves={rounds+3} maps=3 ") or
                        guest.stdout.strip()!='GUEST OK starts=2 connection=3 last=1'):
                    raise RuntimeError('Host: '+err+' Guest: '+guest.stderr)
                print(output.strip())
                print(guest.stdout.strip())
            finally:
                if host.poll() is None:
                    host.kill()
                    host.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('exe', type=Path)
    parser.add_argument('--rounds',type=int,default=50)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--build')
    parser.add_argument('--maps', type=Path)
    args = parser.parse_args()
    test(args.exe.resolve(),args.rounds,args.corpus,args.build,args.maps)
