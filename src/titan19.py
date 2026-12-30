"""Moloch siege organism. Build a new skinned mesh around local Biovore slots.

Units are metres, +Y up, +Z forward. Keep WHM sibling order and WHE action
vocabulary so existing infantry selection, pathing and weapon orders work.
No source WHMs, game textures or reference photographs are distributed here.
"""
from pathlib import Path
import math
import struct
from math import sin, cos, pi
import numpy as np

import remesh15 as whm
from world3d import chunk, parts, header, string, integer, pack, walk, IDENT
from chunks import s as read_string

MODEL = Path("art/ebps/races/tyranids/troops/k5hierophant")
MATERIAL = "art/ebps/races/tyranids/texture_share/k5_marrow1"
SHELL, VEIN, EDGE, TEETH, MUSCLE, ACID, DARK, ORANGE = range(8)
# attachment, elbow, ground, bend axis, lift cycle. Opposite diagonal
# limbs move together, with support overlap at the ends of each step.
LIMBS = {}
GUN = {}
for side, hind, front, gun in ((-1,6,14,17),(1,10,25,28)):
    for i, back in ((front,False), (hind,True)):
        anchor = (side*1.03,6.54,-1.47) if back else (side*1.12,6.43,1.12)
        elbow = (side*3.47,8.35,-3.15) if back else (side*4.25,9.12,2.52)
        foot = (side*4.1,.02,-4.55) if back else (side*5.25,.02,4.35)
        LIMBS[i] = (np.array(anchor),np.array(elbow),np.array(foot),0 if (side==1)==back else .5)
    GUN[gun] = (side, np.array((side*.98, 6.28, 1.35)), np.array((side*2.39,4.86,6.7)))


def _unit(a):
    return a / np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1.e-10)


def atlas(n=512):
    """UV bands for overlapping plates, striated ligaments and exposed bone."""
    y,x=(np.indices((n,n),dtype="f8")+.5)/n
    v=8*y%1
    wave=np.sin
    f=wave(143*v+1.5*wave(4*x+26*v))+wave(216*v+2*wave(10*x))+wave(343*v+45*x)
    grain=wave(164*x+18*v)*wave(145*v+13*x)
    growth=wave(63*x+wave(v*24))+wave(78*x-8*v)
    cap=np.clip((x-.65+.012*f)/.31,0,1)
    lip=np.exp(-np.square((x-.912+.011*f)*30))
    keel=np.exp(-np.square((v-.5)*16))
    streak=f*.028+grain*.027+growth*.014
    g=np.clip(x*.49+.45+streak+keel*.12+cap*.24+lip*.32,.15,1.52)
    # Dark integument, wine-red cuticle, blooded claws, ivory, exposed muscle,
    # green sensory organs, recessed vents and orange points of light.
    start=np.array([[19,13,22],[86,8,17],[53,3,14],[97,43,32],[85,14,24],[16,88,8],[6,4,11],[162,18,3]])
    end=np.array([[61,42,60],[182,32,31],[222,64,28],[244,212,159],[179,72,61],[179,255,36],[23,9,20],[255,201,57]])
    region=np.minimum((8*y).astype(int),7)
    h=np.clip(x+.04*f,0,1)[...,None]
    rgb=(start[region]*(1-h)+end[region]*h)*g[...,None]
    seam=(.45+.53*wave(116*v+3.1*wave(25*v+11*x)+.67*wave(201*v))+grain*.22)
    dark=np.exp(-np.square(6.6*seam))*(.44+.56*x)
    ridge=wave(78*x+5*wave(10*v)+f*.34)
    chitin=wave(20*v+5*x)+wave(62*v-5*x)+wave(85*v+wave(24*x))
    striae=(.55*f+.27*grain+.62*chitin)*(.2+.8*x)
    gold=(cap*24+16*lip+9*striae+4*ridge+6*growth-27*dark)
    rgb+=np.where(region==SHELL,gold,0)[...,None]*np.array([1.,.78,.74])
    rgb+=np.where((region==VEIN)|(region==MUSCLE)|(region==EDGE),
                  10*f+6*grain+13*growth-31*dark,0)[...,None]*np.array([1.,.59,.48])
    rgb+=np.where(region==TEETH,11*f-23*dark,0)[...,None]*np.array([1.,.88,.8])
    # Long pale streaks grow in a feathered band along each chitin edge.
    # Several distinct wavelengths survive the minified battle view.
    fibre=wave(89*v+4*wave(29*v)+1.4*wave(9*x+14*v)+.45*wave(272*v))
    mark=np.clip((x-.51+.13*fibre+.05*chitin)*4,0,1)
    wear=mark*(.52+.28*fibre+.2*grain)
    scale=np.clip(1.-np.abs(np.cos(8*pi*x-.75*wave(10*v)+f*.073))**18,0,1)
    speck=wave(101*x+3*wave(55*v)+4*wave(22*x))*wave(59*v-28*x)
    cut=(1.-scale)*(.78+.18*fibre)
    rib=np.exp(-np.square(10*(wave(29*v+3*wave(7*x))+wave(19*v+8*x))))
    rgb+=np.where(region==SHELL,19*wear+10*fibre+24*cut+11*speck+12*rib,0)[...,None]*np.array([1.13,.73,.60])
    rgb+=np.where(region==SHELL,11*chitin-3,0)[...,None]*np.array([.88,.62,.75])
    rgb+=np.where((region==VEIN)|(region==MUSCLE),
                  20*speck+21*cut+14*chitin-26*mark*ridge,0)[...,None]*np.array([1.,.63,.43])
    import colossi192
    return colossi192.enamel(rgb,region,x,v,SHELL,TEETH,MUSCLE)


