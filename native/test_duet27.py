"""Two local clients use different address spaces and one host-only campaign input."""
from pathlib import Path
import argparse
import hashlib
import subprocess
import tempfile
from test_fields26 import FLAGS, archived, battle, fixture, require, scenarios

EXPECTED = "DUET OK maps=2 schemes=2 strategic=5 orders=2 duplicates=2 dropped=3 retries=2 owners=10,3"
FILES = ["savegame%d.cmp" % k for k in (0, 1, 3, 4, 6)] + ["savegame1.sav", "savegame4.sav"]


def synthetic(output, data):
    sites = dict(scenarios(data / "scenarios/sp"))
    for number, target in [(0, 0xffffffff), (1, 32), (3, 0xffffffff), (4, 35), (6, 0xffffffff)]:
        raw = bytearray.fromhex(fixture["strategy"](target, supply=500+number))
        index = raw.index(b"DATAMMTR") + 24
        # The synthetic fixture has empty garrisons in 29-byte records.
        raw[index+32*29] = 3 if number < 3 else 10
        raw[index+34*29] = 3
        (output/f"savegame{number}.cmp").write_bytes(raw)
        if number in (1, 4):
            (output/f"savegame{number}.sav").write_bytes(bytes.fromhex(battle(target, sites[target])))


def sample(corpus, data):
    entries = {"data:scenarios\\sp\\" + name.lower(): site for site, name in scenarios(data/"scenarios/sp")}
    archive = archived(corpus, entries)
    candidates = []
    for path, _, good in archive.get(32, []):
        if not good or path.name != "savegame1.sav":
            continue
        if not any(p == path.with_name("savegame4.sav") and valid for p, _, valid in archive.get(35, [])):
            continue
        if all((path.parent / name).is_file() for name in FILES):
            candidates.append(path.parent)
    require(len(candidates) <= 1, "Use a corpus with at most one matching two-battle run")
    return candidates[0] if candidates else None


def stamps(folder):
    result = {}
    for name in FILES:
        path = folder / name
        require(not path.is_symlink() and path.resolve(strict=True).parent == folder.resolve()
                and 0 < path.stat().st_size <= (16 if name.endswith(".sav") else 1)*1024*1024,
                "Invalid local test recording")
        result[name] = hashlib.sha256(path.read_bytes()).digest()
    return result


def compare(exe, data, build, folder, kind):
    before = stamps(folder)
    common = dict(cwd=exe.parent, text=True, encoding="utf-8", creationflags=FLAGS, stdin=subprocess.DEVNULL)
    with subprocess.Popen([exe,"duet-host",build,data,folder], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, **common) as host:
        try:
            port = host.stdout.readline().strip()
            require(port.isdecimal() and 0 < int(port) <= 65535, "Missing local test listener")
            # No recording paths, tactical snapshots or player folders on the guest command line.
            peer = subprocess.run([exe,"duet-guest",build,data,port], timeout=35, capture_output=True, **common)
            out, err = host.communicate(timeout=18)
            require(host.returncode == peer.returncode == 0 and out.strip() == peer.stdout.strip() == EXPECTED,
                    f"Duet {kind} host={host.returncode} {err} client={peer.returncode} {peer.stderr}")
        finally:
            if host.poll() is None:
                host.kill()
                host.wait()
    require(stamps(folder) == before, "Test input changed")
    print(kind, EXPECTED, flush=True)


def check(exe, data, build, corpus):
    with tempfile.TemporaryDirectory(prefix="duet-", dir=exe.parent) as temp:
        folder = Path(temp)
        synthetic(folder, data)
        compare(exe, data, build, folder, "SYNTHETIC")
    if corpus:
        picked = sample(corpus, data)
        if picked:
            compare(exe, data, build, picked, "RECORDED")
        else:
            print("RECORDED DUET skipped, no matching recording in supplied archive", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("build")
    parser.add_argument("--corpus", type=Path)
    args = parser.parse_args()
    check(args.executable.resolve(strict=True), args.data.resolve(strict=True), args.build, args.corpus)
