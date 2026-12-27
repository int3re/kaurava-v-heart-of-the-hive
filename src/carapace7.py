"""Campaign Tyrant models keep their own rigs and the army's live team materials."""
from pathlib import Path
import struct
import zlib

from world3d import walk

ART = Path("Tyranids_Art/Tyranids_Art/Data")
NIDS = Path("Tyranids/Tyranids/Data")
TROOPS = Path("art/ebps/races/tyranids/troops")
SHARE = Path("art/ebps/races/tyranids/texture_share")
FE = Path("art/ui/3d_models")
MODELS = (TROOPS / "k5titan_fe.whm", FE / "k5_frontend.whm", FE / "k5_wargear.whm")
EBP = Path("attrib/ebps/races/tyranids/troops/tyranids_hive_tyrant_hg_dxp3.rgd")
PALETTE = Path("art/team_colours/tyranids_race/Moloch.teamcolour")
RACE = Path("scenarios/sp/races/tyranids_race.race")
STOCK = b"races/tyranids/troops/hivetyrant"
CAMPAIGN = b"races/tyranids/troops/k5titan_fe"
MATERIALS = ("hivetyrant", "hivetyrantweapon")


def _bindings(raw, chitin=False):
    # Both the shader table and the per-mesh bindings must still name the
    # installed RSH/WTP pair. A flat private RTX bypasses the army palette.
    names = []
    for tag, name, _, body, _ in walk(raw):
        if tag != "DATASSHR":
            continue
        length, = struct.unpack_from("<I", body)
        assert len(body) == 4 + length and body[4:] == name.rstrip(b"\0")
        names.append(body[4:].lower())
    refs = [(SHARE / m).as_posix().encode("ascii") for m in MATERIALS]
    if chitin:
        from chitin18 import MAT
        refs.append(MAT.encode("ascii"))
        assert raw.lower().count(refs[2]) > 2
    assert sorted(names) == sorted(refs)
    lowered = raw.lower()
    assert (SHARE / "k5titan_fe").as_posix().encode("ascii") not in lowered
    assert lowered.count(refs[0]) > lowered.count(refs[1]) > 2


def fixed_shader(mods, suffix):
    if suffix not in ("", "weapon"):
        raise ValueError("unknown Tyrant material")
    path = SHARE / ("hivetyrant" + suffix + ".rsh")
    raw = (mods / ART / path).read_bytes()
    old = next(n.rstrip(b"\0") for tag, n, _, _, _ in walk(raw) if tag == "FOLDSHRF")
    new = (SHARE / ("k5titan_fe" + suffix)).as_posix().encode()
    assert old.lower() == path.with_suffix("").as_posix().encode()
    # Folder names and the single bound shader channel. No changes inside
    # the BC2 texture, mip chain, alpha, normal lighting or material settings.
    assert len(old) == len(new) and raw.count(old) == 4
    red = raw.replace(old, new)
    get = lambda blob: next(b for tag, _, _, b, _ in walk(blob) if tag == "FOLDTXTR")
    assert get(raw) == get(red) and red.replace(new, old) == raw
    return red


def menu_material(blob,reverse=False):
    a=(SHARE / "hivetyrant").as_posix().encode()
    b=(SHARE / "k5titan_fe").as_posix().encode()
    if reverse:a,b=b,a
    assert a in blob and b not in blob
    return blob.replace(a,b)


