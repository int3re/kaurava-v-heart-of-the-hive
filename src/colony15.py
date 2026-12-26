"""Blender 4.5 / Kaurava V. Offline study of the playable citadel, no game access.

blender --background --factory-startup --python-exit-code 1 --python colony15.py -- --source terrain --view nest
blender --background --factory-startup --python-exit-code 1 --python colony15.py -- --source build --view nest colony

Use --draft for framing. The full scene comes from the actual SGB placements,
height grid, road plates, and private WHM aliases. Industrial remains, spores,
the sky, and lighting are illustrative set dressing for this study.
"""
from pathlib import Path
import math,sys,os,struct,json,argparse,random
import bpy
import numpy as np
from mathutils import Vector
from math import sin,cos,pi

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
sys.dont_write_bytecode=True
import remesh15
V=ROOT.parent/'local/kaurava/film-engine/v15'
OUT=V/'colony'
OUT.mkdir(exist_ok=True,parents=True)
parser=argparse.ArgumentParser()
parser.add_argument('--source',choices=['auto','terrain','build','snapshot'],default='auto')
parser.add_argument('--view',nargs='+',choices=['nest','colony','rift','mouth','node','court'],default=['nest'])
parser.add_argument('--draft',action='store_true')
parser.add_argument('--width',type=int)
parser.add_argument('--height',type=int)
parser.add_argument('--samples',type=int)
parser.add_argument('--device',choices=['CPU','OPTIX','CUDA'],default='CPU')
parser.add_argument('--threads',type=int,default=8)
parser.add_argument('--tag',default='')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
if not all(c.isalnum() or c in '-_' for c in args.tag):raise ValueError('Unsafe tag')
BUILD=V/'build/KauravaNative/Mod/Data'
WHM=Path('art/ebps/races/tyranids/structures')
FINAL=V/'preview/finaltextures/materials.json'
if args.source=='auto':
    args.source='build' if (BUILD/WHM/'k5nursery.whm').is_file() and FINAL.exists() else 'terrain'
if args.source=='snapshot':
    import hashlib
    snapshot=OUT/'updated'
    for path,sha in json.loads((snapshot/'id.json').read_text('utf8')).items():
        if hashlib.sha256((snapshot/path).read_bytes()).hexdigest()!=sha:
            raise RuntimeError('Staged model or texture changed: '+path)
    BUILD=snapshot/'Data'
    FINAL=snapshot/'textures/materials.json'
live=args.source in ('build','snapshot')
DATA=BUILD if live else V/'terrain/Data'
NEST=DATA/WHM/'k5nursery.whm' if live else V/'prior/KauravaNative/Mod/Data'/WHM/'k5nursery.whm'
NODE=DATA/WHM/('k5synapse.whm' if live else 'k5c_capillarytower.whm')
materials=json.loads((FINAL if live else V/'preview/textures/materials.json').read_text('utf-8-sig'))
if not (NEST.exists() and NODE.exists()):raise FileNotFoundError((NEST,NODE))
# A model-only pass can precede the full campaign build. Use the separate
# validated sector in that case, and switch to the packaged map once ready.
SECTOR=DATA if (DATA/'scenarios/sp/4p_k5_cistern.sgb').is_file() else V/'terrain/Data'
MAP=SECTOR/'scenarios/sp/4p_k5_cistern'
rng=random.Random(31005)
def walk(raw):
    for k,v,n,b in remesh15._chunks(raw):
        if k.startswith(b'FOLD'):yield from walk(b)
        else:yield k,b
sgb=list(walk(MAP.with_suffix('.sgb').read_bytes()[24:]))
src=dict(sgb)
height=np.frombuffer(src[b'DATAHMAP'],dtype='u1',offset=8).reshape((257,257))*.25
def sea(x,z):
    c=128+x/2;r=128+z/2
    i,j=int(c),int(r)
    u,v=c-i,r-j
    return (height[j,i]*(1-u)+height[j,i+1]*u)*(1-v)+(height[j+1,i]*(1-u)+height[j+1,i+1]*u)*v
def strings(key,ids=False):
    arr=[];p=4;data=src[key]
    for _ in range(struct.unpack_from('<I',data)[0]):
        name,p=remesh15._text(data,p)
        arr.append(name.lower().replace('\\','/'))
        if ids:p+=4
    return arr