class Form:
    """Closed lofts with transported elliptical sections and one shared atlas."""
    def __init__(self):
        self.parts=[]
        self.count=0

    def arc(self,bone,points,radius,band,flat=1.,rings=10,sectors=10,guide=(0,1,0),ribs=0.,tip=None,flute=0.):
        # A Bezier spine. Pin both poles to the end of the actual bone or claw.
        ctrl=np.asarray(points,dtype='f8')
        t=np.linspace(0,1,rings+2)
        def bezier(p):
            k=len(p)-1
            return np.stack([math.comb(k,j)*t**j*(1-t)**(k-j) for j in range(k+1)],1)@p
        path=bezier(ctrl)
        axis=_unit(bezier(np.diff(ctrl,axis=0)))
        v=np.asarray(guide,dtype='f8')
        if abs(axis[0]@_unit(v))>.93:
            v=np.eye(3)[np.argmin(np.abs(axis[0]))]
        axes=[]
        for a in axis:
            v=_unit(v-(a@v)*a)
            axes.append(v)
        up=np.array(axes)
        across=np.cross(up,axis)
        phi=np.linspace(0,2*pi,sectors+1)
        w=np.interp(t,np.linspace(0,1,len(radius)),radius)
        w*=1+ribs*np.sin(10*pi*t)
        tang=across[1:-1,None]*np.cos(phi)[None,:,None]+flat*up[1:-1,None]*np.sin(phi)[None,:,None]
        if flute:
            twist=.5*np.sin(t[1:-1,None]*6)
            grooves=np.cos(6*phi[None,:]+twist)+.35*np.cos(8*phi[None,:]+twist*.6)
            tang*=1+flute*grooves[...,None]
        rows=path[1:-1,None]+w[1:-1,None,None]*tang
        vertices=np.vstack((path[0],rows.reshape(-1,3),path[-1]))
        end=len(vertices)-1
        # The WHM draw uses a seam, joined normals, and no zero-area caps.
        a=np.arange(sectors)
        bottom=np.stack((np.zeros(sectors,int),a+2,a+1),1)
        top=np.stack((np.full(sectors,end),end-sectors-1+a,end-sectors+a),1)
        idx=(1+np.arange(rings-1)[:,None]*(sectors+1)+a).ravel()
        j=idx+sectors+1
        f=np.vstack((bottom, np.stack((idx,idx+1,j+1),1),np.stack((idx,j+1,j),1),top))
        normal=np.zeros_like(vertices)
        area=np.cross(vertices[f[:,1]]-vertices[f[:,0]], vertices[f[:,2]]-vertices[f[:,0]])
        for i in range(3):np.add.at(normal,f[:,i],area)
        seam=1+np.arange(rings)*(sectors+1)
        normal[seam]+=normal[seam+sectors]
        normal[seam+sectors]=normal[seam]
        tex=np.vstack(((.018,.5),np.stack((np.repeat(.018+.963*t[1:-1],sectors+1),
                np.tile(.08+.84*phi/(2*pi),rings)),1),(.981,.5)))
        tex[:,1]=(tex[:,1]+band)/8
        self.parts.append((vertices,_unit(normal),tex,f+self.count,bone,tip))
        self.count+=len(vertices)

    def knob(self,b,p,scale,band,n=9):
        x,y,z=p
        a,c,d=scale
        self.arc(b,((x,y,z-d),(x,y,z+d)),np.array([0,.62,.86,.98,1,.98,.86,.62,0])*a,
                 band,c/a,7,n)

    def skin(self,label,bones):
        vertices=[];normals=[];tex=[];faces=[];ids=[];weights=[]
        for v,n,uv,f,b,tip in self.parts:
            vertices.append(v); normals.append(n); tex.append(uv); faces.append(f)
            ind=np.full((len(v),4),255,'u1')
            ind[:,0]=b
            w=np.zeros((len(v),4),'<f4')
            w[:,0]=1
            if tip is not None:
                ind[:,1]=tip
                w[:,1]=np.clip((uv[:,0]-.43)/.28,0,1)
                w[:,0]=1-w[:,1]
            ids.append(ind);weights.append(w)
        ids=np.vstack(ids)
        palette=tuple((bones[int(i)].name,int(i)) for i in np.unique(ids) if i!=255)
        prefix=pack("IBIII",0,1,0,0,len(palette))+b"".join(string(n)+integer(i) for n,i in palette)
        if self.count>65535:raise ValueError("Exceeded the Relic mesh index range")
        return whm.Mesh(label,-1,np.vstack(vertices),np.vstack(normals),np.vstack(tex),
                        ids,np.vstack(weights),[whm.Material(MATERIAL,np.vstack(faces))],palette,prefix)


