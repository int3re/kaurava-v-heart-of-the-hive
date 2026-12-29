"""Install the inert battle API once. Only the authenticated host can bind it."""
from pathlib import Path
import re

NATIVE = Path(__file__).absolute().parents[1] / "native"
SCRIPTS = ("K5Points23.scar", "K5Control20.scar", "K5Local34.scar", "K5Intel35.scar")
PATH = Path("scar/K5Coop19.scar")
MARK = 'if K5Control34_Protocol==nil then import("K5Coop19.scar") end'
ANCHOR = re.compile(r'^import\("ScarUtil\.scar"\)(\r?\n)', re.MULTILINE)


def script():
    parts = []
    for name in SCRIPTS:
        path = NATIVE / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError(f"Missing control source {name}")
        parts.append(path.read_text('ascii').strip())
    joined = "\n\n".join(parts) + "\n\nK5Control34_Protocol=34\n"
    if re.search(r'(?m)^[ \t]*(?:Scar_AddInit|Rule_Add\w*|dofile|import|loadstring)\s*\(', joined):
        raise ValueError("The bridge must not schedule commands or load external scripts")
    for name in ('K5Control20_Bind', 'K5Control20_Roster', 'K5Control20_Submit',
                 'K5Control20_Sample', 'K5Control20_Release', 'K5Points23_Sample', 'K5Control27_Held',
                 'K5Control34_Selected','K5Intel35_Sample'):
        if joined.count("function "+name+"(") != 1:
            raise ValueError(f"Missing or ambiguous operation {name}")
    return joined.encode('ascii')


def attach(text):
    """Preserve each map's original encoding and newline convention."""
    if text.count(MARK) or len(ANCHOR.findall(text)) != 1:
        raise ValueError("Unexpected SCAR include list")
    return ANCHOR.sub(lambda m: m.group(0) + MARK + m[1], text, count=1)


def install(data):
    target = Path(data) / PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as out:
        out.write(script())


def check(data):
    from lupa.lua51 import LuaRuntime
    data = Path(data)
    actual = (data / PATH).read_bytes()
    if actual != script():
        raise ValueError("Build and control sources do not match")
    maps = [data/'scar/winconditions/K5Brood.scar', *sorted((data/'scenarios/sp').glob('stronghold_*.scar'))]
    if len(maps) != 10:
        raise ValueError("Expected one shared campaign rule and nine strongholds")
    for path in maps:
        raw = path.read_text('latin1')
        if raw.count(MARK) != 1 or attach(raw.replace(MARK+'\n', '')) != raw:
            raise ValueError(f"Bad control import in {path.name}")
    vm = LuaRuntime(encoding="ascii", register_eval=False, register_builtins=False)
    vm.execute('imports = 0\nfunction import(name) assert(name == "K5Coop19.scar") imports=imports+1 load() end')
    vm.globals().load = vm.compile(actual, name="@K5Coop19.scar")
    vm.execute(MARK + '\n' + MARK)
    vm.execute('assert(imports==1 and K5Control34_Protocol==34 and not K5Control20.active)\n'
               'assert(K5Control20_Submit(1,1,0,127,127)==false and K5Control20_Roster(1)==nil)\n'
               'assert(K5Control34_Selected(1)==nil and K5Intel35_Sample(1)==nil)')
    print("BATTLE BRIDGE PASS | shared rule, 9 fortress imports, no solo activation or orders")
