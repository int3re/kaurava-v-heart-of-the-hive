"""Read-only Lua regression tests for stronghold captions. See qa_fortresses16.py."""
from pathlib import Path
import re

import fortress16
import gfx
import hints16
import qa_fortresses16 as qa


# Mock one dedicated interval. Mark duplicate scheduling or hiding someone
# else's text as failures even when pcall would otherwise swallow the error.
_MOCK = r"""
local add, remove=Rule_AddInterval, Rule_Remove
local egExists, egCount=EGroup_Exists, EGroup_Count
local sgExists, sgCount=SGroup_Exists, SGroup_Count
shown,hidden,bad,exits=0,0,0,0
egroups={}
charge=1
function Rule_AddInterval(f,seconds)
    if f~=K5Hint16_Tick then return add(f,seconds) end
    if timer or seconds~=1 then bad=bad+1 end
    timer=f
end
function Rule_Remove(f)
    if f~=K5Hint16_Tick then return remove(f) end
    if not timer then bad=bad+1 end
    timer=nil
end
function Rule_RemoveAll()
    if active or timer then bad=bad+1 end
    exits=exits+1
end
function W40k_ShowSystemMessage(msg)
    if active or not timer then bad=bad+1 end
    active=msg
    shown=shown+1
end
function W40k_HideSystemMessage(msg)
    if active~=msg then bad=bad+1 end
    active=nil
    hidden=hidden+1
end
function advance(seconds)
    for i=1,seconds do if timer then timer() end end
end
function EGroup_Exists(name)
    if type(name)=="string" and string.find(name,"^eg_") then
        return egroups[name]~=nil or egExists(name)
    end
    return egExists(name)
end
function EGroup_Count(name)
    if egroups[name]~=nil then return egroups[name] end
    return egCount(name)
end
function SGroup_Exists(name)
    if name=="sg_firstTroops" then return charge~=nil end
    return sgExists(name)
end
function SGroup_Count(name)
    if name=="sg_firstTroops" then return charge end
    return sgCount(name)
end
"""

_PAIR = re.compile(
    r'if g_raceName ~= "tyranids_race" then\s+'
    r'Util_StartIntel\(g_ie_(\w+)_Array\[g_intelEvent_raceId\]\)\s+end\s+'
    r'K5Hint16_Request\((\d+),(\d)\)'
)


def _idle(g):
    assert g.bad == 0 and not g.timer and not g.active
    assert g.K5Hint16_Id == g.K5Hint16_Time == g.K5Hint16_Next == g.K5Hint16_Priority == 0
    assert g.hidden == g.shown


def _vm(raw, race=qa.K5):
    vm = qa._vm(raw, race)
    vm.execute(_MOCK)
    return vm


def _exercise(raw, pairs):
    trials = 0
    for race in (*qa.STOCK, qa.K5):
        vm = _vm(raw, race)
        g = vm.globals()
        for restoring in (False, True):
            if restoring:
                g.OnGameRestore()
            for ident, (block, priority) in pairs.items():
                g.g_prisonerCage_numFreed = 5 if ident == 18145812 else 1
                voice, shown = g.voice, g.shown
                vm.execute(block)
                if race == qa.K5:
                    assert g.voice == voice and g.active == "$"+str(ident)
                    assert g.shown == shown+1 and g.K5Hint16_Priority == priority
                    g.advance(3 if priority == 1 else 5)
                    assert g.active == "$"+str(ident)
                    g.advance(1)
                else:
                    assert g.voice == voice+1 and g.shown == shown
                _idle(g)
                trials += 1
    return trials


