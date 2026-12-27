"""Kaurava V · Tail hook for the Tyrant's empty SyncKill_4.

Build from each local rig. One swing, lift, impact and release timed to
the existing 5.2 second simulation window. No squad or RGD changes.
"""
from pathlib import Path
import math
import struct
import numpy as np
from world3d import chunk, parts, header, string, integer, pack, walk
import remesh15
import pose15
from battle_gear12 import _actions

TROOPS = Path("art/ebps/races/tyranids/troops")
ART = Path("Tyranids_Art/Tyranids_Art/Data")
CLIP = "k5_tail_hook"
DURATION, COUNT, SCALE = 5.2, 156, .7
GRAB, SLAM, RELEASE = 26, 66, 108
# Held in the tail spike. Same attachment for whip, scythe and ranged loadouts.
TIP = "legbone10"
GRIP = "k5_tail_grip"
TOSS = "k5_tail_release"
IMPACT = "k5_tail_ground"
CHAIN = ("legbone02", "legbone03", "legbone04", "legbone05", "legbone06",
         "legbone07", "legbone08", "legbone09")
# Frame and phase of the base turn. Keep the weight on the planted feet
# while the articulated tail does the lifting. No second half-turn at exit.
TURN = ((0,0), (7,.254), (11,.406), (14,.46), (17,.494), (20,.52),
        (23,.556), (26,.593), (31,.607), (50,.622), (66,.642), (82,.654),
        (102,.672), (108,.699), (114,.741), (124,.86), (140,.969), (155,1))
# Desired contact point in game metres. Legs stay planted during the hold.
ARC = ((15,.17,2.9,-4.47), (17,2.33,2.84,-3.12), (19,3.54,2.31,-.86),
       (21,3.62,1.92,1.11), (23,2.52,1.57,2.59), (26,0,1.25,3.52),
       (31,-.34,1.66,3.15), (38,-.74,2.08,2.80), (48,.24,3.72,2.18), (54,.72,3.97,1.98),
       (58,.95,3.62,2.18), (63,.49,1.74,2.63), (66,.30,.33,2.75),
       (69,.31,.54,2.76), (75,.38,.50,2.64), (85,.95,1.48,2.46),
       (93,1.84,2.53,1.95), (99,1.96,2.08,2.08), (103,1.26,1.55,2.65),
       (108,-.49,2.32,2.91), (111,-.97,2.86,2.73), (117,1.67,2.26,2.34))
TORSO = ((0,0), (18,3), (26,8), (49,-10), (57,-7), (66,10), (76,7),
         (97,-5), (104,5), (110,-10), (122,3), (134,-5), (155,0))


def _curve(keys, f):
    """Cubic Hermite interpolation with zero velocity at local extrema."""
    keys = np.asarray(keys, dtype=float)
    t, y = keys[:,0], keys[:,1:]
    if f <= t[0]:
        return y[0]
    if f >= t[-1]:
        return y[-1]
    j = np.searchsorted(t, f, side="right")-1
    d = np.diff(y, axis=0)/np.diff(t)[:,None]
    v = np.zeros_like(y)
    same = d[1:]*d[:-1] > 0
    v[1:-1] = np.divide(2*d[1:]*d[:-1], d[1:]+d[:-1],
                        out=np.zeros_like(d[1:]), where=same)
    dt = t[j+1]-t[j]
    u = (f-t[j])/dt
    return ((1-u)**2*((1+2*u)*y[j]+u*dt*v[j])+
            u*u*((3-2*u)*y[j+1]+(u-1)*dt*v[j+1]))


def _ease(x):
    x = max(0.,min(1.,x))
    return x*x*(3-2*x)


def _unit(a):
    return a/np.linalg.norm(a)


def _turn(q, radians):
    """Rotate a joint by a rotation vector expressed in its parent frame."""
    a = np.linalg.norm(radians)
    if a < 1e-10:
        return q
    v = radians*(math.sin(.5*a)/a)
    w = math.cos(.5*a)
    return _unit(np.r_[w*q[:3]+q[3]*v+np.cross(v,q[:3]), w*q[3]-v@q[:3]])


