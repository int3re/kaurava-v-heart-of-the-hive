"""Run the localhost Steam adapter double with disposable strategy fixtures."""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test(executable, rounds, corpus=None, build=None, maps=None, recorded=None, data=None, diagrams=False):
    if not 1 <= rounds <= 1000:
        raise ValueError("use 1..1000 rounds")
    if not build:
        build = hashlib.sha256(executable.read_bytes()).hexdigest()
    generate = runpy.run_path(str(HERE / 'test-host17.py'))
    strategy, battle = generate['strategy'], generate['battle']
    first, second = strategy(34), strategy(35, 650, True, kept=True)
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
    lines=result.stdout.splitlines()
    if (result.returncode or len(lines)!=2 or lines[0]!=f"MAPS OK {len(source)}" or
            not lines[1].startswith('SAVES OK eligible=')):
        raise RuntimeError("Strategy check failed: "+result.stderr)
    print(result.stdout.strip(),flush=True)
    with tempfile.TemporaryDirectory(prefix='campaign19-') as tmp:
        folder = Path(tmp)
        for name, blob in [('home.cmp',strategy(0xffffffff)),('first.cmp', first),('second.cmp',second),
                           ('named.cmp',strategy(35,650,False,kept=True)),
                           ('city.sav',battle(34)),('masts.sav',battle(35))]:
            (folder/name).write_bytes(bytes.fromhex(blob))
        menu = subprocess.run([executable,'menu',build,folder],capture_output=True,
                              text=True,timeout=20,creationflags=FLAGS)
        if menu.returncode or not menu.stdout.startswith('MENU OK launchers=3 guards=6 '):
            raise RuntimeError('Campaign frontend failed: '+menu.stderr)
        print(menu.stdout.strip(),flush=True)
        controls = subprocess.run([executable,'controls',build,folder],capture_output=True,
                                  text=True,timeout=30,creationflags=FLAGS)
        if controls.returncode or controls.stdout.strip() != "GROUP OK events=4096 owned=6 capture=1 rejoin=1 enqueue=1":
            raise RuntimeError("Selection model failed: "+controls.stderr)
        print(controls.stdout.strip(),flush=True)
        board = subprocess.run([executable,'board',build],capture_output=True,
                               text=True,timeout=30,creationflags=FLAGS)
        if board.returncode or board.stdout.strip() != "BOARD OK viewports=10 cells=650250 hard-locks=10":
            raise RuntimeError("Board projection failed: "+board.stderr)
        print(board.stdout.strip(),flush=True)
        intel = subprocess.run([executable,'intel35',build,folder],capture_output=True,
                               text=True,timeout=30,creationflags=FLAGS)
        if intel.returncode or intel.stdout.strip() != ("INTEL35 OK limit=128 kinds=2 malformed=1 held=1 "
                                                        "empty=1 lost=1 rejoin=1 finish=1"):
            raise RuntimeError("Contact protocol failed: "+intel.stderr+intel.stdout)
        print(intel.stdout.strip(),flush=True)
        if maps:
            for site in range(31,36):
                (folder/f'{site}.cmp').write_bytes(bytes.fromhex(strategy(site)))
                (folder/f'{site}.sav').write_bytes(bytes.fromhex(battle(site)))
            terrain = subprocess.run([executable,'terrain',build,folder,maps],capture_output=True,
                                     text=True,timeout=30,creationflags=FLAGS)
            if (terrain.returncode or not terrain.stdout.startswith('TERRAIN OK maps=5 cells=325125 ')
                    or 'CAPTURE OK sites=5 markers=85 flags=60 objectives=15 relics=10 retries=85' not in terrain.stdout):
                raise RuntimeError('Terrain test failed: '+terrain.stderr)
            print(terrain.stdout.strip(),flush=True)
            files = [f"board{i}.svg" for i in range(31, 36)]
            files += [f"board34-{suffix}.svg" for suffix in ("full", "last", "empty")]
            for name in files:
                diagram = (folder/name).read_bytes()
                if not diagram.startswith(b"<svg ") or not diagram.endswith(b"</svg>"):
                    raise RuntimeError("Bad tactical diagram")
                if diagrams:
                    with (executable.parent/name).open("xb") as output:
                        output.write(diagram)
            print("PAINT OK maps=5 diagrams=8 cells=325125", flush=True)
        if data:
            cases = runpy.run_path(str(HERE / 'test_vitality24.py'))['generate'](data)
            (folder/'health24.txt').write_text(cases,encoding='ascii')
            life = subprocess.run([executable,'vitality',build,folder],capture_output=True,
                                  text=True,timeout=30,creationflags=FLAGS)
            if (life.returncode or life.stdout.strip() !=
                    "VITALITY OK sets=24 frames=48 squads=1488 commanders=48 rejoins=3 faults=13"):
                raise RuntimeError("Host health simulation failed: "+life.stderr)
            print(life.stdout.strip(),flush=True)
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
                        not output.startswith(f"HOST OK starts=2 moves={rounds+7} maps=4 ") or
                        guest.stdout.strip()!='GUEST OK starts=2 connection=4 last=1'):
                    raise RuntimeError('Host: '+err+' Guest: '+guest.stderr)
                print(output.strip())
                print(guest.stdout.strip())
            finally:
                if host.poll() is None:
                    host.kill()
                    host.wait()
        # Separate lifetimes. No in-memory party, roster or cached state survives.
        reload_pair(executable,build,folder,False)
        if recorded:
            if recorded.suffix.lower()!='.cmp' or not 0<recorded.stat().st_size<=1024*1024:
                raise ValueError('Expected a local strategy sample')
            before=recorded.read_bytes()
            reload_pair(executable,build,recorded,True)
            if before!=recorded.read_bytes():
                raise RuntimeError('Sample changed')


def reload_pair(executable,build,path,recorded):
    prefix='recorded' if recorded else 'load'
    with subprocess.Popen([executable,prefix+'-host',build,path,'1'],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True,creationflags=FLAGS) as host:
        try:
            port=host.stdout.readline().strip()
            if not port.isdecimal() or not 1<=int(port)<=65535:
                raise RuntimeError('No restart port')
            guest=subprocess.run([executable,prefix+'-guest',build,port,'1'],
                                 capture_output=True,text=True,timeout=30,creationflags=FLAGS)
            out,err=host.communicate(timeout=20)
            actual=out.strip().removeprefix('RELOAD HOST OK ')
            expected=('province=32 owner=10 ' if recorded else
                      'province=34 owner=10 structures=2 garrison=1 wargear=3 map=')
            if (host.returncode or guest.returncode or not actual.startswith(expected) or
                    out.strip()!='RELOAD HOST OK '+actual or guest.stdout.strip()!='RELOAD GUEST OK '+actual
                    or not actual.split(' map=')[-1].isdigit()):
                raise RuntimeError('Reload failed: '+err+' '+guest.stderr)
            print('RESTORED',prefix,actual.split(' map=')[0], 'host=guest')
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
    parser.add_argument('--diagrams',action='store_true',help='Keep local SVG diagrams next to the QA executable')
    parser.add_argument('--recorded',type=Path,help='Optional local K5 .cmp with Tyranid territory 32')
    parser.add_argument('--data',type=Path,help='Private staged KauravaNative/Mod/Data for 0.18.5 or later')
    args = parser.parse_args()
    test(args.exe.resolve(),args.rounds,args.corpus,args.build,args.maps,args.recorded,args.data,args.diagrams)
