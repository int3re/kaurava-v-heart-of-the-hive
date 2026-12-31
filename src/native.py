"""Build the native Soulstorm mod from the installed DE data and a separate Tyranids dependency."""
from pathlib import Path
import os
if __name__ == "__main__" and not os.environ.get("K5_JOB_DIR"):
    import runpy
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    runpy.run_path(str(Path(__file__).resolve().parents[1]/"build19.py"),run_name="__main__")
    raise SystemExit(0)
if not all(os.environ.get(key) for key in ('GAME', 'APPDATA', 'K5_OUTPUT', 'K5_WORK_ROOT', 'K5_JOB_DIR', 'K5_MODS_ROOT')):
    raise SystemExit('Private build paths required. See docs/SOURCE.md or run check_source.py.')
import sys,os,re,shutil
from biomorphs import slots
from story import story, fates
import dispatches
from sga import SGA
game=Path(os.environ['GAME'])
from inputs19 import ASSETS, PRIVATE, mod_inputs
mods=mod_inputs()
base=Path(os.environ['K5_OUTPUT']).resolve()
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace19
workspace=workspace19.root()
job=workspace/"temp/build/files"
if base != job/"publish/KauravaNative" or Path(os.environ["K5_JOB_DIR"])!=job:
    raise SystemExit("Use build19.py and the managed K5 workspace")
workspace19._verify(job.parent,workspace)
installed=Path(os.environ["APPDATA"])/'Relic Entertainment/Dawn of War/Mods'
if base.exists() or any(base.is_relative_to(p.resolve()) for p in (mods, game, installed, PRIVATE)):
    raise SystemExit('Choose a new private K5_OUTPUT outside the game and installed mods.')
if not all((PRIVATE/k).exists() for k in ('assets','race-ru.txt','combat-ru.txt','KAURAVA-V-RU.md')):
    raise SystemExit('Missing private data. See docs/SOURCE.md or run check_source.py.')
data=base/'Mod/Data'
sp=data/'scenarios/sp'
nid='tyranids_race'
source=SGA(game/'DXP3/DXP3Data.sga')
def get(key):
    return source.read('scenarios/sp/'+key).decode('latin1').replace('\r','')
def write(f,s):
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(s,'latin1',newline='\r\n')
def insert(s,field,item):
    a=re.search(r'(?m)^'+field+r'\s*=\s*\{',s)
    if not a: raise ValueError(field)
    return s[:a.end()]+'\n    '+item+',\n'+s[a.end():]
def edit(s,k,v):
    s,n=re.subn(r'(?m)^(\s*'+k+r'\s*=\s*)"[^"\n]*"',lambda m:m[1]+'"'+v+'"',s)
    if not n:raise ValueError(k)
    return s
