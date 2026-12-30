"""Replay live staged AVM1 actions and typed bridge34 writes, strictly offline.

Use test_actions37.ps1 from a managed Win64 workspace. Browser input is sent
only to the isolated headless page. No profiles, game or network are needed.
"""
import argparse
import base64
import ctypes as c
import os
from pathlib import Path
import runpy
import sys
from unittest.mock import patch
from urllib.parse import urlparse

from test_bridge34 import HERE, need, reference, tool, work
import party32
from test_movie32 import CLICK, HTML, ORIGIN, as_swf, host_action

p = party32.p
ID, PTR, INT = c.c_uint64, c.c_void_p, c.c_int
PASS, HANDLED, REJECTED = 0, 1, 2
PROFILE = ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOME")


class Span(c.Structure):
    _fields_ = [("data", PTR), ("size", c.c_uint32)]

    @classmethod
    def of(cls, data):
        raw = data.encode() if isinstance(data, str) else data
        return cls(c.cast(c.c_char_p(raw), PTR), len(raw))

    def text(self):
        return c.string_at(self.data, self.size).decode("utf-8") if self.size else ""


def host_access():
    """Add test-only AVM1 accessors to the in-memory player shim.

    They implement typed field reads/writes. Neither knows the pages, creates
    a button nor emits FSCommand. The original timeline keeps running.
    """
    def var(name):
        return p.push(name) + b"\x1c"  # GetVariable
    external = var("flash") + p.push("external") + b"\x4e" + p.push("ExternalInterface") + b"\x4e"
    target = var("clip") + b"\x1c" + var("key")
    result = b""
    for name in ("read37", "write37", "clear37"):
        # Ruffle converts empty external arguments to null. Use an actual
        # empty AVM1 string when clearing a previously populated text box.
        value = p.push("") if name == "clear37" else var("value")
        body = target + value + b"\x4f" if name != "read37" else b""
        body += target + b"\x4e\x3e\0"  # GetMember, Return
        header = b"\0" + p.u(3) + b"clip\0key\0value\0" + p.u(len(body))
        anonymous = b"\x9b" + p.u(len(header)) + header + body
        result += (anonymous + p.ROOT + p.push(name) + p.push(3) + external +
                   p.push("addCallback") + b"\x52\x17")
    return result


class Film:
    def __init__(self, browser, package, raw, main):
        self.main = main
        self.errors = []
        self.page = page = browser.new_page(viewport={"width": 1024, "height": 768}, service_workers="block")
        page.set_default_timeout(10000)
        page.on("pageerror", lambda exc: self.errors.append(str(exc)))

        # Snapshot the receiver on FSCommand, not when Python eventually drains the queue.
        html = HTML.replace("window.actions.push([String(event)", "window.actions.push([window.slot, String(event)")
        need(html != HTML, "Unknown Ruffle host")
        def serve(route):
            url = urlparse(route.request.url)
            if url.netloc != "movie.invalid":
                return route.abort()
            if url.path == "/":
                return route.fulfill(content_type="text/html", body=html)
            path = package / url.path.lstrip("/")
            if path.parent != package or path.suffix not in (".js", ".wasm") or not path.is_file():
                return route.abort()
            work._simple(path, directory=False)
            mime = "application/wasm" if path.suffix == ".wasm" else "application/javascript"
            route.fulfill(content_type=mime, body=path.read_bytes())

        page.route("**/*", serve)
        page.goto(ORIGIN)
        code = (host_action("OnScreenEnter") if main else b"") + host_access()
        player = as_swf(raw, code)
        # Ruffle only exposes ExternalInterface to SWF 8+. The campaign menu
        # is v7. Raise just its in-memory player shim to v8, leaving the AVM1
        # button code and all staged files intact. Movie32 checks v7 directly.
        if player[3] == 7:
            player = player[:3] + b"\x08" + player[4:]
        page.evaluate("d=>window.loadSample(d)", base64.b64encode(player).decode("ascii"))
        page.wait_for_timeout(1450)
        page.evaluate("window.api=document.querySelector('ruffle-player').ruffle(); window.slot='0'")
        need(not self.errors and not self.events(), f"Input before activation {self.errors}")
        self.expect("K5Mode._visible" if main else "K5Roster._visible", False)

    def access(self, field, *value):
        clip, _, key = ("_root." + field).rpartition(".")
        args = ["write37" if value else "read37", clip, key, *value]
        if value == ("",):
            args = ["clear37", clip, key]
        return self.page.evaluate("args=>window.api.callExternalInterface(...args)", args)

    def expect(self, field, wanted):
        actual = self.access(field)
        need(type(actual) is type(wanted) and actual == wanted, f"{field}: {actual!r} != {wanted!r}")

    def events(self):
        history = self.page.evaluate("window.actions.splice(0)")
        need(not self.errors, f"Ruffle errors {self.errors}")
        return [(int(token or 0), name, arg) for token, name, arg in history
                if name in ("ButtonClicked", "K5Party")]

    def click(self, panel, action, channel="K5Party"):
        if not panel:
            xy = (890, {"ContinueCampaign": 300, "NewCampaign": 432, "LoadCampaign": 485, "Back": 731}[action])
        else:
            xy = party32.controls(self.main)[1][panel, action]
        self.page.mouse.move(42, 428)
        self.page.wait_for_timeout(60)
        need(not self.events(), "An action leaked between transitions")
        self.page.mouse.move(*xy)
        self.page.wait_for_timeout(90)
        self.page.mouse.click(*xy, delay=78)
        self.page.wait_for_timeout(130)
        history = self.page.evaluate("window.actions")
        events = self.events()
        need(len(events) == 1 and events[0][1:] == (channel, action) and
             [line[1:] for line in history].count(CLICK) == 1, f"Wrong {panel}/{action}: {history}")
        return events[0]


