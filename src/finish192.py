"""Moloch sync kills, built against the player's own Tyranid rigs.

The Carnifex originally linked SyncKill_4 to idle. The two eligible
blueprints have the same attack range but different visual scales.
Warrior and Genestealer retain their original WHE, flag bits and timing.
"""
from pathlib import Path
import math
import struct
import numpy as np
import battle_gear12 as gear
import pose15
import remesh15 as whm
import strike184 as tail
from world3d import chunk, parts, header, string, integer, pack

SCALES = {"carnifex": .80, "carnifex_skiller": .65}
TROOPS = tail.TROOPS
ATTR = Path("attrib/ebps/races/tyranids/troops")
CLIP = "k5_gore_lift"
GRIP = "k5_nasal_hook"
RELEASE = "k5_brow_cast"
COUNT, SECONDS = 172, 5.73
GRAB, TOSS = 37, 105
STEALER = ("sync_kill_1", "rendingclaws_sync_kill_2", "scythingtalons_sync_kill_2",
           "rendingclaws_sync_kill_3", "scythingtalons_sync_kill_3")
WARRIOR = tuple("synckill_4_"+key+"_1" for key in ("rc","st","vc","ds","dv"))
STEMS = (*SCALES, "genestealer", "warrior")


def _unit(a):
    return a / np.linalg.norm(a,axis=-1,keepdims=True)


def _mul(a,b):
    v = a[...,3:]*b[...,:3] + b[...,3:]*a[...,:3] + np.cross(a[...,:3],b[...,:3])
    w = a[...,3:]*b[...,3:] - np.sum(a[...,:3]*b[...,:3],axis=-1,keepdims=True)
    return _unit(np.concatenate([v,w],axis=-1))


def _inv(q):
    return q*[-1.,-1.,-1.,1.]


def _turn(v):
    r = np.linalg.norm(v,axis=-1,keepdims=True)
    return np.concatenate([v*(.5*np.sinc(r/(2*np.pi))),np.cos(.5*r)],axis=-1)


def _rotate(q,v):
    t = 2*np.cross(q[...,:3],v)
    return v + q[...,3:]*t + np.cross(q[...,:3],t)


def _curve(keys,n=COUNT):
    return np.asarray([tail._curve(keys,t) for t in range(n)])


def _bend(old,parent,rotation):
    """Apply a world rotation to one local orientation."""
    return _mul(_inv(parent),_mul(rotation,_mul(parent,old)))


def _walk_legs(rest, rotations, move, lift, start):
    """Three-link ankle IK. Lock each hoof during stance and level it in flight."""
    chain = range(start,start+4)
    points = rest[list(chain),:3,3] + move[:,None,:]
    goal = rest[start+3,:3,3]+lift
    identity = np.tile([0.,0.,0.,1.],(len(move),1))
    correction = [identity.copy() for _ in chain]
    for _ in range(28):
        error = goal-points[:,-1]
        if np.max(abs(error))<2e-6:
            break
        r = points[:, -1:, :] - points[:, :3, :]
        metric = np.eye(3)*((r*r).sum((1,2))+.04)[:,None,None]-r.transpose(0,2,1)@r
        step = np.linalg.solve(metric,error[...,None])
        d = np.cross(r,step.transpose(0,2,1))
        d *= np.minimum(.84,.24/np.maximum(np.linalg.norm(d,axis=2).max(1),1.e-7))[:,None,None]
        for j in range(3):
            delta = _turn(d[:,j])
            root = points[:,j:j+1]
            points[:,j+1:] = root+_rotate(delta[:,None,:],points[:,j+1:]-root)
            for k in range(j,3):
                correction[k] = _mul(delta,correction[k])
    if np.max(abs(goal-points[:,-1]))>2e-4:
        raise ValueError("Carnifex stride exceeds its leg reach")
    # Compensate in the ankle so its sole stays parallel to the terrain.
    parent = rotations[0]
    for j,k in enumerate(chain):
        initial = rotations[k].copy()
        rotations[k] = _bend(initial, parent, _mul(_inv(correction[j-1]),correction[j]))
        parent = _mul(parent,initial)


