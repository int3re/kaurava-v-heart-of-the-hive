"""Verify the DXP2 overlay against retail tags, optionally execute it in local Ruffle."""
from base64 import b64encode
from hashlib import sha256
from urllib.parse import urlparse
import re
import struct

import party31 as dc
from test_kronus29 import SGA, listing, require
from test_movie28 import HTML, ORIGIN

p = dc.p


def audit(game):
    archive = SGA(game / "DXP2/DXP2Data.sga")
    definition = archive.read("scenarios/sp/kronus.map").decode("latin1")
    races, sites = [listing(definition, key) for key in ("Races", "Territories")]
    selectors = archive.read("art/ui/swf/raceselection.gfx")
    require(sha256(selectors).hexdigest() == dc.RACE_SCREEN, "unknown DXP2 race screen")
    choices = re.findall(rb"([a-z_]+_race)\0_root\0SelectRace\0DeactivateTextToolTip\0", selectors)
    require(sorted(races) == sorted(x.decode() for x in choices) and len(choices) == 7, "race actions")
    movies, actions = {}, {}
    for main in (True, False):
        name = "metamap_mainmenu" if main else "metamap"
        stock = archive.read(f"art/ui/swf/{name}.gfx")
        patched = movies[main] = dc.patch(stock, main)
        overlay, keys = dc.layer(patched, main)
        require(len(patched) - struct.unpack_from("<I", patched, 4)[0] == 8, "size")
        require(b"K5Party" not in patched and b"K5Ready" not in patched, "cross-campaign command")
        require(p.set_field("", "DCReady", True) not in patched, "self activation")
        require(all(k.encode() not in overlay for k in dc.LABELS), "foreign race text")
        require(all(p.set_field("DC"+key, "_visible", False) in overlay
                    for key in (p.MAIN if main else p.MAP) + ("Exit", "Confirm")), "visible at startup")
        for bad in (stock[:-1], patched, stock[:17] + b"x" + stock[18:]):
            try:
                dc.patch(bad, main)
            except ValueError:
                continue
            raise AssertionError("altered input accepted")
        # Undo only our inserts and check all original tags in sequence,
        # including all map actions, tooltip payloads and the second frame.
        first = next(i for i, t, _ in p.segments(patched) if t == 1)
        comparison = patched[:first-len(overlay)] + patched[first:]
        before = [(t, data) for _, t, data in p.segments(stock)]
        after = [(t, data) for _, t, data in p.segments(comparison)]
        require(len(before) == len(after), "movie tag count")
        for (t, raw), row in zip(before, after):
            if main and t == 34 and p.short(raw) in p.LAUNCH:
                launcher = p.LAUNCH[p.short(raw)]
                raw = dc.symbols(p.route(raw, launcher))
                require(dc.symbols(p.dispatch(launcher)) in raw, "launcher opt-in")
            require(row == (t, raw), "changed stock movie tag")
        if not main:
            require(len(sites) == 25 and all(p.fs("ButtonClicked", site) in patched for site in sites),
                    "lost map button")
        for key in {k for _, k in keys} | (set(p.LAUNCH.values()) if main else set()):
            require(p.fs("DCParty", key) in patched, "missing action " + key)
            actions[key] = ("DCParty", key)
    print("GFX31 OK screens=3 race_actions=7 provinces=25 launchers=3", flush=True)
    return movies, actions, races, sites


def render(package, movies, actions, preview=None):
    """Use a private headless page. No browser requests leave the local router."""
    from playwright.sync_api import sync_playwright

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

    count = 0
    received = set()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1024, "height": 768})
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/*", serve)
            page.goto(ORIGIN)
            for main, keys in [(True, p.MAIN), (False, p.MAP)]:
                cases = [(key, True) for key in (*keys, "Exit", "Confirm")]
                if main:
                    cases += [("", state) for state in (None, False, True)]
                for key, ready in cases:
                    raw, positions = dc.project(movies[main], main, key, "Алексей", "В сети    1 / 2", ready)
                    page.evaluate("d=>window.loadSample(d)", b64encode(raw).decode("ascii"))
                    page.wait_for_timeout(460)
                    if preview and key in ("Mode", "Roster"):
                        preview(key, page.screenshot(type="jpeg", quality=83))
                    targets = [(point, action) for (panel, action), point in positions.items() if panel == key]
                    if key and key not in ("Exit", "Linked"):
                        # Exercise the actual control below the modal, not only
                        # inert margins. No underlying launcher must fire.
                        covered = positions["", "LoadCampaign" if main else "Underlay"]
                        targets.extend([(point, None) for point in [(68, 96), (512, 72), covered]])
                    for point, expected in targets:
                        page.evaluate("window.actions=[]")
                        page.mouse.click(*point, delay=78)
                        page.wait_for_timeout(96)
                        actual = page.evaluate("window.actions")
                        wanted = []
                        if expected:
                            wanted.append(list(actions[expected]) if ready else ["ButtonClicked", expected])
                            if expected not in p.LAUNCH.values():
                                wanted.append(["PlaySound", "MetaMap/FE_MMSFX_button_click"])
                        require(not errors and actual == wanted, str((main, key, ready, point, wanted, actual, errors)))
                        if expected and ready:
                            actions[expected] = tuple(actual[0])
                            received.add(expected)
                        count += 1
        finally:
            browser.close()
    require(received == set(actions), "not all GFX actions were replayed")
    print(f"MOVIE31 OK clicks={count} actions={len(received)} solo_fallback=6", flush=True)
