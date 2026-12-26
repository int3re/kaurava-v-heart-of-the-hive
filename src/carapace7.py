"""Campaign-only material bindings. The original skirmish blueprints keep team colours."""
from world3d import header,chunk,parts,string
from pathlib import Path
import zlib,struct
def build(mods,data):
    model='art/ebps/races/tyranids/troops'
    share='art/ebps/races/tyranids/texture_share'
    art=mods/'Tyranids_Art/Tyranids_Art/Data'
    nid=mods/'Tyranids/Tyranids/Data'
    old='hivetyrant'
    new='k5titan_fe'
    assert len(old)==len(new)
    for extra in ('','weapon'):
        orig=share+'/'+old+extra
        name=share+'/'+new+extra
        src=(art/(orig+'.rsh')).read_bytes()
        ref=orig+'_default_1'
        assert (art/(ref+'.rtx')).is_file()
        _,_,_,shader,_=next(parts(src,24))
        _,_,tv,tex,_=next(parts((art/(ref+'.rtx')).read_bytes(),24))
        output=chunk('FOLDTXTR',tv,tex,name)
        ref=name
        for label,n,ver,b,_ in parts(shader):
            if label!='FOLDSHDR':continue
            children=b''
            for k,sub,v,g,_ in parts(b):
                if k=='DATACHAN' and int.from_bytes(g[12:16],'little'):
                    length=int.from_bytes(g[12:16],'little')
                    assert g[16:16+length].decode('ascii').lower()==orig
                    g=g[:12]+string(ref)+g[16+length:]
                children+=chunk(k,v,g,sub)
            output+=chunk(label,ver,children,name)
        target=data/(name+'.rsh')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(header+chunk('FOLDSHRF',1,output,name))
    def rename(raw):
        before=(share+'/'+old).encode('ascii')
        assert raw.count(before)>10
        return raw.replace(before,(share+'/'+new).encode('ascii'))
    path=data/model
    path.mkdir(parents=True,exist_ok=True)
    (path/(new+'.whm')).write_bytes(rename((art/model/(old+'.whm')).read_bytes()))
    for suffix in ('.whe','.lua'):
        (path/(new+suffix)).write_bytes((art/model/(old+suffix)).read_bytes())
    for name in ['k5_wargear','k5_frontend']:
        f=data/('art/ui/3d_models/'+name+'.whm')
        f.write_bytes(rename(f.read_bytes()))
    rgd=data/'attrib/ebps/races/tyranids/troops/tyranids_hive_tyrant_hg_dxp3.rgd'
    identifier=b'races/tyranids/troops/hivetyrant'
    b=rgd.read_bytes()
    assert b.count(identifier)==1
    b=b.replace(identifier,b'races/tyranids/troops/k5titan_fe')
    rgd.write_bytes(b[:44]+struct.pack('<I',zlib.crc32(b[52:]))+b[48:])
    frontend=(nid/'frontendmodels.lua').read_text('latin1')
    (data/'frontendmodels.lua').write_text(frontend.replace('Art/EBPs/Races/Tyranids/Troops/Frontend','Art/UI/3D_Models/K5_Frontend'),'latin1')