def _lifetime(key, raw, text, pairs):
    vm = _vm(raw)
    g = vm.globals()
    req = g.K5Hint16_Request
    first = next(iter(pairs))
    vm.execute(pairs[first][0])
    assert g.active
    g.OnGameRestore()
    _idle(g)
    g.advance(8)
    _idle(g)
    # Execute every inserted exit pair, even the early-loss branches.
    ends = re.findall(r'K5Hint16_Stop\(\)\s+Rule_RemoveAll\(\)', text)
    for end in ends:
        vm.execute(pairs[first][0])
        assert g.active
        vm.execute(end)
        _idle(g)
    assert g.exits == len(ends)
    if key == "imperial_guard":
        req(first, 3)
        g.egroups.eg_MegaBasilisk_Objective = 0
    elif key == "tau":
        req(18145801, 2)
        req(18145802, 2)
        assert g.active == "$18145802"
        g.advance(6)
        _idle(g)
        req(18145801, 2)
        g.egroups.eg_defenseBase_Buildings_Objective = 0
    elif key == "eldar":
        req(18145803, 2)
        req(18145808, 3)
        req(18145806, 2)
        assert g.active == "$18145808" and g.K5Hint16_Next == 18145806
        g.advance(6)
        assert g.active == "$18145806"
        g.egroups.eg_hologram_generator_turrets = 0
        g.advance(1)
        _idle(g)
        g.egroups.eg_hologram_generator_turrets = 1
        req(18145805, 3)
        req(18145806, 2)
        g.egroups.eg_super_turret_Objective = 0
        g.g_AllHoloRocksDestroyed = True
        g.advance(1)
        _idle(g)
        req(18145807, 2)
        for group in ("eg_northBase_supportPortal", "eg_southBase_aspectPortal"):
            g.egroups[group+"1"] = g.egroups[group+"2"] = 0
    else:
        assert key == "dark_eldar"
        for charge in (None, 0):
            g.charge = charge
            req(18145813, 3)
            _idle(g)
        g.charge = 1
        req(18145813, 3)
        req(18145814, 2)
        assert g.active == "$18145813" and g.K5Hint16_Next == 18145814
        g.OnGameRestore()
        _idle(g)
        g.g_prisonerCage_numFreed = 1
        req(18145810, 3)
        req(18145811, 1)
        assert g.active == "$18145810" and not g.K5Hint16_Next
        g.g_playerHQ_built = True
        g.advance(1)
        _idle(g)
        g.g_prisonerCage_numFreed = 5
        req(18145812, 1)
        g.g_prisonerCage_numFreed = 6
    g.advance(1)
    _idle(g)
    return g.exits


def _failures(raw, block):
    cases = (
        "W40k_ShowSystemMessage=nil", "W40k_HideSystemMessage=nil", "pcall=nil",
        "Rule_AddInterval=nil", "Rule_Remove=nil",
        'function Rule_AddInterval() error("unavailable") end',
        'function W40k_ShowSystemMessage() error("unavailable") end',
        'function K5Hint16_Current() error("missing groups") end',
    )
    for code in cases:
        vm = _vm(raw)
        vm.execute(code + "\n" + block + "\ncontinued=true")
        g = vm.globals()
        assert g.continued and not g.active and not g.timer and not g.voice
        assert g.K5Hint16_Id == 0
    return len(cases)


def check(data=None):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    ru, en = hints16.strings("Russian"), hints16.strings("English")
    assert set(ru) == set(en) == set(range(18145800, 18145815))
    assert en == hints16.strings("fallback")
    assert all(0 < len(s) <= 68 and '\t' not in s and '\n' not in s for s in (*ru.values(), *en.values()))
    assert all(s.isascii() for s in en.values())
    assert all(re.search("[а-яё]", s) for s in ru.values())
    probe = {18145800: "taken"}
    try:
        hints16.add_strings(probe, "Russian")
    except ValueError:
        assert probe == {18145800: "taken"}
    else:
        raise AssertionError("A caption overwrote an occupied string ID")
    if data is not None:
        data = Path(data)
        for lang in ("Russian", "English"):
            ucs = (data.parent / "Locale" / lang / "K5.ucs").read_text("utf16").splitlines()
            for ident, caption in hints16.strings(lang).items():
                assert [line for line in ucs if line.startswith(str(ident)+"\t")] == [f"{ident}\t{caption}"]
    total = exits = failures = 0
    for key in fortress16._VOICES:
        path = f"scenarios/sp/stronghold_{key}.scar"
        original = gfx.a.read(path)
        raw = fortress16._patch(key, original)
        # In the lab only, exercise the candidate before integration.
        if data is None and b"K5Hint16_Request" not in raw:
            raw = hints16.patch(raw, key)
        if data is not None:
            assert raw == (data / path).read_bytes(), key
        text = raw.decode("latin1")
        lines = iter(raw.splitlines(keepends=True))
        assert all(line in lines for line in original.splitlines(keepends=True))
        expected = [(event, hints16.BASE+i, priority)
                    for i, (name,event,priority,_,_) in enumerate(hints16.LINES) if name==key]
        matches = list(_PAIR.finditer(text))
        assert [(m[1],int(m[2]),int(m[3])) for m in matches] == expected
        pairs = {int(m[2]): (m[0],int(m[3])) for m in matches}
        assert qa._dialogue(original, text) == len(pairs)
        total += _exercise(raw, pairs)
        exits += _lifetime(key, raw, text, pairs)
        failures += _failures(raw, matches[0][0])
    assert (total, exits, failures) == (300, 10, 32)
    print(f"HINTS PASS - {total} Lua event checks, {exits} exits, {failures} missing/error cases")
    return total, exits, failures


if __name__ == "__main__":
    check()
