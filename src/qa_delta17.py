"""Run with the assembled K5Brood.scar, without starting DE or touching saves."""
from pathlib import Path

from lupa.lua51 import LuaRuntime

CASES = (
    "pool", "fields", "reverse", "together", "solo", "offset", "guest_only",
    "no_host", "no_guest", "host_ally", "host_truce", "orphan", "absent",
    "missing", "unpaired", "unconfirmed", "third", "allied", "defender",
    "wrong", "disagree", "ambiguous", "drop", "identity", "switch",
    "deactivate", "disconnect", "truce", "guard_dead",
)


def check(scar):
    fixture = Path(__file__).with_name("test_delta17.lua").read_bytes()
    for case in CASES:
        vm = LuaRuntime()
        vm.execute(fixture)
        vm.execute(scar)
        try:
            ok = vm.globals().verifyDelta17(case)
        except Exception as exc:
            raise AssertionError(f"Delta co-op failed in {case}") from exc
        if not ok:
            raise AssertionError(f"Delta co-op failed in {case}")
    print(f"DELTA CO-OP PASS - {len(CASES)} Lua scenarios covering both mission timers and ownership")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scar", type=Path, help="assembled K5Brood.scar")
    check(parser.parse_args().scar.read_text("ascii"))
