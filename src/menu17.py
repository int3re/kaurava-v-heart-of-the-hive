"""Reflow Soulstorm's main menu only, from the player's installed Engine.sga.

The K5 module inherits DXP3 and Engine, not DoWDE.sga's nine-button variant.
Run after hud7.build(mods, data). No changes to the common UI style sheet.
"""
from pathlib import Path
import math
import os

from lupa.lua51 import LuaRuntime
from sga import SGA


SCREEN = "art/ui/screens/mainmenu.screen"
STYLES = "art/ui/styles/uistyles.styles"
BUTTONS = ("btnQuit", "btnCredits", "btnOptions", "btnMod", "btnPaint",
           "btnMultiplayer", "btnQuickBattle", "btnTutorial", "btnSinglePlayer",
           "btnBattle1", "btnBattle2")


def _vm():
    vm = LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
    vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
    return vm


def _read(blob):
    vm = _vm()
    vm.execute(blob)
    return vm, vm.globals().Screen


def _source():
    archive = SGA(Path(os.environ["GAME"]) / "Engine/Engine.sga")
    vm, source = _read(archive.read(SCREEN))
    vm.execute(archive.read(STYLES))
    style = next(s for s in vm.globals().StyleSheet.Styles.values()
                 if s.name == "btn_MainMenu_16pt")
    if style.buttonType != "ClickOnRelease" or len(style.Presentation.Art) != 10:
        raise ValueError("Unexpected Engine menu style")
    return vm, source, style


def _child(group, name):
    return next(w for w in group.Children.values() if w.name == name)


def _parts(screen):
    root, tips = screen.Widgets, screen.TooltipWidgets
    bg = _child(root, "grpBackround")  # spelling in the retail file
    menu = _child(bg, "grpMenu")
    return (root, tips, bg, menu, _child(menu, "menuTech"), _child(menu, "grpButtons"),
            _child(menu, "grpProfileName"), _child(tips, "tooltip"))


def _width(width, height):
    if width <= 0 or height <= 0:
        raise ValueError("Expected positive viewport dimensions")
    return max(1.0, min(1.75, .75 * width / height))


def _encode(vm, obj):
    # This game expects literal screen tables and decimal numbers (no Lua
    # helpers or exponents). Stable ordering keeps packaging reproducible.
    write = vm.eval(r'''function(root)
        local function fmt(t)
            local kind=type(t)
            if kind=="string" then return string.format("%q", t) end
            if kind=="number" then return (string.format("%.9f",t):gsub("0+$",""):gsub("%.$","")) end
            if kind=="boolean" then return tostring(t) end
            local keys={}
            for k in pairs(t) do table.insert(keys,k) end
            table.sort(keys,function(a,b)
                if type(a)==type(b) then return a<b end
                return type(a)=="number"
            end)
            local result={}
            for _,k in ipairs(keys) do
                local key=type(k)=="number" and "" or k.." = "
                table.insert(result,key..fmt(t[k]))
            end
            return "{"..table.concat(result,",\n").."}"
        end
        return "Screen = "..fmt(root).."\n"
    end''')
    return write(obj).replace("\n", "\r\n").encode("latin1")


