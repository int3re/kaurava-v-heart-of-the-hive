"""Select one existing honour guard squad per race, using that race's own campaign cost table."""
import re
# Hive, Pool, Spores, Ruins and Wastes. Entries are unambiguous keys from BonusSquadCosts.
roster={
 'eldar_race': 'wraithlord seer_council rangers fire_dragon warp_spider',
 'space_marine_race': 'dreadnought_advance apothecary scout terminator_assault squad_assault_veteran',
 'chaos_marine_race': 'defiler sorcerer cultist obliterator raptor_champion',
 'tau_race': 'broadside kroot_shaper stealth_suit fire_warrior crisis_suit',
 'ork_race': 'killa_kan bad_dok shoota_boy tankbusta stormboy',
 'guard_race': 'hellhound psyker guardsmen kasrkin sentinel',
 'necron_race': 'tomb_spyder immortal basic_warrior flayed_one destroyer',
 'sisters_race': 'immolator confessor battle_sister celestian seraphim',
 'dark_eldar_race': 'raider haemonculus mandrake incubus reaver',
 'tyranids_race': 'carnifex warrior termagant genestealer ravener'
}
def compile_areas(get,tyranids):
    rows=[[] for i in range(5)]
    for race,keys in roster.items():
        src=tyranids if race=='tyranids_race' else get('races/'+race+'.race')
        costs=re.search(r'BonusSquadCosts\s*=\s*\{(.*?)\}',src,re.S)[1]
        names=re.findall(r'(?m)^\s*(\w+)\s*=\s*\d+',costs)
        assert len(set(keys.split()))==5
        for row,pattern in zip(rows,keys.split()):
            matches=[x for x in names if '_'+pattern in x]
            if len(matches)!=1:raise ValueError((race,pattern,matches))
            row.append('    { Race = "%s", Blueprint = "%s", Count = 1 },'%(race,matches[0]))
    return ['{\n'+'\n'.join(r)+'\n}' for r in rows]
