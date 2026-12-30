"""Vents, spores and exhalations on the occupied half of the capital."""
from functools import lru_cache
from terrain13 import _style
from world3d import chunk,header,integer,string

# Scale from floor to the actual bound of each WHM, not a common world Y.
sources={'magmavent':('cinder',.91),'capillarytower':('fruit',.91),
         'sporechimney':('fruit',.97),'elitehive':('fruit',.86),
         'reclamationpool':('bile',.38),'stealerhive':('bile',.56),
         'relichive':('fruit',.81),'heavyhive':('bile',.79),
         'hq':('fruit',.91),'troophive':('bile',.69),'warriorhive':('fruit',.83)}

@lru_cache(None)
def anchors():
    import terrain15,invasion9
    groups={1:[[],[],[]],-1:[[],[],[]]}
    for p in terrain15.anchors(invasion9.terrain(0)):
        s=p['side']
        x,z=p['x']*s,p['z']*s
        # The two main arteries feed different wings. The inner court and
        # the cistern remain active until the last nest dies.
        idx=2 if min(x,z)>=20 and x+z>=80 else int(z>x)
        event,m=sources[p['model']]
        groups[s][idx].append((event,p['x'],round(p['y']+p['height']*m,2),p['z']))
    return groups

def script():
    def encode(groups):
        return '{'+',\n'.join('{'+','.join('{"%s",%s,%s,%s}'%p for p in g)+'}' for g in groups)+'}'
    return '{'+',\n'.join('[%s]=%s'%(s,encode(groups)) for s,groups in anchors().items())+'}'

def definition(name):
    mist=name=='bile'
    fire=name=='cinder'
    if mist:
        life,cycle,extent,texture=3.9,6.4,1.9,'VAPOUR'
        rate=(0,.35,.2,1.8,.56,.6,.81,0,1,.35)
        col=((0,164,215,58,0),(.29,190,228,104,97),(.55,155,194,81,62),(1,133,168,113,0))
        radii=(0,.51,.51,1.57,1,2.38)
        path=((0,0,0,0),(.43,.11,.69,.36),(1,1.66,1.95,.86))
    elif fire:
        life,cycle,extent,texture=2.25,4.6,.88,'EMBER'
        rate=(0,.5,.21,2.6,.34,9,.48,1,.67,0,1,.5)
        col=((0,255,41,20,0),(.12,255,225,129,244),(.44,255,97,30,219),(1,228,50,12,0))
        radii=(0,.42,.26,.34,.85,.16,1,.08)
        path=((0,0,0,0),(.32,.23,1,.14),(.7,.44,2.28,0),(1,.96,2.45,-.43))
    else:
        # Leave the exhale peak intact and narrow its trailing plume. The
        # living hives run 10 or 12 of these loops depending on orientation.
        life,cycle,extent,texture=4.2,5.75,1.66,'POLLEN'
        rate=(0,.3,.19,.82,.3,5.2,.51,2.55,.78,.14,1,.3)
        col=((0,255,98,63,0),(.14,255,207,136,239),(.6,254,144,72,192),(1,229,72,60,0))
        radii=(0,.1,.25,.32,.74,.24,1,.12)
        path=((0,0,0,0),(.24,.02,1.1,.42),(.76,2.28,1.87,.56),(1,3.59,1.3,1.04))
    return spray_effect(life,cycle,extent,texture,rate,col,radii,path,mist,fire)


