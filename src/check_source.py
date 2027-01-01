"""Offline checks for the Kaurava V preview. No game files required."""
from pathlib import Path
import argparse
import ast
import re
import sys
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
SOURCES = frozenset("""K5Base17.scar
K5Adapt19.scar
K5Front19.scar
K5Tactics.scar
K5Field20.scar
K5Guard20.scar
K5Doctrine20.scar
K5Supply20.scar
K5Withdrawal20.scar
K5Command21.scar
K5Breakout211.scar
operations20.py
withdrawal20.py
qa_operations20.py
qa_withdrawal20.py
test_field20.lua
test_withdrawal20.lua
test_breakout211.lua
opening20.py
economy20.py
qa_economy20.py
qa_opening20.py
adapt19.py
qa_adapt19.py
qa_front19.py
qa_tactics19.py
tactics19.py
test_adapt19.lua
test_front19.lua
test_tactics19.lua
strike19.py
tyrant19.py
crown191.py
qa_crown191.py
living191.py
qa_living191.py
broods192.py
qa_broods192.py
colossi192.py
discharge192.py
qa_discharge192.py
finish192.py
qa_finish192.py
pulse192.py
qa_pulse192.py
roots192.py
qa_roots192.py
test_roots192.lua
qa_mass192.py
qa_tyrant19.py
K5Scenes19.scar
scenes19.py
qa_scenes19.py
test_scenes19.lua
K5Mother19.scar
mother19.py
qa_mother19.py
test_mother19.lua
titan19.py
titanunit19.py
qa_titan19.py
qa_titanunit19.py
K5Siege19.scar
siege19.py
outposts19.py
qa_outposts19.py
qa_siege19.py
test_siege19.lua
inputs19.py
budgets19.py
test_budgets19.py
K5Brood.scar
K5Delta.scar
K5Ecology.scar
K5Escort.scar
K5Evac.scar
K5Gear.scar
K5HQ17.scar
K5Hive.scar
K5Landing.scar
K5Masts.scar
K5Port.scar
K5Resin.scar
K5Restore.scar
ai16.py
air15.py
apex18.py
artwork.py
audit_campaign_hp.py
audit_geometry15.py
audit_models182.py
audit_necrons182.py
base17.py
balance185.py
difficulty188.py
brood186.py
battle_gear12.py
biomorphs.py
carapace7.py
check_source.py
chitin18.py
choice17.py
chunks.py
cinema/__init__.py
cinema/mix13.py
cinema/mix15.py
cinema/stage8.py
cinema/stage9.py
colony15.py
damage15.py
delta13.py
dispatches.py
districts10.py
ecology18.py
journey187.py
guard187.py
routes187.py
elite17.py
escort16.py
evolution18.py
flag17.py
flag_mesh18.py
fleet16.py
fortress16.py
garrison15.py
gear17.py
gearwide12.py
gfx.py
health13.py
hints16.py
hive14.py
hiveqa14.py
honour15.py
hq17.py
hud7.lua
hud7.py
icons12.py
invasion9.py
living15.py
loading12.py
locale7.py
lore18.py
menu17.py
metamap.py
native.py
organisms14.py
party21.py
port10.py
pose15.py
preview15.py
progression13.py
province7.py
qa7.py
qa_base17.py
qa_balance185.py
qa_difficulty188.py
qa_brood186.py
qa_roster186.py
qa_chitin18.py
qa_contacts17.py
qa_delta17.py
qa_ecology18.py
qa_journey187.py
qa_guard187.py
qa_escort16.py
qa_fortresses16.py
qa_hints16.py
qa_hq17.py
qa_lore18.py
qa_native.py
qa_orbit182.py
qa_orbit183.py
qa_party21.py
qa_resin18.py
qa_shared17.py
qa_strike184.py
relay12.py
remesh15.py
reserves15.py
resin18.py
retinue17.py
roles16.py
routes7.py
russian.py
runtime19.py
selection.py
sga.py
shared17.py
siege_research15.py
siege_units14.py
story.py
strength16.py
strike184.py
strongholds16.py
surface9.py
terrain12.py
terrain13.py
terrain14.py
terrain15.py
test_apex18.py
test_base17.lua
test_brood.lua
test_color17.py
test_contacts17.lua
test_damage15.py
test_delta13.lua
test_delta17.lua
test_ecology18.lua
test_elite17.py
test_escort15.lua
test_escort16.lua
test_flag17.py
test_campaign_hp.py
test_health13.py
test_hive14.lua
test_hq17.lua
test_masts15.lua
test_nest17.py
test_port.lua
test_resin18.lua
test_restore.lua
test_retinue17.py
troops15.py
distance194.py
commander194.py
briefing195.py
epilogue196.py
reel197.py
energy195.py
fortressvox195.py
K5FortressVox195.scar
test_fortressvox195.lua
victory14.py
view181.html
view181.py
qa_view191.py
world3d.py""".split())
BATTLE = ("K5Brood", "K5Evac", "K5Port", "K5Masts", "K5Gear", "K5Escort", "K5Landing")
# Stub indices only. The private builder reads the actual territory order.
ROUTES = {0:"Dussala_Precinct",1:"Sama_Desert",6:"Solitude",10:"Rokclaw_Mountains",
          14:"Nan_Yanoi",18:"Upper_Wastes",22:"Coastal_Imossa",24:"Peninsula_of_Iseult",30:"Lacunae",
          3: "Jalaganda_Lowlands", 23: "Morholt_Range", 31: "K5_Hive",
          32: "K5_Pool", 33: "K5_Spores", 34: "K5_Ruins", 35: "K5_Wastes"}
