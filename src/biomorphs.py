"""Frontend-only visibility clauses. No new combat research IDs."""
from world3d import chunk, parts, integer, string, header, pack, walk
# Clause values for the three original evolution slots match the race controller.
# The additional preview clauses occur only in this module's frontend controller.
slots={
    0:('weapon_range_upgrade_main','chaos_assault_cannon','vis_extcaparace'),
    1:('weapon_range_upgrade_hull','chaos_assault_cannon','vis_adrenal'),
    2:('k5_implant','k5_on','vis_spikestail'),
    3:('k5_warp_nodes','k5_on','vis_spikeslegs'),
    4:('k5_venom','k5_on','vis_sackst'),
    5:('weapon_range_upgrade_shoulder','chaos_assault_cannon','vis_wings')
}
def controller(base,whm):
    available={name.rstrip(b'\0').decode() for tag,name,_,_,_ in walk(whm) if tag=='FOLDANIM'}
    clauses=conditions=motions=tests=actions=b''
    for j,(key,value,motion) in slots.items():
        assert motion in available
        label='k5_slot_'+str(j)
        clauses+=chunk('DATACLAS',2,integer(2)+string(key)+integer(0)+string(value)+string('<none>'),label)
        conditions+=chunk('DATACOND',1,integer(1)+string(label),label)
        motions+=chunk('DATAMTON',4,integer(1)+string(motion)+pack('IBII',0,1,0,1)+bytes(39),motion)
        tests+=string(motion)+integer(0)+string(label)
        actions+=string(motion)+integer(1)+string(motion)+integer(3)+integer(0)
    out=header
    for tag,n,v,body,_ in parts(base,24):
        if tag=='FOLDREBP':
            buf=chunk('FOLDCLST',1,clauses)+chunk('FOLDCONL',1,conditions)
            for k,name,ver,d,_ in parts(body):
                if k=='FOLDMTRE':
                    new=b''
                    for sub,sn,sv,p,_ in parts(d):
                        if sn==b'vis_default\0':
                            old=integer(3)+string('vis_spikestail')
                            assert p.startswith(old)
                            p=integer(2)+p[len(old):]
                        new+=chunk(sub,sv,p,sn)
                    d=new+motions
                elif k=='DATAACTS':
                    assert d[:4]==integer(2) and d[-4:]==integer(0)
                    d=integer(2+len(slots))+d[4:-4]+integer(len(slots))+tests+actions
                buf+=chunk(k,ver,d,name)
            body=buf
        out+=chunk(tag,v,body,n)
    return out