class Bridge:
    def __init__(self, films, *, guest=False):
        self.guest = guest
        self.films = films
        self.stock, self.changes = [], []
        self.tokens = {1: 0, 2: 0}
        self.api = api = c.CDLL(str(Path.cwd() / "actions37.dll"))
        stock = c.CFUNCTYPE(INT, PTR, Span, ID)
        flag = c.CFUNCTYPE(INT, PTR, ID, Span, INT)
        text = c.CFUNCTYPE(INT, PTR, ID, Span, Span)
        listen = c.CFUNCTYPE(INT, PTR, ID, ID)

        # Borrowed ABI values must be copied before the callback returns.
        self.callbacks = (
            stock(lambda _, arg, load: self.stock.append((arg.text(), load)) or 1),
            flag(lambda _, m, key, value: int(value in (0, 1) and
                                             self.changes.append((m, key.text(), bool(value))) is None)),
            text(lambda _, m, key, value: self.changes.append((m, key.text(), value.text())) or 1),
            listen(lambda _, m, token: self.changes.append((m, None, token)) or 1),
        )
        api.Start37.argtypes = [INT, stock, flag, text, listen]
        api.Start37.restype = PTR
        api.K5Attach34.argtypes = [PTR, ID, ID]
        api.K5Attach34.restype = ID
        api.K5Movie34.argtypes = [PTR, ID, Span, Span, ID]
        api.K5Loaded34.argtypes = [PTR, ID, Span, Span]
        api.K5Cancelled34.argtypes = api.K5Detach34.argtypes = [PTR, ID]
        api.K5CanAdvance34.argtypes = [PTR]
        api.Stop37.argtypes = [c.POINTER(PTR), INT]
        api.K5Tick34.argtypes = [PTR, ID, PTR]
        api.SameMap38.argtypes = [PTR, PTR, Span]
        self.handle = PTR(api.Start37(guest, *self.callbacks))
        need(self.handle, "Offline client refused staged host")
        self.clock = 0

    def flush(self):
        touched = set()
        changes, self.changes = self.changes, []
        for movie, path, value in changes:
            film = self.films[movie]
            touched.add(film)
            if path is None:
                self.tokens[movie] = value
                film.page.evaluate("token=>window.slot=token", str(value))
            else:
                need(path.startswith("_root.K5"), f"Unexpected field {path}")
                actual = film.access(path[6:], value)
                need(type(actual) is type(value) and actual == value, f"Lost movie write {path}={value!r} -> {actual!r}")
        for film in touched:
            film.page.wait_for_timeout(135)
            need(not film.events(), "Native repaint generated a command")

    def send(self, event, result=HANDLED):
        token, name, arg = event
        self.clock += 10  # Stale events still have a valid, increasing dispatch time.
        code = self.api.K5Movie34(self.handle, token, Span.of(name), Span.of(arg), self.clock)
        need(code == result, f"Route for {event}: {code} != {result}")
        if result != HANDLED:
            need(not self.changes, "A rejected or stock action repainted the movie")
        self.flush()

    def close(self):
        need(self.api.Stop37(c.byref(self.handle), self.guest) == 1 and not self.handle, "Bridge did not close")
        self.flush()
        need(not any(self.tokens.values()), "Dangling listeners")