def _limb(i):
    m=Form()
    hip,knee,tip,_=LIMBS[i]
    side=np.sign(hip[0]);facing=np.sign(hip[2])
    bow=np.array((side*.68,.55,facing*.42))
    shin=np.array((side*1.35,.04,facing*.16))
    bone=i+1
    m.knob(i,hip,(.71,.68,.85),VEIN)
    m.arc(i,(hip,(hip+knee)/2-bow*.4,knee),(0,.62,.42,.49,.59,.65,0),MUSCLE,.77,15,14,ribs=.046)
    for s in (-1,1):
        m.arc(i,(hip,(hip+knee)/2+np.array((-.15*side,-.84,s*.28)),knee),
              (0,.16,.11,.21,0),VEIN,.88,13,8,ribs=.09)
        m.arc(i,(hip,(hip+knee)/2+np.array((-.22*side,-.84,s*.51)),knee),
              (0,.085,.066,.12,0),TEETH,.83,10,7)
    for j in range(3):
        p=hip+(knee-hip)*(.12+j*.23)
        m.arc(i,(p,p+.21*(knee-hip)+bow*.26,p+.39*(knee-hip)+bow*.41),
              (0,.56,.58,.47,.23,0),SHELL,.75,11,12)
    # Overlapping forward-facing scutes shield the exposed joint. The
    # flexor tendons remain visible between the two opposing plates.
    m.knob(i,knee,(.54,.53,.53),DARK)
    for j in range(3):
        scale=1-.12*j
        h=knee+np.array((side*.17,-.37*j,facing*.2))
        m.arc(bone,(h+np.array((0,.63,0)),h+np.array((side*.37,.03,facing*.32)),
                     h+np.array((side*.74,-.69,facing*.45))),
              np.array((0,.61,.68,.53,.22,0))*scale,SHELL,.63,11,13,guide=(side,0,facing*.2))
    for j in range(5):
        start=hip+(knee-hip)*(.15+.093*j)
        edge=np.array((side*.27,-.32,facing*.39))
        m.arc(i,(start,start+edge,start+edge+.27*(knee-hip)),
              (0,.16,.13,.079,.04,0),TEETH,.66,9,7)
    ctrl=(knee,knee+shin*1.8+(tip-knee)*.35,tip+shin*1.4+(knee-tip)*.27,tip)
    def shank(d):
        return sum(math.comb(3,j)*d**j*(1-d)**(3-j)*p for j,p in enumerate(ctrl))
    m.arc(bone,ctrl,(0,.68,.615,.54,.425,.29,.15,.08,0),SHELL,.79,29,24,
          guide=(0,0,1),flute=.057)
    # Side openings in the blade and a continuous inner ligament. Place
    # every spine on the same Bezier spine as its walking limb.
    for j in range(6):
        d=.13+.072*j
        scale=1-.085*j
        for a in (-1,1):
            edge=np.array((side*.38,-.16,.33*a))*scale
            start=shank(d)+edge
            mid=shank(d+.041)+edge*1.34
            end=shank(d+.108)+edge*.67
            m.arc(bone,(start,mid,end),np.array((0,.176,.144,.082,0))*scale,
                  VEIN,.69,9,7)
            m.arc(bone,(start-.14*edge,mid+.34*edge,end-.26*edge),
                  np.array((0,.094,.069,.04,0))*scale,TEETH,.86,8,7)
    for j in range(4):
        d=.045+j*.092
        w=1.-.086*j
        outer=np.array((side*.46,0,facing*.42))
        p=shank(d)
        m.arc(bone,(p,p+outer*1.17,shank(d+.141)+outer*w,shank(d+.191)+outer*.4),
              np.array((0,.46,.54,.425,.19,.075,0))*w,SHELL,.61,11,13,
              guide=(side,0,facing),flute=.064)
    # An unbroken hard cutting edge and a shorter calf spur.
    inner=np.array((-side,0,.27*facing))
    blade=(knee,ctrl[1]+1.17*inner,ctrl[2]+.32*inner,tip)
    m.arc(bone,blade,(0,.24,.254,.223,.181,.14,.088,.05,0),EDGE,.51,29,10,guide=(0,0,1))
    # Split the same cutting edge at its midpoint. Separate arcs with
    # unrelated controls can meet at the toe and still leave a long gap.
    b0,b1,b2,b3=blade
    base=(b0+3*b1+3*b2+b3)/8
    m.arc(bone,(base+.082*inner,(b1+2*b2+b3)/4+.093*inner,
                (b2+b3)/2+.05*inner,tip),
          (0,.136,.105,.075,.05,.024,0),TEETH,.55,16,11,guide=(0,0,1))
    for j in range(5):
        d=.085+.106*j
        p=shank(d)
        size=1-.12*j
        m.arc(bone,(p,p+np.array((side*.25,-.26,facing*.58)),p+np.array((side*.48,1.1,facing*1.45))*size),
              (0,.29*size,.265*size,.105*size,0),SHELL,.85,9,10)
        m.arc(bone,(p+np.array((side*.12,.07,-.33)),p+np.array((side*.36,-.35,-.3)),p+np.array((side*.28,-.85,-.22))),
              (0,.067,.08,.046,0),VEIN,1.,7,7)
    for j in range(2):
        m.arc(i,(knee+np.array((0,-.28,0)),knee+np.array((.38*side,.9,j*.2)),
                 knee+np.array((side*(.56-j*.34),1.52-j*.37,-.98+j*1.68))),
              (0,.4,.32,.18,.07,0),SHELL,.7,10,11)
    import colossi192
    colossi192.forelimb(m,bone,knee,side,facing,(SHELL,VEIN,TEETH))
    return m


