"""Two-process offline menu and campaign test. No Steam client, game, profile or live input."""
from pathlib import Path
import argparse
import os
import sys

from test_kronus29 import (Client, Local, SIGNATURE, ROLES, change, require, battle, strategy, field, FLAGS)
from test_fields26 import fixture
import test_movie31 as movie

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import child19
import workspace19


def build(tmp, args):
    owners, lua, sdk = args.owners, args.lua, args.sdk
    options = ["/nologo", "/std:c++17", "/W4", "/WX", "/utf-8", "/EHsc", "/permissive-", "/O2",
               f"/I{owners}/include", f"/I{HERE}", f"/external:I{sdk}/public", f"/external:I{lua}", "/external:W0"]

    def tool(*cmd):
        child19.run(tmp, cmd, cwd=tmp, check=True, timeout=180, creationflags=FLAGS)

    executable = tmp / "menu31.exe"
    tool("cl.exe", *options, HERE / "test_menu31.cpp", owners / "src/ownership.cpp", "/Fe:menu31.exe")
    if args.regression28:
        # Keep the original K5 client and its tests unchanged.
        sources = sorted(f for f in lua.glob("*.c") if f.name not in ("lua.c", "luac.c", "print.c"))
        tool("cl.exe", "/nologo", "/c", "/TC", "/O2", "/MP2", "/D_CRT_SECURE_NO_WARNINGS", *sources)
        tool("cl.exe", *options, HERE / "test_menu28.cpp", "ownership.obj",
             *(f.stem + ".obj" for f in sources), "/Fe:menu28.exe")
        from test_menu28 import EXPECTED
        out = child19.run(tmp, [sys.executable, "-B", HERE / "test_menu28.py", tmp / "menu28.exe"],
                          cwd=tmp, capture_output=True, timeout=90, creationflags=FLAGS)
        require(out.returncode == 0 and out.stdout.strip() == ("SYNTHETIC " + EXPECTED).encode(),
                "K5 regression failed")
        print(out.stdout.decode().strip(), flush=True)
    return executable


