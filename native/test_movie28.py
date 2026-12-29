"""Replay the three new AVM1 actions in a local Ruffle build, without game files."""
from pathlib import Path
import argparse
from base64 import b64encode
from urllib.parse import urlparse

import party28

ORIGIN = "http://movie.invalid/"
HTML = """<!doctype html><meta charset="utf-8">
<style>body{margin:0}ruffle-player{display:block;width:1024px;height:768px;outline:none}</style>
<script>
window.RufflePlayer = {config:{autoplay:"on",unmuteOverlay:"hidden",allowScriptAccess:true,
    openUrlMode:"deny",splashScreen:false,contextMenu:"off",preferredRenderer:"canvas"}};
</script><script src="/ruffle.js"></script><div id="target"></div>
<script>
window.loadSample=async data=>{
    const movie=window.RufflePlayer.newest().createPlayer();
    document.getElementById("target").replaceChildren(movie);
    const api=movie.ruffle();
    window.actions=[];
    api.addFSCommandHandler((event,argument)=>{
        window.actions.push([String(event),String(argument)]);
        return true;
    });
    await api.load({data:Uint8Array.from(atob(data),c=>c.charCodeAt(0)),swfFileName:"menu28.swf"});
};
</script>"""


def verify(package, output=None):
    from playwright.sync_api import sync_playwright

    package = package.resolve(strict=True)
    if output is not None:
        output.mkdir(exist_ok=True, parents=True)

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
                route.fulfill(status=404, body="")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1024, "height": 768})
            page.set_default_timeout(10000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/*", serve)
            page.goto(ORIGIN)
            count = 0
            for menu in (True, False):
                for modal in (False, True):
                    raw, positions = party28.sample(menu, modal)
                    page.evaluate("d=>window.loadSample(d)", b64encode(raw).decode("ascii"))
                    page.wait_for_timeout(400)
                    if output is not None:
                        name = ("guest" if menu else "host") + ("-confirm" if modal else "")
                        page.screenshot(path=str(output / (name + "28.png")))
                    targets = [(point, key) for (panel, key), point in positions.items()
                               if panel == ("Confirm" if modal else "Exit")]
                    if modal:
                        # Old solo/host controls and the previous exit button must be covered.
                        targets.extend([(point, None) for point in [(512, 291), (512, 72), (46, 80)]])
                    for point, key in targets:
                        page.evaluate("window.actions=[]")
                        page.mouse.click(*point, delay=80)
                        page.wait_for_timeout(90)
                        history = page.evaluate("window.actions")
                        expected = [["K5Party", key], ["PlaySound", "MetaMap/FE_MMSFX_button_click"]] if key else []
                        if errors or history != expected:
                            raise AssertionError((menu, modal, point, expected, history, errors))
                        count += 1
            print(f"MOVIE28 OK clicks={count} surfaces=2 confirmation=2")
        finally:
            browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ruffle", type=Path)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    verify(args.ruffle, args.output)
