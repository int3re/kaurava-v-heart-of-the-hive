"""Replay the private, fully populated DXP3 movie in a local Ruffle player.

Spawn with test_party32.py. Import shims and host callbacks below exist only in
the in-memory FWS copy. They are never present in either installed GFX.
"""
import base64
import json
from pathlib import Path
import struct
import sys
import zlib
from urllib.parse import urlparse

import party32
from test_movie28 import HTML, ORIGIN

p = party32.p
STOCK = ("ContinueCampaign", "NewCampaign", "LoadCampaign", "SaveCampaign", "Back")
CLICK = ["PlaySound", "MetaMap/FE_MMSFX_button_click"]
OVER = ["PlaySound", "MetaMap/FE_MMSFX_button_over"]


def host_action(fn, arg=None):
    operands = p.push(0) if arg is None else p.boolean(arg) + p.push(1)
    return operands + p.ROOT + p.push(fn) + b"\x52\x17"


def transition_keys(menu):
    """Test-only host changing fields on the same live timeline.

    An invisible key listener exists in the in-memory FWS only. It never
    generates a command, receives a click or enters either packaged movie.
    """
    a, b = ("K5Mode", "K5Joining") if menu else ("K5Roster", "K5Waiting")
    keys = {
        "a": p.set_field(a, "_visible", True),
        "s": p.set_field(a, "_visible", False) + p.set_field(b, "_visible", True),
        "d": p.set_field(b, "_visible", False) + p.set_field("", "K5Ready", False),
    }
    key = p.u(3001) + b"\0" + p.u(3) + b"\0"
    for name, body in keys.items():
        key += p.u(0 if name == "d" else len(body) + 5) + p.u(ord(name) << 9) + body + b"\0"
    return p.tag(34, key) + p.place(3001, 916, 0, 0, "TestSwitch32")


def as_swf(gfx, actions, transitions=None):
    """Adapt only Scaleform-specific resource imports for the offline player."""
    out = bytearray(b"FWS" + gfx[3:21])
    first = True
    for _, kind, d in p.segments(gfx):
        if kind == 1000:
            continue
        if kind == 1001:  # no local DDS referenced by a browser
            ident, fmt, w, h = struct.unpack_from("<4H", d)
            d = p.u(ident) + b"\x05" + p.u(1) + p.u(1) + zlib.compress(b"\xff\x35\x32\x31")
            kind = 36
        if kind in (57, 71):
            offset = d.index(0) + 1 + (2 if kind == 57 else 4)
            ident = p.short(d, offset)
            if d.startswith(b"Font"):
                font = b"_serif"
                d = p.u(ident) + b"\0\0" + bytes([len(font)]) + font + p.u(0) + p.u(2)
                kind = 48
            else:
                d = p.u(ident) + p.u(1) + p.SHOW + p.END
                kind = 39
        if kind == 37:  # device font instead of imported outlines
            off = 2 + (5 + 4*(d[2] >> 3) + 7)//8
            d = d[:off+1] + bytes([d[off+1] & 0xfe]) + d[off+2:]
        if kind == 1 and first:
            if transitions is not None:
                out += transition_keys(transitions)
            out += p.tag(12, actions + b"\0")
            first = False
        out += p.tag(kind, d)
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


