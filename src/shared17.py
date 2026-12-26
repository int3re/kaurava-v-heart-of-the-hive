"""Use campaign HQ losses and confirmed-pair sharing in the existing Annihilate rule.

Insertions in CheckAnnihilate, using the existing timer and outcome.
The ordinary HQ policy comes from the assembled campaign script. Other
conditions retain their existing code and live Annihilate exceptions.
"""
from pathlib import Path
import hashlib
import re

REL = Path("scar/winconditions/annihilate.scar")
TYRANIDS = "91b9c5e83719e0e2f1193911f155b1dab76573bb7be2daa5ce0ba020a9af8516"
DXP3 = "f18cf04df2079ae0eb8048ebfb74a750603af85103f702b0ca6d4fa8473de6e3"

# Nested function so other conditions never see a new global or saved closure.
_HELPER = b"""
    local k5Loss=nil
    if type(K5HQ17_Status)=="function" and type(pcall)=="function" then
        local ok,flags=pcall(K5HQ17_Status)
        if ok and type(flags)=="table" then
            if flags.wait then return end
            k5Loss=flags
        end
    end
    local function K5Shared17(player)
        if type(K5Brood)~="table" or K5Brood.active~=true or
           type(K5Brood_Players)~="function" or type(pcall)~="function" then return false end
        local ok,keep=pcall(function()
            local h,g=K5Brood_Players()
            if not h or not g then return false end
            local id=Player_GetID(player)
            local a,b=Player_GetID(h),Player_GetID(g)
            if a==b or (id~=a and id~=b) then return false end
            local team=Player_GetTeam(h)
            if type(team)~="number" or team<0 or team~=Player_GetTeam(g) then return false end
            local partner=g
            if id==b then partner=h end
            return Player_HasBuildingsExcept(partner,_Annihilate.g_annihilate_exceptions)
        end)
        return ok and keep==true
    end
"""
_BEFORE = b" (k5Loss and k5Loss[i]==true) or ((not k5Loss or k5Loss[i]==nil) and "
_CONDITION = b" and not K5Shared17(player))"
_PREVIOUS = "8cc2efcd046d53015015f869abd35acb0463c3a14d609ece64412620c898ec94"
_HQ_ONLY = "cdd7e81bf2440420bfb9173a3b8d452b21de10559f2456242b82652cfe2a55e0"
_RESULT = b'Util_CheckOneTeamLeft("annihilate")'
_POLL = b"""local k5Change17=nil
    if type(k5Loss)=="table" and type(K5Base17_Poll)=="function" then
        local ok,change=pcall(K5Base17_Poll,k5Loss)
        if ok and type(change)=="table" then k5Change17=change end
    end
    local k5Resolved17=""".replace(b"\n", b"\r\n")
_COMMIT = b"""
    if k5Resolved17==true and k5Change17 and type(K5Base17_Commit)=="function" then
        pcall(K5Base17_Commit,k5Change17)
    end""".replace(b"\n", b"\r\n")
_START = b"function CheckAnnihilate()\r\n"
_MATCH = re.compile(rb"(?m)^\s*if[^\r\n]*\bPlayer_HasBuildingsExcept\([^\r\n]*?(?= then\r?$)")


def patch(raw):
    """Support the two reviewed sources only. A changed rule needs new QA."""
    digest = hashlib.sha256(raw).hexdigest()
    if digest not in (TYRANIDS, DXP3):
        raise ValueError(f"Unreviewed Annihilate rule: {digest}")
    if raw.count(_START) != 1:
        raise ValueError("Unexpected Annihilate declaration")
    at = raw.index(_START) + len(_START)
    hits = list(_MATCH.finditer(raw, at))
    if len(hits) != 1:
        raise ValueError("Unexpected Annihilate condition")
    pos = hits[0].end()
    start = raw.index(b"if", hits[0].start(), pos) + 2
    if raw.count(_RESULT) != 1:
        raise ValueError("Unexpected Annihilate result check")
    result = raw.index(_RESULT, pos)
    eol = raw.index(b"\r\n", result)
    if raw[result:eol].rstrip(b";") != _RESULT:
        raise ValueError("Unexpected Annihilate result suffix")
    return (raw[:at] + _HELPER.replace(b"\n", b"\r\n") + raw[at:start] + _BEFORE +
            raw[start:pos] + _CONDITION + raw[pos:result] + _POLL +
            raw[result:eol] + _COMMIT + raw[eol:])


def _source(mods):
    source = (Path(mods) / "Tyranids/Tyranids/Data" / REL).read_bytes()
    if hashlib.sha256(source).hexdigest() != TYRANIDS:
        raise ValueError("Unsupported Tyranids Annihilate rule")
    return source


def build(mods, data):
    raw = _source(mods)
    result = patch(raw)
    dest = Path(data) / REL
    if dest.exists():
        old = dest.read_bytes()
        if old != result and hashlib.sha256(old).hexdigest() in (_PREVIOUS, _HQ_ONLY):
            dest.write_bytes(result)
            return
        if old != result:
            raise FileExistsError(f"Unexpected existing Annihilate override: {dest}")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as file:
        file.write(result)


def check(mods, data):
    raw = _source(mods)
    result = (Path(data) / REL).read_bytes()
    assert result == patch(raw)
    assert result.replace(_POLL, b"", 1).replace(_COMMIT, b"", 1).replace(_HELPER.replace(b"\n", b"\r\n"), b"", 1).replace(_BEFORE, b"", 1).replace(_CONDITION, b"", 1) == raw
    print("SHARED RULE PASS - 5 insertions inside CheckAnnihilate, original rule verified")
