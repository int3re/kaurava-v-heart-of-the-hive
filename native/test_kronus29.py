"""Offline Kronus audit. Each C++ process requests its own local archive data.

The bridge relays only session messages. No raw saves, private paths or SGA
data are sent from the host to the partner. No network or platform calls.
"""
from pathlib import Path
import argparse
import hashlib
import re
import struct
import subprocess
from collections import Counter

from test_fields26 import FLAGS, SGA, chunk, require, root, stage, text, u

ROLES = ("Attacking", "AttackingConquered", "Defending")
SIGNATURE = b"private-test-description"
HOST, GUEST = 91, 107


def field(source, key):
    value, = re.findall(r"^" + key + r"\s*=\s*([^\r\n]+)", source, re.M)
    return value.strip().strip('"')


def listing(source, key):
    rows, = re.findall(r"^" + key + r"\s*=\s*\{(.*?)\}", source, re.M | re.S)
    return re.findall('"([A-Za-z0-9_]+)"', rows)


def labelled(tag, version, payload):
    return tag.encode("ascii") + u(version) + u(len(payload)) + text(SIGNATURE) + payload


def strategy(turn, renamed=False, extra=b""):
    # Synthetic envelope. The opaque test table does not claim to model
    # actual DXP2 ownership, player statistics, selection or target offsets.
    blocks = [
        labelled("DATAMMCD", 2001, u(1) + u(0)),
        chunk("DATAMMPL", 2004, u(500 + turn)),
        chunk("DATAMMRA", 2008, u(8) + bytes(8 * 36 + 28)),
        chunk("DATAMMTR", 2002, u(25) + bytes(25 * 29)),
        chunk("DATAMMWG", 2001, u(2) + u(10) + u(11)),
        *(chunk(tag, 2000, u(0)) for tag in ("DATAMMPE", "DATAMMSP", "DATAMMHG")),
    ]
    if renamed:
        blocks.reverse()
    meta = chunk("DATASGFI", 2000, text(SIGNATURE + (b"-copy" if renamed else b"")))
    return root(labelled("FOLDSGMM", 2000, meta + labelled("FOLDMMCS", 2002, b"".join(blocks) + extra)))


def battle(stem, module=b"DXP2", conflict=False):
    def desc(name):
        scenario = b"DATA:Scenarios\\SP\\" + name.encode("ascii")
        return chunk("DATASDSC", 2, bytes(16) + text(module) + u(0) + text(scenario))

    header = chunk("DATAWMHD", 2001, bytes(8) + text(module))
    nested = chunk("FOLDAPPD", 2, chunk("FOLDGINF", 2, chunk("FOLDWMAN", 2, desc(stem))))
    ref = chunk("FOLDSREF", 2, desc("wrong_recording" if conflict else stem))
    return root(labelled("FOLDSVGM", 2005, header + nested + ref + chunk("DATASGFI", 2000, text(SIGNATURE))))


def change(packet, offset, number=None):
    raw = bytearray.fromhex(packet)
    if number is None:
        raw[offset] ^= 1
    else:
        struct.pack_into("<I", raw, offset, number)
    return raw.hex()


class Local:
    def __init__(self, path):
        self.archive = SGA(path)

    def __call__(self, name):
        require(re.fullmatch(r"scenarios/sp/(?:races/)?[a-z0-9_]+\.[a-z]+", name), "unexpected VFS request")
        if name not in self.archive.files:
            return b""
        require(self.archive.files[name][-1] <= 8 * 1024 * 1024, "oversized local input")
        return self.archive.read(name)