def verify(package, stock, main, board):
    from playwright.sync_api import sync_playwright

    package = package.resolve(strict=True)
    errors, events = [], {True: set(), False: set()}
    counts = dict(mouse=0, keyboard=0, escape=0, panels=0, transitions=0)

    def serve(route):
        url = urlparse(route.request.url)
        if url.netloc != "movie.invalid":
            route.abort()
        elif url.path == "/":
            route.fulfill(content_type="text/html", body=HTML)
        else:
            local = (package / url.path.lstrip("/")).resolve()
            if local.parent == package and local.is_file() and local.suffix in (".js", ".wasm"):
                mime = "application/wasm" if local.suffix == ".wasm" else "application/javascript"
                route.fulfill(content_type=mime, body=local.read_bytes())
            else:
                route.abort()

    def load(src, actions, transitions=None):
        raw = as_swf(src, actions, transitions)
        page.evaluate("d=>window.loadSample(d)", base64.b64encode(raw).decode("ascii"))
        page.wait_for_timeout(1450)
        if errors or page.evaluate("window.actions.some(a=>a[0]=='K5Party'||a[0]=='ButtonClicked')"):
            raise AssertionError(("spontaneous input", errors, page.evaluate("window.actions")))
        counts["panels"] += 1

    def check(main_screen, expected, method, info):
        page.wait_for_timeout(115)
        history = page.evaluate("window.actions")
        if errors or history != expected:
            raise AssertionError((main_screen, method, info, history, expected, errors))
        events[main_screen].update("/".join(pair) for pair in history if pair[0] == "K5Party")
        counts[method] += 1

    def click(xy, main_screen, expected):
        page.mouse.move(42, 428)
        page.wait_for_timeout(60)
        page.evaluate("window.actions=[]")
        page.mouse.move(*xy)
        page.wait_for_timeout(85)
        page.mouse.click(*xy, delay=78)
        check(main_screen, expected, "mouse", xy)

    def keyboard(main_screen, sequence):
        page.mouse.click(180, 240, delay=75)
        for expected in sequence:
            page.evaluate("window.actions=[]")
            page.keyboard.press("Tab")
            page.wait_for_timeout(85)
            page.keyboard.press("Enter")
            check(main_screen, expected, "keyboard", "Tab + Enter")
            # In the stock GFX Escape is owned by the game. It must not be
            # translated into a different button or a silent solo restart.
            page.evaluate("window.actions=[]")
            page.keyboard.press("Escape")
            check(main_screen, [], "escape", "Escape")

    def main_screen(src, ready=None, disabled=False, stock_input=False):
        code = host_action("OnScreenEnter")
        if ready is not None:
            code += p.set_field("", "K5Ready", ready)
        if disabled:
            for name in ("Continue", "Load", "Save"):
                code += host_action("SetButton" + name + "Disabled", True)
        load(src, code)
        y = (285, 415, 467, 519, 714) if stock_input else (300, 432, 485, 540, 731)
        tab = []
        for index, key in enumerate(STOCK):
            expected = []
            if not disabled or key in ("NewCampaign", "Back"):
                channel = "K5Party" if ready is True and key in p.LAUNCH.values() else "ButtonClicked"
                expected = [OVER, ["SetTextToolTipTextID", f"$320100{index+5}"], [channel, key], CLICK]
                tab.append(expected)
            click((890, y[index]), True, expected)
        if not disabled:
            keyboard(True, tab)

    def panel(menu, name):
        code = host_action("OnScreenEnter") if menu else b""
        code += p.set_field("", "K5Ready", True)
        code += p.set_field("K5" + name, "_visible", True)
        if name in ("Roster", "Joining", "Notice", "Waiting", "Lost"):
            code += p.set_field("K5" + name + ".Title", "text", "Север")
            code += p.set_field("K5" + name + ".Detail", "text", "1 / 2")
        if name == "Exit":
            code += p.set_field("K5Linked", "_visible", True)
            code += p.set_field("K5Linked.Title", "text", "Вдвоём")
        load(main if menu else board, code)
        sequence = []
        for (page_name, action), xy in party32.controls(menu)[1].items():
            if page_name != name:
                continue
            expected = [["K5Party", action], CLICK]
            click(xy, menu, expected)
            sequence.append(expected)
        if not sequence:
            raise AssertionError("missing controls for " + name)
        if name != "Exit":
            click((890, 432), menu, [])
            click((512, 72), menu, [])
            keyboard(menu, sequence + sequence[:1])

    def provinces():
        # Fixed stage probes, independent of the functions which draw the
        # actual hit polygons. Let the original overlay timeline settle.
        sites = {"K5_Hive": (208, 265), "K5_Pool": (185, 300),
                 "K5_Ruins": (163, 243), "K5_Wastes": (239, 280),
                 "K5_Spores": (218, 224)}
        for enabled in (True, False):
            load(board, host_action("SetOverlayEnabled", True)
                 + p.set_field("UIOverlay", "_visible", True)
                 + p.set_field("", "TerritorySelectionEnabled", enabled))
            for name, pos in sites.items():
                expected = [["ButtonRollOver", name], ["PlaySound", "MetaMap/FE_MMSFX_territory_over"],
                            ["ButtonClicked", name], ["PlaySound", "MetaMap/FE_MMSFX_territory_click"]]
                click(pos, False, expected if enabled else [])
                page.mouse.move(42, 428)
                check(False, expected + [["ButtonRollOut", name]] if enabled else [], "mouse", pos)

    def lifecycle(menu):
        actions = host_action("OnScreenEnter") if menu else b""
        load(main if menu else board, actions + p.set_field("", "K5Ready", True), menu)
        if menu:
            keyboard(True, [[OVER, ["SetTextToolTipTextID", "$3201005"],
                             ["K5Party", "ContinueCampaign"], CLICK]])
        else:
            page.mouse.click(180, 240, delay=78)
            page.wait_for_timeout(150)
        for key in ("a", "s", "d"):
            page.evaluate("window.actions=[]")
            page.keyboard.press(key)
            page.wait_for_timeout(160)
            # Do not place a new mouse or keyboard focus before this Enter.
            # It must never reuse the previous Host or Invite target.
            page.keyboard.press("Enter")
            check(menu, [], "transitions", key)
            if key == "d":
                if menu:
                    keyboard(True, [[OVER, ["SetTextToolTipTextID", "$3201005"],
                                     ["ButtonClicked", "ContinueCampaign"], CLICK]])
                continue
            names = (("Solo", "Host") if menu else ("Prev", "Next", "Refresh", "Invite"))
            keyboard(menu, [[["K5Party", name], CLICK] for name in (names if key == "a" else ("Cancel",))])

    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1024, "height": 768}, service_workers="block")
            page.set_default_timeout(10000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/*", serve)
            page.goto(ORIGIN)
            main_screen(stock, stock_input=True)
            main_screen(main)
            main_screen(main, False, disabled=True)
            main_screen(main, "true")  # string must never arm the routing switch
            main_screen(main, 1)
            main_screen(main, True)
            provinces()
            for menu in (True, False):
                lifecycle(menu)
                for name in (p.MAIN if menu else p.MAP) + ("Exit", "Confirm"):
                    if name != "Linked":
                        panel(menu, name)
        finally:
            browser.close()
    return dict(counts=counts, main=sorted(events[True]), board=sorted(events[False]))


if __name__ == "__main__":
    game, data, package = map(Path, sys.argv[1:])
    stage = party32._stage(data)
    if not stage.is_relative_to(Path.cwd()) or Path.cwd().name != "files":
        raise RuntimeError("Run via test_party32.py in a dedicated workspace")
    retail = party32.stock(game)
    print(json.dumps(verify(package, retail[party32.MAIN], *(party32._read(stage / key) for key in party32.FILES))))