def _world(parent, xyz, q):
    out = np.eye(4)
    out[:3,:3] = pose15._matrix(q)
    out[:3,3] = xyz
    return parent @ out


def _frame(model, swing, idle, f):
    # Blend back to the exact melee pose, including weapon bones, for exit.
    phase = _curve(TURN,f)[0]
    settle = 1-_ease(f/5)*_ease((COUNT-1-f)/13)
    local, world = {}, {"": np.eye(4)}
    parent = {}
    for bone in model.bones:
        key = bone.name.lower()
        parent[key] = model.bones[bone.parent].name.lower() if bone.parent >= 0 else ""
        poskeys, rotkeys = swing[key]
        p = pose15._sample(poskeys, phase, bone.position)
        q = _unit(pose15._sample(rotkeys, phase, bone.rotation, True))
        if settle:
            ip, iq = idle[key]
            p = (1-settle)*p + settle*pose15._sample(ip,0,bone.position)
            rest = _unit(pose15._sample(iq,0,bone.rotation,True))
            q = _unit((1-settle)*q + settle*(rest if rest@q >= 0 else -rest))
        local[key] = p,q

    def transform(key):
        if key not in world:
            world[key] = _world(transform(parent[key]), *local[key])
        return world[key]

    def rotate(key, delta):
        old = transform(parent[key])
        p,q = local[key]
        local[key] = p,_turn(q,old[:3,:3].T @ delta)
        world[key] = _world(old,*local[key])

    # The body counterbalances the throw independently of the tail chain.
    bend = math.radians(_curve(TORSO,f)[0])
    rotate("bodybone01", np.array((bend,0.,0.)))
    rotate("headbone05", np.array((bend*.46,0.,0.)))
    strength = _ease((f-15)/6)*_ease((120-f)/10)
    if strength:
        tip = transform(TIP)[:3,3]
        target = (1-strength)*tip + strength*_curve(ARC,f)/SCALE
        # Damped least-squares IK. Solve for world angular changes, then
        # express them in each bone's parent frame. Never stretch a bone.
        for _ in range(12):
            tip = world[TIP][:3,3]
            error = target-tip
            if np.linalg.norm(error) < 1e-5:
                break
            axes = np.vstack([tip-world[k][:3,3] for k in CHAIN])
            metric = (np.sum(axes*axes)+.12)*np.eye(3)-axes.T@axes
            delta = np.cross(axes,np.linalg.solve(metric,error))
            delta *= min(.84,.24/max(1e-7,np.linalg.norm(delta,axis=1).max()))
            for k,change in zip(CHAIN,delta):
                rotate(k, change)
            world[TIP] = _world(world[parent[TIP]], *local[TIP])
    return local, transform(TIP)


# Clockwise roll, back tilt and yaw in degrees. The last tail joint is
# unskinned. Twist only the grip there, so the victim lands on its back
# instead of sinking feet-first into the ground while the spike stays put.
TWIST = ((26,0,0,0), (32,13,-8,3), (44,23,11,-18), (52,12,41,-10),
         (58,3,69,6), (66,-7,100,0), (70,-6,94,0), (75,-7,98,0),
         (85,6,67,9), (93,13,35,12), (104,-28,-18,6), (108,-48,6,-13),
         (114,-65,13,-19))


def _product(a,b):
    return _unit(np.r_[a[3]*b[:3]+b[3]*a[:3]+np.cross(a[:3],b[:3]),
                       a[3]*b[3]-a[:3]@b[:3]])