def _head(m):
    # Slung neck, layered cranial shield, independently moving lower jaw.
    m.arc(2,((0,6.95,1.03),(0,6.61,2.58),(0,5.75,3.83)),(0,1.17,.82,.75,.73,0),MUSCLE,1.,18,18,ribs=.059)
    m.arc(3,((0,5.75,2.88),(0,6.07,4.31),(0,5.16,5.19)),(0,1.03,1.03,.86,.68,.4,0),VEIN,.86,15,16)
    for j in range(4):
        z=3.88-j*.38
        y=6.01+j*.28
        m.arc(3,((0,y,z+.66),(0,y+.61,z),(0,y+.66,z-1.08)),
              (0,.91+j*.08,1.08+j*.08,.84,.29,0),SHELL,.49,15,20,flute=.092)
        for side in (-1,1):
            x=side*(.91+j*.08)
            # Bony cheek guards continue the swept crest backwards.
            m.arc(3,((.35*x,y+.23,z+.35),(x,y+.56,z+.28),
                     (1.22*x,y+.27,z-.42),(1.15*x,y+.08,z-.86)),
                  (0,.13,.255,.226,.13,0),SHELL,.65,11,10,flute=.09)
            m.arc(3,((x*.55,y+.31,z+.19),(x*.95,y+.48,z+.21),
                     (x*1.23,y+.35,z-.13),(x*1.16,y+.14,z-.76)),
                  (0,.105,.096,.073,0),TEETH,.64,9,7)
    m.arc(3,((0,5.54,4.58),(0,6.12,5.31),(0,7.44,5.12)),(0,.35,.29,.16,.065,0),EDGE,.74,18,14,flute=.12)
    m.arc(3,((0,6.23,4.28),(0,7.92,3.54),(0,8.27,1.22)),
          (0,.277,.22,.13,.04,0),SHELL,1.4,18,12,flute=.13)
    m.arc(3,((0,5.56,4.96),(0,5.06,5.33),(0,4.91,5.04)),(0,.31,.16,0),SHELL,.84,8,10)
    m.arc(3,((0,5.48,3.77),(0,4.95,4.75)),(0,.76,.77,.45,0),DARK,.61,9,15)
    m.arc(4,((0,5.5,3.57),(0,4.28,4.14),(0,4.29,5.08)),(0,.62,.74,.57,.26,0),SHELL,.58,12,16)
    m.arc(4,((0,4.74,4.15),(0,4.32,5.64),(.33,3.8,5.64)),(0,.19,.13,.06,0),VEIN,.57,13,9)
    for s in (-1,1):
        for j in range(3):
            p=(s*(.87-j*.11),5.91-.125*j,4.02+.29*j)
            m.knob(3,p,(.145,.139,.239),DARK)
            m.knob(3,(p[0]+s*.077,p[1],p[2]+.057),(.09,.073,.15),ACID)
        m.arc(3,((s*.74,5.72,3.65),(s*1.27,4.87,4.8),(s*.9,4.22,5.76)),(0,.33,.29,.15,.063,0),TEETH,.8,13,11)
        m.arc(4,((s*.55,4.54,4.38),(s*.83,4.11,4.84),(s*.68,4.52,5.58)),(0,.17,.1,.047,0),TEETH,.8,10,9)
        for j in range(7):
            z=4.07+.146*j
            x=s*(.73-.053*j)
            y=5.56-.075*j
            m.arc(3,((x,y,z),(x*.95,y-.35-.09*(j%3),z+.15)),(0,.1,.076,.044,0),TEETH,.88,6,7)
            if j<6:
                m.arc(4,((x*.92,4.68-.041*j,z),(x*.92,5.03-.042*j,z+.12)),(0,.09,.058,.038,0),TEETH,.93,6,7)


def _weapons(m):
    for k,(s,root,muzzle) in GUN.items():
        joint=np.array((s*2.85,4.56,1.94))
        m.arc(k,(root,(s*2.12,5.65,1.08),joint),(0,.54,.42,.29,.43,0),VEIN,.82,13,13,ribs=.06)
        m.arc(k,(joint,(s*2.46,4.26,3.45),(s*2.38,4.91,5.64),muzzle),
              (0,.55,.69,.65,.49,.37,.31,.265,.29,0),VEIN,1.14,22,17,guide=(0,1,0),ribs=.062)
        for j in range(5):
            z=2.65+.54*j
            y=4.83+.076*j
            x=s*(2.68-.065*j)
            m.arc(k,((x,y,z-.86),(x,y+.54,z),(x,y+.18,z+.72)),
                  (0,.48-.044*j,.64-.048*j,.34-.036*j,0),SHELL,.74,10,11)
            m.knob(k,(x+s*(.54-.055*j),y-.1,z),(.11,.099,.2),ACID,8)
        m.arc(k,((s*1.2,6.2,.18),(s*2.65,1.91,-.6),(s*3.36,2.43,2.83),(s*2.51,4.67,4.19)),
              (0,.31,.28,.22,.21,.23,0),MUSCLE,.86,22,10,ribs=.106)
        m.arc(k,((s*2.63,4.37,3.27),(s*2.64,3.45,3.97),(s*2.63,3.56,5.87)),
              (0,.35,.25,.13,.055,0),EDGE,.63,13,12)
        for j in range(4):
            p=(s*2.39,4.84,5.48+.31*j)
            m.arc(k,(p,(p[0],4.86,p[2]+.45)),(0,.32,.34,.28,0),SHELL,1.,7,14)
        m.knob(k,(muzzle[0],muzzle[1],6.78),(.225,.216,.086),DARK,13)
        m.knob(k,(muzzle[0],muzzle[1],6.835),(.122,.119,.06),ACID,11)