names=strings(b'DATAEBPT')
models=[]
for kind,b in sgb:
    if kind!=b'DATAENTI':continue
    key,idx,c,_,sn,*rest=struct.unpack_from('<II12f',b)
    x,y,z=rest[-3:]
    models.append((Path(names[idx]).stem,x,z,y,math.atan2(sn,c)))
print('Citadel',len(models),'entities',flush=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.engine='CYCLES'
sc.render.resolution_percentage=100
sc.render.resolution_x=args.width or (880 if args.draft else 1920)
sc.render.resolution_y=args.height or round(sc.render.resolution_x*1061/1920)
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGB'
sc.render.image_settings.compression=28
sc.cycles.samples=args.samples or (4 if args.draft else 24)
sc.cycles.max_bounces=4
sc.cycles.diffuse_bounces=2
sc.cycles.glossy_bounces=2
sc.cycles.transparent_max_bounces=2
sc.cycles.sample_clamp_indirect=4
sc.cycles.use_denoising=True
sc.cycles.use_adaptive_sampling=True
sc.render.threads_mode='FIXED'
sc.render.threads=args.threads
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
sc.view_settings.exposure=.03
if args.device!='CPU':
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type=args.device
    prefs.get_devices()
    for dev in prefs.devices:dev.use=(dev.type==args.device)
    if not any(d.use for d in prefs.devices):raise ValueError('Device unavailable')
    sc.cycles.device='GPU'

def newmat(name):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    return m,m.node_tree,m.node_tree.nodes.get('Principled BSDF')
def put(tree,node,key,val):
    if hasattr(val,'is_output'):tree.links.new(val,node.inputs[key])
    else:node.inputs[key].default_value=val
def calc(tree,op,a,b):
    f=tree.nodes.new('ShaderNodeMath');f.operation=op
    put(tree,f,0,a);put(tree,f,1,b)
    return f.outputs[0]
def ramp(tree,value,stops):
    f=tree.nodes.new('ShaderNodeValToRGB')
    put(tree,f,0,value)
    for i,(p,c) in enumerate(stops):
        el=f.color_ramp.elements[i] if i<2 else f.color_ramp.elements.new(p)
        el.position=p;el.color=(*c,1)
    return f.outputs[0]
def tint(tree,col,factor,second,method='MIX'):
    node=tree.nodes.new('ShaderNodeMixRGB')
    node.blend_type=method
    put(tree,node,0,factor);put(tree,node,1,col);put(tree,node,2,second)
    return node.outputs[0]
def noise(tree,scale,coord=None):
    n=tree.nodes.new('ShaderNodeTexNoise')
    if coord is not None:put(tree,n,0,coord)
    put(tree,n,'Scale',scale)
    put(tree,n,'Detail',4.)
    put(tree,n,'Roughness',.64)
    return n.outputs[0]
def bump(tree,p,value,amount,depth):
    b=tree.nodes.new('ShaderNodeBump')
    put(tree,b,'Height',value);put(tree,b,'Strength',amount);put(tree,b,'Distance',depth)
    put(tree,p,'Normal',b.outputs[0])
def flat(name,c,rough=.6,metal=0.,light=0.):
    m,t,p=newmat(name)
    put(t,p,'Base Color',(*c,1));put(t,p,'Roughness',rough);put(t,p,'Metallic',metal)
    if light:
        put(t,p,'Emission Color',(*c,1));put(t,p,'Emission Strength',light)
    return m
def texture(tree,tex):
    n=tree.nodes.new('ShaderNodeTexImage');n.image=tex
    return n.outputs[0]
def attach(name,mesh):
    ob=bpy.data.objects.new(name,mesh)
    sc.collection.objects.link(ob)
    return ob
def geometry(name,points,faces,uv=None,normal=None):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(points,[],faces)
    mesh.update()
    mesh.polygons.foreach_set('use_smooth',np.ones(len(mesh.polygons),bool))
    if uv is not None:
        layer=mesh.uv_layers.new(name='Surface')
        idx=np.empty(len(mesh.loops),dtype='i')
        mesh.loops.foreach_get('vertex_index',idx)
        layer.data.foreach_set('uv',np.asarray(uv,'f')[idx].ravel())
    if normal is not None:
        mesh.normals_split_custom_set_from_vertices(normal)
    return mesh

def matsoil():
    # Flatten the same colour sheets as the game into one texture atlas in
    # memory. Make a separate height input; no changes to any source image.
    n=2048 if args.draft else 4096
    extent=165
    def read(path):
        b=path.read_bytes()
        w,h=struct.unpack_from('<HH',b,12)
        assert b[2]==2 and b[16]==32
        a=np.frombuffer(b,dtype='u1',offset=18,count=w*h*4).reshape(h,w,4)
        return a[:,:,[2,1,0,3]]
    surface=read(MAP.with_suffix('.tga'))
    pos=(np.arange(n,dtype='f')+.5)*(extent*2/n)-extent
    coord=pos*2+511.5
    ref=np.floor(coord).astype('i')
    f=coord-ref
    pixels=np.empty((n,n,4),'u1')
    # Ground map samples are 0.5 m apart. Match bilinear texture filtering
    # without duplicating all working channels at maximum atlas resolution.
    for i in range(0,n,96):
        q=slice(i,i+96)
        fx=f[None,:,None];fz=f[q,None,None]
        X=ref[None,:];Z=ref[q,None]
        pixels[q]=((1-fz)*((1-fx)*surface[Z,X]+fx*surface[Z,X+1])
                   +fz*((1-fx)*surface[Z+1,X]+fx*surface[Z+1,X+1]))
    tex=strings(b'DATASMAP',True)
    items=src[b'DATAENTY'][4:]
    cache={}
    for i,j,x,z,d,a in struct.iter_unpack('<II4f',items):
        path=SECTOR/(tex[j-100]+'.tga')
        if not path.exists():continue
        if path not in cache:cache[path]=read(path)
        image=cache[path]
        w=d*512
        col=slice(*np.searchsorted(pos,[x-w*.72,x+w*.72]))
        row=slice(*np.searchsorted(pos,[z-w*.72,z+w*.72]))
        dx=(pos[None,col]-x)/w;dz=(pos[row,None]-z)/w
        u=.5+dx*cos(a)-dz*sin(a)
        v=.5+dz*cos(a)+dx*sin(a)
        sample=image[np.clip((v*512).astype('i'),0,511),np.clip((u*512).astype('i'),0,511)]
        alpha=sample[:,:,3].astype('f')/255
        alpha[(abs(u-.5)>.5)|(abs(v-.5)>.5)]=0
        target=pixels[row,col,:3]
        target[:]=target+(sample[:,:,:3].astype('f')-target)*alpha[:,:,None]
    img=bpy.data.images.new('Hive surface',width=n,height=n,alpha=False,float_buffer=False)
    img.colorspace_settings.name='Non-Color'
    img.pixels.foreach_set((pixels.astype('f')/255.).ravel())
    img.update()
    image=img
    m,t,p=newmat('Frozen slag and living capillaries')
    color=texture(t,image)
    g=t.nodes.new('ShaderNodeGamma');put(t,g,'Color',color);put(t,g,'Gamma',2.2)
    coord=t.nodes.new('ShaderNodeTexCoord').outputs['Object']
    rock=noise(t,1.52,coord);dust=noise(t,7.5,coord)
    col=tint(t,g.outputs[0],.57,rock,'MULTIPLY')
    put(t,p,'Base Color',tint(t,col,.5,dust,'MULTIPLY'))
    put(t,p,'Roughness',calc(t,'ADD',.52,calc(t,'MULTIPLY',rock,.43)))
    put(t,p,'Specular IOR Level',.22)
    relief=tint(t,color,.29,dust)
    bump(t,p,relief,.84,.285)
    return m,extent

def floor():
    mat,extent=matsoil()
    n=257
    xyz=[];faces=[];uv=[]
    for j in range(n):
        for i in range(n):
            x,z=(i-128)*2,(j-128)*2
            xyz.append((x,-z,height[j,i]+.062*sin(x*3.1+z*.55)*cos(z*2.35-x*.45)))
            uv.append((.5+x/(extent*2),.5+z/(extent*2)))
            if i and j:
                a=j*n+i
                faces.append((a,a-n,a-n-1,a-1))
    mesh=geometry('Ground',xyz,faces,uv)
    mesh.materials.append(mat)
    attach('Kaurava V',mesh)
floor()

shaders={}
def skin(key):
    key=key.lower().replace('\\','/')
    if key in shaders:return shaders[key]
    image=bpy.data.images.load(str(materials[key]),check_existing=True)
    m,t,p=newmat(Path(key).stem)
    col=texture(t,image)
    put(t,p,'Base Color',col)
    gray=t.nodes.new('ShaderNodeRGBToBW');put(t,gray,0,col)
    put(t,p,'Roughness',calc(t,'ADD',.4,calc(t,'MULTIPLY',gray.outputs[0],.45)))
    put(t,p,'Coat Weight',.17)
    put(t,p,'Coat Roughness',.21)
    micro=noise(t,78)
    bump(t,p,tint(t,gray.outputs[0],.16,micro),.63,.085)
    # Pigmented sacs and lava fissures are visible to the camera in dusk.
    split=t.nodes.new('ShaderNodeSeparateColor')
    put(t,split,0,col)
    lum=calc(t,'MAXIMUM',split.outputs[1],calc(t,'MULTIPLY',split.outputs[0],.58))
    glow=calc(t,'MAXIMUM',0.,calc(t,'SUBTRACT',lum,.27))
    put(t,p,'Emission Color',col)
    put(t,p,'Emission Strength',calc(t,'MULTIPLY',glow,2.4))
    shaders[key]=m
    return m

meshes={}
def model(path,x,z,y,a):
    if path not in meshes:
        asset=remesh15.read(path.read_bytes())
        xyz=[];normal=[];uv=[];tri=[];slot=[];mats=[]
        count=0
        for part in asset.meshes:
            xyz.append(part.positions[:,[0,2,1]]*[1,-1,1])
            normal.append(part.normals[:,[0,2,1]]*[1,-1,1])
            uv.append(np.column_stack([part.uv[:,0],1-part.uv[:,1]]))
            for group in part.materials:
                mat=skin(group.name)
                if mat not in mats:mats.append(mat)
                tri.append(group.faces.astype('i')+count)
                slot.extend([mats.index(mat)]*len(group.faces))
            count+=len(part.positions)
        mesh=geometry(path.stem,np.vstack(xyz).tolist(),np.vstack(tri).tolist(),np.vstack(uv),np.vstack(normal).tolist())
        for mat in mats:mesh.materials.append(mat)
        mesh.polygons.foreach_set('material_index',np.array(slot,'i'))
        meshes[path]=mesh
        print(path.stem,len(mesh.vertices),'vertices',len(mesh.polygons),'triangles',flush=True)
    ob=attach(path.stem,meshes[path])
    ob.location=(x,-z,y-.09)
    ob.rotation_euler[2]=-a
    return ob
for name,x,z,y,a in models:
    if name.startswith('k5c_'):model(DATA/WHM/(name+'.whm'),x,z,y,a)
model(NEST,56,56,sea(56,56),0)
for x,z in [(56,-8),(-8,56)]:
    model(NODE,x,z,sea(x,z),0)
print('Colony loaded',len(meshes),'unique WHM files',flush=True)

# Lightweight original set dressing for the old industrial wall fragments,
# positioned using the non-playable props recorded in the map.
metal=flat('Dark iron',(.059,.045,.045),.54,.56)
brass=flat('Oxidised brass',(.22,.108,.053),.47,.65)
stone=flat('Clinker brick',(.119,.092,.097),.87)
ash=flat('Cold ballast',(.055,.058,.068),.78)
sac=flat('Spore cyst',(.30,.034,.065),.31)
gold=flat('Airborne pollen',(.95,.33,.041),.55,0,3.8)
molten=flat('Orange heat',(.96,.18,.018),.4,0,4)
parts={}
def shape(key,material):
    if (key,material) not in parts:
        if key=='box':bpy.ops.mesh.primitive_cube_add(size=1)
        elif key=='drum':bpy.ops.mesh.primitive_cylinder_add(vertices=12,radius=1,depth=1)
        else:bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=1)
        ob=bpy.context.object
        me=ob.data
        me.materials.append(material)
        if key=='sac':me.polygons.foreach_set('use_smooth',np.ones(len(me.polygons),bool))
        parts[key,material]=me
        bpy.data.objects.remove(ob,do_unlink=True)
    return parts[key,material]