if base.exists() and not (base/'k5-build.txt').exists(): raise FileExistsError(base)
write(base/'k5-build.txt','0.21.0 preview\n')
write(base/'KauravaNative.module','''[global]
UIName = Kaurava V - Heart of the Hive
Description = Soulstorm - The invasion of Kaurava V by Hive Fleet Moloch
DllName = DXP3Mod
Playable = 1
ModFolder = Mod
ModVersion = 0.21.0
TextureFE =
TextureIcon =
RuntimeMode = 3
UseLegacyCampaignList = 0
DataFolder.1 = Data
RequiredMod.1 = Tyranids
RequiredMod.2 = FreeUI
RequiredMod.3 = Tyranids_Art
RequiredMod.4 = DXP3
RequiredMod.5 = DXP2
RequiredMod.6 = WXP
RequiredMod.7 = W40k
''')
texts={0:'Тираниды',1:'Флот-улей «Молох»',2:'Сердце улья',3:'Бассейн биомассы',4:'Споровые поля',5:'Мёртвый город',6:'Заражённые пустоши',7:'Каурава V',8:'Споры осели на поверхности пятого мира. Рой пробивается к порталам на другие планеты.',9:'Рой захватил провинцию.',10:'Рой отступил. Синаптическая связь ослабла.',11:'Разрушение синаптических узлов остановило вторжение.',12:'Мутация флота-улья'}
import brood186
gear=[('hivetyrant_carapace','Хитиновый панцирь'),('hivetyrant_adrenal','Адреналиновые железы'),('hivetyrant_implant','Имплант-атака'),('hivetyrant_warp_field','Варп-поле'),('hivetyrant_toxic_miasma','Ядовитые миазмы'),('hivetyrant_wings','Крылья'),('warrior_adrenal_glands','Ярость воинов'),('warrior_ext_carapace','Защита воинов'),('warrior_leaping','Бросок воинов'),('hormagaunt_adrenal_glands','Адреналин гормогантов')]
story(texts)
import delta13
delta13.install(texts,dispatches)
import hive14,organisms14,victory14
hive14.install(texts,dispatches)
import relay12,damage15,gear17,hq17,elite17,base17
relay12.install(texts)
texts[315]='Рой удержал провинцию.'
texts.update({
  310:'Врата, это Дозор. На площади рой! У нас раненые!',
  311:'Дозор, держите перекрёсток!',
  312:'Вижу «Химеру»! Грузим раненых!',
  313:'Всем постам! Отход к вратам! Прикройте транспорт!',
  314:'Всем, кто остался, держаться до конца!',
  316:'Врата, машина прошла! Закрывайте!',
  317:'Врата… Машина горит. Мы остались одни.',
  318:'Эвакуация сорвана. Гвардия отступает к воротам.'
})
def loc(i):return '$'+str(18145000+i)
t=get('races/tau_race.race')
t='IntroMovie="k5_intro"\n'+dispatches.timings(loc)+'OutroMovie=""\nOutroMovieText={}\nNuggetMovie="k5_standard"\n'+t[t.index('ForceName ='):]
unit='Art/EBPs/Races/Tyranids/Troops/k5titan_fe'
for k,v in dict(ForceName=loc(1),TeamColourForceName='Hive Fleet Moloch',TeamColour='Moloch',
    CommanderName='tyranids_squad_hive_tyrant_hg_dxp3',ArmyModel=unit,
    CommanderScreenModel='Art/UI/3D_Models/K5_Wargear',WargearScreenModel='Art/UI/3D_Models/K5_Wargear',
    RaceImage='Race_K5',CommanderScreenBackgroundImage='Art/UI/RaceImages/Race_K5',
    WargearScreenBackgroundImage='Art/UI/Wargear/K5_Brood',ImageVictory='K5Victory',ImageDefeat='K5Defeat',
    Model='K5_Frontend',CommanderScreenAction='idle',WargearScreenAction='idle',
    TextVictoryAttacking=loc(9),TextVictoryDefending=loc(315),TextDefeatAttacking=loc(10),TextDefeatDefending=loc(10)).items():
    t=edit(t,k,v)
t=re.sub(r'TerritoryColour\s*=\s*\{[^}]*\}', 'TerritoryColour = { 181, 57, 48 }',t)
t=insert(t,'VictoryScreen' ,'TextDescription_tau_race = "'+loc(11)+'"')
for i,victim in enumerate(fates):
    t=edit(t,'TextDescription_'+victim,loc(150+i))
t=t.replace('$3002000',loc(129))
for i in range(10): t=t.replace('$'+str(3003000+i),loc(130+i))
rep={'plasma_generator':'digest_pool','barracks':'gaunt_hive','research_building':'warrior_hive','kroot_nest':'xeno_hive','missile_turret_sp':'capillary_tower','vehicle_building':'carnifex_hive','shrine_of_montka':'carnifex_hive','shrine_of_kauyon':'relic_hive','builder_squad':'squad_woth','fire_warrior_squad':'squad_termagant','drone_squad':'squad_gargoyle','kroot_carnivore_squad':'squad_hormagaunt','broadside_battlesuit_squad':'squad_warrior','crisis_suit_squad':'squad_ravener','skyray_squad':'squad_zoanthropes','stealth_team_squad':'squad_genestealer','pathfinder_squad':'squad_lictor','hammerhead_gunship_squad':'squad_carnifex','commander_squad_advance_sp':'squad_hive_tyrant_hg_dxp3'}
reward=['termagant','hormagaunt','genestealer','warrior','ravener','lictor','zoanthropes','carnifex','gargoyle']
import balance185
assert set(reward)==set(balance185.COSTS)
costs='\n'.join('    tyranids_squad_'+q+' = '+str(balance185.COSTS[q])+',' for q in reward)
t=t[:t.index('BonusSquadCosts =')]+'BonusSquadCosts = {\n'+costs+'\n}\n'+t[t.index('ReinforcementStructures ='):]
for old,new in rep.items():t=t.replace('"tau_'+old+'"','"tyranids_'+new+'"')
items=''
for j,(key,name) in enumerate(gear):
    texts[j+20]=name
    clause,on,_=slots.get(j,('<none>','<none>',None))
    items+=f'''  {{ Research="tyranids_{key}_research", WeaponName=nil, WeaponNameDefault=nil,
    ClauseKey="{clause}", ClauseValueOn="{on}", ClauseValueDefault="<none>",
    Name="{loc(j+20)}", Icon={44+j}, Description="{loc(50+j)}", Specification="{loc(60+j)}", AIVictoriesRequired={j+1} }},
'''
t=t[:t.index('WarGear =')]+'WarGear = {\n'+items+'}\n'+t[t.index('Promotions ='):]
bp={f.stem.lower() for f in (mods/'Tyranids/Tyranids/Data/attrib').rglob('*.rgd')}
refs=re.findall(r'(?:Blueprint|CommanderName|Research)\s*=\s*"([^"]+)"',t)
assert not set(refs)-bp, set(refs)-bp
# Retain the squad mapping for the Tau drone slots. A spore chimney needs a
# resource anchor and aborts the engine when created at an ordinary marker.
defence=t.split('AIStartingStructuresDefending =',1)[1].split('AIStartingSquadsAttacking =',1)[0]
assert 'tyranids_spore_chimney' not in defence and 'tyranids_squad_gargoyle' in defence
import progression13
t=progression13.configure(t)
write(sp/'races/tyranids_race.race',t)
main=get('kaurava.map')
main=insert(main,'Races','"tyranids_race"')
main=main.replace('"Kaurava_IV"','"Kaurava_IV",\n  "Kaurava_V"')
import invasion9
territories=[
 ('K5_Hive',nid,['K5_Pool','K5_Spores','K5_Ruins','K5_Wastes']),
 ('K5_Pool','guard_race',['K5_Hive','K5_Ruins','K5_Wastes']),
 ('K5_Spores','guard_race',['K5_Hive','K5_Ruins','K5_Wastes']),
 ('K5_Ruins','guard_race',['K5_Hive','K5_Pool','K5_Spores','Jalaganda_Lowlands']),
 ('K5_Wastes','guard_race',['K5_Hive','K5_Pool','K5_Spores','Morholt_Range'])]
