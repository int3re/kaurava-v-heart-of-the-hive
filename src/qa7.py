"""0.7 regression checks, run after qa_native with the same K5_OUTPUT."""
from qa_native import *
import locale7,routes7
import zlib,struct
BROODS_WITH_CHITIN=('0.18.1 preview','0.18.2 preview','0.18.3 preview','0.18.4 preview','0.18.5 preview','0.18.6 preview','0.18.7 preview','0.18.8 preview',*BUILDS_19)
def rewards():
    ids=seq(lua(sp/'kaurava.map').Races)
    costs={}
    for name in ids:
        path='scenarios/sp/races/'+name+'.race'
        race=lua(data/path) if (data/path).exists() else settings(gfx.a.read(path))
        costs[name]=dict(race.BonusSquadCosts)
    rows=[]
    for territory in mm.order:
        t=lua(sp/(territory.lower()+'.ter'))
        pool=seq(t.VictoryBonusSquads)
        expected=set(ids)-({'tyranids_race'} if territory=='K5_Hive' else set())
        assert len(pool)==len(expected) and {q.Race for q in pool}==expected
        for q in pool:
            assert q.Count==1
            cost=costs[q.Race][q.Blueprint]
            assert cost>0
            for suf,size in (('',256),('_large',1024)):
                path='art/ui/swf/icons/'+q.Blueprint+suf+'.dds'
                tex=(data/path).read_bytes() if (data/path).exists() else gfx.a.read(path)
                assert struct.unpack_from('<II',tex,12)==(size,size),path
            if q.Race=='tyranids_race':
                assert (data/'attrib/sbps/races/tyranids'/(q.Blueprint+'.rgd')).is_file()
            rows.append((territory,q.Race,q.Blueprint,str(cost)))
    assert len({q[2] for q in rows})==49
    return rows
