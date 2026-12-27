"""Offline comparison of SCAR grants to the staged squad blueprints."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'src'
if not (SOURCE / "battle_gear12.py").is_file():
    SOURCE = HERE.parent / "kaurava-native"
sys.path.insert(0, str(SOURCE))
from battle_gear12 import TYPE, _read, _string, _table

CAPTURE = 0x7C4F7D0F
FLAGS = (0x948482F9, 0x95DBB7CF)


def capture_flags(blob):
    ext = _table(_read(blob)).get(CAPTURE)
    if ext is None:
        return None
    if ext[0] != 100:
        raise ValueError("Invalid flag-control extension")
    fields = _table(ext[1])
    if fields[TYPE][0] != 3 or _string(fields[TYPE]) != r"sbpextensions\squad_capture_strategic_point_ext.lua":
        raise ValueError("Unrecognised capture extension")
    result = []
    for key in FLAGS:
        kind, data = fields[key]
        if kind != 2 or not data or data[0] not in (0,1) or any(data[1:]):
            raise ValueError("Unrecognised capture flag")
        result.append(data[0])
    return tuple(result)


def audit(data):
    roster = (HERE / 'K5Control20.scar').read_text('ascii')
    rules = (HERE / 'K5Points23.scar').read_text('ascii')
    body = re.search(r'K5Control20_Types=\{([^}]+)}', roster)[1]
    declared = re.findall(r'(\w+)\s*=\s*(\d+)', body)
    units = {name:int(kind) for name,kind in declared}
    eligible = re.search(r'K5Points23_Capturers=\{([^}]+)}', rules)[1]
    capture = {int(kind) for kind in re.findall(r'\[(\d+)]\s*=\s*true', eligible)}
    neutral = re.search(r'K5Points23_Neutralizers=\{([^}]+)}', rules)[1]
    remove = {int(kind) for kind in re.findall(r'\[(\d+)]\s*=\s*true', neutral)}
    if (len(remove)!=2 or (capture & remove) or not remove.issubset(units.values())
            or len(units) != len(declared) or len(units)!=31 or set(units.values())!=set(range(1,18))
            or len(capture)!=6 or not capture.issubset(units.values())):
        raise ValueError("Incomplete roster or capture policy")
    counts = [0,0,0]
    directory = data / 'attrib/sbps/races/tyranids'
    for name,kind in units.items():
        base = re.sub(r'^k5_(?:aux_)?','',name)
        if not base.startswith('tyranids_squad_') or units.get(base)!=kind:
            raise ValueError(f"Unmatched squad alias {name}")
        flags = capture_flags((directory / (name+'.rgd')).read_bytes())
        if (flags == (1,1)) != (kind in capture) or (flags == (0,1)) != (kind in remove):
            raise ValueError(f"Capture mismatch for {name}, bits={flags}")
        counts[0 if flags==(1,1) else 1 if flags else 2] += 1
    if counts != [15,3,13]:
        raise ValueError(f"Unexpected capture permissions {counts}")
    print('SQUADS OK definitions=31 kinds=17 enabled=15 neutralize_only=3 no_extension=13')


def stock(game):
    for directory in (HERE.parent/"installer", HERE.parent/"kaurava"):
        if (directory/"sga.py").is_file():
            sys.path.insert(0,str(directory))
            break
    from sga import SGA
    archive = SGA(game/"DXP3"/"DXP3Data.sga")
    for path in ("guard/guard_squad_sentinel","necrons/necron_wraith_squad",
                 "dark_eldar/dark_eldar_squad_reaver"):
        if capture_flags(archive.read("attrib/sbps/races/"+path+".rgd"))!=(0,1):
            raise ValueError(f"Different stock capture flags for {path}")
    print('STOCK OK examples=3 flags=0,1')


if __name__ == '__main__':
    if len(sys.argv) not in (2,3):
        raise SystemExit('Pass KauravaNative/Mod/Data and optionally the game directory')
    audit(Path(sys.argv[1]))
    if len(sys.argv)==3:
        stock(Path(sys.argv[2]))