def _charge(model,scale):
    bones = model.bones
    if len(bones)!=113 or bones[16].name!="carnifexneckhead" or bones[12].name!="carnifexspine1":
        raise ValueError("Unsupported Carnifex skeleton")
    rest = pose15.world_matrices(bones)
    xyz = np.tile(np.asarray([b.position for b in bones])[:,None],(1,COUNT,1))
    q = np.tile(_unit(np.asarray([b.rotation for b in bones]))[:,None],(1,COUNT,1))
    # Leading point on the chitinous snout, slightly inside the target torso.
    # Rotate through the hips to gather the target at 4 m. Solve the stride
    # independently for each scale to avoid a visible jump at attachment.
    pivot = rest[12,:3,3]
    tooth = np.array([-.183,3.200,3.096])
    hook = tooth + [.08,.055,-.02]
    x,y,z = hook-pivot
    pitch = math.atan2(y,z)-math.asin((1.34/scale-pivot[1])/math.hypot(y,z))
    forward = z*math.cos(pitch)+y*math.sin(pitch)
    yaw = math.asin(-pivot[0]/math.hypot(x,forward))-math.atan2(x,forward)
    distance = 4/scale-pivot[2]-forward*math.cos(yaw)+x*math.sin(yaw)
    # Shoulder coil, two beats of opposing lateral shake and a rising cast.
    motion = _curve(((0,0,0,0), (12,-6,-5,2), (25,3,7,-4),
                    (GRAB,math.degrees(pitch),math.degrees(yaw),0),
                    (40,math.degrees(pitch)-6,3,0), (57,-23,14,9),
                    (65,-18,8,7), (76,-10,-15,-12), (85,-18,6,9),
                    (94,-4,-13,-10), (99,-7,-13,-8),
                    (TOSS,-25,15,3), (111,-32,36,13), (121,-17,27,9),
                    (132,6,6,-6), (148,-8,-7,4), (160,3,2,-2), (171,0,0,0)))
    # Roll goes first so the grab frame is independent of follow-through.
    a,b,c = np.radians(motion).T
    turn = _mul(_turn(b[:,None]*[0,1,0]),
                _mul(_turn(a[:,None]*[1,0,0]),_turn(c[:,None]*[0,0,1])))
    q[12] = _bend(q[12],q[0],turn)
    move = _curve(((0,0,0,0),(8,.24,-.11,-.16),(18,.19,.04,.22),
                   (27,-.11,.02,.57),(GRAB,0,0,1),(57,.12,.17,.94),
                   (80,-.11,-.04,.95),(96,-.14,-.18,.92),
                   (110,.13,.16,1.),(122,.14,0,.91),(134,-.16,0,.57),
                   (147,.16,.03,.25),(161,.09,-.09,.02),(171,0,0,0)))
    move[:,2] *= distance
    xyz[0] += move
    for start,foot,f,g,r,s in ((1,111,6,27,136,157),(107,112,23,42,119,140)):
        stride = _curve(((0,0,0),(f,0,0),((f+g)/2,.5,.36),(g,1,0),
                         (r,1,0),((r+s)/2,.5,.27),(s,0,0),(171,0,0)))
        lift = np.c_[np.zeros(COUNT),stride[:,1],stride[:,0]*distance]
        xyz[foot] += lift
        _walk_legs(rest,q,move,lift,start)
    # Counterbalance with the tail. Independent paired arms open before
    # the charge, recoil at the catch and fold in on the return step.
    swing = _curve(((0,0,0,0),(10,-7,6,8),(27,14,18,23),(37,6,25,30),
                    (49,-4,12,8),(62,-12,6,29),(74,9,10,14),(86,-9,4,22),
                    (98,13,16,6),(108,-16,10,25),(128,8,12,9),(145,-5,5,18),(171,0,0,0)))
    for i in range(5,12):
        phase = np.maximum(0,np.arange(COUNT)-(i-5)*2)
        waves = swing[phase,0]*np.minimum(1.,(171-np.arange(COUNT))/12)
        q[i] = _bend(q[i],_chain(q,bones,bones[i].parent),
                     _turn(np.radians(waves[:,None])*[.16,-.45,0]))
    # Keep the low points of the rear blades, claws and barrels above
    # their rest height even during the weight transfer on the back step.
    clearance = _curve(((0,0),(10,4),(40,4),(120,0),(144,6),(163,6),(171,0)))[:,0]
    for idx,side in ((23,-1),(28,1),(33,-1),(38,1),(43,-1),(47,1),
                     (66,-1),(70,1),(89,-1),(94,1),(99,-1),(103,1)):
        lift = swing[:,1]+side*swing[:,0]*.15
        if idx in (33,38):
            lift += np.abs(motion[:,2])*.9+clearance
        if idx in (89,94):
            lift += clearance
        sweep = np.c_[-lift*.93,side*lift*.74,side*lift*.54]
        q[idx] = _bend(q[idx],_chain(q,bones,14),_turn(np.radians(sweep)))
    # Keep both hands of each ranged loadout together through the dip.
    for idx in (51,60,74,83):
        q[idx] = _bend(q[idx],_chain(q,bones,14),
                       _turn(np.radians(-1.28*swing[:,1,None]-clearance[:,None])*[1,0,0]))
    q[17] = _bend(q[17],_chain(q,bones,16),_turn(np.radians(swing[:,2,None])*[1,0,0]))
    # The grip lives on the head, not on the tongue or the weapon layer.
    head = _chain(q,bones,16)
    orientation = np.array([pose15._matrix(t) for t in head])
    point = pivot+move+_rotate(turn,hook-pivot)
    if np.linalg.norm(point[GRAB]*scale-[0,1.34,4])>.0001:
        raise ValueError("Invalid Carnifex contact")
    target = np.array([[-1.,0.,0.],[0.,0.,1.],[0.,1.,0.]])
    offset = rest[16,:3,:3].T@(hook-rest[16,:3,3])
    grip = tail._marker(GRIP,bones[16].name,offset,orientation[GRAB].T@target)
    velocity = _unit(point[TOSS+1]-point[TOSS-1])
    normal = _unit(np.cross(velocity,[0.,1.,0.]))
    axes = np.column_stack((velocity,np.cross(normal,velocity),normal))
    release = tail._marker(RELEASE,"",point[TOSS],axes)
    idle = dict(pose15._clips(model))["idle_all_1"]
    keys = {b.name:(xyz[i],q[i]) for i,b in enumerate(bones)}
    return _encode(idle,keys,COUNT,SECONDS),grip+release