def prop(key,m,x,z,y,w,d,h,angle=0):
    ob=attach(key,shape(key,m))
    ob.location=(x,-z,y)
    ob.scale=(w,d,h)
    ob.rotation_euler[2]=-angle
    return ob
def spore(x,z,y,r):
    prop('sac',gold,x,z,y,r,r,.93*r)
def pipe(m,x,z,y,X,Z,Y,r):
    a=Vector((x,-z,y));b=Vector((X,-Z,Y))
    ob=attach('Pipe',shape('drum',m))
    ob.location=(a+b)*.5
    ob.rotation_euler=(b-a).to_track_quat('Z','Y').to_euler()
    ob.scale=(r,r,(b-a).length)
def point(name,x,z,y,energy,c,radius):
    obj=bpy.data.lights.new(name,type='POINT')
    obj.energy=energy;obj.color=c;obj.shadow_soft_size=radius
    attach(name,obj).location=x,-z,y

for name,x,z,y,a in models:
    if name.startswith('corruption_bubble'):
        for i in range(3):
            r=rng.uniform(.18,.86)
            prop('sac',sac,x+rng.uniform(-.7,.7),z+rng.uniform(-.7,.7),y-.08,r,r*.81,r*1.12,a)
    elif name.startswith('corruption_tentacle'):
        for i in range(3):
            r=rng.uniform(.38,.85)
            px=x+rng.uniform(-1.1,1.1);pz=z+rng.uniform(-1.1,1.1)
            prop('sac',sac,px,pz,y,r,r*.75,1.1*r,a)
    elif any(k in name for k in ('ruble','twistedmetal','guard_debris','volcanic','roadchunk','rebar','russ_')):
        for i in range(9):
            r=rng.uniform(.19,1.44)
            obj=prop('stone',stone if i%2 else ash,x+rng.uniform(-2,2),z+rng.uniform(-2,2),y-.05,r*1.32,r,r*.86,rng.random()*6)
            obj.rotation_euler[0]=rng.uniform(-1,1)
    elif 'factory_wall' in name or 'factory_corner' in name:
        w=.93 if 'corner' in name else 4.3
        h=rng.uniform(3.2,7.2)
        for j in range(3):
            t=(j-1)*w*.73
            X=x-sin(a)*t;Z=z+cos(a)*t
            H=h*(1+rng.uniform(-.4,.15))
            prop('box',stone,X,Z,y+H*.5-.4,1.1,w*.74,H,a)
            prop('box',metal,X,Z,y+H-.52,1.23,w*.74,.33,a)
            prop('box',metal,X,Z,y+H*.51-.4,1.22,.3,H*1.05,a)

            # Cast-iron ribs, broken inspection slots, and ember-lit vents.
            if w>1:
                for side in (-1,1):
                    face=side*.593
                    xx=X+cos(a)*face; zz=Z+sin(a)*face
                    for t in range(4):
                        shift=(t-1.5)*.51
                        xx1=xx-sin(a)*shift;zz1=zz+cos(a)*shift
                        prop('box',ash,xx1,zz1,y+H*.7,.089,.42,H*.26,a)
                        if (t+j)%3==0:
                            prop('box',molten,xx1+side*cos(a)*.045,zz1+side*sin(a)*.045,y+H*.71,.022,.13,H*.16,a)
                    for t in (.23,.49,.87):
                        prop('box',brass if t==.49 else metal,xx,zz,y+H*t,.29,w*.74,.17,a)
                    obj=prop('box',metal,xx,zz,y+H*.31,.33,w*.12,H*.69,a)
                for q in (0,1):
                    rx=X+cos(a)*.85-sin(a)*q
                    rz=Z+sin(a)*.85+cos(a)*q
                    pipe(brass,rx,rz,y,rx,rz,y+H*.64,.075)
            for i in range(2):
                prop('drum',brass,X+rng.uniform(-.39,.39),Z+rng.uniform(-.35,.35),y+H,.056,.056,rng.uniform(1,2.7))
    elif 'smoke_stack' in name:
        h=rng.uniform(14,22) if name.endswith('_00') else rng.uniform(5,9)
        prop('drum',stone,x,z,y+h/2-.6,2.,2.,h)
        for j in range(6):prop('drum',metal,x,z,y+1+j*(h-2)/5,2.15,2.15,.42)
        prop('drum',brass,x,z,y+h-.6,2.03,2.03,.22)
        prop('drum',ash,x,z,y+h-.46,1.71,1.71,.31)
        for i in range(6):
            a=i*pi/3
            rx=x+2.03*cos(a);rz=z+2.03*sin(a)
            prop('box',metal,rx,rz,y+h*.33,.56,.47,h*.75,a)
            px=x+2.48*cos(a);pz=z+2.48*sin(a)
            pipe(metal,px,pz,y,rx,rz,y+h*.80,.17)
            if i%2==0:prop('drum',brass,rx,rz,y+h*.69,.18,.18,h*.84)
    elif 'pipes_10m' in name or 'pipes_03m' in name:
        length=10 if '10m' in name else 3
        X=x+cos(a)*length;Z=z+sin(a)*length;H=y+5.25
        pipe(metal,x,z,H,X,Z,H,.87)
        for n in (0,.5,1.):
            p=x+(X-x)*n;q=z+(Z-z)*n
            pipe(brass,p,q,H,p+.21*cos(a),q+.21*sin(a),H,.96)
            if n!=.5:
                prop('box',metal,p,q,y+2,1.23,1.2,5.5,a)
    elif 'sandbags' in name:
        for i in range(3):
            prop('sac',stone,x,z,y+.22+i*.34,1.24,.47,.29,a)
    elif 'oildrum' in name:
        prop('drum',metal,x,z,y+.48,.39,.39,1.08)
        prop('drum',brass,x,z,y+.87,.405,.405,.11)
    elif 'fire_01' in name:
        prop('sac',molten,x,z,y,.45,.45,1.45)
        point('Furnace',x,z,y+1.5,160,(1,.19,.04),.84)