def _tip_twist(model, frames):
    tip = next(i for i,b in enumerate(model.bones) if b.name.lower()==TIP)
    if any(b.parent==tip for b in model.bones) or any(
        m.parent==tip or (m.palette and (m.indices==tip).any()) for m in model.meshes
    ):
        raise ValueError("The grip requires a free leaf joint")
    chain = []
    i = model.bones[tip].parent
    while i >= 0:
        chain.append(model.bones[i].name.lower())
        i = model.bones[i].parent

    def parent(f):
        q = np.array([0.,0.,0.,1.])
        for key in reversed(chain):
            q = _product(q, frames[f][key][1])
        return q

    contact = _product(parent(GRAB),frames[GRAB][TIP][1])
    for f in range(GRAB+1, 125):
        roll,tilt,yaw = np.radians(_curve(TWIST,f))
        desired = contact
        for change in ([0.,yaw,0.],[tilt,0.,0.],[0.,0.,-roll]):
            desired = _turn(desired,np.asarray(change))
        local = _product(parent(f)*[-1,-1,-1,1],desired)
        point, old = frames[f][TIP]
        amount = _ease((125-f)/(125-RELEASE))
        if old@local < 0:
            local = -local
        frames[f][TIP] = point,_unit(old*(1-amount)+amount*local)


def _visible_tracks(raw):
    # Preserve the campaign-only armour and weapon visibility records as
    # stored on this particular model. No screen or camera tracks here.
    count, = struct.unpack_from("<I",raw,8)
    i = 12
    for _ in range(count):
        for size in (1,16,20):
            n, = struct.unpack_from("<I",raw,i)
            i += 4+size*n
        i += 1
    assert raw[i:] and raw.endswith(bytes(4))
    return raw[i:]


def _keys(rows, rotation=False):
    a = np.array(rows,dtype="f8")
    if rotation:
        # Keep successive quaternion signs continuous for the game reader.
        for i in range(1,len(a)):
            if a[i]@a[i-1]<0:
                a[i] *= -1
    assert np.isfinite(a).all()
    if np.max(np.abs(a-a[0])) < 1e-7:
        a = a[:1]
    result = np.column_stack((np.linspace(0,1,len(a)),a))
    return integer(len(a))+result.astype("<f4").tobytes()


def _marker(name,parent,position,rotation):
    # On disk each basis vector occupies one row followed by the origin.
    tf = np.vstack((rotation.T,position))
    return string(name)+string(parent)+tf.astype("<f4").tobytes()


def _markers(tip):
    # Match the upright torso marker of a facing infantry model at capture.
    contact = tip[GRAB][:3,:3]
    target = np.array([[-1.,0.,0.],[0.,0.,1.],[0.,1.,0.]])
    hold = _marker(GRIP, TIP, np.zeros(3), contact.T @ target)
    # Detach at the actual release point along the tangent of the swing.
    v = _unit(tip[RELEASE+1][:3,3] - tip[RELEASE-1][:3,3])
    z = _unit(np.cross(v, np.array([0.,1.,0.])))
    axes = np.column_stack((v,np.cross(z,v),z))
    throw = _marker(TOSS, "", tip[RELEASE][:3,3], axes)
    foot = tip[SLAM][:3,3].copy()
    foot[1] = 0
    return hold + throw + _marker(IMPACT, "", foot, np.eye(3))


def _build_clip(model):
    a = pose15._tracks(model, "melee_3")[0]
    b = pose15._tracks(model, "melee_idle")[0]
    frames, tip = zip(*(_frame(model,a,b,i) for i in range(COUNT)))
    _tip_twist(model, frames)
    data = bytearray(pack("IfI",COUNT,DURATION,len(model.bones)))
    for bone in model.bones:
        k = bone.name.lower()
        data += string(bone.name)
        data += _keys([f[k][0] for f in frames])
        data += _keys([f[k][1] for f in frames], True)
        data += bytes([1])
    raw = next(raw for key,raw in pose15._clips(model) if key=="melee_3")
    data += _visible_tracks(raw)
    # A conservative bound, validated against every sampled pose.
    box = pack("6f",-12,-4,-12,12,13,12)
    return chunk("FOLDANIM",3,chunk("DATADATA",2,data,CLIP)+chunk("DATAANBV",1,box,CLIP),CLIP),_markers(tip)


