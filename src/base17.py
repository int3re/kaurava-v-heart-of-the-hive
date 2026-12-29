"""Assemble the four verified K5 skirmish layouts into the combined rule."""
from pathlib import Path
import re

import hq17

SITES = ("K5_Pool", "K5_Spores", "K5_Ruins", "K5_Wastes")
NAMES = ("terraces", "glasshouse", "breakwater", "masts")


def layouts(sp, keys):
    import invasion9 as maps
    if tuple(keys[-5:]) != ("K5_Hive", *SITES) or maps.starts != [
        (96, 96), (-96, -96), (-96, 96), (96, -96)
    ]:
        raise ValueError("Check K5 territory and deployment order")
    allowed = hq17.eligible(sp, keys)
    for slot, (key, name) in enumerate(zip(SITES, NAMES), 1):
        site = keys.index(key)
        text = (Path(sp) / (key.lower() + ".ter")).read_text("latin1")
        text = re.sub(r"--\[\[.*?\]\]|--[^\n]*", "", text, flags=re.S)
        for field in ("MissionFileAttacking", "MissionFileAttackingConquered", "MissionFileDefending"):
            if re.findall(r'\b' + field + r'\s*=\s*"([^"]+)"', text) != ["4p_k5_" + name]:
                raise ValueError(f"{key} uses an unexpected {field}")
        if site not in allowed or maps.tags[slot] != name:
            raise ValueError(f"Unverified campaign rules for {key}")
        flags = maps.economy(slot)
        extra = maps.centres[slot] + maps.relics[slot]
        if len(set(flags)) != 12 or len(flags) != 12 or len(extra) != 5:
            raise ValueError(f"Check K5 marker count for {key}")
        yield site, flags + extra


def script(sp, keys):
    # The first twelve markers are checked against world and player-owned flags.
    # All seventeen are exclusion zones for restoration.
    rows = []
    for site, markers in layouts(sp, keys):
        points = ",".join("{%d,%d}" % p for p in markers)
        rows.append("        {site=%d,points={%s}}" % (site, points))
    src = Path(__file__).with_name("K5Base17.scar").read_text("ascii")
    for marker, value in (("@K5_BASE_LAYOUTS@", ",\n".join(rows)),
                          ("@K5_HIVE_SITE@", str(keys.index("K5_Hive")))):
        if src.count(marker) != 1:
            raise ValueError(f"Missing or repeated {marker}")
        src = src.replace(marker, value)
    import outposts19
    return outposts19.script(sp,keys)+"\n"+src
