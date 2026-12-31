"""Assemble the field controller and the strategic map from the same territories."""
from pathlib import Path
import re

FILES = ("K5Supply20.scar", "K5Doctrine20.scar", "K5Guard20.scar", "K5Field20.scar")

# Keep the original three phases, spending cap, attack chance, army rank,
# range and auto-resolve. Eliminate multiple strength increases per turn.
PRIORITIES = {
    "WeightBuildStrongholdPerimeter": (.75, .5, .25),
    "WeightObtainWarpGate": (.25, .65, .75),
    "WeightReconnectIsolatedTerritory": (1, 1, 1),
    "TargetChangeProbability": (.25, .25, .15),
    "TerritoryMilitaryStrengthMultipleIncreasePerTurnProbability": (0, 0, 0),
}


def strategy(raw):
    for name, sequence in PRIORITIES.items():
        pattern = re.compile(rb"(?m)^([ \t]*"+name.encode("ascii")+rb"[ \t]*=[ \t]*)[0-9.]+(?=,)")
        if len(pattern.findall(raw)) != len(sequence):
            raise ValueError("Unexpected strategic setting " + name)
        values = iter(sequence)
        raw = pattern.sub(lambda m: m[1]+str(next(values)).encode("ascii"), raw)
    return raw


def graph(sp, keys):
    if len(set(keys)) != 36 or len(keys) != 36:
        raise ValueError("Expected 36 unique sites")
    links, capitals = {}, {}
    for i, key in enumerate(keys):
        raw = (sp / (key.lower()+".ter")).read_text("latin1")
        text = re.sub(r"--\[\[.*?\]\]|--[^\n]*", "", raw, flags=re.S)
        neighbors, = re.findall(r"\bNeighborTerritories\s*=\s*\{([^}]+)\}", text)
        links[i] = sorted(keys.index(n) for n in re.findall(r'"([^"]+)"', neighbors))
        if not links[i] or i in links[i] or len(links[i]) != len(set(links[i])):
            raise ValueError("Invalid neighbours for "+key)
        if re.search(r"\bStronghold\s*=\s*true\b", text):
            owner, = re.findall(r'\bOwnerPrimary\s*=\s*"([a-z_]+)"', text)
            if owner in capitals:
                raise ValueError("Ambiguous home for "+owner)
            capitals[owner] = i
    if (len(capitals)!=10 or sum(map(len,links.values()))!=130 or
            any(i not in links[j] for i,row in links.items() for j in row)):
        raise ValueError("Unexpected supply graph")
    return links, capitals


def script(sp, keys):
    links, capitals = graph(sp, keys)
    rows = [f"[{i}]={{{','.join(map(str,row))}}}" for i,row in links.items()]
    homes = [f"{race}={index}" for race,index in sorted(capitals.items())]
    atlas = ("function K5Field20_Graph()\n    return {\n        " + ",\n        ".join(rows)
             + "\n    },{" + ",".join(homes) + "}\nend\n")
    return "\n".join([atlas, *(Path(__file__).with_name(k).read_text("ascii") for k in FILES)])