def check7():
    rows=rewards()
    print('GUARD PASS - 5 territories, no home reward for Tyranids, 49 paid slots, 98 icons')
    print('Tyranids:',', '.join(z[2] for z in rows if z[1]=='tyranids_race'))
    if os.environ.get('K5_REPORT_DIR'):
        report=Path(os.environ['K5_REPORT_DIR'])/'K5-Guard.tsv'
        report.write_text('territory\trace\tsquad\tcost\n'+'\n'.join('\t'.join(z) for z in rows)+'\n','utf-8-sig')
    icons=data/'art/ui/swf/icons'
    for name,size in [('tyranids_squad_hive_tyrant_hg_dxp3',1024),('tyranids_race',128),('tyranids_race_large',512)]:
        assert struct.unpack_from('<II',(icons/('commander_icon_'+name+'.dds')).read_bytes(),12)==(size,size)
    b=(data/'art/ui/swf/metamap.gfx').read_bytes()
    defs={mm.I(r):r for _,t,r,_ in gfx.tags(b,21) if t in (32,39)}
    assert not any(token in b for token in [b'K5PreviewTest',b'img://commander_icon_tyranids_squad',b'K5TestStage'])
    for sprite,children in [(208,{141}),(141,{644}),(644,{140,640,641,642,643})]:
        placed={mm.I(r[3:]) for _,t,r,_ in gfx.tags(defs[sprite],4) if t==26 and r[0]&2}
        assert children<=placed
    centres={name:mm.site(i) for i,name in enumerate(w.ids)}
    for path,id in zip(routes7.routes(centres),['k5_ruins','k5_wastes']):
        assert path[0]==centres[id]
        assert min(x for x,y in path)>120 and max(x for x,y in path)<793
    assert sum(1 for _,t,r,_ in gfx.tags(b,21) if t==37 and r.endswith(b'$3211060\0') and mm.I(r[14:])==570)==4
    print('MAP PASS - both routes inside pulsing layer, button labels and portrait sizes')
    strings={}
    for lang in ['Russian','English']:
        doc=(base/('Mod/Locale/'+lang+'/K5.ucs')).read_text('utf16')
        strings[lang]=dict((int(i),t) for i,t in (s.split('\t',1) for s in doc.splitlines()))
    assert strings['Russian'][18426140]=='Тиран Улья' and strings['English'][18426140]=='Hive Tyrant'
    rgds=list((data/'attrib').rglob('*.rgd'))
    scenery={f for f in rgds if f.parent==data/'attrib/ebps/environment/k5'}
    import roles16
    cast={data/roles16.SBPS/(dst+'.rgd') for _,dst in roles16.roles()}
    assert len(cast)==13 and cast<=set(rgds) and not cast&scenery
    version=(base/'k5-build.txt').read_text('ascii').strip()
    difficulty=version in ('0.18.8 preview',*BUILDS_19)
    journey=difficulty or version=='0.18.7 preview'
    split=journey or version=='0.18.6 preview'
    balanced=split or version=='0.18.5 preview'
    if journey:
        import qa_journey187
        qa_journey187.check(data)
    if version in ("0.20.0 preview","0.20.4 preview","0.20.5 preview","0.21.0 preview","0.21.2 preview","0.21.3 preview"):
        import qa_opening20, qa_economy20
        qa_opening20.check(data)
        qa_economy20.check(data)
    if difficulty:
        import qa_difficulty188
        qa_difficulty188.check(data)
    if split:
        import qa_brood186
        qa_brood186.check(data)
    if balanced:
        import qa_balance185
        qa_balance185.check(data)
    # Nine adaptations. Two new creatures, their two SBPs, three weapons
    # and five neutral research flags. Existing hive RGDs stay in place.
    learned=9+5+5+2 if version in BUILDS_19 else 0
    assert len(set(rgds)-scenery-cast)==248+int(balanced)+int(split)+int(difficulty)+learned, (len(rgds),len(scenery))
    if (base/'k5-build.txt').read_text('ascii').strip() in ('0.9 preview','0.10 preview','0.11 preview','0.12 preview','0.13 preview','0.14 preview','0.15 preview','0.15.1 preview','0.15.2 preview','0.15.3 preview','0.16.0 preview','0.17.0 preview','0.17.1 preview',*BUILDS_18):
        import invasion9
        assert {f.stem for f in scenery}=={model for bio in invasion9.biomes for model in bio[-1]}|{'relichive'}
    for f in rgds:
        raw=f.read_bytes()
        assert struct.unpack_from('<II',raw,32)==(1,len(raw)-44),f.name
        assert zlib.crc32(raw[52:])==struct.unpack_from('<I',raw,44)[0],f.name
        for txt in locale7.ID.findall(raw):
            code=int(txt[::2])
            if 18425000<=code<18430000:assert all(s.get(code) for s in strings.values())
    print('LANG PASS -',len(rgds),'CRC checks, private references resolve in both languages')
    screen=lua(data/'art/ui/screens/gamescreen.screen').Screen
    bg=next(item for item in seq(screen.Widgets.Children) if item.name=='grpBackground')
    assert abs(bg.position[1]+1/6)<1e-5 and abs(bg.size[1]-4/3)<1e-5
    assert screen.Widgets.Children[2].size[2]==1
    assert 'K5Cinema' not in (base/'KauravaNative.module').read_text('latin1')
    if (base/'k5-build.txt').read_text('ascii').strip() in ('0.17.0 preview','0.17.1 preview',*BUILDS_18):
        import menu17,choice17
        menu17.check(data)
        grounded=balanced or version=='0.18.4 preview'
        choice17.check(mods,data,grounded=grounded)
        if grounded:
            import qa_strike184
            qa_strike184.check(Path(os.environ["GAME"]),mods,data)
        if version in BUILDS_19:
            assert b'k5_talon_cross' in (data/'art/ebps/races/tyranids/troops/hivetyrant.whm').read_bytes()
            import qa_titan19
            qa_titan19.check(data)
        if version in ('0.19.1 preview','0.19.2 preview','0.19.3 preview','0.19.4 preview','0.19.5 preview','0.19.6 preview','0.19.7 preview','0.20.0 preview','0.20.4 preview','0.20.5 preview','0.21.0 preview','0.21.2 preview','0.21.3 preview'):
            import qa_living191
            qa_living191.check(mods,data)
            import qa_crown191
            qa_crown191.check(data)
        if version in ('0.19.2 preview','0.19.3 preview','0.19.4 preview','0.19.5 preview','0.19.6 preview','0.19.7 preview','0.20.0 preview','0.20.4 preview','0.20.5 preview','0.21.0 preview','0.21.2 preview','0.21.3 preview'):
            import qa_pulse192, qa_roots192, qa_broods192, qa_finish192, qa_discharge192, qa_mass192
            qa_pulse192.check(data)
            qa_roots192.check(data)
            qa_broods192.check(data)
            qa_finish192.check(mods,data,Path(os.environ["GAME"]))
            qa_discharge192.check(data)
            qa_mass192.check(data)
        import gear17,carapace7
        gear17.check(data)
        carapace7.check(mods,data,chitin=version in BROODS_WITH_CHITIN)
        if version=='0.18.2 preview':
            import qa_orbit182
            qa_orbit182.check(data)
        if grounded or version=='0.18.3 preview':
            import qa_orbit183
            qa_orbit183.check(data)
        import retinue17,elite17,flag17
        flag17.check(Path(os.environ["GAME"]),mods,data,include_op=False)
        retinue17.check(data)
        elite17.check(data)
    import hud7,gearwide12,battle_gear12,loading12,icons12
    hud7.check_hits(screen,1920,1080)
    import test_health13,progression13
    test_health13.check(data)
    import test_damage15, honour15, relay12
    test_damage15.check(data)
    relay12.check(data)
    honour15.check(data)
    progression13.check(data)
    import delta13
    delta13.check(data)
    import victory14,organisms14,hive14
    victory14.check(data)
    if (base/'k5-build.txt').read_text('ascii').strip() in ('0.16.0 preview','0.17.0 preview','0.17.1 preview',*BUILDS_18):
        import fortress16, strongholds16
        fortress16.check(data)
        strongholds16.check(data)
        assert len(list((data/'scenarios/sp').glob('stronghold_*.scar')))==9
        print('FORTRESSES PASS - 9 original missions with native Tyranid start branches')
    organisms14.check(data)
    import siege_units14
    siege_units14.check(data)
    hive14.check(data)
    import siege_research15,remesh15,living15,troops15,air15,reserves15
    for extra in (siege_research15,remesh15,living15,troops15,air15,reserves15):
        extra.check(data)
    if (base/'k5-build.txt').read_text('ascii').strip() in BUILDS_18:
        # The 0.18.0 single-material topology is the input to the later
        # multi-material pass. Check each generation with its own invariants.
        import apex18
        if version in BROODS_WITH_CHITIN:
            import qa_chitin18
            previous=os.environ.get('K5_APEX_REF')
            ref=Path(previous) if previous else None
            if ref is not None:apex18.check(ref)
            qa_chitin18.check(ref,data,gear=ref is not None)
        else:
            apex18.check(data)
    battle_gear12.check(data)
    if version in ('0.19.4 preview','0.19.5 preview','0.19.6 preview','0.19.7 preview','0.20.0 preview','0.20.4 preview','0.20.5 preview','0.21.0 preview','0.21.2 preview','0.21.3 preview'):
        import commander194
        commander194.check(data)
    if version in ('0.19.5 preview','0.19.6 preview','0.19.7 preview','0.20.0 preview','0.20.4 preview','0.20.5 preview','0.21.0 preview','0.21.2 preview','0.21.3 preview'):
        import energy195, fortressvox195, briefing195
        energy195.check(data)
        fortressvox195.check(data)
        briefing195.check(Path(os.environ['GAME']),data)
    if version in ('0.19.6 preview','0.19.7 preview','0.20.0 preview','0.20.4 preview','0.20.5 preview','0.21.0 preview','0.21.2 preview','0.21.3 preview'):
        import epilogue196
        epilogue196.check(data)
        epilogue196.check_reel(base/'Mod/Movies/k5_standard.webm')
    if version in ('0.19.7 preview','0.20.0 preview','0.20.4 preview','0.20.5 preview','0.21.0 preview','0.21.2 preview','0.21.3 preview'):
        import reel197
        reel197.check(base/'Mod/Movies',epilogue196.CUTS)
    loading12.check(data)
    if (base/'k5-build.txt').read_text('ascii').strip() in ('0.15.2 preview','0.15.3 preview','0.16.0 preview','0.17.0 preview','0.17.1 preview',*BUILDS_18):
        import garrison15
        garrison15.check(data)
        icons12.check(data, garrison=True)
    else:
        icons12.check(data)
    assert [(t,b,p) for t,r,b,p in rows if r=='tyranids_race']==[
        (t,'k5_tyranids_squad_'+s,str(p)) for t,s,p in
        zip(('K5_Pool','K5_Spores','K5_Ruins','K5_Wastes'),('warrior','termagant','genestealer','ravener'),(475,225,275,350) if balanced else (275,125,225,325))]
    print('HUD PASS - full viewport, 16:9 panel anchors. No test menu in product.')
if __name__=='__main__':check7()
