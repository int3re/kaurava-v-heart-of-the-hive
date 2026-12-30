"""Second Tyrant finisher. Build on a local K5 rig after strike184.

The right talon lifts the victim. The other blade passes through the
torso just before the outward throw. A weighted WHE motion on the high
scything talons chooses between this and the original tail hook. Other
weapons can only call the tail hook. Both take the same simulation time.
"""
import math
import struct
import numpy as np

import pose15
import remesh15 as whm
import strike184 as tail
from battle_gear12 import _actions
from world3d import chunk, parts, header, integer, string, pack, walk

CLIP = "k5_talon_cross"
SHARED = "k5_claw_finishes"
GRIP, TOSS = "k5_talon_grip", "k5_talon_release"
GRAB, CUT, RELEASE = 26, 72, 106
RIGHT = ("sthrbone02", "sthrbone01", "sthrbone00", "sthrbone03")
LEFT = ("sthlbone00", "sthlbone01", "sthlbone02", "sthlbone03")

# World tracks in game metres. The victim begins upright on its actual
# infantry marker, 3.5 m from the Tyrant. Never move a unit in the RGD.
LIFT = ((0,2.38,2.16,1.35), (7,2.9,2.54,1.07), (13,3.54,3.60,.79),
        (16,3.62,3.50,1.19), (19,2.88,2.72,2.3), (22,1.55,1.86,3.13),
        (24,.57,1.415,3.405), (26,0,1.335,3.5), (28,-.19,1.48,3.48),
        (31,-.17,1.65,3.41), (38,.12,2.05,3.11),
        (51,.4,3.28,2.58), (56,.33,3.43,2.47), (63,.07,3.14,2.47),
        (69,-.075,2.69,2.515), (72,-.05,2.54,2.56), (76,.25,2.12,2.7),
        (83,.72,2.09,2.78), (94,.06,1.65,2.45), (98,-.19,1.84,2.54),
        (103,1.05,2.62,2.92), (106,2.05,3.28,2.72), (111,3.28,3.7,1.81),
        (119,3.42,3.5,.71), (129,2.93,2.38,.67), (145,2.35,2.14,1.43))
# The second blade runs past the near side of the loaded claw. Keep it
# against the torso for three samples, then let its momentum carry it low.
CROSS = ((0,-2.88,1.84,.93), (20,-2.36,2.04,1.36), (34,-2.73,1.76,.91),
         (48,-3.22,2.54,1.12), (58,-3.37,3.77,.98), (62,-3.28,4.2,1.35),
         (65,-2.58,3.94,1.9), (68,-1.05,3.2,2.26), (70,-.37,2.81,2.418),
         (72,-.125,2.623,2.441), (74,.06,2.34,2.416), (78,.62,1.36,2.01),
         (81,.55,1.21,1.91), (86,-.57,1.23,1.92),
         (98,-1.47,1.64,2.06), (110,-2.65,2.38,1.), (126,-2.95,2.19,.7),
         (145,-2.88,1.84,.93))
# Start the chest turn before the cut and counter-rotate the neck. The
# snout follows the lifted body, then follows through after the throw.
TORSO = ((0,0,0), (14,-6,16), (29,13,-21), (33,14,-20), (55,-12,-6),
         (63,-8,-14), (76,8,15), (84,5,8), (98,13,-16), (112,-10,19),
         (120,-8,14), (133,5,3), (150,0,0))
HEAD = ((0,0,0), (14,9,-18), (27,7,26), (38,-5,24), (55,-11,12),
        (65,-9,10), (73,-12,-16), (78,-4,-15), (87,0,5), (97,-2,15),
        (107,-18,27), (113,-14,34), (128,-4,-6), (150,0,0))
ROLL = ((26,0,0,0), (34,6,5,-4), (47,-21,13,9), (57,-33,1,14),
        (66,-17,-18,6), (72,5,-12,0), (78,31,17,5), (90,49,9,16),
        (99,56,-23,23), (106,34,11,10), (116,6,31,0))


def _conjugate(q):
    return q * [-1., -1., -1., 1.]