def _chain(q,bones,i):
    out = q[i]
    while bones[i].parent>=0:
        i = bones[i].parent
        out = _mul(q[i],out)
    return out


def _encode(raw,changes,count,duration):
    """Preserve unaffected tracks byte-for-byte, including disabled channels."""
    size, = struct.unpack_from("<I",raw,8)
    out = bytearray(pack("IfI",count,duration,size))
    offset = 12
    modified = 0
    for _ in range(size):
        start = offset
        n, = struct.unpack_from("<I",raw,offset)
        name = raw[offset+4:offset+4+n].decode("ascii").lower()
        offset += 4+n
        for stride in (16,20):
            keys, = struct.unpack_from("<I",raw,offset)
            offset += 4+keys*stride
        if name in changes:
            xyz,q = changes[name]
            if len(xyz)!=count or len(q)!=count:
                raise ValueError("Inconsistent motion keys")
            out += string(name)+tail._keys(xyz)+tail._keys(q,True)+raw[offset:offset+1]
            modified += 1
        else:
            out += raw[start:offset+1]
        offset += 1
    if modified!=len(changes):
        raise ValueError("Missing animated joints")
    return bytes(out)+raw[offset:]


# Protected key ranges bracket WHE impact, blood, attachment and release events.
# Degrees in the other keys describe the new preparatory and follow-through arcs.
_COILS = {
    "1": ((0,0),(19,-7),(36,13),(47,26),(54,0),(60,0),(71,-19),(86,8),
          (99,-7),(113,-26),(124,0),(136,0),(146,19),(158,-6),(170,0)),
    "2": ((0,0),(16,-8),(32,13),(47,26),(56,0),(63,0),(72,-18),
          (92,9),(107,-24),(116,0),(124,0),(134,16),(146,-5),(155,0)),
    "3": ((0,0),(12,-7),(28,12),(37,5),(49,-28),(59,0),(65,0),(72,16),(80,0))
}
_STRIKES = {
    "rc": ((0,0),(6,12),(9,0),(14,0),(28,-16),(39,25),(47,0),(75,0),
           (82,-18),(88,0),(94,0),(107,22),(117,0),(122,0),(130,-12),(140,0)),
    "st": ((0,0),(5,12),(8,0),(17,0),(22,-13),(26,0),(31,0),(35,8),(37,0),
           (48,0),(55,-21),(60,0),(66,0),(70,13),(75,0),(80,0),(86,-12),
           (91,0),(106,0),(110,12),(115,0),(120,0),(129,-12),(140,0)),
    "vc": ((0,0),(18,13),(29,-7),(43,24),(53,0),(60,0),(73,-17),(85,-7),
           (101,21),(112,0),(119,0),(128,-13),(140,0)),
    "ds": ((0,0),(11,18),(19,0),(24,0),(29,-10),(33,0),(38,0),(51,21),
           (65,-16),(81,23),(91,0),(99,0),(107,-16),(114,0),(120,0),(129,11),(140,0)),
    "dv": ((0,0),(9,14),(15,0),(23,0),(38,-17),(47,22),(55,0),(88,0),
           (96,-20),(104,0),(110,0),(122,19),(132,-6),(140,0))
}


