"""Read-only checks on a generated module. Does not launch or control the game."""
import math,os,re,sys,struct,hashlib,subprocess
from pathlib import Path
import os
if not all(os.environ.get(key) for key in ('GAME', 'APPDATA', 'K5_OUTPUT')):
    raise SystemExit('Private build paths required. See docs/SOURCE.md or run check_source.py.')
from lupa.lua51 import LuaRuntime, LuaError
import gfx, chunks, world3d as w, metamap as mm
from biomorphs import slots
from russian import translated
if not __debug__: raise RuntimeError('Assertions required')
from inputs19 import mod_inputs
mods=mod_inputs()
base=Path(os.environ['K5_OUTPUT']).resolve()
data=base/'Mod/Data'
sp=data/'scenarios/sp'
root=Path(__file__).parent
# The ten colony aliases already existed. Their live counterparts and one
# shared material are new files in 0.19.1, with no change to the RGD budget.
INVENTORY_19 = {
    '0.19.0 preview': (782, 46, 6),
    '0.19.1 preview': (793, 56, 7),
    '0.19.2 preview': (806, 56, 8),
    '0.19.3 preview': (806, 56, 8),
    '0.19.4 preview': (806, 56, 8),
    '0.19.5 preview': (808, 56, 8),
    '0.19.6 preview': (812, 56, 8),
    '0.19.7 preview': (812, 56, 8),
    '0.20.0 preview': (815, 56, 8),
    '0.20.4 preview': (815, 56, 8),
    '0.20.5 preview': (815, 56, 8),
    '0.21.0 preview': (815, 56, 8),
    '0.21.2 preview': (815, 56, 8),
    '0.21.3 preview': (815, 56, 8),
}
BUILDS_19=tuple(INVENTORY_19)
BUILDS_18=('0.18.0 preview','0.18.1 preview','0.18.2 preview','0.18.3 preview','0.18.4 preview','0.18.5 preview','0.18.6 preview','0.18.7 preview','0.18.8 preview',*BUILDS_19)

def check_inventory19(folder, marker):
    suffixes = [p.suffix.lower() for p in folder.rglob('*') if p.is_file()]
    counts = len(suffixes), suffixes.count('.whm'), suffixes.count('.rsh')
    assert counts == INVENTORY_19[marker], (marker, counts, INVENTORY_19[marker])
    print('INVENTORY PASS - %d files, %d WHM, %d RSH' % counts)

def fresh():
    vm=LuaRuntime(encoding='latin1',register_eval=False, register_builtins=False)
    vm.execute('io=nil os=nil package=nil debug=nil require=nil loadfile=nil dofile=nil python=nil')
    return vm
def settings(b):
    vm=fresh()
    vm.execute(b)
    return vm.globals()
def lua(path):return settings(path.read_bytes())
def seq(t):return [t[i] for i in range(1,len(t)+1)]
def check_graph():
    main=lua(sp/'kaurava.map')
    stock=settings(gfx.a.read('scenarios/sp/kaurava.map'))
    assert seq(main.Races)==['tyranids_race']+seq(stock.Races)
    assert seq(main.Planets)==seq(stock.Planets)+['Kaurava_V']
    assert seq(main.Territories)==seq(stock.Territories)+mm.order
    areas={name:lua(sp/(name.lower()+'.ter')) for name in mm.order}
    money=0
    exits=set()
    for name,g in list(areas.items()):
        assert g.Model==name and g.Planet=='Kaurava_V'
        assert g.OwnerPrimary==g.OwnerSecondary==('tyranids_race' if name=='K5_Hive' else 'guard_race')
        assert bool(g.Stronghold)==(name=='K5_Hive')
        assert 6<=len(g.History)<=8
        if g.OwnerPrimary=='tyranids_race':money+=g.PlanetaryRequisition
        assert 'K5Brood' in seq(g.SkirmishWinConditions)
        for k in ['MissionFileAttacking','MissionFileAttackingConquered','MissionFileDefending']:
            assert g[k].startswith('4p_k5_') and (sp/(g[k]+'.sgb')).is_file()
        for other in seq(g.NeighborTerritories):
            if other not in mm.order:
                exits.add((name,other))
                out=lua(sp/(other.lower()+'.ter'))
                assert g.WarpGate and out.WarpGate
                assert name in seq(out.NeighborTerritories)
                assert 'K5Brood' in seq(out.SkirmishWinConditions)
                continue
            assert name in seq(areas[other].NeighborTerritories)
    assert len(set(g.History[1] for g in areas.values()))==5
    reachable={'K5_Hive'}
    for _ in range(4):
        reachable |= {n for q in reachable for n in seq(areas[q].NeighborTerritories) if n in areas}
    assert reachable==set(areas)
    assert exits=={('K5_Ruins','Jalaganda_Lowlands'),('K5_Wastes','Morholt_Range')}
    assert money==100
    assert {q for q in seq(areas['K5_Hive'].NeighborTerritories) if areas[q].OwnerPrimary=='guard_race'}=={'K5_Ruins','K5_Wastes','K5_Spores','K5_Pool'}
    import invasion9
    invasion9.verify(sp)
    print('GRAPH PASS - 10 races, 36 territories, 1 Tyranid, 4 Guard, income',money,'2 reciprocal exits')
