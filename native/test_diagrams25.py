"""Optional typography check for the SVG files produced by check-network19.ps1."""
from pathlib import Path
import sys

BOUNDS = """
[...document.querySelectorAll('text')].map(t=>{
    const b=t.getBBox();
    return {x:b.x,y:b.y,X:b.x+b.width,Y:b.y+b.height,s:t.textContent};
})
"""


def check(root, fields=False):
    from playwright.sync_api import sync_playwright
    if fields:
        names = [f"field26-{site}" for site in range(36)] + ["field26-scene"]
    else:
        names = [f"board{site}" for site in range(31, 36)]
        names.extend("board34-" + state for state in ("empty", "last", "full"))
    count = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1000, "height": 680}, offline=True)
            page.set_default_timeout(5000)
            for name in names:
                file = root / (name + ".svg")
                if file.resolve(strict=True).parent != root:
                    raise ValueError(f"{name}: file outside test folder")
                page.goto(file.as_uri())
                page.evaluate("document.fonts.ready")
                cells = page.evaluate(BOUNDS)
                if len(cells) < 20:
                    raise ValueError(f"{name}: missing labels")
                for i, t in enumerate(cells):
                    if (t["x"] < 0 or t["y"] < 0 or t["X"] > 1000 or t["Y"] > 680
                            or t["X"] <= t["x"] or t["Y"] <= t["y"]):
                        raise ValueError(f"{name}: bad bounds for {t}")
                    for j in cells[:i]:
                        if (min(j["X"], t["X"]) > max(j["x"], t["x"]) and
                                min(j["Y"], t["Y"]) > max(j["y"], t["y"])):
                            raise ValueError(f"{name}: overlapping labels {t} and {j}")
                count += len(cells)
                with (root / (name + ".png")).open("xb") as target:
                    target.write(page.screenshot())
        finally:
            browser.close()
    print(f"DIAGRAMS OK diagrams={len(names)} labels={count}")


if __name__ == "__main__":
    if len(sys.argv) not in (2,3) or (len(sys.argv)==3 and sys.argv[2]!="--fields"):
        raise SystemExit("Pass local test output directory, optionally --fields")
    check(Path(sys.argv[1]).resolve(strict=True), len(sys.argv)==3)