def layout(width=1920, height=1080):
    vm, screen, style = _source()
    root, tips, bg, menu, tech, buttons, profile, tip = _parts(screen)
    if {b.name for b in buttons.Children.values()} != set(BUTTONS):
        raise ValueError("Expected the Soulstorm main menu from Engine.sga")

    span = _width(width, height)
    margin = (span - 1) / 2
    # Preserve the 4:3 stage origin and 3D scene. Child transforms are in
    # stage units; the Art/HitArea rectangles are relative to their widget.
    # Both root clipping and root hit tests have to reach past the old stage.
    for layer in (root, tips):
        layer.Clip = False
        hit = layer.HitArea[1]
        hit.position[1], hit.size[1] = -2, 5
    menu.position[1], menu.size[1] = -bg.position[1] - margin, span
    menu.Clip = False
    # 2657 is the original bottom shade. It now fills the expanded parent.
    bar = menu.Presentation.Art[1]
    if bar.ID != 2657 or bar.type != "Rectangle":
        raise ValueError("Unexpected menu footer")
    bar.position[1], bar.size[1] = 0, 1
    tip.position[1] -= margin
    tip.size[1] += 2 * margin

    # Align the panel exactly to x=width, including its stock 0.00043
    # right gap. Move whole groups so clicks, profile and art stay together.
    shift = span - tech.position[1] - tech.size[1]
    for widget in (tech, buttons, profile):
        widget.position[1] += shift
    # No active button uses the overhanging transparent strip.
    buttons.size[1] = min(buttons.size[1], span - buttons.position[1])

    # The stock marker extends to 27% while text begins at 21%. Align it
    # with the hover frame's left edge in *all* four states. Keep text,
    # sound, text width, hit rectangles and alternate game modes unchanged.
    clone = vm.eval(r'''function(value)
        local function copy(t)
            if type(t)~="table" then return t end
            local out={}
            for k,v in pairs(t) do out[k]=copy(v) end
            return out
        end
        return copy(value)
    end''')
    for index, name in enumerate(BUTTONS):
        btn = _child(buttons, name)
        if btn.size is None:
            btn.size = clone(style.size)
        if btn.Presentation is None:
            btn.Presentation = clone(style.Presentation)
            for j, layer in btn.Presentation.Art.items():
                layer.ID = 500000 + 20 * index + j
        art = btn.Presentation.Art
        left = art[10].position[1]
        for j in (1, 2):
            if "btn_ornate_detail" not in art[j].texture:
                raise ValueError("Missing ornamental menu marker")
            art[j].position[1] = left
    return _encode(vm, screen)


def _same(a, b, skip=()):
    if a is None or isinstance(a, (str, bool, int, float)):
        return a == b
    if b is None or set(a.keys()) - set(skip) != set(b.keys()) - set(skip):
        return False
    return all(_same(a[k], b[k]) for k in a.keys() if k not in skip)


def _hit(widget, x, y):
    hit = widget.HitArea[1]
    return hit.type == "Rectangle" and all(
        hit.position[i] <= val / widget.size[i] <= hit.position[i] + hit.size[i]
        for i, val in ((1, x), (2, y)))


def _validate(blob, width, height):
    if not __debug__:
        raise RuntimeError("Run menu checks without python -O")
    rawvm, before, style = _source()
    vm, after = _read(blob)
    root, tips, bg, menu, tech, buttons, profile, tip = _parts(after)
    _, _, oldbg, oldmenu, oldtech, oldbuttons, oldprofile, oldtip = _parts(before)
    assert before.AspectRatio == after.AspectRatio and before.version == after.version
    assert _same(_child(oldbg, "sceneBackground"), _child(bg, "sceneBackground"))
    assert _same(oldbg, bg, ("Children",))
    assert _same(oldtech, tech, ("position",))
    assert _same(oldprofile, profile, ("position",))
    assert _same(oldtip, tip, ("position", "size"))
    for name in ("txtBuildNumber", "txtThought"):
        assert _same(_child(oldmenu, name), _child(menu, name))
    assert not root.Clip and not menu.Clip and not tips.Clip
    span = _width(width, height)
    left = (1 - span) / 2
    origin = bg.position[1] + menu.position[1]
    assert math.isclose(origin, left, abs_tol=1e-8)
    assert abs(origin + tech.position[1] + tech.size[1] - (1-left)) < 1e-8
    for new, old in ((profile, oldprofile), (buttons, oldbuttons)):
        assert abs(new.position[1] - tech.position[1] - old.position[1] + oldtech.position[1]) < 1e-8
        assert new.position[2] == old.position[2]
    footer = menu.Presentation.Art[1]
    assert _same(oldmenu.Presentation.Art[1], footer)
    assert abs(menu.size[1] * footer.size[1] - span) < 1e-8
    assert abs(tip.position[1] - left - oldtip.position[1]) < 1e-8
    assert abs(tip.size[1] - oldtip.size[1] - (span-1)) < 1e-8
    assert tip.position[2] >= footer.position[2] and tip.position[2] + tip.size[2] < 1
    for x in (left+.00001, .5, 1-left-.00001):
        assert _hit(root, x, .97) and _hit(tips, x, .97)
        assert _hit(bg, x-bg.position[1], .97-bg.position[2])
        assert _hit(menu, x-origin, .97)

    def verify_button(group, btn):
        for u in (.01, .5, .99):
            for v in (.04, .5, .96):
                x, y = u * btn.size[1], v * btn.size[2]
                assert _hit(btn, x, y), btn.name
                x, y = x + btn.position[1], y + btn.position[2]
                # Profile has an empty nonblocking HitArea in the stock screen.
                if len(group.HitArea):
                    assert _hit(group, x, y), btn.name
                assert 0 < x < group.size[1] and 0 < y < group.size[2]
                x, y = x + group.position[1], y + group.position[2]
                assert _hit(menu, x, y)
                assert _hit(bg, x + menu.position[1], y + menu.position[2])
                assert _hit(root, x + origin, y) and left < x + origin < 1-left
    verify_button(profile, _child(profile, "btnProfileName"))
    assert [b.name for b in buttons.Children.values()] == [b.name for b in oldbuttons.Children.values()]
    ids = set()
    for name in BUTTONS:
        btn, old = _child(buttons, name), _child(oldbuttons, name)
        verify_button(buttons, btn)
        assert _same(old, btn, ("Presentation", "size"))
        assert _same(old.size or style.size, btn.size)
        base = old.Presentation or style.Presentation
        assert _same(base.Sound, btn.Presentation.Sound)
        art = btn.Presentation.Art
        assert len(art) == len(base.Art)
        for j, layer in art.items():
            assert layer.ID not in ids
            ids.add(layer.ID)
            assert _same(base.Art[j], layer, ("ID", "position") if j in (1, 2) else ("ID",))
        for state in ("Normal", "Active", "Hover", "Disabled"):
            layers = [q for q in art.values() if state in q.states.values()]
            marker = next(t for t in layers if "btn_ornate_detail" in (t.texture or ""))
            text = next(t for t in layers if t.type == "Text")
            assert text.position[1] - marker.position[1] - marker.size[1] > .024
            assert text.position[1] + text.size[1] <= 1
    assert _same(oldbuttons.HitArea, buttons.HitArea)
    return origin, tech, buttons


