"""Additional chitin and soft tissue on the two K5 siege organisms.

All positions in the corresponding WHM bind space. Retain the original skin,
draw groups, material names, contact points and paired firing markers.
"""
import numpy as np


def forelimb(m, bone, joint, sign, front, colours):
    shell, red, ivory = colours
    # Hooked, fluted outer knee. The exposed wedge of muscle under each
    # articulation reads from the opposite side of the supporting limb.
    for j in range(3):
        q = joint + (sign * (.18+.15*j), -.28*j, front*.03)
        width = .77-.092*j
        p = q + (sign*(1.07-.084*j), .74-.28*j, -front*(.89+.12*j))
        m.arc(bone, (q+(-sign*.31,.22,.33*front), q+(sign*.78,.43,.01),
                     p+(sign*.14,-.38,.29*front),p),
              np.array([0,.78,1,.72,.26,0])*width,shell,.42,9,10,
              guide=(0,1,0),flute=.065)
        m.arc(bone, (q, q+(sign*.78,.06,.02), p+(0,-.32,.08*front)),
              (0,.21,.186,.12,.052,0),red,.77,7,7,ribs=.10)
    m.arc(bone, (joint+(sign*.08,.21,.09), joint+(sign*.62,.84,.14),
                 joint+(sign*.77,1.33,-.36)),
          (0,.26,.23,.09,0),ivory,.82,8,9)


def guns(m, gun, colours):
    shell, red, ivory, muscle, acid = colours
    for bone,(s,root,muzzle) in gun.items():
        # Overlapping bio-cannon cheeks flare outward to expose the muzzle.
        # Keep a clear circular aperture on the forward axis for the FX.
        for side in (-1,1):
            for j in range(3):
                q = muzzle + (side*.12,.07,-1.96+.42*j)
                end = q + (side*(.66-.08*j),.34-.18*j,1.07)
                m.arc(bone,(q, q+(side*.45,.45,.32),end),
                      (0,.3,.43,.36,.15,0),shell,.61,9,10,
                      guide=(side,0,0),flute=.082)
                m.arc(bone,(q, q+(side*.55,-.15,.42),end+(0,-.27,-.15)),
                      (0,.12,.146,.09,0),muscle,.72,6,7,ribs=.068)
            base=muzzle+(side*.18,.06,-.57)
            m.arc(bone,(base,base+(side*.41,.17,.48),muzzle+(side*.26,.08,.56)),
                  (0,.131,.118,.074,.032,0),ivory,.82,10,8)
            m.arc(bone,(base,base+(side*.39,-.42,.51),muzzle+(side*.18,-.21,.35)),
                  (0,.102,.107,.041,0),ivory,.9,8,8)
        m.arc(bone,(muzzle+(0,-.4,-2.14),muzzle+(0,-.77,-1.46),
                    muzzle+(0,-.27,-.33)),(0,.27,.39,.33,.15,0),
              red,.88,11,11,ribs=.07)
        for side in (-1,1):
            m.arc(bone,(muzzle+(side*.18,-.46,-1.8),
                        muzzle+(side*.39,-.68,-1.32),muzzle+(side*.17,-.41,-.66)),
                  (0,.077,.081,.069,0),acid,.76,9,7)
        # Pigmented tendon and sheath extending into the feeding tube.
        m.arc(bone,((s*2.15,3.54,.87),(s*3.1,2.34,2.19),(s*2.55,4.38,3.54)),
              (0,.21,.165,.141,.23,0),muscle,.9,17,8,ribs=.115)


def cheek(m, colours):
    shell, red, ivory = colours
    for s in (-1,1):
        for j in range(3):
            start = np.array([s*(.65+.083*j),5.87+.074*j,4.08-.28*j])
            m.arc(3,(start,start+(s*.69,.04,-.42),start+(s*.81,-.48,-1.21)),
                  (0,.34,.31,.225,.117,0),shell,.49,9,9,guide=(1,0,0),flute=.076)
            m.arc(3,(start+(0,-.14,0),start+(s*.6,-.36,-.46),start+(s*.62,-.69,-.86)),
                  (0,.15,.116,.08,0),red,.8,7,7)
        m.arc(4,((s*.47,4.53,4.33),(s*.96,3.62,4.24),(s*1.17,3.43,4.72)),
              (0,.185,.125,.061,0),ivory,.75,9,8)