def replay(films, save, *, retag=False):
    main, board = films[1], films[2]
    host = Bridge(films)
    api, client = host.api, host.handle
    try:
        first = api.K5Attach34(client, 1, 0)
        need(first, "Cannot attach real campaign menu")
        host.flush()
        main.expect("K5Ready", True)
        if not retag:
            host.send(main.click("", "Back", "ButtonClicked"), PASS)
            host.send(main.click("", "ContinueCampaign"))
            main.expect("K5Mode._visible", True)
            solo = main.click("Mode", "Solo")
            host.send(solo)
            need(host.stock == [("ContinueCampaign", 0)], "Solo was rerouted")
            main.expect("K5Mode._visible", False)
            host.send(main.click("", "NewCampaign"))
            host.send(solo, REJECTED)
            host.send(main.click("Mode", "Host"))
            name, aborted = host.stock[-1]
            need(name == "NewCampaign" and aborted and api.K5Cancelled34(client, aborted), "Load cancellation")
            host.flush()
            need(not api.K5Attach34(client, 2, aborted), "A cancelled map replaced the menu")
        host.send(main.click("", "LoadCampaign"))
        enter = main.click("Mode", "Host")
        host.send(enter)
        name, load = host.stock[-1]
        need(load and name == "LoadCampaign" and len(host.stock) == (1 if retag else 3), "Duplicate stock dispatch")
        need(api.K5Attach34(client, 2, load), "Map did not bind")
        host.flush()
        main.expect("K5Ready", False)
        board.expect("K5Roster._visible", False)
        need(not api.K5Detach34(client, first), "Old attachment detached the map")
        host.send(enter, REJECTED)
        need(api.K5Loaded34(client, load, Span.of(save), Span.of("tyranids_race")), "Checkpoint rejected")
        host.flush()
        board.expect("K5Roster._visible", True)
        board.expect("K5Roster.Title.text", "Другой")

        # Both inputs originate in the same live roster. Delay dispatch of the
        # first and change recipient without dismissing or recreating the clip.
        pending = board.click("Roster", "Invite")
        forward = board.click("Roster", "Next")
        need(pending[0] == forward[0] != 0, "Listener already changed without delivery")
        host.send(forward)
        board.expect("K5Roster.Title.text", "Напарник")
        current = host.tokens[2]
        need(current and current != pending[0], "Changing recipient reused the old listener")
        if retag:
            # Negative control. A host sampling the token at delivery would send
            # this real first-row click to the wrong friend. The double permits
            # only that second recipient. Prove the fault has an observable cost.
            host.send((current, *pending[1:]))
            need(api.Invites37() == 1, "Late-token mutation did not reproduce a misdirected invitation")
        else:
            host.send(pending, REJECTED)
            need(api.Invites37() == 0 and not api.K5CanAdvance34(client), "Stale invitation escaped")
            board.expect("K5Roster.Title.text", "Напарник")
            valid = board.click("Roster", "Invite")
            need(valid[1:] == pending[1:] and valid[0] == current, "Expected identical payload, new listener")
            host.send(valid)
            host.send(valid, REJECTED)
            need(api.Invites37() == 1, "Missing or duplicate invitation")
        board.expect("K5Roster._visible", False)
        board.expect("K5Roster.Title.text", "")
        board.expect("K5Waiting._visible", True)
        board.expect("K5Waiting.Title.text", "Напарник")
        host.send(board.click("Waiting", "Cancel"))
        board.expect("K5Waiting._visible", False)
        board.expect("K5Waiting.Title.text", "")
        need(api.K5CanAdvance34(client), "Solo map stayed locked after cancellation")
    finally:
        host.close()