KEYS = [ROUTES.get(i, "") for i in range(36)]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def table(filename, name):
    tree = ast.parse(read(filename))
    assignment, = [a for a in tree.body if isinstance(a, ast.Assign)
                   and isinstance(a.targets[0], ast.Name) and a.targets[0].id == name]
    return ast.literal_eval(assignment.value)


def scenario(stem):
    if stem=="K5Adapt19":
        import adapt19
        return adapt19.script(KEYS)
    if stem in ("K5Base17","K5HQ17"):
        text=read(stem+".scar")
        expected={"K5Base17":{"K5_BASE_LAYOUTS","K5_HIVE_SITE"},"K5HQ17":{"K5_ORDINARY"}}
        require(set(re.findall(r"@(\w+)@", text))==expected[stem],"Invalid template "+stem)
        return text.replace("@K5_BASE_LAYOUTS@","").replace("@K5_HIVE_SITE@","31").replace("@K5_ORDINARY@","index==32 or index==33 or index==34 or index==35")
    return re.sub(r"@(\w+)@", lambda m: str(KEYS.index(m[1])), read(stem + ".scar"))


def check_source():
    current = set()
    for path in ROOT.rglob("*"):
        require(not path.is_symlink(), "Unexpected symbolic link in src")
        if path.is_file() and "__pycache__" not in path.parts:
            current.add(path.relative_to(ROOT).as_posix())
    require(current == SOURCES, "Unexpected or missing files in src. Compare against SOURCES.")
    # No game code is executed during the standard-library checks.
    for name in sorted(SOURCES):
        text = read(name)
        require("\x00" not in text, "Unexpected binary in " + name)
        if name.endswith(".py"):
            compile(text, name, "exec", dont_inherit=True)
            external = {"numpy", "lupa", "bpy", "mathutils"}
            if name == "native.py":
                for module in ("workspace19.py", "child19.py", "build19.py", "render_assets19.py",
                               "native/party28.py", "native/party32.py"):
                    helper = ROOT.parent / module
                    require(helper.is_file() and not helper.is_symlink(), "Missing build helper " + module)
                    compile(helper.read_text("utf-8"), module, "exec", dont_inherit=True)
                external.add("workspace19")
            if name in ("native.py","qa_native.py"):
                external.add("party32")
            if name == "colony15.py":
                external.add("render_assets19")
            if name in ("qa_guard187.py","qa_view191.py"):
                external.add("playwright")
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    modules = [node.module]
                else:
                    continue
                for mod in modules:
                    if mod.split(".")[0] in sys.stdlib_module_names | external:
                        continue
                    require(mod.replace(".", "/") + ".py" in SOURCES,
                            "Missing local module in " + name + ": " + mod)
        if name.endswith(".scar"):
            text = scenario(name[:-5])
            require(not re.search(r"@\w+@", text), "Unbound territory in " + name)
            require("World_SetTeamWin" not in text and "World_SetGameOver" not in text,
                    "Unexpected override of stock victory logic in " + name)
    require("MetaMap_IsCoop" in read("K5Brood.scar"), "Missing game-provided co-op guard")
    require("Scar_AddInit(K5Hive_Init)" in read("K5Hive.scar"), "Missing capital initializer")
    require(len(table("cinema/mix13.py", "lines")) == 12, "Invalid delta dialogue list")
    require(len(table("cinema/mix15.py", "lines")) == 6, "Invalid hive dialogue list")
    print("SOURCE PASS |", len(SOURCES), "text files, Python syntax, SCAR placeholders and radio cues")