def _thorax(m):
    # Load-bearing saddle with a separate abdominal bladder. The vent stacks
    # lean back in pairs, tallest against the forward shoulder.
    m.arc(0,((0,5.98,-3.52),(0,6.98,-1.47),(0,6.74,1.56),(0,6.48,2.52)),
          (0,.82,1.18,1.47,1.58,1.49,1.35,1.12,0),VEIN,1.11,21,24,tip=1)
    m.arc(5,((0,6.32,-3.46),(0,4.27,-1.71),(0,5.71,.66)),
          (0,.69,1.09,1,.95,.6,0),MUSCLE,.8,17,18,ribs=.071)
    for j in range(7):
        z=1.97-.72*j
        y=7.24-.094*(j-2.6)**2
        w=1.81-.071*(j-2.65)**2
        k=1 if j<3 else 0
        m.arc(k,((0,y,z+.45),(0,y+1.04,z-.12),(0,y+.89,z-.86),(0,y+.81,z-1.42)),
              np.array((0,.74,1,.89,.6,.35,0))*w,SHELL,.44,13,16)
        m.arc(k,((0,y+.58,z+.18),(0,y+1.57,z-.5),(0,y+1.76,z-1.33)),
              (0,.32,.28,.14,.08,0),SHELL,1.,9,9)
        for s in (-1,1):
            m.arc(k,((s*w*.49,y+.11,z+.13),(s*w*1.14,y+.11,z-.43),
                      (s*w*.92,y-.96,z-1.28)),(0,.39,.33,.2,0),SHELL,.64,10,10)
    for s in (-1,1):
        for j in range(10):
            z=2.06-.474*j
            w=1.65-.029*(j-4.1)**2
            k=1 if j<5 else 0
            m.arc(k,((s*.82,7.63,z),(s*w*1.32,6.75,z+.19),(s*w,5.48,z+.15),
                      (s*.19,5.03+.032*(j-4)**2,z-.43)),(0,.23,.17,.126,.055,0),TEETH,.8,12,8)
            m.arc(k,((s*w*.92,6.89,z-.18),(s*w*1.18,6.28,z-.14),
                      (s*w*.83,5.67,z-.17)),(0,.14,.103,.08,0),DARK,1.,7,7)
        for j in range(3):
            z=1.22-1.52*j
            y=10.22-.39*j
            k=1 if j==0 else 0
            p=np.array((s*(1.59-.095*j),y,z-1.23))
            v=np.array((s*.19,.73,-.65))
            m.arc(k,((s*.92,7.07,z+.21),(s*1.44,8.52,z-.24),p-.69*v,p),
                  (0,.72,.56,.47,.46,.54,.56,0),SHELL,.92,19,21,guide=(1,0,0),flute=.095)
            for idx,a in enumerate((-.24,.08,.32)):
                root=np.array((s*.88,6.7,z+.41+a*.9))
                wall=p+np.array((s*(.33+.061*idx),-.51,a))
                edge=np.array((s*1.94,7.6,z+.21+a))
                m.arc(k,(root,edge,wall-.92*v,wall),(0,.22,.155,.091,.068,0),MUSCLE,.8,13,7,ribs=.089)
            m.arc(k,(p-.32*v,p+.09*v),(0,.48,.5,.5,.46,.43,0),VEIN,.94,9,16,guide=(1,0,0))
            m.arc(k,(p-.16*v,p+.13*v),(0,.36,.38,.38,.34,0),DARK,1.,7,14,guide=(1,0,0))
            for r in range(3):
                q=p-v*(.67+.31*r)
                m.arc(k,(q-.28*v,q+.14*v),(0,.54,.55,.49,0),SHELL,1.,6,12,guide=(1,0,0))
            m.arc(k,(p-.4*v,p+np.array((s*.52,.06,-.18)),p+np.array((s*.61,.62,-.44))),
                  (0,.22,.21,.11,.06,0),SHELL,1.,8,7)
        # Hanging lash whips taper to an ivory barb.
        for j in range(4):
            k=19 if s<0 else 30
            z=1.34-j*.98
            end=np.array((s*(1.46+.33*sin(j*12.3)),2.22+.35*j,z-1.11))
            m.arc(k,((s*.77,5.76,z),(s*1.46,4.17,z+.52),
                  (s*1.17,1.04+.63*j,z-1.42),end),
                  (0,.22,.17,.116,.08,.046,0),VEIN,.82,19,7,ribs=.07)
            m.arc(k,(end-(0,.26,.1),end+(s*.18,.36,.19)),
                  (0,.105,.099,.056,0),TEETH,.66,6,7)
    m.arc(36,((0,6.78,-1.9),(0,5.84,-4.88),(.58,4.41,-5.35),(.78,4.98,-8.07)),
          (0,.81,.72,.59,.42,.25,.19,.09,0),VEIN,.82,27,13,ribs=.084,tip=37)
    for i in range(7):
        p=(.081*i,6.66-.295*i,-2.62-.621*i)
        k=36 if i<4 else 37
        m.arc(k,(p,(p[0],p[1]+.53,p[2]-.43),(p[0],p[1]+.27,p[2]-1.32)),
              np.array((0,.92,1,.62,.27,0))*(.92-.1*i),SHELL,.65,9,10)
    m.arc(37,((.68,4.81,-7.32),(.71,4.81,-8.71),(.75,5.51,-9.31)),
          (0,.28,.24,.14,.066,0),EDGE,.84,11,9)


