"""Limit HQ loss checks to ordinary Annihilation battles on the built campaign map."""
from pathlib import Path
import re


def eligible(sp, keys):
    result=[]
    for index,key in enumerate(keys):
        path=Path(sp)/(key.lower()+".ter")
        if not path.is_file() or key.lower()=="k5_hive":
            continue
        text=re.sub(r"--\[\[.*?\]\]|--[^\n]*","",path.read_text("latin1"),flags=re.S)
        if re.search(r"\b(?:Stronghold|ScriptedMission)\s*=\s*true\b",text,re.I):
            continue
        rule=re.findall(r"\bSkirmishWinConditions\s*=\s*\{([^}]+)\}",text)
        if len(rule)!=1:
            continue
        choices=re.findall(r'"([^"]+)"',rule[0])
        if sorted(choices)==["Annihilate","GameTimer","K5Brood"]:
            result.append(index)
    expected={"K5_Pool","K5_Spores","K5_Ruins","K5_Wastes"}
    if not expected.issubset({keys[i] for i in result}):
        raise ValueError("Check K5 ordinary territory rules")
    return result


def script(sp,keys):
    indices=eligible(sp,keys)
    clause=" or\n           ".join("index=="+str(i) for i in indices)
    source=Path(__file__).with_name("K5HQ17.scar").read_text("ascii")
    if source.count("@K5_ORDINARY@")!=1:
        raise ValueError("Missing or repeated HQ allow-list")
    return source.replace("@K5_ORDINARY@",clause)