for center in ((56,56),(56,-8),(-8,56),(80,48),(46,80),(32,80),(40,16),(87,26)):
    x,z=center
    for _ in range(68):
        angle=rng.uniform(-pi,pi);d=rng.uniform(2,15)
        u=x+d*cos(angle);v=z+d*sin(angle)
        spore(u,v,sea(u,v)+rng.random()**2*11+.5,rng.uniform(.011,.047))
for k in range(9):
    for x,z in [(56,6+k*5),(6+k*5,56)]:
        if k%2:point('Biolight',x,z,sea(x,z)+.9,42,(1,.09,.028),.63)
point('Warm oxygen',57,48,25.4,980,(1,.29,.12),2.6)
point('Synaptic vapour',51.6,50,24,192,(.42,.98,.15),1.25)
point('Node',55,-10,24,240,(1,.18,.12),1.44)

# Fine undergrowth follows the actual court rings and both infected conduits.
def shell(name,lo,hi):
    m,t,p=newmat(name)
    uv=t.nodes.new('ShaderNodeTexCoord').outputs['Object']
    pattern=noise(t,2.4,uv)
    pulse=ramp(t,pattern,[(.24,lo),(.83,hi)])
    put(t,p,'Base Color',pulse)
    put(t,p,'Roughness',.48)
    bump(t,p,pattern,.84,.13)
    return m