def model_patch(raw):
    model = remesh15.read(raw)
    if len(model.bones)!=140 or CLIP in pose15.animations(model) or string(GRIP) in raw:
        raise ValueError("Unexpected or already patched Tyrant")
    clip, markers = _build_clip(model)
    result = bytearray(header)
    for tag,n,ver,payload,_ in parts(raw,24):
        if tag=="FOLDRSGM":
            sub = bytearray()
            for k,name,v,b,_ in parts(payload):
                if k=="DATAMARK":
                    count, = struct.unpack_from("<I",b)
                    b = integer(count+3)+b[4:]+markers
                sub += chunk(k,v,b,name)
            payload = sub + clip
        result += chunk(tag,ver,payload,n)
    assert result.count(string(GRIP))==1 and CLIP.encode() in result
    return bytes(result)


def _event(name, **values):
    body = integer(len(values))+b"".join(string(k)+string(v) for k,v in values.items())
    return chunk("DATAEVNT",3,body,name)


def _motion():
    cues = ((GRAB-1,"sound_knife_attack"),(GRAB,"k5_hook"),(GRAB,"tail_spark_up"),
            (43,"breath"),(SLAM,"k5_slam"),(RELEASE-1,"sound_knife_attack"),
            (RELEASE,"k5_release"),(132,"breath"))
    raw = integer(1)+string(CLIP)+pack("IBI",0,1,len(cues))
    raw += b"".join(string(name)+pack("f",f*DURATION/(COUNT-1)) for f,name in cues)
    # Type 2 holds the last pose until the sync action has ended.
    return raw+pack("I9f3B",2,0,0,0,0,.12,0,.12,0,.06,0,0,0)


def controller_patch(raw):
    fields = list(walk(raw))
    acts = _actions(next(b for k,_,_,b,_ in fields if k=="DATAACTS"))
    assert acts["synckill_4_motion"]==([("synckill_4",3,"")],[])
    old = next(b for k,n,v,b,_ in fields if k=="DATAMTON" and n.rstrip(b"\0")==b"synckill_4")
    if len(old)!=56 or old[:8]!=bytes(8):
        raise ValueError("Expected the original empty SyncKill_4")
    slam = next(b for k,n,v,b,_ in fields if k=="DATAEVNT" and n.rstrip(b"\0")==b"ground_smash")
    assert string("marker_ground_front") in slam
    extra = _event("k5_hook",attach_to_target_marker="sync_kill_4_marker",attach_our_marker=GRIP)
    extra += chunk("DATAEVNT",3,slam.replace(string("marker_ground_front"),string(IMPACT)),"k5_slam")
    extra += _event("k5_release",detach_from_target="yes",detach_marker_transform=TOSS,detach_velocity="5")

    def rewrite(b,start=0):
        out = bytearray(b[:start])
        for k,n,v,p,_ in parts(b,start):
            if k in ("FOLDREBP","FOLDMTRE"):
                p = rewrite(p)
            elif k=="FOLDEVCT":
                p += extra
            elif k=="DATAMTON" and n.rstrip(b"\0")==b"synckill_4":
                assert v==4 and p==old
                p = _motion()
            out += chunk(k,v,p,n)
        return bytes(out)
    result = rewrite(raw,24)
    assert result.count(string(CLIP))==1
    return result


def build(mods,data):
    if data.resolve().is_relative_to((mods/ART).resolve()):
        raise ValueError("Never edit the dependency")
    for stem,source in (("k5titan_fe",data),("hivetyrant",mods/ART)):
        model = TROOPS/(stem+".whm")
        controller = model.with_suffix(".whe")
        patched = model_patch((source/model).read_bytes())
        whe = controller_patch((source/controller).read_bytes())
        (data/model).write_bytes(patched)
        (data/controller).write_bytes(whe)