def spray_effect(life,cycle,extent,texture,rate,col,radii,path,mist=False,fire=False,loop=True):
    seq='ARRAY_TIMEFLOAT';vec='ARRAY_TIMEVECTOR3';z=(0,0,1,0)
    spray=_style('SPRAY',[
      ('Emitter_Duration','FLOAT',cycle),('Emitter_Loop','BOOL',int(loop)),('Emitter_ScaleSpeed','BOOL',0),
      ('Emitter_Direction','INT',0),('Emitter_InheritVelocity','FLOAT',0),('Emitter_Drag','FLOAT',.3),
      ('Emitter_Rate',seq,rate),('Emitter_Rate_LOD%',seq,z),('Emitter_Deviation',seq,(0,29,1,46)),
      ('Emitter_Volume',vec,((0,extent,.4,extent),(1,extent,.4,extent))),
      ('Emitter_Offset',vec,((0,0,0,0),(1,0,0,0))),
      ('Particle_Speed',seq,(0,.24,.34,1.72 if fire else .78,1,.24)),('Emitter_RotRate',seq,z),
      ('Particle_Fx','STRING','wisp'),('Particle_Dynamics','INT',0),
      ('Gravwell_Strength',seq,z),('Particle_Scale',seq,(0,.85,.45,1.19,1,.85))])
    ring=_style('RING',[
      ('Radius',seq,radii),('Offset',vec,path),('SpinX',seq,z),('SpinY',seq,z),('SpinZ',seq,(0,.29,1,.08)),
      ('Colour','ARRAY_TIMECOLOUR',col),('RadiusEpsilon','FLOAT',.06),('RateEpsilon','FLOAT',.1),
      ('SpinEpsilonX','FLOAT',0),('SpinEpsilonY','FLOAT',0),('SpinEpsilonZ','FLOAT',.2),
      ('SpinRandom','BOOL',1),('Duration','FLOAT',life),('UseMesh','BOOL',0),('UseDepthTest','BOOL',1),
      ('UseDepthSort','BOOL',1),('Loop','BOOL',0),('Billboard','BOOL',1),('SelfIlluminated','BOOL',1),
      ('Blending','INT',1 if mist else 2),('Texture','STRING','K5/'+texture+'.TGA'),
      ('Mesh','STRING','Data:art/fx/box.sgm'),('Spawn_Fx','STRING',''),('BirthSpawn_Fx','STRING',''),
      ('RandomBitmap','BOOL',0),('SortOrder','INT',1)])
    return ('fxtypes={\n {effect="root",fx='+spray+'},\n {effect="root>wisp",fx='+ring+'}\n}\n').encode('ascii')

def payload(name):
    values=integer(2)+string('fx')+string('k5\\'+name)+string('spawn_outside_camera_view')+string('1.0')
    return header+chunk('FOLDEVCT',1,chunk('DATAEVNT',3,values,'K5_'+name))

def build(data):
    for name in ('bile','fruit','cinder'):
        (data/'art/events/k5'/(name+'.events')).write_bytes(payload(name))
        (data/'art/fx/k5'/(name+'.lua')).write_bytes(definition(name))

def check(data):
    from lupa.lua51 import LuaRuntime
    vm=LuaRuntime()
    scar=(data/'scar/winconditions/K5Brood.scar').read_text('ascii')
    assert script() in scar
    vm.execute(scar[scar.index('K5PulseGroups=K5PulseGroups or {{},{},{}}'):].split('K5Hive=')[0].split('K5Hive =')[0])
    marker=data.parent.parent/'k5-build.txt'
    build=marker.read_text('ascii').strip() if marker.is_file() else ''
    for name,tex in [('bile','vapour'),('fruit','pollen'),('cinder','ember')]:
        assert (data/'art/events/k5'/(name+'.events')).read_bytes()==payload(name)
        code=(data/'art/fx/k5'/(name+'.lua')).read_bytes()
        if name=='fruit' and (build.startswith(('0.15.','0.16.','0.17.','0.18.')) or build in (
                '0.15 preview','0.19.0 preview','0.19.1 preview','0.19.2 preview','0.19.3 preview')):
            from hashlib import sha256
            assert sha256(code).hexdigest()=='8fdc0cef7fd46dddd2b2bb0781c4569abe372b59a0f21d54c4c6851b143ab854'
        else:
            assert code==definition(name)
        assert (data/'art/fx/k5'/(tex+'.tga')).is_file()
        vm.execute(code)
        assert vm.eval('#fxtypes==2 and fxtypes[2].fx.style=="STYLE_RING"')
    vm.execute("""
        print=function() end
        local ids,seq={},0
        function World_Pos(x,y,z) return {x,y,z} end
        function World_FXEventLooping(n,p)
            seq=seq+1
            ids[seq]=n
            return seq
        end
        function World_FXEventDestroy(i) if not ids[i] then seq=-99999 end ids[i]=nil end
        function active()
            local k=0
            for i,v in pairs(ids) do k=k+1 end
            return k,seq
        end
    """)
    api=vm.globals()
    for s,gs in anchors().items():
        assert sum(map(len,gs))==23 and min(map(len,gs))>0
        for ri in (0,1):
            flags=[True]*3
            for off in (None,ri,1-ri,2):
                if off!=None:flags[off]=False
                api.K5HiveFX(s,*flags)
                n,seq=api.active()
                assert n==sum(len(g)+4 for g,f in zip(gs,flags) if f) and seq>0
                api.K5HiveFX(s,*flags)
                assert api.active()==(n,seq)
    print('HIVE FX PASS - 23 living structures + 12 artery points per direction, both loss orders, no duplicate events')