bone=shell('Ribbed claws',(.085,.012,.022),(.68,.27,.11))
clot=shell('Mature arteries',(.038,.004,.024),(.215,.028,.039))
fiber=shell('Fresh tendons',(.084,.014,.025),(.43,.11,.056))
shellrock=shell('Black scales',(.021,.017,.024),(.109,.062,.047))
roots={}
def sprig(mat,points):
    if mat not in roots:
        data=bpy.data.curves.new(mat.name,'CURVE')
        data.dimensions='3D';data.resolution_u=2
        data.bevel_depth=1;data.bevel_resolution=1
        data.materials.append(mat)
        attach(mat.name,data);roots[mat]=data
    sp=roots[mat].splines.new('POLY')
    sp.points.add(len(points)-1)
    for vertex,(x,z,y,r) in zip(sp.points,points):
        vertex.co=(x,-z,y,1);vertex.radius=max(.005,r)
for nm,cx,cz,yaw in [(n,x,z,a) for n,x,z,y,a in models if n.startswith('k5c_') and max(abs(x),abs(z))<126]+[('nest',56,56,0),('node',56,-8,0),('node',-8,56,0)]:
    special=nm=='nest'
    size=1.62 if special else .9
    for j in range(34 if special else 15):
        a=j*2.39+yaw
        length=rng.uniform(6,14)*size
        p=[];seed=rng.random()*5
        for k in range(21):
            t=k/20
            heading=a+.13*sin(t*9+seed)+.16*sin(t*3+seed)
            X=cx+cos(heading)*length*t;Z=cz+sin(heading)*length*t
            radius=(.42+.18*sin(k*2.3))*(1-t**.56)*size
            p.append((X,Z,sea(X,Z)-.036+radius*.17,radius))
        sprig(clot if j%3 else fiber,p)
        if j%2==0:
            X,Z,H,r=p[10]
            q=rng.uniform(.25,.5)*size
            prop('sac',clot,X,Z,H,q,q*.85,q*1.35)
            prop('sac',fiber,X+rng.uniform(-.56,.36),Z-.47,H,q*.44,q*.62,q*.53)
    if special:
        for i in range(24):
            a=2*pi*i/24
            if sin(a)<-.74 or cos(a)<-.90:continue
            length=9.8+rng.uniform(-.45,.45)
            h=rng.uniform(1,2.45)
            pointline=[]
            for j in range(9):
                t=j/8
                radius=length+.7*sin(t*3)-t
                X=cx+cos(a)*radius;Z=cz+sin(a)*radius
                pointline.append((X,Z,sea(X,Z)-.13+t*h,(1-t)**.81*.44))
            sprig(bone,pointline)