def creature(bones):
    import colossi192
    m=Form()
    _thorax(m)
    _head(m)
    _weapons(m)
    colossi192.cheek(m,(SHELL,VEIN,TEETH))
    colossi192.guns(m,GUN,(SHELL,VEIN,TEETH,MUSCLE,ACID))
    return [m.skin("body",bones)]+[_limb(i).skin(label,bones)
            for i,label in ((14,"larm"),(25,"rarm"),(6,"lleg"),(10,"rleg"))]



def _frame_base(source):
    if len(source.bones)!=42 or [m.name for m in source.meshes]!=["body","larm","rarm","lleg","rleg"]:
        raise ValueError("Unsupported base rig for the siege form")
    parents=[b.parent for b in source.bones]
    # The guns are their own forelimbs, not a child's branch of a walking foot.
    parents[17]=parents[28]=1
    parents[19]=parents[30]=0
    rest=np.zeros((42,3))
    rest[:6]=[(0,6.1,-.38),(0,6.58,.34),(0,6.64,1.51),(0,5.97,3.54),(0,5.31,3.64),(0,5.75,-1.62)]
    for i,(hip,knee,tip,_) in LIMBS.items():
        rest[i:i+3]=[hip,knee,tip]
        if i<14:rest[i+3]=tip
    for i in (17,28):
        rest[i]=GUN[i][1]
        rest[i+1]=GUN[i][2]
        rest[i+2:i+8]=rest[i-1]
    rest[36:]=[(0,6.35,-2.62),(.36,5.08,-5.75),rest[9],rest[13],rest[16],rest[27]]
    rest[19],rest[30]=(-.77,5.76,.11),(.77,5.76,.11)
    bones=[whm.Bone(b.name,parents[i],tuple(rest[i] if parents[i]<0 else rest[i]-rest[parents[i]]),
                    (0.,0.,0.,1.)) for i,b in enumerate(source.bones)]
    return bones, rest


def _joint(a,b):
    # Shortest non-reflecting rotation from a rest segment to a posed segment.
    a,b=_unit(a),_unit(b)
    return _unit(np.array((*np.cross(a,b),1.+a@b)))


def _turn(axis,r):
    q=np.zeros(4)
    q[axis],q[3]=sin(r/2),cos(r/2)
    return q


def _elbow(hip,target,rest,bend):
    a,b,c=rest
    L=np.linalg.norm(b-a)
    R=np.linalg.norm(c-b)
    v=target-hip
    d=np.linalg.norm(v)
    u=v/d
    d=np.clip(d,abs(R-L)+.0001,R+L-.0001)
    x=(d*d+L*L-R*R)/(2*d)
    return hip+u*x+_unit(bend-u*(u@bend))*math.sqrt(max(L*L-x*x,0)), hip+u*d


def _step(i,t,length):
    # 56% stance, 44% swing. The planted foot exactly compensates forward
    # locomotion. Cubic return matches both the position and the speed.
    phase=(t+LIMBS[i][3])%1.
    d=.56
    prog=max((phase-d)/(1-d),0.)
    speed=3.5
    stride=length*speed
    z=stride*(d/2-phase+prog**2*(3-2*prog))
    lift=sin(prog*pi)**2
    return np.array((np.sign(LIMBS[i][0][0])*.34*lift,1.04*lift,z))


def _smooth(t):
    x=min(1.,max(0.,t))
    return x*x*(3-2*x)


def _pose(bones,rest,name,t,duration):
    from strike184 import _product
    from pose15 import _matrix
    sec=t*duration
    phase=t*2*pi
    stride=name.startswith("move")
    melee=name in ("melee1","melee2","melee3")
    dying=name.startswith(("die","syncdeath","thrown_death"))
    death=_smooth((t-.05)/.72) if dying else _smooth(1.-t) if name=="thrown_getup" else 0.
    impact=math.exp(-((sec-.87)/.23)**2)*sin(phase/2)**2 if melee else 0.
    shocked=(1-t)*sin(pi*t) if name.startswith(("melee_damage","thrown")) else 0.
    tremor=(.12*sin(2*phase) if stride else .09*sin(phase))
    lift=tremor*(1-death)-4.21*death-.62*impact-.24*shocked
    lean=.145*sin(phase) if stride else .042*sin(phase)
    frame=np.array([b.position for b in bones])
    q=np.tile([0.,0.,0.,1.],(len(bones),1))
    frame[0]+=(lean,lift,impact*.63-.26*shocked)
    q[0]=_turn(2,(.056 if stride else .018)*sin(phase)+.12*death)
    q[1]=_turn(0,.026*sin(phase)+.061*impact+.082*death)
    variation=int(name[-1]) if name[-1].isdigit() else 0
    swing=sin(phase*(1+int(name in ("idle4","idle5","idle8"))))
    q[2]=_turn(1,swing*(.03+.013*(variation%5)))
    q[3]=_turn(0,.051*sin(phase)-.18*shocked+.25*impact-.39*death)
    # Fold the extended mandibular hooks in as the thorax hits the floor.
    q[4]=_turn(0,.026+.091*sin(phase/2)**2+.29*impact-.49*death)
    q[5]=_turn(0,.047*sin(phase))
    q[36]=_turn(1,.17*sin(phase)+.24*death)
    q[37]=_turn(1,.22*sin(phase-.73)+.16*death)
    for i,side in ((19,-1),(30,1)):
        q[i]=_product(_turn(2,side*(.108+.09*sin(phase)+1.16*death)),_turn(0,.13*swing))
    if name.startswith('idle'):
        frame[5,1]+=.145*swing
    # Keep both weapons on target, then let each sac kick on its own shot.
    for i in GUN:
        when=sec-(.18 if i==28 else 0)
        recoil=0.
        if name=="fire1" and 0<=when<.49:
            recoil=_smooth(when/.076)*(1-_smooth((when-.076)/.414))
        frame[i]+=np.array((0.,.11*recoil,-.34*recoil))
        q[i]=_product(_turn(2,GUN[i][0]*(1.02 if i==17 else .89)*death),
                      _turn(0,.029*sin(phase)-.10*recoil-.02*death-.096*impact))
    root=np.asarray(_matrix(q[0]))
    inv=q[0]*np.array((-1,-1,-1,1))
    for i,(a,b,c,offset) in LIMBS.items():
        hip=frame[0]+root@(a-rest[0])
        target=c.copy()
        side=np.sign(a[0])
        if stride:
            target+=_step(i,t,duration)
        if melee and i>=14 and (name=="melee3" or (i==14)==(name=="melee1")):
            # One swipe or a double strike. Raise before the hit and pull
            # clear of the ground after it. The point never tunnels below 0.
            prepare=_smooth((sec-.06)/.47)*(1-_smooth((sec-.53)/.34))
            slash=_smooth((sec-.34)/.53)*(1-_smooth((sec-.93)/.72))
            target+=(-side*4.19*slash,prepare*2.7+.51*sin(pi*_smooth((sec-.87)/.7))**2,
                     1.94*slash-.56*prepare)
        # Spread the feet and fold the joints around the falling thorax.
        target+=np.array((side*3.22,0,np.sign(c[2])*2.42))*death
        bend=(b-a)+np.array((side*1.72,-2.17,np.sign(c[2])*3.7))*death
        knee,foot=_elbow(hip,target,(a,b,c),bend)
        top=_joint(b-a,knee-hip)
        calf=_joint(c-b,foot-knee)
        q[i]=_product(inv,top)
        q[i+1]=_product(top*np.array((-1,-1,-1,1)),calf)
        frame[{6:38,10:39,14:40,25:41}[i]]=foot
    return frame,q