def invite_here(films, save, changed, renamed):
    board = films[2]
    host = Bridge(films)
    api, client = host.api, host.handle
    snapshot = c.CFUNCTYPE(INT, PTR, ID, c.POINTER(Span), c.POINTER(Span))
    race = b"tyranids_race"
    reads = []
    @snapshot
    def read(_, movie, data, army):
        reads.append(movie)
        snapshots = (save, save, changed, changed, renamed, save, renamed)
        if len(reads) > len(snapshots):
            return 0
        data[0] = Span.of(snapshots[len(reads) - 1])
        army[0] = Span.of(race)
        return 1

    api.K5AttachMap38.argtypes = [PTR, ID, ID, snapshot]
    api.K5AttachMap38.restype = ID
    try:
        board.expect("K5InviteHere._visible", False)
        ticket = api.K5AttachMap38(client, 2, 0, read)
        need(ticket, "Solo map not bound")
        host.flush()
        board.expect("K5InviteHere._visible", True)
        first = board.click("InviteHere", "InviteHere")
        host.send(first)
        board.expect("K5InviteHere._visible", False)
        board.expect("K5Roster._visible", True)
        need(not api.K5CanAdvance34(client), "Roster left strategy controls active")
        host.send(board.click("Roster", "Cancel"))
        board.expect("K5InviteHere._visible", True)
        host.send(first, REJECTED)
        host.send(board.click("InviteHere", "InviteHere"))
        host.send(board.click("Roster", "Next"))
        host.send(board.click("Roster", "Invite"))
        board.expect("K5Notice._visible", True)
        board.expect("K5Notice.Title.text", "Состояние карты изменилось")
        need(api.Invites37()==0, "Sent invitation for an outdated map")
        host.send(board.click("Notice", "Cancel"))
        host.send(board.click("InviteHere", "InviteHere"))
        host.send(board.click("Roster", "Next"))
        host.send(board.click("Roster", "Invite"))
        board.expect("K5Waiting._visible", True)
        need(api.Invites37()==1 and reads==[2]*5 and not host.stock, "Repeated load or stale map")
        guest = Bridge(films, guest=True)
        try:
            need(api.K5Attach34(guest.handle, 1, 0), "Guest menu not attached")
            guest.flush()
            need(api.Accept38(), "Test recipient did not accept invitation")
            for _ in range(6):
                for seat in (guest, host):
                    seat.clock += 120
                    need(api.K5Tick34(seat.handle, seat.clock, None), "Connection pump")
                    seat.flush()
            need(api.SameMap38(client, guest.handle, Span.of(changed)) and
                 not api.SameMap38(client, guest.handle, Span.of(save)), "Wrong synced map")
            need(not api.K5AttachMap38(client, 2, ticket, read) and len(reads) == 6,
                 "Replaced committed campaign with a stale copy")
            need(api.K5AttachMap38(client, 2, ticket, read) and reads == [2] * 7,
                 "Failed to restore the committed campaign")
            host.flush()
            need(api.SameMap38(client, guest.handle, Span.of(changed)) and api.Invites37()==1,
                 "Restoring the movie changed the session")
            for film in (board, films[1]):
                film.expect("K5Linked._visible", True)
            host.send(board.click("Exit", "AskLeave"))
            host.send(board.click("Confirm", "Leave"))
            board.expect("K5InviteHere._visible", True)
            need(api.K5CanAdvance34(client), "Solo map not restored")
            guest.clock += 120
            need(api.K5Tick34(guest.handle, guest.clock, None), "Guest exit pump")
            guest.flush()
            films[1].expect("K5Notice._visible", True)
            guest.send(films[1].click("Notice", "Cancel"))
            need(not guest.stock and not host.stock, "Joining launched a stock campaign")
        finally:
            guest.close()
    finally:
        host.close()
    board.expect("K5InviteHere._visible", False)


