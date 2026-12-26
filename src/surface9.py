"""Procedural terrain materials for Kaurava V and native loading / radar textures."""
import numpy as np
from world3d import pack

def tga(file,col):
    h,w,_=col.shape
    header=pack('BBB9xHHBB',0,0,2,w,h,32,0)
    arr=np.empty((h,w,4),'u1')
    arr[:,:,:3]=np.clip(col[:,:,::-1],0,255)
    arr[:,:,3]=255
    file.write_bytes(header+arr.tobytes())

def sat(a):return np.clip(a,0,1)
def mix(a,b,mask):
    return a+(np.asarray(b,dtype='f')-a)*sat(mask)[:,:,None]
def repeat(x,k):return abs((x+k/2)%k-k/2)
def noise(rng,x,z,d):
    u=x/d;v=z/d
    i,j=np.floor(u).astype('i'),np.floor(v).astype('i')
    f=u-i;g=v-j
    f=f*f*(3-2*f);g=g*g*(3-2*g)
    a=rng.standard_normal((int(514/d)+6,)*2,dtype='f')
    return ((1-g)*((1-f)*a[j,i]+f*a[j,i+1])+g*((1-f)*a[j+1,i]+f*a[j+1,i+1])).astype('f')

def ground(stem,j,h,plan,centre,starts):
    rng=np.random.default_rng(133307+j)
    S=1024
    u=(np.arange(S,dtype='f')+.5)*(512/S)-256
    x,z=np.meshgrid(u,u)
    def N(d):return noise(rng,x,z,d)
    cloud=.62*N(23)+.35*N(8)+.22*N(3)+.13*N(1.3)
    grain=rng.standard_normal(x.shape,dtype='f')
    cut=N(2.2)*.24+N(.75)*.14+grain*.14
    r=np.hypot(x,z)
    q=np.arctan2(z,x)
    biome=np.array([[131,147,153],[139,132,107],[88,90,68],[114,111,105],[110,94,83]],'f')[j]
    out=biome+(cloud*20+grain*6+cut*14)[:,:,None]
    wear=sat(.74+cut*.86+cloud*.24)
    if j==0:
        frost=np.abs(np.sin(.37*r+4*cloud+2*np.sin(9*q)))
        out=mix(out,[196,211,217],sat(.4+cloud)*frost*.69)
    elif j==1:
        salt=np.sin(.9*z+2.7*cloud+.05*x)
        out=mix(out,[173,169,143],salt*.45)
        for k in [-40,40]:
            delta=abs(z-k+cloud*2.7)
            out=mix(out,[48,70,69],sat((18-delta)*.18)*wear)
            out=mix(out,[175,182,155],sat(2-abs(delta-14))*wear)
        out=mix(out,[83,81,76],(repeat(x,80)<5)*wear)
    elif j==2:
        out=mix(out,[126,111,76],sat(.6+.65*cloud))
        delta=abs(abs(x)-40)
        out=mix(out,[60,69,55],(delta<16)*wear)
        out=mix(out,[168,173,149],((repeat(z,8)<.6)|(repeat(x,8)<.5))*(delta<15)*wear)
        out=mix(out,[134,165,155],(abs(cut)>.32)*(delta<17)*wear)
        out=mix(out,[142,126,102],sat(10-abs(x))*.66)
    elif j==3:
        out+=(((repeat(x,8)<.26)|(repeat(z,8)<.26))*-34*wear)[:,:,None]
        delta=np.minimum(np.minimum(abs(x),abs(z)),np.minimum(abs(abs(x)-80),abs(abs(z)-80)))
        out=mix(out,[65,67,70],sat(9-delta)*.86)
        out=mix(out,[203,158,73],sat(1-abs(delta-7.5))*wear)
        out=mix(out,[202,202,178],(delta<.61)*(repeat(x+z,9)<2.6)*wear)
        hazard=(abs(abs(x)-39)<8)&(abs(abs(z)-51)<3)
        out=mix(out,[46,42,37],hazard*wear)
        out=mix(out,[227,162,69],hazard*(repeat(x+z,4)<1.1)*wear)
    else:
        dust=np.sin(.9*z+.38*x+cloud)
        out+=((dust*4+N(3)*6)[:,:,None])
        out=mix(out,[92,96,109],sat(.35+.4*cloud))
        out=mix(out,[69,50,53],sat(7-abs(z-.34*x-14*np.sin(x*.066)))*wear*.7)
    veins=np.zeros_like(x)
    mass=np.zeros_like(x)
    for k,(ix,iz) in enumerate(plan):
        px,pz=centre(ix,iz)
        i=int((px+256)*2);l=int((pz+256)*2)
        box=np.s_[l-94:l+95,i-94:i+95]
        X=x[box]-px;Z=z[box]-pz
        rad=np.hypot(X,Z)
        ang=np.arctan2(Z,X)
        a=ang+.23*np.sin(rad*.22+k)+.094*np.cos(rad*.55+ang*3)+.072*cloud[box]
        width=[24,21,23,17,19][j]
        shape=width*(.87+.16*np.sin(5*a+k)+.14*np.cos(7*a+.5*k))+.95*cloud[box]
        body=sat((shape-rad)*.19+.45+cut[box]*.45)
        mass[box]=np.maximum(mass[box],body)
        ribs=np.abs(np.sin((5+k%3)*a+k*.7))
        sinew=np.exp(-np.square(ribs*(2.1+.36*rad)))
        branch=np.exp(-np.square(np.sin(13*a+.34*rad+k)*8))
        fibre=(sinew+.46*branch)*sat(1.7-rad/(shape+.5))*(.91+cut[box]*.16)
        veins[box]=np.maximum(veins[box],fibre)
    for a,b in starts:
        safe=sat((np.hypot(x-a,z-b)-14)/18)
        veins*=safe;mass*=safe
    flesh=np.array([[86,40,67],[92,47,45],[104,55,49],[89,42,44],[83,45,63]],'f')[j]
    blush=(N(1.15)*6+cloud*13+cut*11)[:,:,None]
    out=mix(out,[42,28,40],sat(mass*1.72)*.67)
    out=mix(out,flesh+blush,mass*.94)
    # Segmented tendrils emerge in relief and soften into the original surface.
    fibre=np.sin((x+1.6*z)*1.28+cloud*4)
    out=mix(out,[39,16,27],sat(veins*3))
    out=mix(out,[164,66,54]+blush,sat((veins-.21)*1.55))
    dy,dx=np.gradient(veins*(1+.1*fibre))
    out+=((dy*.6-dx*.81)*104+veins*fibre*12)[:,:,None]
    out=mix(out,[235,152,91],sat((veins-.83)*3)*.65)
    if j==0:
        import terrain14
        terrain14.paint(out,x,z,cloud,grain)
    if j in (1,2):
        import terrain13
        terrain13.paint(j,out,x,z,cloud,grain)
    if j==4:
        import terrain12
        terrain12.paint(out,x,z,cloud,grain)
    tga(stem.with_suffix('.tga'),out)
    # Minimap covers the inner playable 256 m, while the colour sheet includes the apron.
    terrain=h[64:193,64:193].astype('f')*.25
    gy,gx=np.gradient(terrain)
    shade=(gy-gx)*21
    mini=out[256:768,256:768].copy()
    mini+=shade.repeat(4,0).repeat(4,1)[:512,:512,None]
    mini=mini*.83+6
    if j==0:terrain14.radar(mini)
    for ix,iz in plan:
        cx,cz=centre(ix,iz);cx=256+2*cx;cz=256+2*cz
        mini[cz-15:cz+16,cx-15:cx+16]*=.47
    tga(stem.with_name(stem.name+'_mm.tga'),mini)
    tga(stem.with_name(stem.name+'_icon.tga'),mini*1.12)