def _mix(a, b, weight):
    if a @ b < 0:
        b = -b
    return tail._unit(a * (1-weight) + b * weight)


def _sweep(arc, f):
    """Round the blade path before solving the limb, never its bone lengths."""
    distance = abs(f-CUT)
    if arc is LIFT:
        # Pin the grab, the release and the two samples defining the WHE
        # launch tangent. A symmetric filter introduces no event delay.
        distance = min(distance,abs(f-GRAB),max(0,abs(f-RELEASE)-1))
    center = tail._curve(arc,f)
    if not distance:
        return center
    smooth = (tail._curve(arc,f-2) + 4*tail._curve(arc,f-1) + 6*center
              + 4*tail._curve(arc,f+1) + tail._curve(arc,f+2))/16.
    return center + tail._ease(distance/4.)*(smooth-center)


def _elbow(begin, end, length_a, length_b, pole):
    """Analytic two-link joint, with a controlled bend plane."""
    direction = end - begin
    d = np.linalg.norm(direction)
    if not abs(length_a-length_b) < d < length_a+length_b:
        raise ValueError(f"Tyrant joint out of reach at {d:.3f}")
    u = direction / d
    along = (d*d + length_a**2 - length_b**2) / (2*d)
    side = tail._unit(pole - (u @ pole)*u)
    return begin + u*along + side*math.sqrt(length_a**2 - along**2)


def _arm(positions, target, side):
    # Treat a flexed arm and its blade as two links first, then recover the
    # elbow. The end of the blade sits a little past the victim's marker.
    start = positions[0]
    dx = np.linalg.norm(target - start)
    a,b,c = np.linalg.norm(np.diff(positions,axis=0),axis=1)
    reach = max(1.37, abs(dx-c)+.04)
    if reach >= a+b:
        raise ValueError(f"Unreachable talon target {target}, span {dx:.3f}")
    wrist = _elbow(start,target,reach,c,np.array([side*.77,1.0,.07]))
    elbow = _elbow(start,wrist,a,b,np.array([side*.61,-1.,.51]))
    return np.array([start,elbow,wrist,target])


def _pose(model, tracks, time):
    keys, parent = {}, {}
    for bone in model.bones:
        name = bone.name.lower()
        tr, rot = tracks[name]
        position = pose15._sample(tr,time,bone.position)
        q = tail._unit(pose15._sample(rot,time,bone.rotation,True))
        keys[name] = position, q
        parent[name] = model.bones[bone.parent].name.lower() if bone.parent >= 0 else ""
    return keys, parent


def _tip(model, part, chain):
    # A stock helper bone projects past one side of the actual blade. Place
    # that free leaf at the blade instead. This does not deform any vertex.
    i = next(i for i,b in enumerate(model.bones) if b.name.lower()==chain[-1])
    if any(b.parent==i for b in model.bones) or any(
        m.parent==i or (m.palette and (m.indices==i).any()) for m in model.meshes
    ):
        raise ValueError("The grip requires a free leaf joint")
    mesh = next(m for m in model.meshes if m.name==part)
    index = int(np.argmin(mesh.positions[:,1]))
    wrist = model.bones[i].parent
    if mesh.indices[index,0]!=wrist or mesh.weights[index,0]<.99999:
        raise ValueError("The blade point must follow the wrist")
    bind = pose15.world_matrices(model.bones)[wrist]
    # Leave about 5 cm of the actual blade beyond its contact point.
    return .98 * bind[:3,:3].T @ (mesh.positions[index] - bind[:3,3])