def browser_test(data, package):
    from playwright.sync_api import sync_playwright
    lab = Path.cwd()
    root = work.root()
    need(lab == root / "temp/actions37/files", "Run through test_actions37.ps1")
    work._verify(lab.parent, root)
    for key in (*PROFILE, "TEMP", "TMP", "TMPDIR"):
        expected = lab / key if key in PROFILE else lab
        need(os.environ.get(key) == str(expected), f"Unisolated {key}")
    work._simple(lab / "actions37.dll", directory=False)
    fixture = runpy.run_path(str(HERE / "test-host17.py"))["strategy"]
    save = bytes.fromhex(fixture(0xffffffff))
    changed = bytes.fromhex(fixture(0xffffffff, supply=425))
    renamed = bytes.fromhex(fixture(0xffffffff, supply=425, renamed=True))
    assets = [party32._read(data / key) for key in party32.FILES]
    for index, raw in enumerate(assets):
        source = party32.unpatch(raw, index == 0)
        need(party32.patch(source, index == 0) == raw, "Old or inconsistent staged overlay")
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True)
        try:
            movies = {i: Film(browser, package, raw, i == 1) for i, raw in enumerate(assets, 1)}
            movies[1].click("", "ContinueCampaign", "ButtonClicked")
            replay(movies, save)
            movies[1].click("", "ContinueCampaign", "ButtonClicked")
            replay(movies, save, retag=True)
            invite_here(movies, save, changed, renamed)
        finally:
            browser.close()
    need(assets == [party32._read(data / key) for key in party32.FILES], "Movie changed during test")
    print("ACTIONS37 OK movies=2 live=1 launchers=3 stale=4 invites=1 retag_fault=1 cancelled=1")
    print("INVITE38 OK staged map -> cancel -> stale save -> reordered invite -> two seats -> rebind -> solo, reads=7 reloads=0")


def build(args):
    root = work.root()
    data = work._absolute((args.data or root / "current/KauravaNative/Mod/Data").absolute())
    owners, sdk, package = [work._absolute(path.absolute()) for path in (args.owners, args.sdk, args.ruffle)]
    archive = (args.lua or root / "resources/lua-5.0.3.tar.gz").absolute()
    work._absolute(archive.parent)
    for path in (owners, sdk, archive, package, data):
        need(not path.is_relative_to(root / "temp"), "Keep inputs outside scratch files")
    with work.session("actions37") as lab:
        reference(lab, archive)
        tool(lab, "cl.exe", "/nologo", "/std:c++17", "/W4", "/WX", "/utf-8", "/EHsc", "/permissive-",
             "/MP2", "/Od", "/LD", "/DK5_TEST_CLIENT34", "/DK5_BUILD_CLIENT34",
             f"/I{owners}/include", f"/I{HERE}", f"/external:I{sdk}/public", "/external:Iinclude",
             "/external:W0", owners / "src/ownership.cpp", HERE / "steam33.cpp", HERE / "runtime33.cpp",
             HERE / "scene30.cpp", HERE / "bridge34.cpp", HERE / "test_actions37.cpp", "ref50.lib",
             "/Fe:actions37.dll")
        # A separate worker releases the DLL and the isolated browser before
        # workspace cleanup. Resolve the shared browser binaries first.
        browsers = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(Path(os.environ["LOCALAPPDATA"]) / "ms-playwright")
        for key in PROFILE:
            (lab / key).mkdir()
        with patch.dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=browsers, **{key: str(lab / key) for key in PROFILE}):
            print(tool(lab, sys.executable, "-B", HERE / "test_actions37.py", "--player", data, package)
                  .decode("utf-8").strip())


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--player":
        browser_test(*map(Path, sys.argv[2:]))
    else:
        cli = argparse.ArgumentParser(description=__doc__)
        for option in ("sdk", "owners", "ruffle", "lua", "data"):
            cli.add_argument("--" + option, type=Path, required=option not in ("lua", "data"))
        build(cli.parse_args())