main=main.replace('"Lacunae",','"Lacunae",\n'+''.join('    "'+q[0]+'",\n' for q in territories))
write(sp/'kaurava.map',main)
write(sp/'kaurava.mmcamp','MapFile = "Kaurava"\nAISettingsFile = "Settings"\n')
import province7
bonuses=province7.compile_areas(get,t)
bonuses[0]='\n'.join(line for line in bonuses[0].splitlines() if '"tyranids_race"' not in line)
for j,(name,owner,links) in enumerate(territories):
    mission=invasion9.build(source,data,j)
    text=f'''Model = "{name}"
Planet = "Kaurava_V"
Name = "{loc(j+2)}"
Description = "{loc(100+j)}"
TerrainDescription = "{loc(110+j)}"
History = {{ {dispatches.journal(j,loc)} }}
TerrainType = "$2851402"
MissionFileAttacking = "{mission}"
MissionFileAttackingConquered = "{mission}"
MissionFileDefending = "{mission}"
SkirmishWinConditions = {{ "Annihilate", "GameTimer", "K5Brood" }}
CinematicIntro = "cinematic"
ZoomOutDuration = 1
ArmyModelScaleZoomedIn = 0.75
ArmyModelScaleZoomedOut = 1.5
NeighborTerritories = {{ {', '.join('"'+l+'"' for l in links)} }}
VictoryBonusSquads = {bonuses[j]}
Stronghold = {str(j==0).lower()}
WarpGate = {str(j>=3).lower()}
ScriptedMission = false
PlanetaryRequisition = {100 if not j else 25}
StartingMilitaryStrength = {10 if not j else (3 if j==3 else (1 if j in (1,2) else 2))}
OwnerPrimary = "{owner}"
OwnerSecondary = "{owner}"
StartingResourceBonus = 0.0
'''
    write(sp/(name.lower()+'.ter'),text)
for i,name in enumerate(re.findall(r'"([^"]+)"',re.search(r'(?s)Territories\s*=\s*\{(.*?)--\[\[',get('kaurava.map'))[1])):
    s=get(name.lower()+'.ter')
    for origin,target in [('Jalaganda_Lowlands','K5_Ruins'),('Morholt_Range','K5_Wastes')]:
        if name==origin:
            s=insert(s,'NeighborTerritories','"'+target+'"')
    if 'Stronghold = true' not in s and 'VictoryBonusSquads' in s:
        if 'SkirmishWinConditions' in s:
            s=insert(s,'SkirmishWinConditions','"K5Brood"')
        else:
            defaults=re.search(r'(?s)DefaultSkirmishWinConditions\s*=\s*\{(.*?)\}',main)[1]
            assert re.findall(r'"([^"]+)"',defaults)==['Annihilate','GameTimer']
            s+='\nSkirmishWinConditions = { "Annihilate", "GameTimer", "K5Brood" }\n'
        s=insert(s,'VictoryBonusSquads','{ Race = "tyranids_race", Blueprint = "tyranids_squad_'+reward[i%len(reward)]+'", Count = 1 }')
    if s!=get(name.lower()+'.ter'):write(sp/(name.lower()+'.ter'),s)