for s in (-1,1):
    for axis in (0,1):
        for j in range(-2,3):
            p=[]
            for k in range(83):
                t=k/82
                q=56+j*.78+.6*sin(t*13+.2*j)+.36*sin(t*35+.69*j)
                v=-8+64*t
                x,z=(q*s,v*s) if axis else (v*s,q*s)
                r=(.52-.112*abs(j))*(.95+.19*sin(k*2))
                p.append((x,z,sea(x,z)+.034,r))
            sprig(clot if abs(j)!=1 else fiber,p)
            if j:continue
            for k,(x,z,y,r) in enumerate(p):
                if k%2:continue
                for side in (-1,1):
                    curve=[]
                    for v in range(9):
                        t=v/8
                        d=side*(t*2.5+.32)
                        u=.72*t*t
                        X=x+(d if axis else u);Z=z+(u if axis else d)
                        curve.append((X,Z,sea(X,Z)+.28+.47*sin(t*3.1)-t*.42,.23*(1-t**1.5)))
                    sprig(bone if k%6==0 else clot,curve)
# Chipped ballast and iron slag avoid any floating fragments.
for name,x,z,y,a in models:
    if 'factory' in name or 'stack' in name or 'k5c_' in name or 'pipes_building' in name:
        for i in range(12):
            size=.15+rng.random()**3*.62
            X=x+rng.uniform(-6,6);Z=z+rng.uniform(-6,6)
            if max(abs(X),abs(Z))>171:continue
            obj=prop('stone',shellrock,X,Z,sea(X,Z)-.12,size*1.55,size,size*.84,rng.random()*6)
            obj.rotation_euler[0]=rng.random()