def _accent(model,name,raw):
    """Accent the original choreography around the authored impact frames."""
    bones = model.bones
    count,seconds = struct.unpack_from("<If",raw)
    tracks = pose15._tracks(model,name)[0]
    times = np.linspace(0,1,count)
    xyz,q,changes = {},{},{}
    def load(i):
        if i<0 or i in xyz:
            return
        bone = bones[i]
        t,r = tracks[bone.name]
        xyz[i] = np.asarray([pose15._sample(t,f,bone.position) for f in times])
        q[i] = _unit(np.asarray([pose15._sample(r,f,bone.rotation,True) for f in times]))
        load(bone.parent)

    def origin(i):
        j = bones[i].parent
        return xyz[i] if j<0 else origin(j)+_rotate(_chain(q,bones,j),xyz[i])

    def rotate(i,rotation):
        load(i)
        changes[bones[i].name] = xyz[i],_bend(q[i],_chain(q,bones,bones[i].parent),rotation)

    if name in STEALER:
        if bones[54].name!="spine2" or bones[58].name!="neck_bone":
            raise ValueError("Unsupported Genestealer rig")
        # A coiled reverse cut with opposite lead sides for talons and claws.
        keys = _COILS[name[-1]]
        if name=="rendingclaws_sync_kill_3":
            keys += ((91,-9),(110,0))
        side = -1 if name.startswith("scything") else 1
        angle = np.radians(_curve(keys,count))*side
        twist = _turn(angle*[0,1,0])
        rotate(54,twist)
        rotate(58,_turn(angle*[-.25,-.57,.14]))
        # This exporter left three arm chains, two talons and twelve finger
        # chains as independent roots. Move each with the chest in world space.
        pivot = origin(54)
        for i in (24,28,32,36,37,40,43,84,88,92,96,100,104,108,112,116,120):
            if bones[i].parent!=-1:
                raise ValueError("Unexpected Genestealer arm parent")
            load(i)
            changes[bones[i].name] = pivot+_rotate(twist,xyz[i]-pivot),_mul(twist,q[i])
    else:
        if bones[5].name!="warrior_neck" or bones[106].name!="warrior_tail 01":
            raise ValueError("Unsupported Warrior rig")
        weapon = name.split("_")[2]
        angle = np.radians(_curve(_STRIKES[weapon],count))
        # Head recoil and active tracking. The right arm stays on the victim.
        rotate(5,_turn(angle*[-.68,.54,.24]))
        rotate(8,_turn(np.abs(angle)*[.64,0,0]))
        if weapon in ("rc","st","dv"):
            rotate(14,_turn(angle*[-.75,-.91,-.35]))
        # A delayed lateral whip propagates through the six tail links.
        # Keep the tail's height and all active attachment transforms intact.
        for i in range(106,112):
            delay = 2*(i-106)
            u = np.maximum(0,np.arange(count)-delay)
            wave = angle[u]*np.minimum(1.,(count-1-np.arange(count))/12)[:,None]
            rotate(i,_turn(wave*[0,-.31,0]))
    return _encode(raw,changes,count,seconds)


def patch(name,blob):
    """Apply after mesh work. The exact same function can verify staged WHMs."""
    stem = Path(name).stem.lower()
    if stem not in STEMS:
        return blob
    model = whm.read(blob)
    affected = set()
    additional = b""
    targets = STEALER if stem=="genestealer" else WARRIOR if stem=="warrior" else ()
    if stem in SCALES:
        if CLIP in pose15.animations(model):
            raise ValueError("Carnifex motion already present")
        clip,markers = _charge(model,SCALES[stem])
        content = chunk("DATADATA",2,clip,CLIP)
        content += chunk("DATAANBV",1,pack("6f",-12,-4,-12,12,13,14),CLIP)
        additional = chunk("FOLDANIM",3,content,CLIP)
    result = bytearray(header)
    for tag,n,ver,payload,_ in parts(blob,len(header)):
        if tag=="FOLDRSGM":
            sub = bytearray()
            for k,title,v,b,_ in parts(payload):
                key = title.rstrip(b"\0").decode("latin1")
                if k=="DATAMARK" and stem in SCALES:
                    count, = struct.unpack_from("<I",b)
                    b = integer(count+2)+b[4:]+markers
                    affected.add(CLIP)
                elif k=="FOLDANIM" and key in targets:
                    edited = bytearray()
                    for kind,label,version,record,_ in parts(b):
                        if kind=="DATADATA" and version==2:
                            record = _accent(model,key,record)
                            affected.add(key)
                        edited += chunk(kind,version,record,label)
                    b = edited
                sub += chunk(k,v,b,title)
            payload = sub + additional
        result += chunk(tag,ver,payload,n)
    if affected!=set(targets or (CLIP,)):
        raise ValueError("Missing Tyranid execution tracks")
    return bytes(result)