class Client:
    def __init__(self, exe, role, fetch, reject=False):
        self.proc = subprocess.Popen([exe, role], cwd=exe.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, creationflags=FLAGS)
        try:
            while True:
                line = self.proc.stdout.readline().strip().decode("ascii")
                if not line.startswith("GET "):
                    break
                data = fetch(line[4:])
                self.proc.stdin.write(data.hex().encode("ascii") + b"\n")
                self.proc.stdin.flush()
            if reject:
                require(not line and self.proc.wait(timeout=8) == 3, "incorrect catalog accepted")
            else:
                require(line.startswith("READY "), "catalog could not be loaded")
                self.summary = line.split()
        except BaseException:
            self.stop()
            raise

    def stop(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            stream.close()

    def __enter__(self):
        return self

    def __exit__(self, exc, *_):
        try:
            if not exc and self.proc.poll() is None:
                self.proc.stdin.write(b"QUIT\n")
                self.proc.stdin.flush()
                require(self.proc.wait(timeout=8) == 0, "peer failed on shutdown")
        finally:
            self.stop()

    def ask(self, op, *args, reject=False):
        data = " ".join((op, *map(str, args)))
        self.proc.stdin.write(data.encode("ascii") + b"\n")
        self.proc.stdin.flush()
        out = self.proc.stdout.readline().strip().decode("ascii")
        require(out and (out == "REJECT") == reject, f"unexpected result for {op}")
        return out

    def deny(self, *args):
        self.ask(*args, reject=True)


def inventory(game, host, partner):
    require(host.summary == partner.summary, "different local catalogs")
    require(host.summary[2:12] == "25 42 42 7 11 13 10 812 49 82".split(), "unexpected DXP2 inventory")
    load = Local(game)
    definition = load("scenarios/sp/kronus.map").decode("latin1")
    names = listing(definition, "Territories")
    races = listing(definition, "Races")
    for pos, race in enumerate(races):
        profile = load(f"scenarios/sp/races/{race}.race").decode("latin1")
        key = "/".join((race, field(profile, "CommanderName"), field(profile, "ForceName")))
        require(host.summary[12 + pos] == key, "wrong local commander")
    expected = {}
    routes = []
    sizes = Counter()
    for i, name in enumerate(names):
        source = load(f"scenarios/sp/{name.lower()}.ter").decode("latin1")
        missions = [field(source, "MissionFile" + role) for role in ROLES]
        neighbours = sorted(names.index(item) for item in listing(source, "NeighborTerritories"))
        fields = [name, *(field(source, key) for key in ("Name", "OwnerPrimary", "OwnerSecondary",
                  "StartingMilitaryStrength", "PlanetaryRequisition")),
                  *(int(field(source, key) == "true") for key in ("Stronghold", "ScriptedMission")),
                  *missions, *neighbours]
        check = " ".join(map(str, fields))
        require(check == host.ask("PROVINCE", i) == partner.ask("PROVINCE", i), "wrong local province")
        for role, stem in enumerate(missions):
            if stem not in expected:
                # The Python decoder uses metre coordinates. The native reader
                # independently indexes the same grids using integer arithmetic.
                raw = load(f"scenarios/sp/{stem.lower()}.sgb")
                w, z, grid, elevation, points = stage(raw)
                sizes[w, z] += 1
                markers = b"".join(struct.pack("<IIff", *p) for p in points)
                expected[stem] = (u(w) + u(z) + grid + elevation + markers, grid, points)
            data, grid, points = expected[stem]
            # Test every role including aliases, on both independently loaded copies.
            for process in (host, partner):
                require(bytes.fromhex(process.ask("FIELD", i, role)) == data, "wrong map or marker position")
            open_cell = grid.index(1)
            blocked = grid.index(0)
            routes.append((i, name, role, stem, open_cell, blocked, points[0][0]))
    require(sizes == {(256, 256): 34, (128, 128): 7, (256, 128): 1}, "wrong field extents")
    print("DXP2 LOCAL OK provinces=25 links=42 roles=75 fields=42 points=943 races=7 scripts=13 scenes=10",
          flush=True)
    return races, routes


class Exchange:
    def __init__(self, host, guest):
        self.host, self.guest = host, guest
        self.last_packet = self.last_order = None
        self.steps = self.applied = self.total = 0

    def reset(self, race, number):
        self.applied = 0
        for client in (self.host, self.guest):
            client.deny("ARMY", "not_a_campaign_race", number)
            require(client.ask("ARMY", race, number) == "OK", "new session")
            require(client.ask("VIEW").endswith("WAIT"), "stale session")

    def exchange(self, packet, phase):
        host, guest = self.host, self.guest
        old = host.ask("VIEW")
        require(guest.ask("VIEW") == old, "preexisting divergence")
        body = bytes.fromhex(packet)
        require(SIGNATURE not in body and b"DATASGFI" not in body and b"FOLDSVGM" not in body,
                "metadata leaked")
        require(packet == host.ask("RETRY"), "different retransmission")
        guest.deny("PREPARE", GUEST, packet)
        guest.deny("PREPARE", HOST, packet[:-2])
        guest.deny("PREPARE", HOST, packet + "00")
        # Session, build, local data, race, serial, parent, strategic state.
        for offset in (4, 12, 20, 28, 36, 44, 52):
            guest.deny("PREPARE", HOST, change(packet, offset))
        if phase != "MAP":
            require(b"FOLDSGMM" not in body, "strategy resent in battle packet")
            for offset, value in ((64, 25), (68, 3), (72, None), (80, 0xffffffff), (84, 300),
                                  (92, 3), (96, 0), (100, 11), (-4, 2)):
                guest.deny("PREPARE", HOST, change(packet, offset, value))
        else:
            require(b"FOLDSGMM" in body, "missing portable campaign data")
        if self.last_packet:
            guest.deny("PREPARE", HOST, self.last_packet)
        ack = guest.ask("PREPARE", HOST, packet)
        require(guest.ask("VIEW") == old, "guest committed before acceptance")
        host.deny("ACK", HOST, ack)
        host.deny("ACK", GUEST, change(ack, -1))
        host.deny("COMPLETE", GUEST, ack)
        guest.deny("PREPARE", HOST, change(packet, -1))
        # Drop the first acknowledgement. Repeated proposals must be identical.
        require(guest.ask("PREPARE", HOST, host.ask("RETRY")) == ack, "lost acknowledgement")
        commit = host.ask("ACK", GUEST, ack)
        guest.deny("COMMIT", GUEST, commit)
        guest.deny("COMMIT", HOST, change(commit, -1))
        require(host.ask("ACK", GUEST, ack) == commit and guest.ask("VIEW") == old, "premature commit")
        ready = guest.ask("COMMIT", HOST, commit)
        if phase == "FIGHT":
            early = guest.ask("ORDER", 11, 0, 0, 2, 1)
            host.deny("USE", 1, GUEST, early)
        if phase == "PAUSED":
            guest.deny("ORDER", 11, 0, 0, 2, 6)
        require(host.ask("VIEW") == old, "host committed before remote readiness")
        # Lose the final receipt as well. A duplicate COMMIT must be harmless.
        require(guest.ask("COMMIT", HOST, host.ask("RETRY")) == ready, "lost final receipt")
        host.deny("COMPLETE", HOST, ready)
        host.deny("COMPLETE", GUEST, change(ready, -1))
        require(host.ask("COMPLETE", GUEST, ready) == "OK", "confirmation")
        host.deny("COMPLETE", GUEST, ready)
        host.deny("RETRY")
        guest.deny("PREPARE", HOST, packet)
        view = host.ask("VIEW")
        require(view == guest.ask("VIEW") and view.split()[4] == phase, "postcommit divergence")
        self.steps += 1
        self.last_packet = packet
        return view.split()

    def orders(self, view, site, role, walk, wall, point):
        host, guest = self.host, self.guest
        require(list(map(int, view[5:8])) == [site, role, 2], "wrong battlefield or slot")
        roster = [tuple(map(int, row.split("/"))) for row in view[8:]]
        require([(uid, owner) for uid, owner, _ in roster] == [(11, 1), (15, 0), (30, 0), (45, 1)],
                "commander or mirrored enemy received wrong owner")
        epochs = {actor: epoch for actor, _, epoch in roster}
        guest.deny("ORDER", 30, 0, 0, 2, 1)
        guest.deny("ORDER", 91, 0, 0, 2, 1)
        guest.deny("ORDER", 11, wall % 255, wall // 255, 0, 1)
        guest.deny("ORDER", 11, 255, 1, 1, 1)
        guest.deny("ORDER", 11, 1, 0, 2, 1)
        guest.deny("ORDER", 11, 255, 255, 3, 1)
        guest.deny("ORDER", 11, 0, 0, 6, 1)
        host.deny("LOCAL", 1, 11, 0, 0, 2, epochs[11], 1)
        if self.last_order:
            host.deny("USE", 1, GUEST, self.last_order)
        for action, destination in enumerate((walk, walk, 0, point, point)):
            packet = guest.ask("ORDER", 11, destination % 255, destination // 255, action, action + 1)
            if action == 0:
                self.last_order = packet
                host.deny("USE", 1, GUEST, change(change(packet, 32, wall % 255), 36, wall // 255))
                host.deny("USE", 1, GUEST, change(packet, 28, 30))
                host.deny("USE", 1, GUEST, change(packet, 40, 100))
                host.deny("USE", 1, GUEST, change(packet, 44, 0))
                host.deny("USE", 1, GUEST, change(packet, 48, 2))
            host.deny("USE", 1, HOST, packet)
            host.deny("USE", 0, GUEST, packet)  # simulated engine refused, same sequence can retry
            self.applied += 1
            require(host.ask("USE", 1, GUEST, packet) == f"DONE {self.applied}", "guest order")
            host.deny("USE", 1, GUEST, packet)
        self.applied += 1
        require(host.ask("LOCAL", 1, 30, 0, 0, 2, epochs[30], 1) == f"DONE {self.applied}", "host order")
        self.total += 6

    def scene(self):
        host, guest = self.host, self.guest
        host.deny("RETIRE", 91)
        host.deny("PURCHASE", 50, 2, 5)
        host.deny("PURCHASE", 50, 4, 1)
        host.deny("PURCHASE", 11, 2, 1)
        old = guest.ask("ORDER", 45, 0, 0, 2, 1)
        pending = host.ask("SCENE")
        host.deny("USE", 1, GUEST, old)
        view = self.exchange(pending, "PAUSED")
        roster = [tuple(map(int, row.split("/"))) for row in view[8:]]
        require([(uid, owner) for uid, owner, _ in roster] ==
                [(11, 1), (15, 0), (50, 0), (56, 1), (66, 0)], "production or commander changed owner")
        epochs = {actor: epoch for actor, _, epoch in roster}
        host.deny("LOCAL", 1, 50, 0, 0, 2, epochs[50], 1)
        guest.deny("ORDER", 56, 0, 0, 2, 1)
        resumed = self.exchange(host.ask("RESUME"), "FIGHT")
        require(view[8:] == resumed[8:], "roster changed on resume")
        host.deny("USE", 1, GUEST, old)
        host.deny("PURCHASE", 45, 2, 1)  # retired ID cannot be reused in the same battle
        guest.deny("ORDER", 45, 0, 0, 2, 1)
        guest.deny("ORDER", 50, 0, 0, 2, 1)
        guest.deny("ORDER", 66, 0, 0, 2, 1)
        host.deny("USE", 1, GUEST, guest.ask("ORDER", 11, 0, 0, 2, 1))
        for actor, seq in ((11, 6), (56, 1)):
            command = guest.ask("ORDER", actor, 0, 0, 2, seq)
            host.deny("USE", 1, GUEST, change(command, 28, 45))
            self.applied += 1
            require(host.ask("USE", 1, GUEST, command) == f"DONE {self.applied}", "post-scene order")
        self.total += 2


def synthetic(host, guest, races, routes):
    test = Exchange(host, guest)
    active, turn = -1, 0
    for site, name, role, stem, walk, wall, point in routes:
        army = site * len(races) // 25
        if active != army:
            active = army
            test.reset(races[army], 7300 + army)
            turn = 0
            initial = strategy(turn)
            pos = bytes.fromhex(initial).index(b"DATAMMTR")
            for broken in (initial[:-4], change(initial, pos + 8, 2003), change(initial, pos + 20, 24),
                           strategy(0, extra=chunk("DATAMMPR", 2000, u(0))),
                           strategy(0, extra=chunk("DATAMMTR", 2002, u(25))), battle(stem)):
                host.deny("STRATEGY", broken)
            start = host.ask("STRATEGY", initial)
            test.exchange(start, "MAP")
        host.deny("BATTLE", name, role, battle("cinematic"))
        host.deny("BATTLE", name, role, battle(stem, b"DXP3"))
        host.deny("BATTLE", name, role, battle(stem, conflict=True))
        host.deny("BATTLE", name, 3, battle(stem))
        host.deny("WRONG_RACE", name, role, battle(stem))
        for alternate in {s for i, _, _, s, *_ in routes if i == site and s != stem}:
            host.deny("BATTLE", name, role, battle(alternate))
        host.deny("DUPLICATE", name, role, battle(stem))
        packet = host.ask("BATTLE", name, role, battle(stem.lower()))
        view = test.exchange(packet, "FIGHT")
        test.orders(view, site, role, walk, wall, point)
        test.scene()
        host.deny("STRATEGY", strategy(turn, renamed=True))
        if turn:
            host.deny("STRATEGY", strategy(0))
        turn += 1
        returned = host.ask("STRATEGY", strategy(turn))
        host.deny("USE", 1, GUEST, test.last_order)
        test.exchange(returned, "MAP")
    require(test.steps == 307 and test.total == 600, "scenario coverage")
    print("KRONUS29 SYNTHETIC OK processes=2 armies=7 battles=75 receipts_lost=614 "
          "transitions=307 orders=600 commands=5 scenes=75 reinforcements=225", flush=True)


def recordings(args, host, guest):
    def read(path, ext, limit):
        require(path.suffix.lower() == ext and path.is_file() and not path.is_symlink() and
                0 < path.stat().st_size <= limit * 1024 * 1024, "unsupported recording")
        return path.read_bytes()

    ins = [(args.checkpoint, ".cmp", 1)]
    if args.battle:
        ins.append((args.battle, ".sav", 32))
    saved = [read(*spec) for spec in ins]
    fingerprints = [hashlib.sha256(data).digest() for data in saved]
    test = Exchange(host, guest)
    test.reset(args.army, 9900)
    test.exchange(host.ask("STRATEGY", saved[0].hex()), "MAP")
    if args.battle:
        req = host.ask("BATTLE", args.province, ROLES.index(args.role), saved[1].hex())
        test.exchange(req, "FIGHT")
    require(fingerprints == [hashlib.sha256(read(*spec)).digest() for spec in ins], "recording changed")
    print(f"KRONUS29 SUPPLIED INPUT OK strategy=1 battle={len(saved)-1} controls=synthetic")


def corrupt(exe, archive, first):
    read = Local(archive)
    _, name, _, stem, *_ = first
    ter = f"scenarios/sp/{name.lower()}.ter"
    base = f"scenarios/sp/{stem.lower()}"
    sgb = base + ".sgb"
    cases = [
        ("scenarios/sp/kronus.mmcamp", lambda b: b.replace(b"Kronus", b"Another")),
        ("scenarios/sp/kronus.map", lambda b: b.replace(name.encode(), b"../not_local")),
        (ter, lambda b: b + b'\nName = "$2850000"\n'),
        (ter, lambda b: b.replace(b"NeighborTerritories", b"MissingNeighbours")),
        (base + ".scar", lambda _: b""),
        (sgb, lambda b: b.replace(b"DXP2", b"DXP3", 1)),
        (sgb, lambda b: b[:100]),
        (sgb, lambda b: b.replace(b"DATAPRMP", b"FAKEGRID", 1)),
        (sgb, lambda b: b.replace(b"DATAHMAP", b"FAKEHMAP", 1)),
        (sgb, lambda b: b.replace(b"DATAEBPT", b"FAKEEBPT", 1)),
    ]
    for path, edit in cases:
        damaged = edit(read(path))
        require(damaged != read(path), "fixture mutation had no effect")
        Client(exe, "host", lambda key: damaged if key == path else read(key), reject=True).stop()
    # One different append-only comment leaves the same topology, locations
    # and map dimensions. Independent script bytes must still prevent play.
    def variant(name):
        body = read(name)
        return body + b"\n-- local test\n" if name == base + ".scar" else body

    with Client(exe, "host", read) as host, Client(exe, "partner", variant) as guest:
        require(host.summary[1] != guest.summary[1] and host.summary[2:] == guest.summary[2:],
                "script mismatch went unnoticed")
        for peer in (host, guest):
            peer.ask("ARMY", "tau_race", 7100)
        guest.deny("PREPARE", HOST, host.ask("STRATEGY", strategy(0)))
        require(guest.ask("VIEW").endswith("WAIT"), "mismatched script changed campaign")
    print(f"KRONUS29 NEGATIVE OK rejected_catalogs={len(cases)} different_script=blocked", flush=True)


def check(args):
    exe = args.executable.resolve(strict=True)
    archive = args.game / "DXP2/DXP2Data.sga"
    with Client(exe, "host", Local(archive)) as host, Client(exe, "partner", Local(archive)) as guest:
        races, routes = inventory(archive, host, guest)
        synthetic(host, guest, races, routes)
        if args.checkpoint:
            recordings(args, host, guest)
    if args.faults:
        corrupt(exe, archive, routes[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("game", type=Path)
    parser.add_argument("--faults", action="store_true")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--army")
    parser.add_argument("--battle", type=Path)
    parser.add_argument("--province")
    parser.add_argument("--role", choices=ROLES)
    options = parser.parse_args()
    for label in (options.army, options.province):
        if label is not None and not re.fullmatch(r"[a-zA-Z0-9_]{1,80}", label):
            parser.error("Use a DXP2 identifier for Army and Province")
    if bool(options.checkpoint) != bool(options.army) or (options.battle and not options.checkpoint):
        parser.error("Provide --checkpoint and --army together before using --battle")
    if len({bool(options.battle), bool(options.province), bool(options.role)}) != 1:
        parser.error("Provide --battle, --province and --role together")
    try:
        check(options)
    except OSError:
        raise SystemExit("Local recording, archive or test program unavailable") from None
