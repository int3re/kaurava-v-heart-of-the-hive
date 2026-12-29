"""Offline test of the actual nine generated Honour Guard loops using qa_fortresses16."""
from pathlib import Path

from lupa.lua51 import LuaError

import fortress16
import gfx
import qa_fortresses16 as qa
import strongholds16

CASES = ("mixed", "modern", "bare", "coop", "cpu", "other", "defender",
         "foreign", "changed", "missing", "ambiguous", "collision", "reject",
         "timer", "rollback")


def _run(key, raw, case):
    separate = key in strongholds16.SCENES
    vm = qa._vm(raw, qa.K5)
    vm.globals().case = case
    vm.globals().separate = separate
    vm.execute(Path(__file__).with_name("test_escort16.lua").read_bytes(), name="@test_escort16.lua")
    qa._initial(vm, separate)
    if not separate and key != "imperial_guard":
        qa._delayed(key, vm, raw.decode("latin1"))
    vm.globals().verifyEscortAttack()


def check(data=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    count = controls = 0
    for key in qa.SCENES:
        path = f"scenarios/sp/stronghold_{key}.scar"
        original = gfx.a.read(path)
        if key in strongholds16.SCENES:
            raw = strongholds16._patched(original, key)
        else:
            raw = fortress16._patch(key, original)
        if data is not None:
            assert raw == (Path(data) / path).read_bytes(), key
        for case in CASES:
            try:
                _run(key, raw, case)
            except Exception as exc:
                raise RuntimeError((key, case)) from exc
            count += 1
        for old, new, case in (
            (b"K5Escort_Add(plan.player,sq,ticket.cost)", b"", "mixed"),
            (b"MetaMap_GetAttackerRaceName()~=race or Cpu_IsCpuPlayer(p)~=false",
             b"MetaMap_GetAttackerRaceName()~=race or false", "cpu"),
            (b"                K5Escort_Drop(row.limit)", b"", "mixed"),
        ):
            assert raw.count(old) == 1
            try:
                _run(key, raw.replace(old, new), case)
            except (LuaError, AssertionError):
                controls += 1
                continue
            raise AssertionError((key, old))
    print(f"ESCORT PASS - {count} scripted attacks, {controls} negative controls")
    return count, controls


if __name__ == "__main__":
    check()
