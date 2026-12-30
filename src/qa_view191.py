"""Headless local-only interaction test for Tyrant and Carnifex previews."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright


def verify(html, inspect=None):
    if not __debug__ or not html.is_file():
        raise ValueError("Use assertions and an existing local viewer")
    errors, unexpected = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(offline=True, viewport=dict(width=1280,height=820),
                                      reduced_motion="reduce")
            page = ctx.new_page()
            page.set_default_timeout(12000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: unexpected.append(r.url) if r.url != html.as_uri() else None)
            page.goto(html.as_uri())
            assert not errors and page.is_hidden("#bad"), errors
            assert page.inner_text("#pause") == "Играть" and page.is_hidden("#compare")
            beast=page.evaluate("!!data.brow")
            phases=[[37,76,105]] if beast else [[26,72,106],[26,66,108]]
            duration,frames=(5.73,171) if beast else (5.2,155)
            assert page.evaluate("data.clips.map(c=>c[1])")[-len(phases):] == [frames]*len(phases)
            assert page.evaluate("data.cues") == phases
            if beast:
                assert page.is_hidden("#gear") and page.inner_text("h1")=="Карнифекс"
                assert page.evaluate("data.brow.every((v,i)=>v.length===data.clips[i][1]+1)")
            for i, steps in enumerate(phases, 1):
                page.click(f"#finish button:nth-child({i})")
                for j, frame in enumerate(steps, 1):
                    btn = f"#cues button:nth-child({j})"
                    page.click(btn)
                    page.wait_for_selector(btn+'[aria-pressed="true"]')
                    assert int(page.input_value("#time")) == round(1000*frame/frames)
                    page.wait_for_function("s=>document.querySelector('#clock').textContent.startsWith(s)",
                                           arg=f"{duration*frame/frames:.1f} /")
                    if inspect and i == 1 and j == 2:
                        inspect(page)
            for i in (1,2,3):
                page.click(f"#acts button:nth-child({i})")
                assert page.is_hidden("#cues")
            if not beast:
                page.click("#all")
                assert page.inner_text("#count") == "10 / 10"
            for j in (1,2,3,4):
                page.click(f"#views button:nth-child({j})")
            if not beast:
                page.click("#reset")
            assert page.inner_text("#count") == "0 / 10"
            page.click("#slow")
            page.click("#pause")
            page.wait_for_function("document.querySelector('#time').valueAsNumber>10")
            page.click("#pause")
            assert page.inner_text("#pause") == "Играть"
            page.set_viewport_size(dict(width=390,height=844))
            page.click(f"#finish button:nth-child({len(phases)})")
            page.click("#cues button:nth-child(3)")
            page.wait_for_selector('#cues button:nth-child(3)[aria-pressed="true"]')
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not page.evaluate("gl.isContextLost() || gl.getError() !== gl.NO_ERROR")
            assert not errors and not unexpected, (errors,unexpected)
            ctx.close()
        finally:
            browser.close()
    print("VIEWER PASS |", "4 clips, 3 phases, tracking" if beast else "5 clips, 6 phases, 10 biomorphs",
          "| 4 views, 2 widths, no network")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