class Pair:
    def __init__(self, host, partner, actions):
        self.h, self.g = host, partner
        self.actions = actions
        self.delivered = self.dropped = self.transitions = 0

    def button(self, client, key, reject=False):
        return client.ask("TRIGGER", *self.actions[key], reject=reject)

    @staticmethod
    def page(client, expected, enabled=False):
        state = client.ask("PAGE")
        require(state == f"{expected} {int(enabled)}", f"wanted {expected} {enabled}, got {state}")

    @staticmethod
    def field(client, key, value):
        actual = client.ask("VALUE", key)
        require(actual == (value.encode().hex() if value else "EMPTY"), f"unexpected {key} value")

    def main(self, who):
        who.ask("CLOSE")
        who.ask("ATTACH", "main")
        self.page(who, "Closed", True)
        self.field(who, "Ready", "1")
        require(who.ask("TRIGGER", "K5Party", "NewCampaign") == "PASS", "other campaign input")
        require(who.ask("TRIGGER", "ButtonClicked", "Back") == "PASS", "stock input")

    def launch(self, race, key, save, order):
        h = self.h
        self.main(h)
        h.ask("RECORD")
        self.button(h, key)
        self.page(h, "Mode")
        h.deny("STALE", *self.actions["Host"])
        if order == 2:
            h.ask("SYNC", race, save)
        self.button(h, "Host")
        require(h.ask("STOCK") == key, "wrong solo dispatcher")
        if order != 2:
            self.page(h, "Loading")
            if key == "NewCampaign":
                h.deny("SELECT", "tyranids_race")
                h.ask("SELECT", race)
            else:
                h.deny("SELECT", race)
            h.deny("LATE", race, save)
            if order == 0:
                h.ask("ATTACH", "map")
            h.ask("LOAD", race, save)
            if order == 1:
                h.ask("ATTACH", "map")
        h.deny("LOAD", race, save)

    def stock(self, race):
        h = self.h
        for key in movie.p.LAUNCH.values():
            self.main(h)
            self.button(h, key)
            self.button(h, "Cancel")
            require(h.ask("STOCK") == "NONE", "cancel called stock")
            self.button(h, key)
            self.button(h, "Solo")
            self.page(h, "Closed", True)
            require(h.ask("STOCK") == key, "lost solo launcher")
            h.deny("ATTACH", "map")
            self.button(h, key)
            self.button(h, "Host")
            h.ask("ABORT")
            self.page(h, "Closed", True)
        for failure in ("_root.DCConfirm._visible", "listen", "_root.DCMode._visible", "_root.DCReady"):
            h.ask("CLOSE")
            h.ask("FAIL", failure)
            h.deny("ATTACH", "main")
            self.field(h, "Ready", "0")
        h.ask("FAIL", "none")
        for selected, active, save in [(race, race, fixture["strategy"](0xffffffff)),
                                       (race, "tyranids_race", strategy(0)),
                                       (race, "tau_race", strategy(0)),
                                       (race, race, strategy(0, extra=b"x"))]:
            self.main(h)
            self.button(h, "NewCampaign")
            self.button(h, "Host")
            h.ask("SELECT", selected)
            h.ask("ATTACH", "map")
            h.deny("LOAD", active, save)
            self.page(h, "Notice")
            self.button(h, "Invite", True)
            self.button(h, "Cancel")
            self.page(h, "Closed", True)
        self.launch(race, "LoadCampaign", strategy(0), 0)
        self.button(h, "Invite")
        h.ask("TICK", 90000)
        self.page(h, "Notice")
        h.deny("BEFORE")
        self.button(h, "Cancel")

    def agree(self, race, n):
        h, g = self.h, self.g
        h.ask("ONLINE", 0)
        self.launch(race, list(movie.p.LAUNCH.values())[n % 3], strategy(0), (n // 3) % 3)
        self.page(h, "Empty")
        h.ask("ONLINE", 1)
        self.button(h, "Refresh")
        self.page(h, "Roster")
        self.field(h, "Roster.Title.text", "Игрок один")
        h.ask("RECORD")
        self.button(h, "Next")
        h.deny("STALE", *self.actions["Invite"])
        self.button(h, "Prev")
        h.ask("INVITE", 0)
        self.button(h, "Invite", True)
        self.page(h, "Roster")
        h.ask("INVITE", 1)
        self.button(h, "Invite")
        self.page(h, "Waiting")
        self.main(g)
        code = h.ask("CODE")
        parts = code.split("|")
        require(parts[0] == "dc31" and parts[5] == race, "wrong invite")
        g.deny("SPOOF", code)
        for i in range(len(parts)):
            damaged = parts.copy()
            damaged[i] += "1"
            # The invitation callback, not an external URI, supplies the
            # session nonce. A different valid nonce is another invitation.
            if i != 1:
                g.deny("JOIN", "|".join(damaged))
        g.deny("JOIN", code.replace("|" + parts[1] + "|", "|0|", 1))
        g.ask("FRIEND", 0)
        g.deny("JOIN", code)
        g.ask("FRIEND", 1)
        g.ask("JOIN", code)
        self.page(g, "Joining")
        g.deny("JOIN", code)
        for client in (h, g):
            client.deny("REQUEST", 0)
            client.ask("REQUEST", 1)
            client.deny("LOST", 0)
        first = g.ask("PULL")
        require(bytes.fromhex(first)[28:] == b"D31J", "wrong join")
        for sender in (1, 2):
            h.ask("GIVE", sender, first)
        for pos in (0, 4, 20, 28):
            h.ask("GIVE", 0, change(first, pos))
        require(h.ask("PULL") == "NONE", "wrong channel, sender or game accepted")
        h.ask("GIVE", 0, first)
        self.sync("MAP")
        return code

    def sync(self, phase, drop=None):
        h, g = self.h, self.g
        seen = []
        for _ in range(32):
            quiet = True
            for sender, receiver in ((h, g), (g, h)):
                wire = sender.ask("PULL")
                if wire == "NONE":
                    continue
                quiet = False
                raw = bytes.fromhex(wire)
                require(raw[:4] == b"D31P" and SIGNATURE not in raw and b"DATASGFI" not in raw
                        and b"FOLDSVGM" not in raw, "save metadata on wire")
                kind = raw[28:32].decode()
                seen.append(kind)
                if kind == drop:
                    self.dropped += 1
                    drop = None
                    receiver.ask("RECORD")
                    receiver.ask("LOST", 1)
                    self.page(receiver, "Lost")
                    receiver.deny("ORDER", 11, 1, 2)
                    self.button(receiver, "Retry")
                    receiver.deny("EXPIRED", 1)
                    receiver.ask("GIVE", 0, wire)
                    continue
                receiver.ask("GIVE", 0, wire)
                self.delivered += 1
            if quiet:
                break
        else:
            raise AssertionError("protocol loop")
        require(not drop, "fault was not exercised")
        if phase is None:
            return
        a, b = h.ask("STATE"), g.ask("STATE")
        require(a == b and f" {phase} " in a, f"split state {a} versus {b} after {seen}")
        self.page(h, "Linked", phase == "MAP")
        self.page(g, "Linked")
        self.transitions += 1
        return {int(col.split("/")[0]): tuple(map(int, col.split("/")[1:])) for col in a.split()[5:]}

    def play(self, race, other, site, role, stem, n):
        h, g = self.h, self.g
        raw = battle(stem)
        h.deny("BATTLE", site, role, other, raw)
        h.deny("BATTLE", site, role, race, battle(stem, b"DXP3"))
        g.deny("BATTLE", site, role, race, raw)
        if n % 2:
            for client in (h, g):
                client.ask("RECORD")
                client.ask("DETACH")
                client.deny("STALE", *self.actions["AskLeave"])
        h.ask("BATTLE", site, role, race, raw)
        if n % 2:
            h.ask("ATTACH", "map")
            g.ask("ATTACH", "main")
        grants = self.sync("FIGHT", ("D29P", "D29A", "D29C", "D29R", "D31S", "D31A")[n % 6])
        require({key: owner for key, (owner, _) in grants.items()} == {10: 0, 11: 1, 12: 0}, "split")
        self.button(h, "AskLeave", True)
        for who, unit in [(h, 10), (g, 11)]:
            who.deny("ORDER", unit, grants[unit][1], 1)
        h.ask("PLAY")
        after = self.sync("FIGHT")
        require(after[14][0] == 1, "production owner")
        for client in (h, g):
            client.ask("DETACH")
        g.deny("ORDER", 10, grants[10][1], 1)
        h.deny("ORDER", 11, grants[11][1], 1)
        h.ask("ORDER", 10, grants[10][1], 1)
        g.deny("ORDER", 11, grants[11][1]+1, 1)
        g.ask("ORDER", 11, grants[11][1], 1)
        packet = g.ask("PULL")
        h.ask("GIVE", 1, packet)
        require(h.ask("SEEN") == "10", "spoofed order")
        h.ask("GIVE", 0, packet)
        require(h.ask("SEEN") == "11", "guest cannot issue orders")
        require(g.ask("NEXT", 11, grants[11][1]) == "0", "pending command accepted")
        ack = h.ask("PULL")
        require(bytes.fromhex(ack)[28:32] == b"D31K", "missing order receipt")
        g.ask("GIVE", 0, ack)
        require(g.ask("NEXT", 11, grants[11][1]) == "2", "receipt ignored")
        h.deny("ORDER", 12, grants[12][1], 2)
        h.ask("ORDER", 12, grants[12][1], 1)
        h.ask("GIVE", 0, packet)
        require(h.ask("SEEN") == "12", "duplicate order replayed")
        h.ask("REFUSE")
        g.ask("ORDER", 11, grants[11][1], 2)
        self.sync("FIGHT")
        require(g.ask("NEXT", 11, grants[11][1]) == "2" and h.ask("SEEN") == "12", "rejection counted")
        g.ask("ORDER", 11, grants[11][1], 2)
        g.ask("RECORD")
        h.ask("FAILSEND")
        h.ask("GIVE", 0, g.ask("PULL"))
        self.page(h, "Lost")
        require(h.ask("SEEN") == "11", "failed receipt lost accepted order")
        h.ask("ATTACH", "map")
        g.ask("ATTACH", "main")
        self.button(h, "Retry")
        self.sync("FIGHT")
        g.deny("EXPIRED", 1)
        require(g.ask("NEXT", 11, grants[11][1]) == "3", "order number lost during reconnect")
        g.deny("ORDER", 11, grants[11][1], 2)
        h.ask("FAILSEND")
        h.deny("KILL")
        self.page(h, "Lost")
        self.button(h, "Retry")
        require(11 not in self.sync("FIGHT"), "dead squad")
        g.deny("ORDER", 11, grants[11][1], 2)
        h.deny("RESTORE", strategy(0, True))
        h.ask("RESTORE", strategy(n+1))
        self.sync("MAP")
        for client in (h, g):
            client.ask("TICK", 3000)
        self.sync("MAP")
        for client in (h, g):
            client.ask("TICK", 15000)
            self.page(client, "Lost")
            self.button(client, "Retry")
        self.sync("MAP")

    def depart(self, code, guest):
        h, g = self.h, self.g
        who, other = (g, h) if guest else (h, g)
        self.field(who, "Exit._visible", "1")
        self.button(who, "AskLeave")
        self.field(who, "Confirm._visible", "1")
        who.ask("RECORD")
        self.button(who, "Keep")
        who.deny("STALE", *self.actions["Leave"])
        self.button(who, "AskLeave")
        self.button(who, "Leave")
        self.page(who, "Closed", True)
        self.sync(None)
        self.page(other, "Notice")
        self.button(other, "Cancel")
        self.page(other, "Closed", True)
        g.deny("JOIN", code)
        require(g.ask("STATE") == h.ask("STATE") == "WAIT", "link retained on departure")


def verify(executable, args):
    movies, actions, races, sites = movie.audit(args.game)
    if args.ruffle:
        movie.render(args.ruffle, movies, actions)
    path = args.game / "DXP2/DXP2Data.sga"
    with Client(executable, "host", Local(path)) as host, Client(executable, "partner", Local(path)) as partner:
        require(host.summary == partner.summary, "different local DXP2 inventories")
        pair = Pair(host, partner, actions)
        pair.stock(races[0])
        local = Local(path)
        # All three roles on every territory. Rotate every stock launcher
        # through all seven armies and vary the order of the map callbacks.
        covered = set()
        for n in range(len(ROLES)*len(sites)):
            army = races[n % len(races)]
            territory = sites[n % len(sites)]
            route = n // len(sites)
            covered.add((army, n % 3, route))
            source = local(f"scenarios/sp/{territory.lower()}.ter").decode("latin1")
            stem = field(source, "MissionFile"+ROLES[route])
            code = pair.agree(army, n)
            pair.play(army, races[(n+1) % len(races)], territory, route, stem, n)
            pair.depart(code, n % 2)
        require(len(covered) == 7*3*3, "missing race, launcher or battle role")
        print(f"MENU31 OK sessions={n+1} roles=3 sites={len(sites)} races={len(races)} states={pair.transitions} "
              f"frames={pair.delivered} dropped={pair.dropped} forced_send_failures={2*(n+1)}", flush=True)


def path(value):
    return Path(value).resolve(strict=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "owners", "sdk", "lua", "ruffle"):
        cli.add_argument("--"+name, type=path, required=name != "ruffle")
    cli.add_argument("--regression28", action="store_true")
    args = cli.parse_args()
    if not os.environ.get("K5_WORK_ROOT"):
        raise ValueError("K5_WORK_ROOT required")
    with workspace19.session("kronus31") as files:
        verify(build(files, args), args)