# Terrain outside the playable apron. Three ridges sample different fractal
# contours; broken rock faces provide a receding sunset horizon.
for layer,d in enumerate((185,208,239)):
    xyz=[];faces=[]
    levels=8;steps=840
    def crag(a):
        return (5.4*sin(11*a+layer*.7)+3.6*sin(32*a+.3)+1.4*cos(66*a)+.52*sin(107*a)+1.24*sin(143*a+.38))
    for j in range(levels):
        v=j/(levels-1)
        for i in range(steps):
            a=2*pi*i/steps
            r=d+v*15+4*sin(22*a)+1.3*sin(78*a+v)+.8*cos(91*a+2.7*v)
            h=10+v*(25+layer*4+crag(a))+rng.uniform(-1.4,1.4)
            xyz.append((r*cos(a),r*sin(a),h))
            if j:
                p=j*steps+i;q=j*steps+((i+1)%steps)
                faces.append((p-steps,q-steps,q,p))
    me=geometry('Basalt escarpment',xyz,faces)
    me.materials.append(shellrock)
    attach('Basalt escarpment',me)
disk=flat('Late sun',(1,.64,.20),.3,0,23)
bpy.ops.mesh.primitive_uv_sphere_add(radius=6.1,segments=72,ring_count=36,location=(89,-255,56.2))
ob=bpy.context.object;ob.data.materials.append(disk)
for key in ('visible_shadow','visible_glossy','visible_diffuse','visible_transmission','visible_volume_scatter'):
    setattr(ob,key,False)

