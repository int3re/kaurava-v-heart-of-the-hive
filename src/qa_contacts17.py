"""Read-only, offline test harness. No game files written or client launched."""
from pathlib import Path
import sys
import re

from lupa.lua51 import LuaRuntime

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3] / "kaurava-native" if HERE.name == "mp17" else HERE
BASE = (
    "guest", "host", "both", "late", "reverse", "load", "solo",
    "bad_race", "enemy", "dupe", "no_meta", "extra", "missing", "broken", "guard_friend",
    "drop", "replacement", "dead", "host_dead", "turncoat", "inactive",
)
TESTS = [(i, s) for i in (34, 35) for s in BASE] + [(34, "gate"), (35, "tie"), (35, "tie_inv")]


def _vm(script, *fixtures):
    vm = LuaRuntime(unpack_returned_tuples=True)
    for name in fixtures:
        vm.execute(((HERE if name == "test_contacts17.lua" else PROJECT) / name).read_bytes())
    vm.execute(script)
    return vm.globals()


def check(script):
    """Call from qa_native with compiled rule text or bytes."""
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if isinstance(script, bytes):
        script = script.decode("ascii")
    if "function K5Brood_Players(" not in script:
        raise ValueError("This test requires the real paired player query")
    for territory, case in TESTS:
        try:
            _vm(script, "test_contacts17.lua").contacts17(territory, case)
        except Exception as exc:
            raise AssertionError(f"territory {territory}, case {case}") from exc
    print(f"CONTACTS PASS - {len(TESTS)} mission cases")
    return len(TESTS)


def previous(script):
    cases = ("normal", "loss", "wiped", "defeat", "reverse", "wastes", "allied", "orks", "blocked", "lost", "audio")
    for case in cases:
        _vm(script, "test_brood.lua", "test_port.lua").testPort(case)
    count = _vm(script, "test_masts15.lua").verifyMasts()
    assert count == 24
    for case in ("city", "relays"):
        vm = LuaRuntime(unpack_returned_tuples=True)
        vm.execute((PROJECT / "test_restore.lua").read_bytes())
        vm.execute(script)
        g = vm.globals()
        g.primeRestore(case)
        vm.execute(script)
        assert g.verifyRestore(case)
    print(f"SOLO PASS - {len(cases)} city, {count} relay, 2 reload cases")


def local_script():
    # Build these relevant sections in memory in the project's usual order.
    parts = []
    for name in ("K5Brood", "K5Evac", "K5Port", "K5Masts", "K5Gear", "K5Restore"):
        file = (HERE if name in ("K5Port", "K5Masts") else PROJECT) / (name + ".scar")
        parts.append(file.read_text("ascii"))
    header = "K5Delta={}\nK5Hive={}\n"
    return header + "\n".join(parts).replace("@K5_Wastes@", "35").replace("@K5_Ruins@", "34")


if __name__ == "__main__":
    script = Path(sys.argv[1]).read_text("ascii") if len(sys.argv) > 1 else local_script()
    previous(script)
    check(script)