def clips(source,bones,rest):
    from strike184 import _keys,_visible_tracks
    import pose15
    results=[]
    for name,raw in pose15._clips(source):
        frames,duration,count=struct.unpack_from("<IfI",raw)
        if count!=len(bones) or not 0<duration<8:
            raise ValueError("Unexpected source motion "+name)
        keys=61 if name.startswith(("move","melee")) else 101 if name=="fire1" else 29
        moves,rots=map(np.stack,zip(*(_pose(bones,rest,name,t,duration) for t in np.linspace(0,1,keys))))
        encoded=bytearray(raw[:12])
        for i,b in enumerate(bones):
            encoded+=string(b.name)+_keys(moves[:,i])+_keys(rots[:,i],True)+bytes([1])
        encoded+=_visible_tracks(raw)
        clip=chunk("DATADATA",2,bytes(encoded),name)
        bound=chunk("DATAANBV",1,pack("6f",-12.,-3.,-12.,12.,14.,12.),name)
        results.append(chunk("FOLDANIM",3,clip+bound,name))
    if len(results)!=33:raise ValueError("Missing action clips")
    return b"".join(results)



def _markers(bones,rest):
    # All foot markers sit on the ankle bones. Independent muzzle sockets
    # follow recoil instead of emitting inside the creature's chest.
    marks=[("marker_icon",None,(0,11.46,0)),("sync_kill_4_marker",None,(0,4.6,2.4)),
        ("marker_bite",3,(0,5.04,5.09)),("marker_neck_front",2,(0,6.42,2.88)),
        ("marker_chest_front",1,(0,6.13,1.71)),("marker_canon",17,GUN[17][2]+(0,0,.2)),
        ("marker_canon_r",28,GUN[28][2]+(0,0,.2)),("footfall_l",9,rest[9]),
        ("footfall_r",13,rest[13]),("hand_l",16,rest[16]),("hand_r",27,rest[27])]
    raw=bytearray(integer(len(marks)))
    for n,i,pos in marks:
        pos=pos if i is None else pos-rest[i]
        # Local X is the particle emission axis. Up is the last basis vector.
        rot=(0,0,1,1,0,0,0,1,0) if n.startswith("marker_canon") else (1,0,0,0,0,-1,0,1,0)
        raw+=string(n)+string("" if i is None else bones[i].name)+pack("12f",*rot,*pos)
    return chunk("DATAMARK",1,bytes(raw))


def model(raw):
    from world3d import modelbounds
    src=whm.read(raw)
    bones,rest=_frame_base(src)
    meshes=creature(bones)
    skel=integer(len(bones))+b"".join(string(b.name)+pack("i7f",b.parent,*b.position,*b.rotation) for b in bones)
    group=bytearray()
    for m in meshes:
        mesh=chunk("DATADATA",2,whm._encode(m,b""))+modelbounds(m.positions)[2]
        group+=chunk("FOLDMSLC",1,mesh,m.name)
    group+=chunk("DATADATA",1,integer(len(meshes))+b"".join(string(m.name)+pack("Ii",0,-1) for m in meshes))
    group+=modelbounds(np.vstack([m.positions for m in meshes]))[2]
    body=chunk("DATASSHR",2,string(MATERIAL),MATERIAL)+chunk("DATASKEL",5,skel)
    body+=chunk("FOLDMSGR",1,bytes(group))+_markers(bones,rest)+clips(src,bones,rest)
    return header+chunk("FOLDRSGM",3,body,MODEL.name)