def check_layout():
    colony = table("terrain15.py", "COLONY")
    heights = table("terrain15.py", "HEIGHT")
    require(len(colony) == 23 and len({row[0] for row in colony}) == 23, "Invalid site layout")
    require(len(heights) == 11 and min(heights.values()) > 0, "Invalid structure types")
    models, placements = set(), set()
    for side in (-1, 1):
        for _, positive, negative, x, z, angle in colony:
            model = positive if side > 0 else negative
            models.add(model)
            require(abs(x) < 128 and abs(z) < 128, "Out-of-bounds site")
            require((x*side, z*side) not in placements, "Overlapping site anchors")
            placements.add((x*side, z*side))
            for gx, gz in ((56, -8), (-8, 56), (56, 56)):
                require((x-gx)**2+(z-gz)**2 > 8**2, "Occupied objective anchor")
    require(models == set(heights), "Undeclared or unused model type")
    poster = ROOT.parent / "docs" / "images" / "citadel.svg"
    if poster.is_file():
        groups = ET.parse(poster).findall(".//{*}g[@class='hive']")
        plotted = set()
        for g in groups:
            match = re.search(r"X (-?\d+) / Z (-?\d+)", g.findtext("{*}title", ""))
            require(match, "Missing map coordinates")
            plotted.add(tuple(map(int, match.groups())))
        require(plotted == placements and len(groups) == 46, "Map does not match the layout")
    print("LAYOUT PASS |", len(placements), "sites,", len(models), "types, both orientations")