victory14.install(sp,get,write)
from russian import translated
ru=translated(mods/'Tyranids/Tyranids/Locale/Russian/Tyranids.ucs')
import locale7
import hints16, ecology18, journey187, difficulty188, adapt19, scenes19, mother19
import siege19, titan19, titanunit19
private=locale7.override(mods,data,ru)
import fleet16
fleet16.build(mods,data,ru,private)
print('Russian gameplay strings',len(ru))
for lang in ('Russian','English'):
    l=base/'Mod/Locale'/lang/'K5.ucs'
    l.parent.mkdir(parents=True,exist_ok=True)
    localized={18145000+i:v for i,v in texts.items()}
    localized.update(private[lang])
    localized.update(organisms14.strings(lang))
    localized.update(victory14.strings(lang))
    localized.update(progression13.strings(lang))
    localized.update(damage15.strings(lang))
    assert not set(localized).intersection(gear17.strings(lang))
    localized.update(gear17.strings(lang))
    assert not set(localized).intersection(elite17.strings(lang))
    localized.update(elite17.strings(lang))
    localized.update(relay12.strings(lang))
    hints16.add_strings(localized, lang)
    localized.update(ecology18.strings(lang))
    journey187.update(localized, lang)
    difficulty188.localize(localized, lang)
    import fortressvox195, withdrawal20
    for extension in (adapt19,scenes19,mother19,siege19,titanunit19,fortressvox195,withdrawal20):
        labels=extension.strings(lang)
        if set(labels).intersection(localized):
            raise ValueError(f"Duplicate campaign labels in {extension.__name__}")
        localized.update(labels)
    # Match the in-place 0.7 upgrade by appending the new caption block after gameplay strings.
    l.write_text(''.join(f'{i}\t{v}\n' for i,v in sorted(localized.items(),key=lambda row:(18145260<=row[0]<18145260+len(dispatches.subtitles),row[0]))),'utf16',newline='\r\n')
print('OK',len(set(refs)),'blueprints',len(territories),'new territories')

# Derive route IDs from the final map, including the stock territorial order.
keys=re.findall(r'"([^"]+)"',re.search(r'(?s)Territories\s*=\s*\{(.*?)--\[\[',main)[1])
assert keys[-5:]==[t[0] for t in territories]
landing=Path(__file__).with_name('K5Landing.scar').read_text('ascii')
landing=re.sub(r'@(\w+)@',lambda m:str(keys.index(m[1])),landing)
import runtime19
runtime19.install(data)
scar=runtime19.attach(Path(__file__).with_name('K5Brood.scar').read_text('ascii'))
evac=Path(__file__).with_name('K5Evac.scar').read_text('ascii')
port=Path(__file__).with_name('K5Port.scar').read_text('ascii').replace('@K5_Ruins@',str(keys.index('K5_Ruins')))
masts=Path(__file__).with_name('K5Masts.scar').read_text('ascii')
masts=re.sub(r'@(\w+)@',lambda m:str(keys.index(m[1])),masts)
battleGear=Path(__file__).with_name('K5Gear.scar').read_text('ascii')
escort=Path(__file__).with_name('K5Escort.scar').read_text('ascii')
import resin18, tactics19, operations20
front=Path(__file__).with_name('K5Front19.scar').read_text('ascii')
restore=Path(__file__).with_name('K5Restore.scar').read_text('ascii')
write(data/'scar/winconditions/K5Brood.scar','\n'.join([
    scar,evac,port,masts,adapt19.script(keys),battleGear,escort,landing,
    delta13.script(keys),scenes19.script(keys),mother19.script(),hive14.script(keys),
    hq17.script(sp,keys),base17.script(sp,keys),
    front,ecology18.SRC.read_text('ascii'),siege19.script(),resin18.SRC.read_text('ascii'),
    tactics19.script(sp,keys),operations20.script(sp,keys),withdrawal20.script(),restore]))
import selection
selection.build(data)


import world3d
world3d.build(data)