def _events(raw):
    if not raw.startswith(integer(1)):
        return raw
    name,i=read_string(raw,4)
    if name=="fire1":
        cues=[("water_still",0),("fire_canon",0),("sound_canon",0),("fire_canon_r",.18),("sound_canon",.18)]
    elif name in ("move1","move_under","move_charge"):
        # Diagonal supports touch down at 0 and half the cycle.
        cues=[("water_move",0),("footfall_fl",0),("footfall_r",0),
              ("footfall_fr",1.016667),("footfall_l",1.016667)]
    elif name in ("melee1","melee2","melee3"):
        cues=[("water_still",0)]
        if b"sound_vocal_combat" in raw:cues.append(("sound_vocal_combat",.11))
        cues.append(("sound_claw",.79))
        for side,skip in (("l","melee2"),("r","melee1")):
            if skip!=name:
                cues+=[("melee_claw_"+side,.87),("footfall_f"+side,.87)]
    elif name in ("die1","die2"):
        cues=[("sound_die",0),("sound_bodyfall",1.01 if name=="die1" else 1.35)]
    else:
        return raw
    _,mode,n=struct.unpack_from("<IBI",raw,i)
    if mode!=1 or n>32:raise ValueError("Unexpected motion event format")
    end=i+9
    for _ in range(n):
        _,end=read_string(raw,end)
        end+=4
    return raw[:i+5]+integer(len(cues))+b"".join(string(k)+pack("f",v) for k,v in cues)+raw[end:]


def controller(raw):
    top,=[d for tag,n,v,d,_ in parts(raw,24) if tag=="FOLDREBP" and v==4]
    new=bytearray()
    for tag,n,v,d,_ in parts(top):
        if tag in ("FOLDEVCT","FOLDMTRE"):
            children=bytearray()
            for typ,name,version,body,_ in parts(d):
                if typ=="DATAMTON":body=_events(body)
                children+=chunk(typ,version,body,name)
                if typ=="DATAEVNT" and name==b"fire_canon\0":
                    second=body.replace(string("marker_canon"),string("marker_canon_r"))
                    if second==body:raise ValueError("Missing left muzzle")
                    children+=chunk(typ,version,second,"fire_canon_r")
            d=bytes(children)
        elif tag=="DATASEUI":
            d=pack("I19f",0,4.9,5.3,0,-.17,0,5.36,-.48,6.82,5.45,7.77,*IDENT)
        new+=chunk(tag,v,d,n)
    return header+chunk("FOLDREBP",4,bytes(new))


def surface(template):
    import chitin18
    old=chitin18.MAT.encode("ascii")
    attr,=[d for tag,n,v,d,_ in walk(template) if tag=="DATAATTR"]
    setting,=[d for tag,n,v,d,_ in walk(template) if tag=="FOLDSHDR"]
    if len(MATERIAL)!=len(old) or old not in setting or struct.unpack("<4I",attr)!=(10,512,512,10):
        raise ValueError("Unexpected material channels")
    rgb=atlas()
    levels=[]
    while True:
        levels.append(chitin18._bc2(rgb))
        size=len(rgb)
        if size==1:break
        rgb=rgb.reshape(size//2,2,size//2,2,3).mean(axis=(1,3))
    tex=chunk("FOLDIMAG",1,chunk("DATAATTR",2,attr)+chunk("DATADATA",2,b"".join(levels)))
    texture=chunk("FOLDTXTR",1,chunk("DATAHEAD",1,pack("2I",6,1))+tex,MATERIAL)
    shader=chunk("FOLDSHDR",1,setting.replace(old,MATERIAL.encode("ascii")),MATERIAL)
    return header+chunk("FOLDSHRF",1,texture+shader,MATERIAL)


def files(data):
    import organisms14, chitin18
    src=organisms14.ART/MODEL.with_name("biovore")
    return {
        MODEL.with_suffix(".whm"): model(src.with_suffix(".whm").read_bytes()),
        MODEL.with_suffix(".whe"): controller(src.with_suffix(".whe").read_bytes()),
        MODEL.with_suffix(".lua"): b"simvis_attributes = {\r\nselection_child = 1,\r\nselection_ground = 1,\r\nshadow_type = 1,\r\nshadow_scale = 0.18,\r\noccludee = 1,\r\n}\r\n",
        Path(MATERIAL+".rsh"):surface((data/chitin18.RSH).read_bytes())
    }



ICON = "tyranids_icons/k5_hierophant"
ICONS = tuple(Path("art/ui")/folder/(ICON+suffix+".tga")
              for folder,suffix in (("ingame",""),("ingame","__multi"),("ingame_disabled",""),
                                    ("ingame_disabled","__multi")))


def portraits(whm_raw):
    import mother19
    creature=whm.read(whm_raw)
    rgb,mask=mother19._portrait(creature,{MATERIAL:atlas()},target=(0,5.94,4.27),
                    span=6.01,yaw=-.49,angle=.08,clip="idle4",t=.246,layers=())
    if not .25<mask.mean()<.985:
        raise ValueError("Check titan portrait framing")
    normal,locked=mother19.framed(rgb,mask)
    return dict(zip(ICONS,(normal,normal,locked,locked),strict=True))


def build(data):
    data=Path(data).resolve()
    import organisms14
    if data==organisms14.ART.resolve() or data.is_relative_to(organisms14.ART.resolve()):
        raise ValueError("Campaign staging directory required")
    result=files(data)
    result.update(portraits(result[MODEL.with_suffix(".whm")]))
    for name,raw in result.items():
        path=data/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw)
