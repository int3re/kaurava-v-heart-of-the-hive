"""Assemble the solo reserve rule after building the four K5 assault maps."""
from pathlib import Path
import math
import re

import hq17


SRC = Path(__file__).with_name("K5Tactics.scar")
MAPS = {
    "K5_Pool": "terraces",
    "K5_Spores": "glasshouse",
    "K5_Ruins": "breakwater",
    "K5_Wastes": "masts",
}


def template(keys):
    """Expand only the four territory IDs. Pure Python for the public checks."""
    text = SRC.read_text("ascii")
    entries = re.findall(r"@(\w+)@", text)
    if len(entries) != len(MAPS) or set(entries) != set(MAPS) or any(keys.count(k) != 1 for k in MAPS):
        raise ValueError("Check K5 reserve territory references")
    return re.sub(r"@(\w+)@", lambda match: str(keys.index(match[1])), text)


def verify_plots(sp, keys, text):
    # Check coordinates in the actual SCAR. Do not separately maintain a set
    # of 'good' firing positions that can drift away from the game script.
    from routes187 import read_layout, tile, visible
    from world3d import walk

    allowed = set(hq17.eligible(sp, keys))
    for key, name in MAPS.items():
        site = keys.index(key)
        mission = "4p_k5_" + name
        ter = (sp / (key.lower() + ".ter")).read_text("latin1")
        ter = re.sub(r"--\[\[.*?\]\]|--[^\n]*", "", ter, flags=re.S)
        for field in ("MissionFileAttacking", "MissionFileAttackingConquered"):
            if site not in allowed or re.findall(rf'\b{field}\s*=\s*"([^"]+)"', ter) != [mission]:
                raise ValueError(f"{key} is not the expected K5 assault")
        file = sp / (mission + ".sgb")
        layout = read_layout(file)
        markers = layout["relics"] + layout["flags"] + layout["objectives"]
        raw, = [buf for tag, _, _, buf, _ in walk(file.read_bytes()) if tag == "DATAPRMP"]
        clearance = raw[20:]
        start = (-96, -96)
        row, = re.findall(rf"if site=={site} then return (.+?) end", text)
        points = [(int(x), int(z)) for x, z in re.findall(r"\{x=(-?\d+),z=(-?\d+)\}", row)]
        if len(points) != 2 or math.dist(*points) < 24 or start not in layout["starts"]:
            raise ValueError(f"Check reserve firing arcs on {key}")
        for pos in points:
            if (not 30 <= math.dist(start, pos) <= 45 or clearance[tile(pos)] < 5
                    or not visible(start, pos, clearance) or min(math.dist(pos, p) for p in markers) < 14):
                raise ValueError(f"Unsafe reserve placement on {key} at {pos}")


def script(sp, keys):
    text = template(keys)
    verify_plots(Path(sp), keys, text)
    return text