def check_lua():
    # Additional dependency only. Isolated Lua 5.1 states use our own test doubles.
    from lupa.lua51 import LuaRuntime
    import delta13
    import hive14
    import hiveqa14

    def vm(*tests):
        lua = LuaRuntime(encoding="ascii", register_eval=False, register_builtins=False)
        lua.execute("io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil")
        for test in tests:
            lua.execute(read(test).encode("ascii"), name="@" + test)
        return lua

    delta = delta13.script(KEYS)
    hive = hive14.script(KEYS)
    combined = "\n".join([*(scenario(stem) for stem in BATTLE), delta, hive, scenario("K5Restore")])
    from qa_contacts17 import TESTS as contacts
    from qa_delta17 import CASES as deltas
    for territory, case in contacts:
        lua = vm("test_contacts17.lua")
        lua.execute(combined)
        lua.globals().contacts17(territory, case)
    for case in deltas:
        lua = vm("test_delta17.lua")
        lua.execute(combined)
        require(lua.globals().verifyDelta17(case),"Unexpected mission result "+case)
    print("PAIR PASS |",len(contacts)+len(deltas),"mission simulations, no network connection")
    from qa_resin18 import CASES as patches
    for case in patches:
        lua = vm("test_resin18.lua")
        lua.execute(scenario("K5Resin"))
        require(lua.globals().verifyResin(case),"Unexpected resin result "+case)
    print("RESIN PASS |",len(patches),"simulated cases")
    from qa_ecology18 import CASES as ecology
    colony = "\n".join(scenario(s) for s in ("K5Brood","K5HQ17","K5Front19","K5Ecology","K5Resin"))
    import qa_adapt19,qa_front19,qa_tactics19
    qa_adapt19.verify(scenario("K5Adapt19"))
    import fortressvox195
    fortressvox195.fixtures()
    qa_front19.verify(colony+"\n"+scenario("K5Masts"))
    import qa_roots192
    qa_roots192.verify(colony+"\n"+scenario("K5Masts"))
    print("ROOTS PASS | growth, decay, density cap and missing FX")
    qa_tactics19.verify(scenario("K5Tactics"))
    import qa_operations20
    qa_operations20.verify()
    import qa_scenes19
    qa_scenes19.verify(scenario("K5Scenes19"))
    import qa_mother19
    qa_mother19.verify(scenario("K5Mother19"))
    import qa_siege19
    qa_siege19.verify("\n".join(scenario(s) for s in ("K5Adapt19","K5Mother19","K5Resin","K5Siege19")))
    for case in ecology:
        lua = vm("test_ecology18.lua")
        lua.execute("print=function() end")
        lua.execute(colony)
        require(lua.globals().verifyEco(case),"Unexpected ecology result "+case)
    print("ECOLOGY PASS |",len(ecology),"simulated cases")
    for script, method, count in (("test_escort15.lua", "verifyEscort", 15),
                                  ("test_masts15.lua", "verifyMasts", 24)):
        lua = vm(script)
        lua.execute("print=function() end")
        lua.execute(combined)
        require(lua.globals()[method]()==count, "Unexpected test count for " + script)
        print(method + " PASS |", count, "simulated cases")
    for case in ("capital", "defence", "pool", "spores", "city", "relays", "gear", "bad", "idle"):
        lua = vm("test_restore.lua")
        lua.execute(combined)
        lua.globals().primeRestore(case)
        lua.execute(combined)
        require(lua.globals().verifyRestore(case), "Failed to restore " + case)
    print("RELOAD PASS | 9 simulated cases")
    for case in hiveqa14.CASES:
        hiveqa14._play(hive, case)
    print("SIEGE PASS |", len(hiveqa14.CASES), "simulated cases")
    for case in ("pool", "fields", "reverse", "other", "coop", "owner", "ended"):
        lua = vm("test_delta13.lua")
        lua.execute(delta)
        lua.globals().verifyDelta(case)
    print("DELTA PASS | 7 simulated cases")
    for case in ("normal", "loss", "wiped", "defeat", "reverse", "wastes", "allied",
                 "orks", "blocked", "lost", "audio"):
        lua = vm("test_brood.lua", "test_port.lua")
        lua.execute(combined)
        lua.globals().testPort(case)
    print("PORT PASS | 11 simulated cases")
    for case in ("no_query", "outside", "solo", "no_pcall", "solo_cpu", "three",
                 "enemy", "other_race", "dead", "pair", "interleaved", "duplicate_id",
                 "collision", "missing_group", "drop_flag", "drop_group", "replacement", "new_human"):
        lua = vm("test_brood.lua")
        lua.execute(combined)
        require(lua.globals().exercise(case) == (19 if case in ("pair", "interleaved") else 0),
                "Unexpected mock ownership change")
    print("OWNERSHIP PASS | 18 simulation cases only, no multiplayer session")
    for a, b, unit in [(34, 3, "termagant"), (35, 23, "gargoyle")]:
        for case in ("ok", "onebased", "invalid", "defence", "other", "outside",
                     "ai", "no_position", "reverse", "unrelated", "gate", "lost_gate",
                     "at_home", "elsewhere", "forgot", "broken_index", "cooperative"):
            lua = vm("test_brood.lua")
            lua.execute(combined)
            route = {"onebased": (a+1, b+1), "reverse": (b, a), "unrelated": (11, b), "elsewhere": (a, 16)}
            expected = "k5_tyranids_squad_"+unit if case in ("ok", "onebased", "gate") else None
            lua.globals().landing(*route.get(case, (a, b)), case, expected)
    print("ROUTES PASS | 34 simulated cases")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lua", action="store_true", help="run Lua fixtures with numpy and lupa.lua51")
    args = parser.parse_args()
    require(__debug__, "Run without Python optimization (-O)")
    check_source()
    check_layout()
    if args.lua:
        try:
            check_lua()
        except ImportError as exc:
            raise SystemExit("Install compatible numpy and lupa.lua51 first. See docs/SOURCE.md.") from None