def carina(belly, shafts, cable, horn, shell):
    """Wrap each of the six asymmetric breathing stacks at its own height."""
    def tube(a,b,c,radii,uv,w=.75,n=8):
        belly.sweep((a,b,c),radii,uv,w,n,"carnifexspine2",guide=(0,0,1),flutes=.057)
    for ids in shafts:
        v=belly.m.positions[ids]
        sign=np.sign(v[:,0].mean()-.115)
        # A slope fit follows the original leaning shaft. Its opening stays
        # hollow and its inner and outer seam vertices remain unchanged.
        h=v[:,1]
        slope=((v-v.mean(0))*(h-h.mean())[:,None]).sum(0)/np.sum((h-h.mean())**2)
        top=v.mean(0)+slope*(h.max()-h.mean()-.18)
        scale=min(1.,np.ptp(v[:,2])/.85)
        for j in range(3):
            p=top-slope*(.31*j+.20)
            a=p+(0,-.18,.03)
            b=p+(sign*.47*scale,.11,.015)
            c=p+(sign*.42*scale,.41,-.36)
            tube(a,b,c,np.array([.114,.176,.202,.176,.133,.071])*scale,shell,.77,9)
            # Slit under the swept armour, open to the side and rear.
            tube(a,p+(sign*.52*scale,-.03,.04),c+(0,-.23,.04),
                 np.array([.052,.087,.08,.047])*scale,cable,.83,7)
        tube(top-slope*.91,top+(-.08*sign,.14,-.51),top+(sign*.07,.51,-.42),
             [.108,.14,.12,.085,.039],horn,.78,8)

    # Branches cradle the embryo compartments rather than crossing their
    # centres. Lower ends follow the same gestation weights as the chamber.
    for s in (-1,1):
        def lateral(x,y,z):
            return (.115+s*x-.126*z,y,z)
        for j,(x,z) in enumerate(((1.48,.10),(1.51,.76),(1.36,1.42),(.98,1.94))):
            tube(lateral(x*.84,2.5,z-.11),lateral(x+.61,2.00,z-.06),
                 lateral(x+.16,1.39,z+.14),[.073,.081,.075,.059,.034],cable,.77,7)
            tube(lateral(x*.76,2.74,z-.21),lateral(x+.48,2.54,z-.11),
                 lateral(x+.34,2.10,z+.17),[.152,.211,.203,.151,.083],shell,.72,8)
        tube(lateral(.7,1.83,1.93),lateral(.94,1.31,2.62),
             lateral(.40,1.16,2.78),[.078,.123,.114,.083,.05],horn,.83,9)


def enamel(rgb, regions, u, v, shell, ivory, muscle):
    """Longitudinal growth edges and fine broken striations in the K5 atlas."""
    w=np.sin
    fibre=.61*w(v*37+3.1*w(u*7)+.62*w(85*v))+.39*w(79*v-16*u)
    seam=np.exp(-((u-.83-.065*fibre)*36)**2)
    fringe=np.clip(4*(u-.54+.17*fibre),0,1)
    bands=.5+.5*w(66*u+2.7*fibre+w(30*v))
    dark=np.exp(-((u-.71+.07*fibre)*37)**2)
    cold=rgb*np.array([.72,.89,.76]) + np.array([2,4,5])
    cold+=(16*fringe+22*seam+13*fibre-14*dark+9*bands)[...,None]*[1.05,1.,.96]
    out=np.where((regions==shell)[...,None],cold,rgb)
    stain=26*w(37*v-8*u+fibre)-19*(1-u)+14*fringe
    out+=np.where(regions==ivory,stain,0)[...,None]*[1.,.86,.68]
    tendon=np.clip(w(72*v+4*w(13*u+5*v))+fibre*.42,0,1)
    out+=np.where(regions==muscle,28*tendon-16*dark,0)[...,None]*[1.,.52,.42]
    return np.clip(out,0,255)