def _frame(model, tracks, tips, f):
    # The body uses the rig's own planted melee stance. Only the upper
    # body, free marker bones and the two talons receive authored keys.
    local,parent = _pose(model,tracks,f/(tail.COUNT-1))
    weight = tail._ease(f/14)*tail._ease((145-f)/20)
    if f >= 135:
        rest,_ = _pose(model,tracks,0.)
        fade = tail._ease((f-135)/20)
        for key,(p,q) in local.items():
            end,rot = rest[key]
            local[key] = (1-fade)*p+fade*end, _mix(q,rot,fade)
    origin = np.array([0.,0.,0.])
    identity = np.array([0.,0.,0.,1.])
    world = {"": (origin,identity)}

    def transform(name):
        if name not in world:
            p,q = local[name]
            start,old = transform(parent[name])
            world[name] = start + np.asarray(pose15._matrix(old)) @ p, tail._product(old,q)
        return world[name]

    def swing(name, rotation):
        p,q = local[name]
        space = np.asarray(pose15._matrix(transform(parent[name])[1]))
        local[name] = p,tail._turn(q,space.T @ np.radians(rotation))

    pitch,yaw = tail._curve(TORSO,f)
    swing("bodybone01", [pitch,yaw,.2*yaw])
    pitch,yaw = tail._curve(HEAD,f)
    swing("headbone05", [pitch,yaw,-.35*yaw])
    # Open a corridor between the lower arms for the right claw's lift.
    for name in ("dvllbone03","stllbone03","vcbeltbone07","bsbeltbone11"):
        swing(name, [0.,-13.*weight,0.])
    for name in ("dvlrbone03","stlrbone01","vcgunbone02","bsgunbone02"):
        swing(name, [0.,13.*weight,0.])

    for sign,chain,arc in ((1,RIGHT,LIFT),(-1,LEFT,CROSS)):
        leaf = chain[-1]
        old,rot = local[leaf]
        local[leaf] = (1-weight)*old + weight*tips[leaf],rot
        initial = [transform(k) for k in chain]
        target = _sweep(arc,f)
        shape = _arm(np.stack([v for v,_ in initial])*tail.SCALE,target,sign)
        for i,k in enumerate(chain[:-1]):
            # Keep each segment's authored roll while the plane of its
            # swing follows the IK target. Use shortest-arc rotations.
            v = tail._unit(initial[i+1][0]-initial[i][0])
            aim = tail._unit(shape[i+1]-shape[i])
            align = tail._unit(np.r_[np.cross(v,aim),1.+v@aim])
            goal = tail._product(align,initial[i][1])
            _,old = transform(parent[k])
            xyz,q = local[k]
            local[k] = xyz,_mix(q,tail._product(_conjugate(old),goal),weight)
            del world[k]
        del world[leaf]
        if sign>0:
            # Rotate only the helper bone. Its origin stays at the tip.
            roll,tilt,twist = np.radians(tail._curve(ROLL,f))
            desired = identity
            for delta in ([0.,twist,0.],[tilt,0.,0.],[0.,0.,-roll]):
                desired = tail._turn(desired,np.asarray(delta))
            xyz,q = local[leaf]
            rel = tail._product(_conjugate(transform(parent[leaf])[1]),desired)
            # The free leaf can finish rotating after the wind-up. Its
            # orientation must be exact for the entire attached interval.
            settle = tail._ease(f/21)*tail._ease((151-f)/23)
            local[leaf] = xyz,_mix(q,rel,settle)
        position = transform(leaf)[0]*tail.SCALE
        if weight==1. and np.linalg.norm(position-target) > .00001:
            raise ValueError("IK residual on "+leaf)
    return local


def _markers():
    # Match the upright victim's torso marker at the initial pin.
    target = np.array([[-1.,0.,0.],[0.,0.,1.],[0.,1.,0.]])
    grip = tail._marker(GRIP, RIGHT[-1], np.zeros(3), target)
    v = tail._unit(tail._curve(LIFT,RELEASE+1)-tail._curve(LIFT,RELEASE-1))
    z = tail._unit(np.cross(v,[0.,1.,0.]))
    toss = np.column_stack((v,np.cross(z,v),z))
    return grip + tail._marker(TOSS,"",tail._curve(LIFT,RELEASE)/tail.SCALE,toss)