def _controller(raw):
    events = tail._event("k5_brow_attach",attach_to_target_marker="sync_kill_4_marker",attach_our_marker=GRIP)
    events += tail._event("k5_brow_detach",detach_from_target="yes",
                          detach_marker_transform=RELEASE,detach_velocity="5")
    cues = ((8,"sound_vocal_combat"),(27,"sound_footfall_squiggoth"),
            (GRAB-1,"sound_hit_st"),(GRAB,"k5_brow_attach"),
            (42,"sound_footfall_squiggoth"),(TOSS-1,"sound_hit_st_2"),
            (TOSS,"k5_brow_detach"),(140,"sound_footfall_squiggoth"),
            (157,"sound_footfall_squiggoth"))
    motion = integer(1)+string(CLIP)+pack("IBI",0,1,len(cues))
    motion += b"".join(string(k)+pack("f",f*SECONDS/(COUNT-1)) for f,k in cues)
    motion += pack("I9f3B",2,0,0,0,0,.12,0,.12,0,.06,0,0,0)
    def rewrite(b,start=0):
        out = bytearray(b[:start])
        for k,n,v,r,_ in parts(b,start):
            if k=="FOLDREBP":
                r = rewrite(r)
            elif k=="FOLDEVCT":
                r += events
            elif k=="FOLDMTRE":
                r += chunk("DATAMTON",4,motion,CLIP)
            elif k=="DATAACTS":
                actions = gear._actions(r)
                old = string("synckill_4")+integer(0)+integer(1)+string("idle")+integer(3)
                if actions["synckill_4"]!=([],[("idle",3,"")]) or r.count(old)!=1:
                    raise ValueError("Expected unmodified Carnifex SyncKill_4")
                # Reuse the six weapon conditions but only their visibility
                # layers. Playing 'idle' here hides the entire finishing motion.
                layers = actions["idle"][1]
                new = string("synckill_4")+integer(1)+string(CLIP)+integer(3)+integer(len(layers))
                for action,flag,condition in layers:
                    layer = action.replace("idle_","vis_")
                    if actions[layer]!=([(layer,3,"")],[]) or not condition:
                        raise ValueError("Invalid Carnifex loadout layer")
                    new += string(layer)+integer(flag)+string(condition)
                r = r.replace(old,new)
            out += chunk(k,v,r,n)
        return bytes(out)
    return rewrite(raw,len(header))


def _weight(body,old=0.,new=1.):
    """Change only the pre-existing slot, leaving the global chance alone."""
    def edit(blob,path):
        table = gear._table(blob)
        key = path[0]
        if len(path)==1:
            if (table[key]!=(0,pack("f",old)) or gear._string(table[0xbbf2098b])!="SyncKill_4"
                    or table[0x2a69d664]!=(0,pack("f",SECONDS)) or table[0xb0916e2f]!=(0,pack("f",4.))):
                raise ValueError("Unexpected Carnifex SyncKill_4 settings")
            table[key] = (0,pack("f",new))
        else:
            kind,value = table[key]
            if kind!=100:
                raise ValueError("Unexpected sync kill attribute table")
            table[key] = (kind,edit(value,path[1:]))
        return gear._pack(table)
    return edit(body,(0x1d225ef8,0xda2a5f41,0xfd68096d,0x0186f17d))


def build(mods,data):
    for stem in STEMS:
        path = data/TROOPS/(stem+".whm")
        path.write_bytes(patch(stem,path.read_bytes()))
        if stem in SCALES:
            whe = (mods/tail.ART/TROOPS/(stem+".whe")).read_bytes()
            path.with_suffix(".whe").write_bytes(_controller(whe))
            rgd = data/ATTR/("tyranids_"+stem+".rgd")
            original = rgd.read_bytes()
            body = gear._read(original)
            changed = _weight(body)
            if _weight(changed,1.,0.)!=body:
                raise ValueError("Unexpected gameplay change")
            gear._write(rgd,original,changed)
    print("Moloch - Carnifex charge and toss on two rigs, five Genestealer and five Warrior sync motions")
