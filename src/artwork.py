"""Locally generated icons and a camera-equipped variant of the installed Tyranid model."""
from world3d import pack,integer,chunk,parts,header,string,pi,sin,cos,sqrt
from pathlib import Path
import os,struct
from biomorphs import controller
def cam(name,y,dist,yaw):
    return string(name)+pack('13f',dist*sin(yaw),y,dist*cos(yaw),0,cos(yaw/2),0,-sin(yaw/2),.723,.1,80,0,y,0)
def cameras(path,mods):
    src=mods/'Tyranids_Art/Tyranids_Art/Data/art/ui/3d_models'
    template=(src/'tyranids_frontend.whm').read_bytes()
    cams=integer(4)+cam('raceselectioncamera',1.62,6.91,.32)+cam('commander_cam',1.25,8.85,.4)+cam('wargear_cam',1.25,8.85,.43)+cam('wargear_unit_center',1.25,8.85,.43)
    buf=header
    for label,desc,version,body,_ in parts(template,24):
        if label=='FOLDRSGM':
            out=b'';added=False
            for k,n,v,d,_ in parts(body):
                if k=='DATACAMS':continue
                if k=='FOLDANIM' and not added:
                    added=True
                    out+=chunk('DATACAMS',1,cams)
                out+=chunk(k,v,d,n)
            assert added
            body=out
        buf+=chunk(label,version,body,desc)
    (path/'k5_frontend.whm').write_bytes(buf)
    (path/'k5_frontend.whe').write_bytes((src/'tyranids_frontend.whe').read_bytes())

    (path/'k5_wargear.whm').write_bytes(buf)
    (path/'k5_wargear.whe').write_bytes(controller((src/'tyranids_frontend.whe').read_bytes(),buf))

cache=Path(os.environ.get("K5_TEXTURES",Path(__file__).resolve().parents[1]/'local/kaurava/film-engine/v7/textures'))
def relic_texture_data(dds, w, h):
    """DDS scanlines are top-down. Relic RTX uses bottom-up UV for the FE backdrop.
    Transfer BC3 colour and alpha indices losslessly. Preserve both endpoint pairs."""
    assert w%4==h%4==0
    payload=dds[128:]
    pitch=4*w
    result=bytearray(len(payload))
    for row in range(h//4):
        out=row*pitch
        start=len(payload)-out-pitch
        for x in range(0,pitch,16):
            raw=payload[start+x:start+x+16]
            alpha=int.from_bytes(raw[2:8],'little')
            code=((alpha&4095)<<36)|(((alpha>>12)&4095)<<24)|(((alpha>>24)&4095)<<12)|(alpha>>36)
            result[out+x:out+x+16]=raw[:2]+code.to_bytes(6,'little')+raw[8:12]+raw[15:11:-1]
    return bytes(result)
def rtx(data, filename, texture):
    b=(cache/(texture+'.dds')).read_bytes()
    h,w=struct.unpack_from('<II',b,12)
    assert b[84:88]==b'DXT5' and len(b)==128+w*h
    payload=relic_texture_data(b,w,h) if texture=='sky' else b[128:]
    buf=chunk('DATAHEAD',1,pack('II',7,1))+chunk('FOLDIMAG',1,chunk('DATAATTR',2,pack('4I',11,w,h,1))+chunk('DATADATA',2,payload))
    dest=data/(filename+'.rtx')
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(header+chunk('FOLDTXTR',1,buf,filename))
def build(data,mods,gear):
    cameras(data/'art/ui/3d_models',mods)
    out=data/'art/ui/swf/icons'
    out.mkdir(parents=True,exist_ok=True)
    def copy(texture,name,folder=out):
        folder.mkdir(parents=True,exist_ok=True)
        b=(cache/(texture+'.dds')).read_bytes()
        assert b[:4]==b'DDS ' and b[84:88]==b'DXT5'
        (folder/(name+'.dds')).write_bytes(b)
    for name in ['race_icon_tyranids_race','race_icon_small_tyranids_race_large','race_icon_tyranids_race_defeated']:
        copy('plaque',name)
    # The DE reward screen requests race keys irrespective of legacy ImageVictory.
    # Scaleform places the incoming texture at native dimensions on its fixed
    # 4096 x 2048 stage. Import both existing source paintings at that DDS size.
    import subprocess,tempfile
    tool='texconv.exe'
    with tempfile.TemporaryDirectory(prefix='k5-rewards-') as tmp:
        subprocess.run([str(tool),'-nologo','-w','4096','-h','2048','-f','BC3_UNORM',
                        '-m','0','-o',tmp,str(cache/'triumph.png'),str(cache/'fall.png')],check=True)
        for texture,kind in [('triumph','victory'),('fall','loss')]:
            b=(Path(tmp)/(texture+'.dds')).read_bytes()
            assert b[84:88]==b'DXT5' and struct.unpack_from('<II',b,12)==(2048,4096)
            (out/('background_'+kind+'_tyranids_race.dds')).write_bytes(b)
    copy('gear0','wargear_awarded_tyranids_race')
    copy('gear_preview0','wargear_awarded_tyranids_race_large')
    copy('plaque_small','race_icon_small_tyranids_race')
    copy('plaque_end','end_race_icon_tyranids_race')
    copy('portrait_full','commander_icon_tyranids_squad_hive_tyrant_hg_dxp3')
    copy('portrait_full','commander_icon_tyranids_squad_hive_tyrant')
    copy('portrait_tile','commander_icon_tyranids_race')
    copy('portrait','commander_icon_tyranids_race_large')
    copy('plaque_small','race_icon_tyranids_race_defeated')
    for squad in ('termagant','hormagaunt','genestealer','warrior','ravener','lictor','zoanthropes','carnifex','gargoyle','hive_tyrant_hg_dxp3'):
        for size in ('','_large'):
            file='squad_'+squad+size
            copy(file,'tyranids_'+file)
    copy('portrait','k5portrait',out.parent)
    copy('sigil','k5sigil',out.parent)
    for j,area in enumerate(('hive','pool','spores','ruins','wastes')):
        copy('area'+str(j),'territory_icon_k5_'+area)
    for j,(key,_) in enumerate(gear):
        name='tyranids_'+key+'_research'
        copy('gear'+str(j),name)
        copy('gear_preview'+str(j),name+'_preview')
    for img,name in [('triumph','k5victory'),('fall','k5defeat')]:
        copy(img,name,data/'art/ui/victoryscreens')
    rtx(data,'art/ui/raceimages/race_k5','sky')
    rtx(data,'art/ui/wargear/k5_brood','brood')
    rtx(data,'art/ui/3d_models/texture_share/k5_veins','planet')
    palette=Path('art/team_colours/tyranids_race/Moloch.teamcolour')
    scheme=(mods/'Tyranids/Tyranids/Data'/palette).read_text('latin1')
    for prev,new in ((27,40),(33,36),(157,126),(182,172),(215,204),(235,225)):
        scheme=scheme.replace('= '+str(prev)+',','= '+str(new)+',')
    scheme=scheme.replace('b = 39,','b = 90,').replace('= 39,','= 84,')
    (data/palette).parent.mkdir(exist_ok=True,parents=True)
    (data/palette).write_text(scheme,'latin1')