def _clip(model):
    tracks = pose15._tracks(model,"melee_idle")[0]
    tips = {chain[-1]:_tip(model,part,chain) for part,chain in (("sthl",LEFT),("sthr",RIGHT))}
    frames = [_frame(model,tracks,tips,f) for f in range(tail.COUNT)]
    data = bytearray(pack("IfI",tail.COUNT,tail.DURATION,len(model.bones)))
    for b in model.bones:
        name = b.name.lower()
        data += string(b.name)
        data += tail._keys([frame[name][0] for frame in frames])
        data += tail._keys([frame[name][1] for frame in frames],True)
        data += bytes([1])
    data += tail._visible_tracks(dict(pose15._clips(model))["melee_idle"])
    box = pack("6f",-12,-4,-12,12,13,12)
    return chunk("FOLDANIM",3,chunk("DATADATA",2,data,CLIP)+chunk("DATAANBV",1,box,CLIP),CLIP)


def model_patch(raw):
    model = whm.read(raw)
    clips = pose15.animations(model)
    if len(model.bones)!=140 or CLIP in clips or tail.CLIP not in clips:
        raise ValueError("Expected the tail-hook Tyrant before the talon pass")
    addition = _clip(model)
    result = bytearray(header)
    for tag,n,ver,payload,_ in parts(raw,len(header)):
        if tag=="FOLDRSGM":
            sub = bytearray()
            for k,name,v,b,_ in parts(payload):
                if k=="DATAMARK":
                    count, = struct.unpack_from("<I",b)
                    b = integer(count+2)+b[4:]+_markers()
                sub += chunk(k,v,b,name)
            payload = sub + addition
        result += chunk(tag,ver,payload,n)
    return bytes(result)


def controller_patch(raw):
    # Use the same hardpoint condition as the existing scything talons.
    # Stock Necron Lord uses a shared weighted motion with distinct clips.
    fields = list(walk(raw))
    conditions = {name.rstrip(b"\0"):b for k,name,_,b,_ in fields if k=="DATACOND"}
    if conditions.get(b"wep_sth") != integer(1)+string("weapon_sth") or CLIP.encode() in raw:
        raise ValueError("Expected unmodified high scything talon selector")
    event = tail._event("k5_pin",attach_to_target_marker="sync_kill_4_marker",attach_our_marker=GRIP)
    event += tail._event("k5_cast",detach_from_target="yes",detach_marker_transform=TOSS,detach_velocity="5")
    cues = ((18,"breath"),(GRAB-1,"sound_knife_attack"),(GRAB,"k5_pin"),(GRAB,"spark_sthr3"),
            (53,"breath"),(CUT-1,"sound_knife_attack"),(CUT,"spark_sthl3"),
            (RELEASE,"k5_cast"),(114,"breath"))
    attack = integer(1)+string(CLIP)+pack("IBI",0,1,len(cues))
    attack += b"".join(string(k)+pack("f",f*tail.DURATION/(tail.COUNT-1)) for f,k in cues)
    attack += pack("I9f3B",2,0,0,0,0,.12,0,.12,0,.06,0,0,0)
    shared = integer(0)+integer(2)+string("synckill_4")+pack("f",1.)+string(CLIP)+pack("f",1.)
    shared += pack("BII",1,0,1)+bytes(39)
    motions = chunk("DATAMTON",4,attack,CLIP)+chunk("DATAMTON",4,shared,SHARED)

    def rewrite(b,start=0):
        out = bytearray(b[:start])
        for k,n,v,r,_ in parts(b,start):
            if k=="FOLDREBP":
                r = rewrite(r)
            elif k=="FOLDEVCT":
                r += event
            elif k=="FOLDMTRE":
                r += motions
            elif k=="DATAACTS":
                original = string("synckill_4_motion")+integer(1)+string("synckill_4")+integer(3)+integer(0)
                replacement = (string("synckill_4_motion")+integer(2)+string(SHARED)+integer(0)+
                               string("wep_sth")+string("synckill_4")+integer(2)+integer(0))
                if _actions(r)["synckill_4_motion"]!=([("synckill_4",3,"")],[]) or r.count(original)!=1:
                    raise ValueError("Unexpected SyncKill_4 action")
                r = r.replace(original,replacement)
            out += chunk(k,v,r,n)
        return bytes(out)
    return rewrite(raw,len(header))