def film(data,j):
    """High frequency tide marks, capillaries and wrecked colony surfaces."""
    rng=np.random.default_rng(77403+j)
    folder=data/'art/decals/k5'
    folder.mkdir(parents=True,exist_ok=True)
    names=[]
    def save(name,col,alpha):
        arr=np.empty((*alpha.shape,4),'u1')
        arr[:,:,:3]=np.clip(col[:,:,::-1],0,255)
        arr[:,:,3]=(255*sat(alpha)).astype('u1')
        (folder/(name+'.tga')).write_bytes(pack('BBB9xHHBB',0,0,2,512,512,32,8)+arr.tobytes())
        names.append('art/decals/k5/'+name)
    px=(np.arange(512,dtype='f')+.5)-256
    x,z=np.meshgrid(px,px)
    def N(d):return noise(rng,x,z,d)
    fine=N(1.3)
    haz=N(39)*.62+N(16)*.37+N(5)*.24+fine*.1
    edge=sat((250-np.maximum(abs(x),abs(z)))*.07)
    for k in range(2):
        X=x+haz*6;Z=z+N(21)*4
        r=np.hypot(X,Z)
        ang=np.arctan2(Z,X)
        a=ang+.23*np.sin(r*.034+k)+.073*np.cos(r*.066+ang*3)+.025*haz
        w=135+28*np.sin(5*a+j)+22*np.cos(7*a+.5*j)+haz*15
        body=sat((w-r)*.036+.54+fine*.05)
        rays=np.abs(np.sin((6+k)*a+k*2.7))
        sinew=np.exp(-np.square(rays*(2.2+.085*r)))
        branch=np.exp(-np.square(np.sin(17*a+.069*r+k)*6.8))
        thread=np.exp(-np.square(np.sin(41*a+.061*r-haz)*7.1))
        stripe=np.sin(r*.48+haz*2+np.cos(8*a))
        veins=sat(sinew+.53*branch+.24*thread)*(1+.12*stripe)
        relief=veins*(1+.07*fine)
        dy,dx=np.gradient(relief)
        shine=sat((dy*.6-dx*.81)*3)
        tone=np.asarray([[93,32,73],[119,53,45],[117,53,47],[104,34,41],[86,44,74]][j],'f')
        out=tone*.68+(fine*6+haz*19)[:,:,None]
        out=mix(out,[35,17,29],sat(veins*3))
        out=mix(out,tone*1.49,sat((veins-.18)*1.3))
        out=mix(out,[251,168,101],sat(veins*1.16-1+shine*.73))
        out+=((dy*.6-dx*.81)*106+veins*stripe*14)[:,:,None]
        alpha=sat(body*.81+sat(veins*3)*sat((235-r)*.025))
        save('root_%s_%s'%(j,k),out,alpha*edge*.94)
    wear=sat(.62+fine*.29+N(4)*.26+haz*.34)
    out=np.asarray([[115,145,163],[94,109,91],[82,90,68],[75,75,78],[89,76,71]][j],dtype='f')+(haz*18+fine*10)[:,:,None]
    line=abs(z)
    if j in (0,3):
        seam=(repeat(x,96)<2)|(repeat(z,96)<2)
        out=mix(out,[31,29,30],seam*.62)
        out=mix(out,[33,31,34],sat((126-line)*.3)*.51)
        out=mix(out,[246,190,67],(abs(line-110)<5)*wear)
        out=mix(out,[216,216,198],(line<5)*(repeat(x,77)<24)*wear)
        out=mix(out,[24,21,23],(abs(line-146)<14)*wear)
        out=mix(out,[245,172,46],(abs(line-146)<12)*(repeat(x+z,24)<5)*wear)
        out=mix(out,[21,24,28],(abs(line-58)<13)*wear*.35)
        alpha=sat((198-line)*.028)*(.8 if j==3 else .46)
    elif j==1:
        pool=sat((137-line+haz*15)*.027)
        out=mix(out,[38,72,65],pool)
        out=mix(out,[189,203,152],(abs(line-128+haz*11)<13)*wear)
        out+=((.5+.5*np.cos(z*.18+haz*4))*35)[:,:,None]
        alpha=sat((194-line)*.021)*.85
    elif j==2:
        out=mix(out,[40,55,49],((repeat(x,75)<5)|(repeat(z,102)<6))*wear)
        out=mix(out,[175,203,188],((repeat(x,75)<1.9)|(repeat(z,102)<2.5))*wear)
        out=mix(out,[170,195,170],sat(N(5)*.95-.64)*wear)
        alpha=sat((214-line)*.02)*.78
    else:
        crack=np.abs(np.sin(z*.019+x*.008+haz*.28))
        out=mix(out,[55,37,44],sat(.9-crack))
        out=mix(out,[208,143,84],sat(.21-crack)*3*wear)
        alpha=sat((201-line)*.019)*.72
    save('colony_'+str(j),out,alpha*edge)
    return names