def check_engine_data():
    marker=(base/'k5-build.txt').read_text('ascii').strip()
    if marker in BUILDS_19:
        check_inventory19(base,marker)
    for key in ('background_victory','background_loss','wargear_awarded'):
        f=data/'art/ui/swf/icons'/(key+'_tyranids_race.dds')
        assert f.is_file()
        if key.startswith('background_'):assert struct.unpack_from('<II',f.read_bytes(),12)==(2048,4096)
    assert (data/'art/ui/swf/icons/wargear_awarded_tyranids_race_large.dds').is_file()
    vm=fresh()
    files=[f for f in base.rglob('*') if f.suffix.lower() in ('.map','.ter','.race','.mmcamp','.scar','.lua','.teamcolour')]
    for path in files: vm.compile(path.read_bytes())
    loc=base/'Mod/Locale/Russian/K5.ucs'
    lines=loc.read_text('utf16').splitlines()
    strings={int(k):v for k,v in (s.split('\t',1) for s in lines)}
    assert len(lines)==len(strings)
    import fleet16
    fleet16.check(mods,data)
    expected=translated(mods/'Tyranids/Tyranids/Locale/Russian/Tyranids.ucs')
    import locale7
    used={n for n in expected if locale7.remap(n) in strings}
    assert {16026140,16025435}<=used
    expected={locale7.remap(n):expected[n] for n in used}
    if marker in BUILDS_18:
        import ecology18
        expected.update(ecology18.strings("Russian"))
    if marker in ('0.18.7 preview','0.18.8 preview',*BUILDS_19):
        import journey187
        expected.update(journey187.strings("Russian"))
    assert all(strings[i]==v for i,v in expected.items())
    for f in files+list((data/'art/ui/swf').glob('*.gfx')):
        for ref in re.findall(rb'\$(18145\d{3})',f.read_bytes()):
            assert int(ref) in strings,(ref,f)
    assert not any('++' in value for k,value in strings.items() if 18145200<=k<18145250)
    for cue in ('fallen','waiting','cover','fire','trench','single','dark','stop','gun','last'):
        p=data/'sound/speech/nis'/('k5_masts_'+cue+'.fda')
        assert p.read_bytes().startswith(w.header) and p.with_suffix('.rat').is_file()
    print('LUA + UCS PASS -',len(files),'compiled files,',len(expected),'gameplay and',len(strings)-len(expected),'campaign strings')
    for f in (data/'art').rglob('*.*'):
        b=f.read_bytes()
        if f.suffix in ('.whm','.whe','.rtx'):
            assert b.startswith(w.header), f
            parts=list(chunks.walk(b))
            if f.suffix=='.rtx':
                attr=next(d for k,n,v,d,_ in parts if k=='DATAATTR')
                fmt,x,y,m=struct.unpack('<4I',attr)
                px=next(d for k,n,v,d,_ in parts if k=='DATADATA')
                assert len(px)==x*y and (fmt,m)==(11,1)
        if f.suffix=='.dds':
            h,width=struct.unpack_from('<II',b,12)
            levels=struct.unpack_from('<I',b,28)[0] or 1
            assert b[:4]==b'DDS ' and b[84:88]==b'DXT5'
            assert len(b)==128+sum(max(1,((width>>j)+3)//4)*max(1,((h>>j)+3)//4)*16 for j in range(levels)),f
    for name in ('raceselection','metamap'):
        b=(data/'art/ui/swf'/(name+'.gfx')).read_bytes()
        assert len(b)==struct.unpack_from('<I',b,4)[0]
        ids=set()
        for p,k,d,start in gfx.tags(b,21):
            assert start+len(d)<=len(b)
            if k in (2,22,32,34,37,39,1001):
                assert mm.I(d) not in ids,(name,mm.I(d))
                ids.add(mm.I(d))
            if k==39:
                frames=list(gfx.tags(d,4))
                assert frames[-1][1]==0 and frames[-1][3]==len(d)
                assert sum(t==1 for i,t,r,x in frames)==mm.I(d[2:]),mm.I(d)
        if name=='raceselection':
            assert b'ButtonBrood' in b and b'K5PreviewTest' not in b
            assert b'K5Selected' not in b and b'K5Brood_local' not in b
            assert b'K5Nids\0' in b and b'k5portrait' in b and b'$18145040' in b
        else:
            assert b'k5sigil' in b and all((b'FSCommand:ButtonClicked\0'+i.encode()+b'\0') in b for i in mm.order)
    print('ASSET PASS - GFX frames, definitions, controls, DDS payloads, WHM/WHE/RTX chunk lengths')
def check_gear():
    r=lua(sp/'races/tyranids_race.race')
    assert r.RaceSelectionScreen.Model=='K5_Frontend'
    for ref,ext in [(r.CommanderScreenModel,'.whm'),(r.WargearScreenModel,'.whe'),(r.WargearScreenBackgroundImage,'.rtx'),(r.CommanderScreenBackgroundImage,'.rtx')]:
        assert (data/(ref.lower()+ext)).is_file()
    icons=data/'art/ui/swf/icons'
    assert len(r.WarGear)==10
    parts=list(chunks.walk((data/(r.WargearScreenModel.lower()+'.whe')).read_bytes()))
    whm=(data/(r.WargearScreenModel.lower()+'.whm')).read_bytes()
    anim=[n[:-1].decode() for k,n,v,d,_ in chunks.walk(whm) if k=='FOLDANIM']
    actions=next(d for k,n,v,d,_ in parts if k=='DATAACTS')
    def number():
        nonlocal offset
        offset+=4
        return mm.I(actions[offset-4:offset])
    def text():
        nonlocal offset
        value,offset=chunks.s(actions,offset)
        return value
    offset=0
    actions_seen={}
    for i in range(number()):
        key=text()
        motion=[(text(),number()) for _ in range(number())]
        conditions=[]
        for _ in range(number()):
            child=text()
            flag=number()
            conditions.append((child,text() if flag!=3 else ''))
        actions_seen[key]=(motion,conditions)
    assert offset==len(actions)
    for i,item in enumerate(seq(r.WarGear)):
        for end in ('.dds','_preview.dds'):assert (icons/(item.Research+end)).exists()
        if i not in slots:continue
        key,value,vis=slots[i]
        assert item.ClauseKey==key and item.ClauseValueOn==value and vis in anim
        assert (vis,'k5_slot_'+str(i)) in actions_seen['idle'][1]
        assert actions_seen[vis][0]==[(vis,3)]
        assert any(k=='DATACLAS' and w.string(key) in d and w.string(value) in d for k,n,v,d,_ in parts)
    if (base/'k5-build.txt').read_text('ascii').strip() in BUILDS_18:
        import evolution18
        evolution18.check(data)
    print('GEAR PASS - 10 icon pairs, 6 base and 4 brood mutations')
def check_surface():
    meshes=[w.geometry(i) for i in range(5)]
    def contains(poly,x,y):
        hits=0
        for (x1,y1),(x2,y2) in zip(poly,poly[1:]+poly[:1]):
            if (y1>y)!=(y2>y) and x<x1+(y-y1)*(x2-x1)/(y2-y1): hits+=1
        return hits%2
    import routes7
    # Match the exact, quantized GFx curves against the WHM seams.
    polygons=[[(round(x*20)/20,round(y*20)/20) for x,y in mm.footprint(j)[0]] for j in range(5)]
    def picker(pt):
        return [i for i,poly in enumerate(polygons) if contains(poly,*pt)]
    def seam(a,b):
        for i,k in zip(a,b,strict=True):
            for channel in range(3):
                assert math.dist(meshes[i[0]][channel][i[1]],meshes[k[0]][channel][k[1]])<1e-6
    cols=w.SECTORS
    for i,name in enumerate(w.RIM):
        j=w.ids.index(name)
        k=w.ids.index(w.RIM[(i+1)%4])
        seam([(j,q) for q in range(cols+1)],
             [(0,w.HIVE_ROWS*(4*cols+1)+i*cols+q) for q in range(cols+1)])
        seam([(j,row*(cols+1)+cols) for row in range(w.RIM_ROWS+1)],
             [(k,row*(cols+1)) for row in range(w.RIM_ROWS+1)])
    tests=0
    for j,(vs,ns,uv,idx) in enumerate(meshes):
        assert len(vs)==len(ns)==len(uv) and max(idx)<len(vs) and min(idx)==0
        # The stored surface is outward-facing in Relic winding order.
        for a,b,c in zip(idx[::3],idx[1::3],idx[2::3]):
            n=w.cross(w.add(vs[b],w.mul(vs[a],-1)),w.add(vs[c],w.mul(vs[a],-1)))
            assert sum(x*y for x,y in zip(n,ns[a]))>0, (j,a,b,c)
        for t in (.26,.50,.74):
            turn=w.longitude(j,t)
            r=w.boundary(turn)
            for z in ((.1,.2,.3) if j==0 else (r+.12,r+.33,r+.57)):
                pt=mm.project_raw(w.add(w.C,w.mul(w.direction(turn,z),w.R)))
                assert picker(pt)==[j],(j,t,z,pt,picker(pt))
                tests+=1
    centres={key:mm.site(j) for j,key in enumerate(w.ids)}
    for (a,b),path in routes7.roads(centres).items():
        assert path==[centres[a],centres[b]]
        # A local move crosses exactly one real frontier, never a third province.
        seen=[]
        for i in range(101):
            xy=tuple((u*(100-i)+v*i)/100 for u,v in zip(*path))
            hit=picker(xy)
            assert len(hit)==1,(a,b,xy,hit)
            if not seen or seen[-1]!=hit[0]:seen.append(hit[0])
        assert seen==[w.ids.index(a),w.ids.index(b)],(a,b,seen)
    print("SURFACE PASS - 8 WHM seams, %d interior probes, 808 road probes"%tests)
def check_scar():
    rules=data/'scar/winconditions'
    meta=lua(rules/'K5Brood_local.lua').Localization
    assert not meta.exclusive and not meta.always_on and not meta.victory_condition
    scar=(rules/'K5Brood.scar').read_text('ascii')
    if (base/'k5-build.txt').read_text('ascii').strip() in BUILDS_19:
        import qa_adapt19,qa_front19,qa_tactics19,runtime19
        runtime19.check(data)
        sys.path.insert(0,str(root.resolve().parent / 'native'))
        import party32
        screens=party32.prepare(Path(os.environ["GAME"]),data)
        assert all((data/key).read_bytes()==movie for key,movie in screens.items())
        print("CAMPAIGN MENU PASS - 2 original DXP3 movies, reversible bindings, 5 provinces")
        qa_adapt19.check(data,scar)
        qa_front19.check(scar)
        if (base/"k5-build.txt").read_text("ascii").strip() in ("0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
            import qa_operations20
            qa_operations20.check(data,scar)
            if (base/"k5-build.txt").read_text("ascii").strip() in ("0.21.0 preview","0.21.2 preview","0.21.3 preview"):
                import qa_withdrawal20
                qa_withdrawal20.check(data,scar)
        qa_tactics19.check(data,scar)
        import qa_scenes19
        qa_scenes19.check(data,scar)
        import qa_mother19
        qa_mother19.check(data,scar)
        import qa_siege19
        qa_siege19.check(data,scar)
        import qa_titanunit19
        qa_titanunit19.check(data)
        import test_budgets19
        test_budgets19.check(data)
    if (base/'k5-build.txt').read_text('ascii').strip() in ('0.17.0 preview','0.17.1 preview',*BUILDS_18):
        import qa_delta17,qa_contacts17,qa_shared17
        qa_delta17.check(scar)
        assert qa_contacts17.check(scar)==45
        assert qa_shared17.check(mods,data)==58
        import qa_hq17
        assert qa_hq17.check(mods,data)==158
        import qa_base17
        assert qa_base17.check(mods,data)==398
        if (base/'k5-build.txt').read_text('ascii').strip() in ('0.17.1 preview',*BUILDS_18):
            import qa_resin18
            qa_resin18.check(data,scar)
        if (base/'k5-build.txt').read_text('ascii').strip() in BUILDS_18:
            import qa_ecology18
            qa_ecology18.check(data,scar)
    doc=(Path(os.environ['GAME'])/'Tools/ScarDoc/function_list.htm').read_text('utf16')
    for f in set(re.findall(r'\b([A-Z]\w+_\w+)\b',scar)):
        if f=='CT_Support':
            assert "CT_Support to get current support cap" in doc
        elif f=='RT_Requisition':
            assert re.search(rb'\bRT_Requisition\b',gfx.a.read('scar/tutorial/tutorial-imperialguard.scar'))
        elif f=='SCMD_Move':
            assert re.search(rb'\bSCMD_Move\b',gfx.a.read('scar/command.scar'))
        elif f=='SCMD_Entrench':
            assert b'SCMD_Entrench' in gfx.a.read('scenarios/sp/meta_introscenes6.scar')
        elif f in ('STANCE_StandGround','STANCE_CeaseFire','OS_Complete','RS_Complete','MAT_Player','MUT_Addition',
                   'AD_Advanced','AD_Hard','CT_Attacking','SQUADSTATEID_Move',
                   'RT_Power','CT_SquadCap','SQUADSTATEID_Idle','STATEID_Idle','RS_Available'):
            assert f in doc or f.encode() in gfx.a.read('scar/tutorial/tutorial.scar'),f
        else:assert f.startswith('K5') or ('name="'+f+'"') in doc,f
    assert 'PortPlay' not in scar and 'K5PortLoadTest' not in scar
    for case in ('normal','loss','wiped','defeat','reverse','wastes','allied','orks','blocked','lost','audio'):
        vm=fresh()
        vm.execute((root/'test_brood.lua').read_bytes())
        vm.execute((root/'test_port.lua').read_bytes())
        vm.execute(scar)
        vm.globals().testPort(case)
    vm=fresh()
    vm.execute((root/'test_escort15.lua').read_bytes())
    vm.execute(scar)
    assert vm.globals().verifyEscort()==15
    print('ESCORT PASS - 15 cases for legacy honour guard, expiry and paid units')
    for annihilate in [gfx.a.read('scar/winconditions/annihilate.scar'),
                       (mods/'Tyranids/Tyranids/Data/scar/winconditions/annihilate.scar').read_bytes()]:
        vm=fresh()
        vm.execute((root/'test_masts15.lua').read_bytes())
        vm.execute(annihilate)
        vm.execute(scar)
        assert vm.globals().verifyMasts()==24
    print('MASTS PASS - 24 cases with each of 2 installed victory rules')
    for case in ('capital','defence','pool','spores','city','relays','gear','bad','idle'):
        vm=fresh()
        vm.execute((root/'test_restore.lua').read_bytes())
        vm.execute(scar)
        vm.globals().primeRestore(case)
        vm.execute(scar)
        assert vm.globals().verifyRestore(case),case
    print('RELOAD PASS - 9 scenarios, saved mission state and player/group lookup')
    print('PORT MOCK PASS - 11 scenarios, orbital marker ignored, one relief column, survivors only, AI released')
    def exercise(code,case):
        vm=fresh()
        vm.execute((root/'test_brood.lua').read_bytes())
        vm.execute(code)
        return vm.globals().exercise(case)
    for case in ('no_query','outside','solo','no_pcall','solo_cpu','three','enemy','other_race','dead',
                 'duplicate_id','collision','missing_group','drop_flag','drop_group','replacement','new_human'):
        assert exercise(scar,case)==0
    for case in ('pair','interleaved'):
        assert exercise(scar,case)==19
    for before,after,case in [('not ok or not paired','not ok','solo'),('not state.giveNext','true','pair'),('not Squad_IsAttached(sq)','true','pair'),
                              ('Player_GetID(Squad_GetPlayerOwner(sq)) == state.hostId','Squad_GetPlayerOwner(sq) == h','pair'),
                              ('not SGroup_ContainsSquad(seen,sq)','true','pair'),
                              ('Player_GetID(h) == Player_GetID(g)','h == g','duplicate_id')]:
        try:exercise(scar.replace(before,after),case)
        except LuaError:continue
        raise AssertionError('Undetected mutation '+before)
    for a,b,unit in [(34,3,'termagant'),(35,23,'gargoyle')]:
        for case in ('ok','onebased','invalid','defence','other','outside','ai','no_position','reverse','unrelated','gate','lost_gate','at_home','elsewhere','forgot','broken_index','cooperative'):
            vm=fresh()
            vm.execute((root/'test_brood.lua').read_bytes())
            vm.execute(scar)
            f,t=(a+1,b+1) if case=='onebased' else (b,a) if case=='reverse' else (11,b) if case=='unrelated' else (a,16) if case=='elsewhere' else (a,b)
            vm.globals().landing(f,t,case,'k5_tyranids_squad_'+unit if case in ('ok','onebased','gate') else None)
    print('ROUTE MOCK PASS - 34 conditions, duplicate callbacks do not repeat deployments')
    print('MOCK SCAR PASS - 18 scenarios, 2 x 19 simulated transfers, 6 deliberate regressions detected')
def check_movie():
    m=base/'Mod/Movies'
    race=lua(sp/'races/tyranids_race.race')
    import dispatches
    assert race.IntroMovie=='k5_intro'
    defence=(sp/'races/tyranids_race.race').read_text('latin1').split('AIStartingStructuresDefending =',1)[1].split('AIStartingSquadsAttacking =',1)[0]
    assert 'tyranids_spore_chimney' not in defence and 'tyranids_squad_gargoyle' in defence
    current=(base/'k5-build.txt').read_text('ascii').strip() in ('0.9 preview','0.10 preview','0.11 preview','0.12 preview','0.13 preview','0.14 preview','0.15 preview','0.15.1 preview','0.15.2 preview','0.15.3 preview','0.16.0 preview','0.17.0 preview','0.17.1 preview',*BUILDS_18)
    cues=dispatches.subtitles if current else dispatches.legacy07
    duration=151.4 if current else 98
    from inputs19 import ASSETS
    media=ASSETS/('K5-Port' if current else 'K5-Chronicle')
    assert len(race.IntroMovieText)==len(cues)==(36 if current else 25)
    end=-1
    for i,sub in enumerate(seq(race.IntroMovieText)):
        assert (sub.Start,sub.End)==cues[i][:2]
        assert sub.Text=='$'+str(18145260+i)
        assert end<sub.Start<sub.End<duration
        end=sub.End
    cfg=lua(m/(lua(sp/'races/tyranids_race.race').IntroMovie+'.lua'))
    playback=lua(m/'DOWMissions/NIS/k5_intro.lua')
    assert cfg.audio==playback.audio=='speech/nis/k5_intro'
    assert cfg.movie==playback.movie=='k5_intro.webm' and cfg.maintainAspect and not playback.maintainAspect
    track=data/'sound'/(cfg.audio+'.fda')
    assert track.read_bytes()==(media.with_suffix('.fda')).read_bytes()
    chunks_by_name={tag:d for tag,name,v,d,path in chunks.walk(track.read_bytes())}
    assert struct.unpack_from('<4I',chunks_by_name['DATAINFO'])==(2,16,2048,44100)
    encoded=chunks_by_name['DATADATA']
    assert len(encoded)-4==struct.unpack_from('<I',encoded)[0]
    assert abs((len(encoded)-4)/44100.-duration)<.03
    assert lua(track.with_suffix('.rat')).priority==99
    print('VOICE PASS - Relic stereo FDA, both movie descriptors, speech mix present')
    for f in (m/cfg.movie,media.with_suffix('.mp4')):
        probe=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',str(f),'-t','0','-f','null','-'],capture_output=True,check=True).stderr
        fmt,audio=(b'vp9',b'opus') if f.suffix=='.webm' else (b'h264',b'aac')
        video=next(line for line in probe.splitlines() if b'Video: '+fmt in line)
        assert b'1920x1080' in video and b'30 fps' in video,video
        assert b'Audio: '+audio in probe
        r=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','3','-i',str(f),'-progress','pipe:1','-f','null','-'],capture_output=True,check=True)
        frames=int(re.findall(rb'frame=(\d+)',r.stdout)[-1])
        assert frames==round(duration*30),frames
        sound=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(f),'-map','0:a:0','-ac','2','-ar','48000','-f','s16le','-'],capture_output=True,check=True)
        assert abs(len(sound.stdout)/192000.-duration)<.08
    standard=lua(m/(race.NuggetMovie+'.lua'))
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','3','-i',str(m/standard.movie),'-progress','pipe:1','-f','null','-'],capture_output=True,check=True)
    assert int(re.findall(rb'frame=(\d+)',r.stdout)[-1])==426
    print(f'MOVIE PASS - WebM and MP4, {frames} frames each with audio, 426 frames for second movie')
if __name__=='__main__':
    check_graph()
    check_engine_data()
    check_gear()
    check_surface()
    check_scar()
    import qa_fortresses16
    qa_fortresses16.check(data)
    import qa_hints16
    qa_hints16.check(data)
    import qa_escort16
    qa_escort16.check(data)
    import roles16
    roles16.check(data)
    import ai16
    ai16.check(mods,data)
    import strength16
    strength16.check(mods,data)
    check_movie()
    print('PASS / OFFLINE ONLY')
