"""Offline test harness for retinue17. Run with GAME and PYTHONPATH set.
All temporary files are created beside this test, never in the game folder.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import re

import hud7
import retinue17 as r
from qa_native import fresh, mods


def run():
    free = mods / "FreeUI/FreeUI/Data"
    with TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
        for w, h in ((1024, 768), (1600, 900), (1920, 1080), (2560, 1080)):
            stage = Path(tmp) / str(w)
            hud7.layout(mods, stage, w, h)
            original = (stage/r.SCREEN).read_bytes()
            source = (stage if (stage/r.TASKBAR).exists() else free) / r.TASKBAR
            bindings = source.read_bytes()
            # Prove the generated delta changes no other selectors or layouts.
            r.build(mods, stage)
            r.check(stage)
            screen, task = (stage/f for f in (r.SCREEN, r.TASKBAR))
            assert task.read_bytes().replace(r._NEW, r._OLD) == bindings
            clean, count = re.subn(
                rb',\r\n\{HitArea = \{\{position = \{0,\r\n0\},\r\nsize = \{1,\r\n1\},\r\n'
                rb'type = "Rectangle"\}\},\r\nPresentation = \{Art = \{\{ID = 721410,.*?'
                rb'name = "K5Retinue".*?visible = false\}', b"", screen.read_bytes(), flags=re.S)
            assert count == 1 and clean == original
            assert {f.relative_to(stage) for f in stage.rglob("*") if f.is_file()} == {r.SCREEN, r.TASKBAR}
            vm = fresh()
            vm.execute(screen.read_bytes())
            hud7.check_hits(vm.globals().Screen, w, h)
            before = (screen.read_bytes(),task.read_bytes())
            r.build(mods, stage)
            assert before == (screen.read_bytes(),task.read_bytes())
            print(f"{w}x{h}: coverage, reversible HUD-only delta and rebuild passed")
        # A reintroduced shared target or a conflicting ID must fail closed.
        task.write_bytes(bindings)
        try:
            r.check(stage)
        except AssertionError:
            pass
        else:
            raise AssertionError("Original shared binding not detected")
        try:
            r._widget(original + b"\n-- ID = 721410\n")
        except ValueError:
            pass
        else:
            raise AssertionError("Conflicting art ID accepted")


if __name__ == "__main__":
    run()
