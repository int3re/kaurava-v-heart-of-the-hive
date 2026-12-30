"""Headless local-only interaction test for the optional Tyrant viewer."""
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
            assert page.evaluate("data.clips.map(c=>c[1]).slice(-2)") == [155,155]
            assert page.evaluate("data.cues") == [[26,72,106],[26,66,108]]
            for i, steps in enumerate(([26,72,106],[26,66,108]), 1):
                page.click(f"#finish button:nth-child({i})")
                for j, frame in enumerate(steps, 1):
                    btn = f"#cues button:nth-child({j})"
                    page.click(btn)
                    page.wait_for_selector(btn+'[aria-pressed="true"]')
                    assert int(page.input_value("#time")) == round(1000*frame/155)
                    page.wait_for_function("s=>document.querySelector('#clock').textContent.startsWith(s)",
                                           arg=f"{5.2*frame/155:.1f} /")
                    if inspect and i == 1 and j == 2:
                        inspect(page)
            for i in (1,2,3):
                page.click(f"#acts button:nth-child({i})")
                assert page.is_hidden("#cues")
            page.click("#all")
            assert page.inner_text("#count") == "10 / 10"
            for j in (1,2,3,4):
                page.click(f"#views button:nth-child({j})")
            page.click("#reset")
            assert page.inner_text("#count") == "0 / 10"
            page.click("#slow")
            page.click("#pause")
            page.wait_for_function("document.querySelector('#time').valueAsNumber>10")
            page.click("#pause")
            assert page.inner_text("#pause") == "Играть"
            page.set_viewport_size(dict(width=390,height=844))
            page.click("#finish button:nth-child(2)")
            page.click("#cues button:nth-child(3)")
            page.wait_for_selector('#cues button:nth-child(3)[aria-pressed="true"]')
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not page.evaluate("gl.isContextLost() || gl.getError() !== gl.NO_ERROR")
            assert not errors and not unexpected, (errors,unexpected)
            ctx.close()
        finally:
            browser.close()
    print("VIEWER PASS | 5 clips, 6 phases, 4 views, 10 biomorphs, 2 widths, no network")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