def build(data, width=1920, height=1080):
    out = Path(data) / SCREEN
    content = layout(width, height)
    _validate(content, width, height)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(content)
    return out


def check(data, width=1920, height=1080):
    blob = (Path(data) / SCREEN).read_bytes()
    origin, tech, buttons = _validate(blob, width, height)
    scale = height * 4 / 3
    panel = round((width - scale) / 2 + scale * (origin + tech.position[1]))
    campaign = _child(buttons, "btnSinglePlayer")
    center = round((width - scale) / 2 + scale * (origin + buttons.position[1] +
                   campaign.position[1] + campaign.size[1] / 2))
    panel_end = round((width - scale) / 2 + scale * (origin + tech.position[1] + tech.size[1]))
    print("MENU PASS", width, height, "panel", panel, panel_end, "campaign", center,
          round(height * (buttons.position[2] + campaign.position[2] + campaign.size[2]/2)),
          "11 buttons + profile, all states and footer")


def selftest():
    """Exercise exact 16:9 portability and intentionally broken menu variants in memory."""
    design = layout()
    for width, height in ((1280, 720), (1600, 900), (1920, 1080), (2560, 1440),
                          (3840, 2160), (1366, 768), (1920, 1061), (1440, 1080)):
        screen = layout(width, height)
        _validate(screen, width, height)
        if width * 9 == height * 16:
            assert screen == design
    for case in ("hover", "marker", "footer", "edge", "tooltip", "profile"):
        vm, screen = _read(design)
        root, tips, bg, menu, tech, buttons, profile, tip = _parts(screen)
        campaign = _child(buttons, "btnSinglePlayer")
        if case == "hover":
            campaign.HitArea[1].size[1] = .5
        elif case == "marker":
            campaign.Presentation.Art[1].position[1] = .15768
        elif case == "footer":
            menu.size[1] = 1
        elif case == "edge":
            root.HitArea[1].position[1], root.HitArea[1].size[1] = 0, 1
        elif case == "tooltip":
            tip.position[1] = .01027
        else:
            profile.position[1] -= 1 / 6
        try:
            _validate(_encode(vm, screen), 1920, 1080)
        except AssertionError:
            continue
        raise AssertionError("Undetected main menu regression: " + case)
    print("MENU TEST PASS - 8 sizes, 6 bad variants rejected")


if __name__ == "__main__":
    selftest()
    stage = Path(__file__).parent / "stage/Mod/Data"
    build(stage)
    check(stage)
