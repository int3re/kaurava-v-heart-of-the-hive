"""Offline test harness for retinue17. Run with GAME and PYTHONPATH set.
Set K5_HUD_TEST_ROOT for a separate temporary workspace. No game installation changes.
"""
from pathlib import Path
import os
from tempfile import TemporaryDirectory

import hud7
import retinue17 as r
from qa_native import fresh, mods


def run():
    free = mods / "FreeUI/FreeUI/Data"
    with TemporaryDirectory(dir=os.environ.get("K5_HUD_TEST_ROOT",Path(__file__).resolve().parent)) as tmp:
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
            assert task.read_bytes().replace(r._NEW, r._OLD).replace(r._WEAPON_LIST,r._ORIGINAL) == bindings
            clean = screen.read_bytes()
            for _,name in r._CLONES:
                clone,_ = r._template(clean,name)
                assert clean.count(b",\r\n"+clone)==1
                clean=clean.replace(b",\r\n"+clone,b"")
            assert clean==original
            # Reproduce the 0.17.0 bug, where the broodlord was isolated but
            # the Warrior's first upgrade shared the droppod binding.
            full = task.read_bytes()
            task.write_bytes(full.replace(r._WEAPON_LIST,r._ORIGINAL))
            try:
                r.check(stage)
            except (AssertionError,ValueError):
                pass
            else:
                raise AssertionError("Shared weapon binding not detected")
            task.write_bytes(full)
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
        for name in ("K5Weapon01","K5Weapon05","K5Retinue"):
            try:
                r._widget(original + b'\\nname = "' + name.encode() + b'"')
            except ValueError:
                pass
            else:
                raise AssertionError("Conflicting button name accepted")
        try:
            r._widget(original + b"\n-- ID = 721410\n")
        except ValueError:
            pass
        else:
            raise AssertionError("Conflicting art ID accepted")


if __name__ == "__main__":
    run()