import metamap,artwork
metamap.build(data)
artwork.build(data,mods,gear)
import icons12,loading12,gearwide12,battle_gear12
icons12.build(data,gear)
import flag17
flag17.build(game,mods,data,include_op=False)
import garrison15
garrison15.build(data)
loading12.build(data)
import hud7
hud7.build(mods,data)
import briefing195
briefing195.build(game,data)
import epilogue196
epilogue196.build(data)
import retinue17
retinue17.build(mods,data)
import menu17
menu17.build(data)
gearwide12.build(data)
import carapace7
carapace7.build(mods,data)
battle_gear12.build(data)
balance185.build(data)
brood186.build(data)
difficulty188.build(data)
import health13
health13.build(data)
elite17.build(data)
relay12.build(source,data)
organisms14.build(data)
import siege_units14
siege_units14.build(data)
import commander194
commander194.build(data)
import roles16
roles16.build(data)
import siege_research15, remesh15, living15, troops15, air15, reserves15
# Existing saves can still name the older generic prop.
(data/'attrib/ebps/environment/k5/relichive.rgd').write_bytes(invasion9.fern(source,'relichive'))
siege_research15.build(data)
remesh15.build(data)
living15.build(data)
import apex18
apex18.build(data)
troops15.build(data)
air15.build(data)
resin18.build(data)
ecology18.build(data)
scenes19.build(data)
reserves15.build(data)
import honour15
honour15.build(data)
import ai16
ai16.build(mods,data)
import economy20
economy20.build(data)
import strength16
strength16.build(mods,data)
import choice17, shared17
choice17.build(mods,data)
shared17.build(mods,data)
import fortress16, strongholds16
fortress16.build(data)
strongholds16.build(data)
import evolution18
evolution18.build(data)
adapt19.build(data,keys)
# The layered chitin pass expects the final uncoated, rigged WHMs.
# Build all four outputs before replacing their staging copies.
import chitin18, tempfile
with tempfile.TemporaryDirectory(prefix='k5-chitin-') as scratch:
    overlay=Path(scratch)/'coat'
    chitin18.build(data,overlay)
    for rel in (*remesh15.MODELS,chitin18.RSH):
        shutil.copyfile(overlay/rel,data/rel)
import strike184
strike184.build(mods,data)
import tyrant19
tyrant19.build(data)
mother19.build(data)
titan19.build(data)
siege19.build(data)
titanunit19.build(data)
siege19.tune(data)
import living191
living191.build(mods,data)
import pulse192, roots192, broods192, finish192, discharge192
pulse192.build(data)
roots192.build(data)
# The Tervigon uses the unarmoured donor. Sync animations share the final meshes.
broods192.build(data)
finish192.build(mods,data)
discharge192.build(data)
sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'native'))
import party32
if set(party32.install(game,data)) != set(party32.FILES):
    raise ValueError("Both original campaign screens must be adapted on a clean build")
movies=base/'Mod/Movies'
# The campaign resolves names in Movies. W40k_PlayMovie resolves DOWMissions/NIS.
clip='movie = "k5_intro.webm"\naudio = "speech/nis/k5_intro"\nmaintainAspect = '
write(movies/'k5_intro.lua',clip+'true\n')
write(movies/'DOWMissions/NIS/k5_intro.lua',clip+'false\n')
assets=ASSETS
import reel197
master=assets/'K5-Port.webm'
if epilogue196.digest(master)!=epilogue196.SOURCE:
    raise ValueError("Check capture and shot boundaries before applying the Moloch grade")
reel197.intro(master,movies/'k5_intro.webm',job)
sound=data/'sound/speech/nis'
sound.mkdir(parents=True,exist_ok=True)
delta13.audio(sound)
hive14.audio(sound)
write(sound/'k5_intro.rat','version = 9\npriority = 99\nvolume = 0.800000\n')
shutil.copyfile(assets/'K5-Port.fda',sound/'k5_intro.fda')
write(data/'scar/winconditions/K5Brood_local.lua','''Localization = {
 exclusive = false, victory_condition = false, always_on = false,
 title = "$18145070", description = "$18145071", win_message = "", lose_message = ""
}
''')


write(movies/'k5_standard.lua','movie = "k5_standard.webm"\nmaintainAspect = false\n')
epilogue196.encode(movies/'k5_intro.webm',movies/'k5_standard.webm')

for key in ('watch','hold','load','cover','away','lost','last'):
    name='k5_port_'+key
    shutil.copyfile(assets/'port11'/(name+'.fda'),sound/(name+'.fda'))
    write(sound/(name+'.rat'),'version = 9\npriority = 99\nvolume = 0.840000\n')

for key in ('fallen','waiting','cover','fire','trench','single','dark','stop','gun','last'):
    name='k5_masts_'+key
    shutil.copyfile(assets/'wastes12'/(name+'.fda'),sound/(name+'.fda'))
    write(sound/(name+'.rat'),'version = 9\npriority = 99\nvolume = 0.840000\n')