def build(mods, data):
    # artwork.cameras has already built both FE models with the stock shader
    # names. Only the model identity and controller are campaign-specific.
    for rel in MODELS[1:]:
        _bindings((data / rel).read_bytes())
    # The main menu has no active team palette. Bind the red base texture
    # directly here. Keep the live campaign unit on its team-coloured shader.
    for suffix in ("","weapon"):
        path=data / SHARE / ("k5titan_fe"+suffix+".rsh")
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(fixed_shader(mods,suffix))
    for rel in MODELS[1:]:
        path=data/rel
        path.write_bytes(menu_material(path.read_bytes()))
    folder = data / TROOPS
    folder.mkdir(parents=True, exist_ok=True)
    for ext in (".whm", ".whe", ".lua"):
        original = (mods / ART / TROOPS / ("hivetyrant" + ext)).read_bytes()
        if ext == ".whm":
            _bindings(original)
        (folder / ("k5titan_fe" + ext)).write_bytes(original)

    raw = (data / EBP).read_bytes()
    assert len(STOCK) == len(CAMPAIGN) and raw.count(STOCK) == 1
    raw = raw.replace(STOCK, CAMPAIGN)
    (data / EBP).write_bytes(raw[:44] + struct.pack("<I", zlib.crc32(raw[52:])) + raw[48:])
    text = (mods / NIDS / "frontendmodels.lua").read_text("latin1")
    text = text.replace("Art/EBPs/Races/Tyranids/Troops/Frontend", "Art/UI/3D_Models/K5_Frontend")
    (data / "frontendmodels.lua").write_text(text, "latin1")


def check(mods, data, *, chitin=False):
    """Run on a staged build, including after remeshing and the entrance animation."""
    from battle_gear12 import _read
    from lupa.lua51 import LuaRuntime

    _bindings((data / MODELS[0]).read_bytes(), chitin)
    for rel in MODELS[1:]:
        _bindings(menu_material((data/rel).read_bytes(),True), chitin)
    if chitin:
        import chitin18
        from qa_chitin18 import shader
        material = (data/chitin18.RSH).read_bytes()
        shader(material)
        assert material == chitin18.material((data/chitin18.TEMPLATE).read_bytes())
    for suffix in ("","weapon"):
        assert (data/SHARE/("k5titan_fe"+suffix+".rsh")).read_bytes()==fixed_shader(mods,suffix)
    assert _read((data / EBP).read_bytes()).count(CAMPAIGN) == 1
    assert "Art/UI/3D_Models/K5_Frontend" in (data / "frontendmodels.lua").read_text("latin1")

    def settings(path):
        vm = LuaRuntime(encoding="latin1", register_eval=False, register_builtins=False)
        vm.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
        vm.execute(path.read_text("latin1"))
        return vm.globals()

    race = settings(data / RACE)
    assert race.TeamColour == "Moloch" and race.ApplyTeamColours
    assert race.RaceSelectionScreen.Model == "K5_Frontend"
    assert race.CommanderScreenModel == race.WargearScreenModel == "Art/UI/3D_Models/K5_Wargear"
    assert race.ArmyModel.lower().endswith(CAMPAIGN.decode("ascii"))
    scheme = settings(data / PALETTE).UnitCustomization
    assert scheme.force_name == race.TeamColour and scheme.pattern_name == "default"
    assert scheme.Primary.r > 2 * max(scheme.Primary.g, scheme.Primary.b)
    assert max(scheme.Secondary.r, scheme.Secondary.g, scheme.Secondary.b) < 100
    assert scheme.Weapons.r > scheme.Weapons.g > scheme.Weapons.b > 135

    for name, size, levels in zip(MATERIALS, (512, 1024), (10, 11)):
        for ext in (".rsh", "_default.wtp", "_default_0.rtx"):
            rel = SHARE / (name + ext)
            assert (mods / ART / rel).is_file() and not (data / rel).exists(), rel
        rsh = (mods / ART / SHARE / (name + ".rsh")).read_bytes()
        attr, = (b for tag, _, _, b, _ in walk(rsh) if tag == "DATAATTR")
        assert struct.unpack("<4I", attr) == (10, size, size, levels)
        wtp = (mods / ART / SHARE / (name + "_default.wtp")).read_bytes()
        masks = [struct.unpack_from("<2I", b) for tag, _, _, b, _ in walk(wtp) if tag == "DATAPTLD"]
        assert sorted(masks) == [(i, size * size) for i in range(6)]
    print("TYRANT PALETTE PASS - live Moloch colours and red menu body and weapon materials")
