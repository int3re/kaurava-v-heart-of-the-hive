"""Separate stronghold actors and auxiliary units from the live campaign rolls.

During a cinematic DE can count an actor whose squad blueprint matches a
purchased guard as a member of the army. When the actor goes away the guard
can be lost *before* GetRaceStartingSquadsList. Never use a roster blueprint
for a cinematic, a starting wave or a prisoner.
"""
from pathlib import Path
import shutil
import re

UNITS = ("hormagaunt","termagant","warrior","genestealer")
SOLDIERS = {"tyranids_squad_"+u:"k5_aux_tyranids_squad_"+u for u in UNITS}
SBPS = Path("attrib/sbps/races/tyranids")

def actor(role):
    # NIS #4 can be scenery for two races. Scenery does not claim a squad.
    if role is None or role=="tyranids_digest_pool":
        return "tyranids_digest_pool"
    return "tyranids_squad_k5nis_" + ("lord" if role=="hive_tyrant_hg_dxp3" else role)

def roles():
    import fortress16, strongholds16
    roster=set()
    for seq in [*fortress16._NIS.values(),*strongholds16.SCENES.values()]:
        roster.update(u for u in seq if u and not u.startswith('tyranids_'))
    assert set(UNITS)==set(x for group in fortress16._START.values() for x in group)
    for u in sorted(roster):
        src=("tyranids_squad_" if u=="hive_tyrant_hg_dxp3" else "k5_tyranids_squad_")+u
        yield src,actor(u)
    for src,dst in SOLDIERS.items():
        yield "k5_"+src,dst

def build(data):
    for src,dst in roles():
        source=data/SBPS/(src+".rgd")
        path=data/SBPS/(dst+".rgd")
        if not source.is_file() or source==path or path.is_symlink():
            raise ValueError(f'Cannot stage {src}')
        shutil.copyfile(source,path)

def check(data):
    import honour15
    actors=set()
    for src,dst in roles():
        assert dst not in actors and dst not in honour15.NAMES and dst not in honour15.NAMES.values()
        assert dst!="tyranids_squad_hive_tyrant_hg_dxp3"
        actors.add(dst)
        assert (data/SBPS/(src+".rgd")).read_bytes()==(data/SBPS/(dst+".rgd")).read_bytes()
    used=set()
    for path in (data/'scenarios/sp').glob('stronghold_*.scar'):
        raw=path.read_text("latin1")
        for field,bp in re.findall(r'(?m)^[ \t]*(g_Nis_Blueprint\d*|g_(?:starting|prisoner)_blueprint_\d+)\s*=\s*"((?:k5_\w*?)?tyranids_squad_\w+)"',raw):
            if field.startswith("g_Nis_"):
                assert bp.startswith("tyranids_squad_k5nis_"),(path,field,bp)
            else:
                assert bp in SOLDIERS.values(),(path,field,bp)
            used.add(bp)
    assert used==actors,used^actors
    print('K5 CAST PASS -',len(used)-len(SOLDIERS),'NIS squads,',len(SOLDIERS),'auxiliary squads, no guard IDs')