def sunlight(name,direction,energy,c,deg):
    sun=bpy.data.lights.new(name,type='SUN')
    sun.energy=energy;sun.color=c;sun.angle=math.radians(deg)
    ob=attach(name,sun)
    ob.rotation_euler=Vector((-direction[0],direction[1],-direction[2])).to_track_quat('-Z','Y').to_euler()
    return ob
sunlight('Setting sun',(.49,.97,.27),9.2,(1,.43,.17),4)
sunlight('Cold rim',(-.76,.18,.58),2.1,(.33,.59,1),18)
sunlight('Diffuse light',(-.21,-.51,1),1.23,(.91,.76,.83),44)
sc.world=bpy.data.worlds.new('Spore twilight')
sc.world.use_nodes=True
t=sc.world.node_tree
back=t.nodes.get('Background')
direction=t.nodes.new('ShaderNodeTexCoord').outputs['Generated']
sep=t.nodes.new('ShaderNodeSeparateXYZ')
put(t,sep,0,direction)
up=calc(t,'ADD',.17,calc(t,'MULTIPLY',sep.outputs['Z'],-1))
cloud=noise(t,9.3,direction)
y=calc(t,'ADD',up,calc(t,'MULTIPLY',cloud,.22))
sky=ramp(t,y,[(0,(.12,.064,.125)),(.21,(1.93,.48,.18)),(.282,(5.4,1.94,.56)),
              (.36,(1.5,.39,.2)),(.50,(.39,.14,.22)),(.76,(.105,.075,.16)),(1,(.056,.054,.108))])
rays=t.nodes.new('ShaderNodeLightPath')
lightcolor=tint(t,(.235,.196,.288,1),rays.outputs['Is Camera Ray'],sky)
put(t,back,0,lightcolor);put(t,back,1,.79)
sc.world.mist_settings.start=21
sc.world.mist_settings.depth=169
sc.world.mist_settings.falloff='LINEAR'
sc.view_layers[0].use_pass_mist=True
sc.use_nodes=True
t=sc.node_tree
t.nodes.clear()
r=t.nodes.new('CompositorNodeRLayers')
fac=t.nodes.new('CompositorNodeMath');fac.operation='MULTIPLY'
put(t,fac,0,r.outputs['Mist']);put(t,fac,1,.84)
mix=t.nodes.new('CompositorNodeMixRGB')
put(t,mix,0,fac.outputs[0]);put(t,mix,1,r.outputs['Image']);put(t,mix,2,(.24,.105,.139,1))
bloom=t.nodes.new('CompositorNodeGlare')
bloom.glare_type='FOG_GLOW';bloom.quality='HIGH'
put(t,bloom,0,mix.outputs[0])
if 'Threshold' in bloom.inputs:put(t,bloom,'Threshold',1.45)
if 'Strength' in bloom.inputs:put(t,bloom,'Strength',.47)
out=t.nodes.new('CompositorNodeComposite');put(t,out,0,bloom.outputs[0])
camera=attach('Cinematic camera',bpy.data.cameras.new('35 mm lens'))
camera.data.clip_start=.1;camera.data.clip_end=650
sc.camera=camera
views={
    'nest':((40,17,31.8),(60,56,28.85),32),
    'colony':((7,-12,56),(48,38,25),33),
    'rift':((71,-25,38),(46,50,24),40),
    'mouth':((60,23,27.8),(58,55,29.3),25),
    'node':((27,-48,32.5),(54,-6,29.3),31),
    'court':((122,18,56),(44,46,25),44)}
for shot in args.view:
    pos,focus,lens=views[shot]
    to_world=lambda p:Vector((p[0],-p[1],p[2]))
    camera.location=to_world(pos)
    camera.rotation_euler=(to_world(focus)-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.lens=lens
    filename='-'.join(q for q in ('build' if live else 'terrain',shot,'draft' if args.draft else '',args.tag) if q)
    sc.render.filepath=str(OUT/(filename+'.png'))
    print('Rendering',Path(filename).name,flush=True)
    bpy.ops.render.render(write_still=True)
print('Colony study complete',flush=True)
